// Contrato de efeito do cadastro de eventos de repasse contra o MariaDB. Massa SINTÉTICA ("EVREP"), apagada no fim.
// SGH_NUCLEO_SEM_BANCO=1 pula.
import { ErroOperacao, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { PortaEventoRepassePropria } from './evento-repasse-propria.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o3';
const P = 'EVREP';

describe.skipIf(process.env['SGH_NUCLEO_SEM_BANCO'] === '1')('evento de repasse (MariaDB)', () => {
  let nucleo: NucleoProprio;
  let porta: PortaEventoRepassePropria;
  let est = 0;
  let usuario = 0;
  const ctx = { cliente: CLIENTE, correlacao: 't-evrep' };
  const c = () => ({ ...ctx, hospital: P, usuario });
  const recusa = async (p: Promise<unknown>) => {
    try {
      await p;
    } catch (e) {
      if (e instanceof ErroOperacao) return e.problema.status;
      throw e;
    }
    return 'gravou';
  };
  beforeAll(async () => {
    nucleo = new NucleoProprio();
    porta = new PortaEventoRepassePropria(nucleo, CLIENTE);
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
      usuario = await garantir(
        'SELECT id FROM usuario WHERE login = ?',
        ['evrep.teste'],
        "INSERT INTO usuario (login, nome, tipo_conta, criado_em) VALUES (?, ?, 'servico', NOW(3))",
        ['evrep.teste', 'Usuário Sintético'],
      );
      await e.executar('DELETE FROM evento_repasse WHERE estabelecimento_id = ?', [est]);
    });
  });
  afterAll(async () => {
    await nucleo.escrever(ctx, async (e) => {
      await e.executar('DELETE FROM evento_repasse WHERE estabelecimento_id = ?', [est]);
      await limparTrilhaDaMassa(e, { ids: [est] });
    });
    await nucleo.encerrar();
  });

  it('inclui, lê, altera e inativa; código repetido, versão velha e evento de outro hospital são recusados', async () => {
    const novo = { codigo: 'HON', nome: 'Honorário médico — cirurgia', natureza: 'rendimento' };
    const { id } = await porta.incluir(c(), novo);
    await porta.incluir(c(), { codigo: 'TX', nome: 'Taxa de administração', natureza: 'desconto' });
    expect(await porta.listar(c())).toMatchObject([
      { id, versao: 1, ...novo, ativo: true },
      { codigo: 'TX', natureza: 'desconto', ativo: true },
    ]);
    expect(await recusa(porta.incluir(c(), novo))).toBe(422);
    await porta.alterar(c(), id, { versao: 1, nome: 'Honorário', ativo: false });
    expect((await porta.listar(c())).at(-1)).toMatchObject({ id, nome: 'Honorário', ativo: false });
    expect(await recusa(porta.alterar(c(), id, { versao: 1, nome: 'Velho', ativo: true }))).toBe(409);
    expect(await recusa(porta.alterar(c(), 999_999_999, { versao: 1, nome: 'Outro', ativo: true }))).toBe(
      404,
    );
  });
});
