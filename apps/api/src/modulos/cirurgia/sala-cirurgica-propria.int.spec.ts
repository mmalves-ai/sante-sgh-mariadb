// Cadastro da sala cirúrgica contra o MariaDB (cliente de teste), massa SINTÉTICA: a primeira sala do centro cirúrgico
// cria a unidade cirúrgica, a segunda a reaproveita; lê igual ao gravado; altera com a versão; código repetido, versão
// velha, unidade de outro tipo e outro estabelecimento são recusados; inativar guarda a linha. O profissional da
// limpeza: terceirizado incluído, lido, alterado e recusado sem empresa. SGH_NUCLEO_SEM_BANCO=1 pula.
import { type Escritor, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { PortaProfissionalHigienizacao } from '../adt/profissional-higienizacao-propria.js';
import { PortaSalaCirurgicaPropria } from './sala-cirurgica-propria.js';

const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o4';
const P = 'rt2sala';
const P2 = `${P}b`;
const EST = 'SELECT id FROM estabelecimento WHERE codigo IN (?, ?)';
const codigoDe = (e: unknown) =>
  (e as { problema?: { codigo?: string } }).problema?.codigo ?? (e as { codigo?: string }).codigo;

async function limpar(e: Escritor): Promise<void> {
  for (const t of [
    'profissional_higienizacao',
    'sala_cirurgica',
    'unidade_cirurgica',
    'setor_funcional',
    'unidade_assistencial',
  ])
    await e.executar(`DELETE FROM ${t} WHERE estabelecimento_id IN (${EST})`, [P, P2]);
  await limparTrilhaDaMassa(e, { codigos: [P, P2] });
  await e.executar(`DELETE FROM estabelecimento WHERE codigo IN (?, ?)`, [P, P2]);
}

describe.skipIf(SEM_BANCO)('cadastro de salas cirúrgicas e de quem faz a limpeza (MariaDB)', () => {
  const nucleo = new NucleoProprio();
  let usuario = 0;
  const est: number[] = [];
  let cc = 0;
  let enfermaria = 0;
  const ctx = (i = 0) =>
    ({ cliente: CLIENTE, hospital: i ? P2 : P, estabelecimento: est[i]!, usuario, correlacao: P }) as never;
  const op = (i = 0) => ({ ...(ctx(i) as object), chaveIdempotencia: '' }) as never;
  const recusado = (p: Promise<unknown>) => p.then(() => 'ok').catch(codigoDe);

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
      for (const [codigo, tipo] of [
        [`${P}CC`, 'centro_cirurgico'],
        [`${P}EN`, 'internacao'],
      ])
        await e.executar(
          `INSERT INTO unidade_assistencial (estabelecimento_id, codigo, nome, tipo_unidade, criado_em)
           VALUES (?, ?, ?, ?, UTC_TIMESTAMP(3))`,
          [est[0], codigo, `Unidade ${codigo}`, tipo],
        );
      cc = await um('SELECT id FROM unidade_assistencial WHERE codigo = ?', [`${P}CC`]);
      enfermaria = await um('SELECT id FROM unidade_assistencial WHERE codigo = ?', [`${P}EN`]);
    });
  }, 60_000);
  afterAll(async () => {
    await nucleo.escrever({ cliente: CLIENTE, correlacao: P }, limpar);
    await nucleo.encerrar();
  });

  it('inclui a primeira sala, lê igual, altera com a versão, inativa e recusa o que não vale', async () => {
    const porta = new PortaSalaCirurgicaPropria(nucleo);
    const setor = Number(
      await nucleo.escrever({ cliente: CLIENTE, correlacao: P }, (e) =>
        e.inserir(
          `INSERT INTO setor_funcional (estabelecimento_id, codigo, nome, tipo, criado_em)
           SELECT ?, ?, 'Setor do bloco', tipo, UTC_TIMESTAMP(3) FROM setor_funcional LIMIT 1`,
          [est[0], P],
        ),
      ),
    );
    const base = { codigo: 'S1', nome: 'Sala 1', nomeCurto: 'S1', unidade: cc, setor, preparoMinutos: 20 };
    const { sala } = await porta.gravar(ctx(), base, op());
    await porta.gravar(ctx(), { ...base, codigo: 'S2', nome: 'Sala 2' }, op());
    const lido = await porta.cadastro(ctx());
    expect(lido.unidades.map((u) => u.id)).toEqual([cc]);
    expect(lido.salas).toHaveLength(2);
    const s1 = lido.salas.find((s) => s.id === sala)!;
    expect(s1).toMatchObject({ ...base, centroCusto: null, situacao: 'ativa', versao: 1 });
    const uc = await nucleo.lerSomente({ cliente: CLIENTE, correlacao: P }, (l) =>
      l.consultar('SELECT id FROM unidade_cirurgica WHERE estabelecimento_id = ?', [est[0]]),
    );
    expect(uc).toHaveLength(1);

    await porta.gravar(ctx(), { ...base, id: sala, versao: 1, nome: 'Sala Um', situacao: 'inativa' }, op());
    expect((await porta.cadastro(ctx())).salas.find((s) => s.id === sala)).toMatchObject({
      nome: 'Sala Um',
      situacao: 'inativa',
      versao: 2,
    });
    expect(await recusado(porta.gravar(ctx(), base, op()))).toBe('codigo-repetido');

    // O setor inativado depois: a sala que já o tinha continua alterável; outra sala não o recebe.
    await nucleo.escrever({ cliente: CLIENTE, correlacao: P }, (e) =>
      e.executar('UPDATE setor_funcional SET ativo = FALSE, data_inativacao = CURRENT_DATE WHERE id = ?', [
        setor,
      ]),
    );
    const s2 = lido.salas.find((s) => s.codigo === 'S2')!;
    await porta.gravar(
      ctx(),
      { ...base, codigo: 'S2', nome: 'Sala 2', id: s2.id, versao: 1, situacao: 'interditada' },
      op(),
    );
    const depois = await porta.cadastro(ctx());
    expect(depois.salas.find((s) => s.id === s2.id)).toMatchObject({ setor, situacao: 'interditada' });
    expect(depois.setores).toEqual([{ id: setor, nome: 'Setor do bloco', ativo: false }]);
    expect(await recusado(porta.gravar(ctx(), { ...base, codigo: 'S6' }, op()))).toBe('setor-inexistente');
    expect(await recusado(porta.gravar(ctx(1), { ...base, codigo: 'S5' }, op(1)))).not.toBe('ok');
    expect(lido.setores.map((x) => x.id)).toEqual([setor]);
    expect(await recusado(porta.gravar(ctx(), { ...base, codigo: 'S3', unidade: enfermaria }, op()))).toBe(
      'unidade-inexistente',
    );
    expect(await recusado(porta.gravar(ctx(1), { ...base, codigo: 'S4' }, op(1)))).toBe(
      'unidade-inexistente',
    );
    expect(await recusado(porta.gravar(ctx(), { ...base, id: sala, versao: 1 }, op()))).not.toBe('ok');
    expect((await porta.cadastro(ctx(1))).salas).toEqual([]);
  });

  it('profissional da limpeza: recusa sem empresa; inclui, lê, altera e inativa', async () => {
    const porta = new PortaProfissionalHigienizacao(nucleo);
    const l0 = await porta.listar(ctx());
    expect(l0.itens).toEqual([]);
    const semVinculo = { vinculo: 'terceirizado', nome: 'Pessoa da Limpeza' };
    expect(await recusado(porta.gravar(ctx(), semVinculo, op()))).toBe('empresa-obrigatoria');
    expect(await recusado(porta.gravar(ctx(), { vinculo: 'proprio' }, op()))).toBe('colaborador-obrigatorio');
    const alvo = l0.empresas[0]
      ? { ...semVinculo, empresa: l0.empresas[0].codigo }
      : l0.colaboradores[0]
        ? { vinculo: 'proprio', colaborador: l0.colaboradores[0].codigo }
        : null;
    expect(alvo, 'o cliente de teste tem empresa ou colaborador').not.toBeNull();
    const { id } = await porta.gravar(ctx(), alvo, op());
    expect((await porta.listar(ctx())).itens).toMatchObject([{ id, ativo: true, versao: 1 }]);
    await porta.gravar(ctx(), { ...alvo, id, versao: 1, ativo: false }, op());
    expect((await porta.listar(ctx())).itens).toMatchObject([{ id, ativo: false, versao: 2 }]);
    expect((await porta.listar(ctx(1))).itens).toEqual([]);
  });
});
