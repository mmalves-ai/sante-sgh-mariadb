// Modelo do checklist cirúrgico contra o MariaDB (cliente de teste), massa SINTÉTICA: sem modelo gravado vale o de
// fábrica; gravar cria a versão 1 e lê igual; alterar cria a 2 e encerra a 1, que continua legível pelo checklist aberto
// nela; a versão velha é recusada; outro estabelecimento não vê. SGH_NUCLEO_SEM_BANCO=1 pula.
import { LISTA_CHECKLIST_VIGENTE } from '@sgh/contratos';
import { type Escritor, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { PortaBlocoSeguroPropria } from './bloco-seguro-porta-propria.js';
import { codigosDosItens, itensDaLista, PortaModeloChecklistPropria } from './modelo-checklist-propria.js';

const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o4';
const P = 'rt3chk';
const P2 = `${P}b`;
const EST = 'SELECT id FROM estabelecimento WHERE codigo IN (?, ?)';
const codigoDe = (e: unknown) => (e as { problema?: { codigo?: string } }).problema?.codigo ?? String(e);

async function limpar(e: Escritor): Promise<void> {
  await e.executar(
    `DELETE i FROM item_checklist_cirurgia i JOIN modelo_checklist_cirurgia m ON m.id = i.modelo_checklist_cirurgia_id
      WHERE m.estabelecimento_id IN (${EST})`,
    [P, P2],
  );
  await e.executar(`DELETE FROM modelo_checklist_cirurgia WHERE estabelecimento_id IN (${EST})`, [P, P2]);
  await limparTrilhaDaMassa(e, { codigos: [P, P2] });
  await e.executar('DELETE FROM estabelecimento WHERE codigo IN (?, ?)', [P, P2]);
}

it('código do item novo nasce do texto, sem repetir', () => {
  expect(
    codigosDosItens([
      { codigo: 'identidade', rotulo: 'x' },
      { codigo: null, rotulo: 'Identidade' },
      { codigo: null, rotulo: 'Implante e órtese conferidos na sala' },
      { codigo: null, rotulo: '123' },
    ]),
  ).toEqual(['identidade', 'identidadeAa', 'implanteOrteseConferidosSa', 'item']);
});

describe.skipIf(SEM_BANCO)('modelo do checklist de cirurgia segura (MariaDB)', () => {
  const nucleo = new NucleoProprio();
  let usuario = 0;
  const est: number[] = [];
  const ctx = (i = 0) =>
    ({ cliente: CLIENTE, hospital: i ? P2 : P, estabelecimento: est[i]!, usuario, correlacao: P }) as never;
  const op = () => ({ ...(ctx() as object), chaveIdempotencia: '' }) as never;

  beforeAll(async () => {
    await nucleo.escrever({ cliente: CLIENTE, correlacao: P }, async (e) => {
      await limpar(e);
      const um = async (sql: string, p: unknown[] = []) =>
        Number((await e.consultar<{ id: number }>(sql, p))[0]?.id ?? 0);
      usuario = await um('SELECT id FROM usuario ORDER BY id LIMIT 1');
      for (const c of [P, P2]) {
        await e.executar(
          `INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, fuso_horario, criado_em)
           VALUES (?, ?, ?, 'America/Sao_Paulo', UTC_TIMESTAMP(3))`,
          [c, `Hospital ${c}`, `Hospital ${c} (fictício)`],
        );
        est.push(await um('SELECT id FROM estabelecimento WHERE codigo = ?', [c]));
      }
    });
  }, 60_000);
  afterAll(async () => {
    await nucleo.escrever({ cliente: CLIENTE, correlacao: P }, limpar);
    await nucleo.encerrar();
  });

  it('parte do modelo de fábrica, grava versões e guarda a anterior', async () => {
    const porta = new PortaModeloChecklistPropria(nucleo);
    const bloco = new PortaBlocoSeguroPropria(nucleo);
    const fabrica = await porta.cadastro(ctx());
    expect(fabrica).toMatchObject({ versao: 0, versoes: [] });
    expect(fabrica.itens).toEqual(itensDaLista(LISTA_CHECKLIST_VIGENTE));
    expect((await bloco.listasChecklist(ctx(), [])).vigente.versao).toBe(0);

    const itens = [
      ...fabrica.itens,
      {
        codigo: null,
        momento: 'saida' as const,
        rotulo: 'Peça anatômica identificada?',
        tipo: 'pergunta' as const,
        atencaoSe: 'nao' as const,
      },
    ];
    expect((await porta.gravar(ctx(), { versaoLida: 0, itens }, op())).versao).toBe(1);
    const v1 = await porta.cadastro(ctx());
    const gravados = itens.map((i) => ({ ...i, codigo: i.codigo ?? 'pecaAnatomicaIdentificada' }));
    expect(v1.itens).toEqual(gravados);
    const lista1 = (await bloco.listasChecklist(ctx(), [])).vigente;
    expect(lista1.itens.slice(0, -1)).toEqual(LISTA_CHECKLIST_VIGENTE.itens);
    expect(lista1.itens.at(-1)).toMatchObject({ observacaoSe: 'nao', alertaSe: 'nao' });

    const menos = v1.itens.filter((i) => i.codigo !== 'pecaAnatomicaIdentificada');
    expect((await porta.gravar(ctx(), { versaoLida: 1, itens: menos }, op())).versao).toBe(2);
    expect(await porta.gravar(ctx(), { versaoLida: 1, itens }, op()).catch(codigoDe)).toBe(
      'modelo-checklist-mudou',
    );
    expect(
      await porta
        .gravar(ctx(), { versaoLida: 2, itens: itens.filter((i) => i.momento !== 'saida') }, op())
        .then(() => 'gravou')
        .catch(() => 'recusado'),
    ).toBe('recusado');
    const v2 = await porta.cadastro(ctx());
    expect(v2.versoes.map((v) => [v.numero, v.vigente, v.fim === null])).toEqual([
      [2, true, true],
      [1, false, false],
    ]);
    // O checklist aberto na versão 1 segue com os itens dela.
    const lidas = await bloco.listasChecklist(ctx(), [lista1.versao]);
    expect(lidas.vigente.itens).toHaveLength(menos.length);
    expect(lidas.porId.get(lista1.versao)?.itens).toHaveLength(itens.length);
    expect((await porta.cadastro(ctx(1))).versao).toBe(0);
  });
});
