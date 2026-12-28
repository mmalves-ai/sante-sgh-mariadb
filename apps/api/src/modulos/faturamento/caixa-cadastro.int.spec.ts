// Contrato de efeito do cadastro de caixas e operadores contra o MariaDB. Massa SINTÉTICA com o código "CXCAD"; no fim, é
// apagada. SGH_NUCLEO_SEM_BANCO=1 pula.
import { randomUUID } from 'node:crypto';
import { type ContextoOperacao, ErroOperacao, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { caixasDoCadastro } from './caixa-cadastro-propria.js';
import { ServicoMovimentosConta } from './conta-movimentos.controller.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o2';
const P = 'CXCAD';

describe.skipIf(process.env['SGH_NUCLEO_SEM_BANCO'] === '1')('cadastro de caixas (MariaDB)', () => {
  let nucleo: NucleoProprio;
  let s: ServicoMovimentosConta;
  let est = 0;
  const pessoas: number[] = [];
  const ctx = { cliente: CLIENTE, correlacao: 'teste-cxcad' };
  const op = (): ContextoOperacao => ({
    ...ctx,
    estabelecimento: est,
    usuario: pessoas[0]!,
    chaveIdempotencia: `cxcad-${randomUUID()}`,
    reautenticadoEm: Date.now(),
  });
  const rodar = (sql: string, p: unknown[]) => nucleo.escrever(ctx, (e) => e.executar(sql, p));
  const ler = () => nucleo.lerSomente(ctx, (l) => caixasDoCadastro(l, est));
  const codigoDe = async (p: Promise<unknown>) => {
    try {
      await p;
    } catch (e) {
      if (e instanceof ErroOperacao) return JSON.stringify(e.problema);
      throw e;
    }
    throw new Error('esperava recusa');
  };
  const limpar = async () => {
    const daqui = 'SELECT id FROM caixa WHERE estabelecimento_id = ?';
    await rodar(`DELETE FROM sessao_caixa WHERE caixa_id IN (${daqui})`, [est]);
    await rodar(`DELETE FROM operador_caixa WHERE caixa_id IN (${daqui})`, [est]);
    await rodar('DELETE FROM caixa WHERE estabelecimento_id = ?', [est]);
    await rodar('DELETE FROM usuario_estabelecimento WHERE estabelecimento_id = ?', [est]);
  };
  beforeAll(async () => {
    nucleo = new NucleoProprio();
    s = new ServicoMovimentosConta(nucleo);
    await nucleo.escrever(ctx, async (e) => {
      const garantir = async (sel: string, p: unknown[], ins: string, pi: unknown[]) => {
        const x = await e.uma<{ id: number }>(sel, p);
        return x ? Number(x.id) : e.inserir(ins, pi);
      };
      est = await garantir(
        'SELECT id FROM estabelecimento WHERE codigo = ?',
        [P],
        'INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, criado_em) VALUES (?, ?, ?, NOW(3))',
        [P, 'ESTAB SINTETICO', 'ESTAB SINTETICO'],
      );
      for (const k of [1, 2, 3])
        pessoas.push(
          await garantir(
            'SELECT id FROM usuario WHERE login = ?',
            [`cxcad.${k}`],
            "INSERT INTO usuario (login, nome, tipo_conta, criado_em) VALUES (?, ?, 'servico', NOW(3))",
            [`cxcad.${k}`, `Operador Sintético ${k}`],
          ),
        );
    });
    await limpar();
    for (const u of pessoas.slice(0, 2))
      await rodar(
        "INSERT INTO usuario_estabelecimento (usuario_id, estabelecimento_id, vigencia_inicio, criado_em) VALUES (?, ?, '2020-01-01', NOW(3))",
        [u, est],
      );
  });
  afterAll(async () => {
    await limpar();
    await nucleo.escrever(ctx, (e) => limparTrilhaDaMassa(e, { ids: [est] }));
    await nucleo.encerrar();
  });

  it('cria, lê, altera, tira e devolve o operador; recusas dizem o motivo', async () => {
    const [a, b, fora] = pessoas as [number, number, number];
    const novo = {
      id: null,
      versao: null,
      codigo: 'REC1',
      descricao: 'Recepção à direita',
      ativo: true,
      operadores: [a, b],
    };
    const r = await s.gravar('caixa.gravar', op(), novo);
    const id = Number(r['id']);
    let c = (await ler()).caixas[0]!;
    expect(c).toMatchObject({ id, codigo: 'REC1', descricao: 'Recepção à direita', ativo: true });
    expect(c.operadores.map((o) => o.id).sort()).toEqual([a, b].sort());
    expect((await ler()).pessoas).toHaveLength(2);
    expect(await codigoDe(s.gravar('caixa.gravar', op(), novo))).toContain('codigo-repetido');
    const muda = (x: Record<string, unknown>) =>
      s.gravar('caixa.gravar', op(), { ...novo, id, versao: c.versao, ...x });
    expect(await codigoDe(muda({ operadores: [fora] }))).toContain('operador-de-fora');
    await rodar(
      'INSERT INTO sessao_caixa (estabelecimento_id, caixa_id, numero, operador_usuario_id, aberta_em, criado_em) VALUES (?, ?, 990001, ?, NOW(3), NOW(3))',
      [est, id, b],
    );
    expect(await codigoDe(muda({ operadores: [a] }))).toContain('caixa-aberto');
    expect(await codigoDe(muda({ ativo: false }))).toContain('caixa-aberto');
    await rodar('DELETE FROM sessao_caixa WHERE caixa_id = ?', [id]);
    await muda({ descricao: 'Recepção central', operadores: [a] });
    expect(await codigoDe(muda({}))).toContain('conflito');
    c = (await ler()).caixas[0]!;
    expect([c.descricao, c.operadores.map((o) => o.id)]).toEqual(['Recepção central', [a]]);
    // Volta no mesmo dia: a mesma linha é retomada, sem duplicar.
    await muda({ operadores: [a, b], ativo: false });
    c = (await ler()).caixas[0]!;
    expect([c.ativo, c.operadores.length]).toEqual([false, 2]);
    const q = await nucleo.lerSomente(ctx, (l) =>
      l.uma<{ q: number }>('SELECT COUNT(*) AS q FROM operador_caixa WHERE caixa_id = ?', [id]),
    );
    expect(Number(q?.q)).toBe(2);
  });
});
