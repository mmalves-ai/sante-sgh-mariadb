// Contrato de efeito dos cadastros de estrutura no MariaDB, na ordem em que um hospital novo os faz: centro de custo,
// bloco e unidade de internação pelo mecanismo das tabelas auxiliares; acomodação e leito pelas operações da gestão; o
// leito novo aparecendo para a internação. Cada um: incluir, ler e comparar, alterar, recusar o que não pode, inativar
// e reativar. Também o setor de diagnóstico. Massa sintética própria (prefixo ESTRL), limpa no início e no fim.
import { randomUUID } from 'node:crypto';
import { ErroOperacao, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { ErroProblema } from '../../problema.filter.js';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { valoresParaBanco } from '../config/dominios-catalogo.js';
import { FonteDominiosPropria } from '../config/dominios-fonte.js';
import { FonteInternacaoPropria } from '../internacao/fonte-propria.js';
import { FonteAdministracaoPropria } from './fonte-propria.js';
import type { ContextoGestao } from './tipos.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o2';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const P = 'ESTRL';
const TABELAS = [
  'leito_hospitalar',
  'acomodacao',
  'unidade_internacao',
  'bloco_internacao',
  'centro_custo',
  'setor_diagnostico',
  'unidade_assistencial',
];

async function codigo(p: Promise<unknown>): Promise<string> {
  try {
    await p;
    return 'gravou';
  } catch (e) {
    if (e instanceof ErroOperacao) return String(e.problema.codigo ?? '');
    if (e instanceof ErroProblema) return String(e.extras?.['codigo'] ?? e.tipo);
    return `outro: ${(e as Error)?.message ?? ''}`;
  }
}

describe.skipIf(SEM_BANCO)('cadastros de estrutura do hospital novo no banco próprio', () => {
  const nucleo = new NucleoProprio();
  let gestao: FonteAdministracaoPropria;
  let dominios: FonteDominiosPropria;
  const ids = { est: 0, outro: 0, gestor: 0, ua: 0, uaFora: 0, cat: 0, centro: 0, unidade: 0 };
  const cg = (): ContextoGestao => ({
    rede: 'rede-sint',
    hospital: P,
    correlacao: 'teste-estrl',
    login: `${P}.GESTOR`,
    usuario: ids.gestor,
    chaveIdempotencia: `testrl-${randomUUID()}`,
    estacao: 'teste',
  });
  const cd = () => ({
    hospital: P,
    usuarioId: String(ids.gestor),
    login: `${P}.GESTOR`,
    correlacao: 'teste-estrl',
    chaveIdempotencia: `testrl-${randomUUID()}`,
  });
  const um = (sql: string, p: unknown[]) =>
    nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'teste-estrl' }, (l) => l.uma(sql, p));
  const gravar = (nome: string, entrada: unknown) => gestao.executar(`organizacao.${nome}`, entrada, cg());
  const cadastro = async (tabela: string) => {
    const d = (await dominios.catalogo()).find((x) => x.tabela === tabela)!;
    expect(d, tabela).toBeDefined();
    return {
      d,
      incluir: (v: Record<string, never> | Record<string, string | number | null>) =>
        (async () => dominios.incluir(cd(), d, valoresParaBanco(d, v, 'incluir')))(),
      alterar: (c: string, versao: number, v: Record<string, string | number | null>) =>
        (async () => dominios.alterar(cd(), d, c, versao, valoresParaBanco(d, v, 'alterar')))(),
      situacao: (c: string, versao: number, ativo: boolean) =>
        dominios.mudarSituacao(cd(), d, c, versao, ativo, 'teste sintético'),
      item: (c: string) => dominios.item(P, d, c),
    };
  };
  const lida = async () => gestao.leitos({ rede: 'rede-sint', hospital: P, traceId: 'teste-estrl' });
  const acomodacao = async (c: string) => (await lida()).acomodacoes.find((a) => a.acomodacao === c)!;
  const leito = async (c: string) => (await lida()).leitos.find((l) => l.leito === c)!;

  async function limpar(): Promise<void> {
    await nucleo.escrever({ cliente: CLIENTE, correlacao: 'limpeza-estrl' }, async (e) => {
      const ests = [ids.est, ids.outro];
      await e.executar(
        'DELETE FROM ocupacao_leito WHERE leito_hospitalar_id IN (SELECT id FROM leito_hospitalar WHERE estabelecimento_id IN (?, ?))',
        ests,
      );
      await e.executar(
        'UPDATE centro_custo SET centro_custo_pai_id = NULL WHERE estabelecimento_id IN (?, ?)',
        ests,
      );
      await e.executar('DELETE FROM integracao_mensagem WHERE estabelecimento_id IN (?, ?)', ests);
      for (const t of TABELAS) await e.executar(`DELETE FROM ${t} WHERE estabelecimento_id IN (?, ?)`, ests);
      await e.executar('DELETE FROM idempotencia_operacao WHERE usuario_id = ?', [ids.gestor]);
      await limparTrilhaDaMassa(e, { codigos: [P, `${P}B`] });
    });
  }

  beforeAll(async () => {
    await nucleo.escrever({ cliente: CLIENTE, correlacao: 'preparo-estrl' }, async (e) => {
      const agora = new Date();
      const g = async (sel: string, p: unknown[], ins: string, pi: unknown[]) => {
        const l = await e.uma<{ id: number }>(sel, p);
        return l ? Number(l.id) : e.inserir(ins, pi);
      };
      const estab = (cod: string) =>
        g(
          'SELECT id FROM estabelecimento WHERE codigo = ?',
          [cod],
          'INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, criado_em) VALUES (?, ?, ?, ?)',
          [cod, `ESTAB ${cod} SINTETICO`, `ESTAB ${cod} SINTETICO`, agora],
        );
      ids.est = await estab(P);
      ids.outro = await estab(`${P}B`);
      ids.gestor = await g(
        'SELECT id FROM usuario WHERE login = ?',
        [`${P}.GESTOR`],
        "INSERT INTO usuario (login, nome, dispensa_cpf, tipo_conta, criado_em) VALUES (?, 'GESTOR SINTETICO', TRUE, 'pessoa', ?)",
        [`${P}.GESTOR`, agora],
      );
      ids.cat = await g(
        'SELECT id FROM categoria_acomodacao WHERE codigo = ?',
        [`${P}-CAT`],
        "INSERT INTO categoria_acomodacao (codigo, descricao, tipo, criado_em) VALUES (?, 'ENFERMARIA ESTRL', 'enfermaria', ?)",
        [`${P}-CAT`, agora],
      );
    });
    await limpar();
    await nucleo.escrever({ cliente: CLIENTE, correlacao: 'preparo-estrl' }, async (e) => {
      const ua = (est: number) =>
        e.inserir(
          "INSERT INTO unidade_assistencial (estabelecimento_id, codigo, nome, tipo_unidade, criado_em) VALUES (?, 'UA', 'INTERNACAO SINTETICA', 'internacao', ?)",
          [est, new Date()],
        );
      ids.ua = await ua(ids.est);
      ids.uaFora = await ua(ids.outro);
    });
    gestao = new FonteAdministracaoPropria(nucleo as never, CLIENTE);
    dominios = new FonteDominiosPropria(nucleo, CLIENTE);
  });

  afterAll(async () => {
    await limpar();
    await nucleo.escrever({ cliente: CLIENTE, correlacao: 'limpeza-estrl' }, async (e) => {
      await e.executar('DELETE FROM categoria_acomodacao WHERE codigo = ?', [`${P}-CAT`]);
      await e.executar('DELETE FROM usuario WHERE login = ?', [`${P}.GESTOR`]);
      await e.executar('DELETE FROM estabelecimento WHERE codigo IN (?, ?)', [P, `${P}B`]);
    });
  });

  it('centro de custo: inclui, lê igual, altera; vigência invertida, ciclo e superior com subordinado recusados', async () => {
    const c = await cadastro('centro_custo');
    const pai = {
      codigo: '1',
      nome: 'Assistência à saúde',
      analitico: 'nao',
      vigenciaInicio: '2026-02-28',
      observacao: 'Observação com acentuação: ção, ã, é. '.repeat(8).trim(),
    };
    await c.incluir(pai);
    expect((await c.item('1'))!.valores).toMatchObject(pai);
    ids.centro = Number(
      (await um('SELECT id FROM centro_custo WHERE estabelecimento_id = ? AND codigo = ?', [ids.est, '1']))![
        'id'
      ],
    );
    await c.incluir({
      codigo: '1.1',
      nome: 'Enfermaria',
      centroCustoPaiId: ids.centro,
      vigenciaInicio: '2026-01-31',
    });
    // Sem resposta, "Aceita lançamento" fica com o padrão do banco (sim).
    expect((await c.item('1.1'))!.valores).toMatchObject({ centroCustoPaiId: ids.centro, analitico: 'sim' });
    const filho = await um('SELECT id FROM centro_custo WHERE estabelecimento_id = ? AND codigo = ?', [
      ids.est,
      '1.1',
    ]);
    expect(await codigo(c.alterar('1', 1, { vigenciaFim: '2026-02-27' }))).toBe('vigencia-invertida');
    expect(await codigo(c.alterar('1', 1, { centroCustoPaiId: Number(filho!['id']) }))).toBe('ciclo');
    expect(await codigo(c.alterar('1', 1, { centroCustoPaiId: ids.centro }))).toBe('ciclo');
    expect(await codigo(c.situacao('1', 1, false))).toBe('centro-com-subordinados');
    await c.alterar('1', 1, { nome: 'Assistência', vigenciaFim: '2026-12-31' });
    expect(await c.item('1')).toMatchObject({
      versao: '2',
      valores: { nome: 'Assistência', vigenciaFim: '2026-12-31' },
    });
    await c.situacao('1.1', 1, false);
    expect((await c.item('1.1'))!.ativo).toBe(false);
    await c.situacao('1.1', 2, true);
    expect((await c.item('1.1'))!.ativo).toBe(true);
  });

  it('bloco e unidade de internação: incluem, leem igual, alteram; o tipo UTI marca a unidade como intensiva', async () => {
    const b = await cadastro('bloco_internacao');
    await b.incluir({ codigo: 'B1', nome: 'Bloco São José', quantidadeAndares: 3 });
    expect((await b.item('B1'))!.valores).toMatchObject({ nome: 'Bloco São José', quantidadeAndares: 3 });
    await b.alterar('B1', 1, { quantidadeAndares: 4 });
    const idBloco = Number(
      (await um("SELECT id FROM bloco_internacao WHERE estabelecimento_id = ? AND codigo = 'B1'", [
        ids.est,
      ]))!['id'],
    );
    const u = await cadastro('unidade_internacao');
    const unidade = {
      codigo: 'U1',
      descricao: 'Clínica médica',
      tipo: 'enfermaria',
      unidadeAssistencialId: ids.ua,
      blocoInternacaoId: idBloco,
      centroCustoId: ids.centro,
      sexoAceito: 'ambos',
      idadeMinimaAnos: 14,
      programaAlta: 'sim',
    };
    await u.incluir(unidade);
    expect((await u.item('U1'))!.valores).toMatchObject({ ...unidade, intensiva: 'nao' });
    await u.incluir({ codigo: 'U2', descricao: 'UTI', tipo: 'uti_adulto', unidadeAssistencialId: ids.ua });
    expect((await u.item('U2'))!.valores).toMatchObject({ intensiva: 'sim' });
    expect(await codigo(u.alterar('U1', 1, { idadeMaximaAnos: 13 }))).toBe('idade-invertida');
    // A unidade de atendimento de outro hospital não é aceita, e o valor fora da lista não chega ao banco.
    expect(await codigo(u.alterar('U1', 1, { unidadeAssistencialId: ids.uaFora }))).toBe(
      'referencia-inexistente',
    );
    expect(await codigo(u.alterar('U1', 1, { tipo: 'inventado' }))).toMatch(/^outro: Valores inválidos/);
    await u.alterar('U1', 1, { idadeMaximaAnos: 120, localizacao: '2º andar' });
    expect((await u.item('U1'))!.valores).toMatchObject({ idadeMaximaAnos: 120, localizacao: '2º andar' });
    expect(await codigo(b.situacao('B1', 2, false))).toBe('bloco-com-unidades');
    await u.situacao('U2', 1, false);
    expect((await u.item('U2'))!.ativo).toBe(false);
    ids.unidade = Number(
      (await um("SELECT id FROM unidade_internacao WHERE estabelecimento_id = ? AND codigo = 'U1'", [
        ids.est,
      ]))!['id'],
    );
    expect((await lida()).opcoes.unidades).toEqual([
      { valor: ids.unidade, rotulo: 'Clínica médica', bloco: 'B1' },
    ]);
  });

  it('acomodação: inclui, lê igual e altera com a versão lida; o que não existe ou repete é recusado', async () => {
    const chave = { bloco: 'B1', unidade: ids.unidade, acomodacao: '201' };
    const nova = {
      ...chave,
      nome: 'Enfermaria feminina 201 — ala São José',
      andar: 2,
      leitos: 2,
      sexo: 'feminino',
      tipo: ids.cat,
      cobertura: 'publica',
      centroCusto: ids.centro,
      idadeMinima: 14,
    };
    expect(await codigo(gravar('incluirAcomodacao', { ...nova, bloco: 'NAO' }))).toBe('bloco-inexistente');
    expect(await codigo(gravar('incluirAcomodacao', { ...nova, unidade: 999_999_999 }))).toBe(
      'unidade-inexistente',
    );
    expect(await codigo(gravar('incluirAcomodacao', { ...nova, centroCusto: 999_999_999 }))).toBe(
      'centro-custo-inexistente',
    );
    expect(await codigo(gravar('incluirAcomodacao', { ...nova, tipo: 999_999_999 }))).toBe(
      'tipo-inexistente',
    );
    await gravar('incluirAcomodacao', nova);
    expect(await codigo(gravar('incluirAcomodacao', nova))).toBe('acomodacao-existente');
    const a = await acomodacao('201');
    expect(a).toMatchObject({
      ...chave,
      nome: nova.nome,
      andar: 2,
      leitosPrevistos: 2,
      sexo: 'feminino',
      tipo: ids.cat,
      cobertura: 'publica',
      centroCusto: ids.centro,
      idadeMinima: 14,
      idadeMaxima: null,
      unidadeNome: 'Clínica médica',
      ativa: true,
      versao: 1,
    });
    expect(
      Number(
        (await um('SELECT idade_minima_dias AS d FROM acomodacao WHERE estabelecimento_id = ?', [ids.est]))![
          'd'
        ],
      ),
    ).toBe(5110);
    expect(await codigo(gravar('alterarAcomodacao', { ...chave, versao: '1', idadeMaxima: 13 }))).toBe(
      'idade-invertida',
    );
    await gravar('alterarAcomodacao', {
      ...chave,
      versao: '1',
      idadeMinima: null,
      idadeMaxima: 12,
      nome: 'Enfermaria 201',
      leitos: 3,
      centroCusto: null,
      cobertura: 'todas',
    });
    expect(await acomodacao('201')).toMatchObject({
      nome: 'Enfermaria 201',
      leitosPrevistos: 3,
      centroCusto: null,
      cobertura: 'todas',
      idadeMinima: null,
      idadeMaxima: 12,
      versao: 2,
    });
    expect(await codigo(gravar('alterarAcomodacao', { ...chave, versao: '1', nome: 'Velha' }))).toBe(
      'conflito-versao',
    );
  });

  it('leito: inclui livre e aparece para a internação; altera, inativa e reativa; ocupado não inativa', async () => {
    const chave = { bloco: 'B1', unidade: ids.unidade, acomodacao: '201' };
    await gravar('incluirLeito', { ...chave, leito: 'A', andar: 2, ramal: 2010 });
    expect(await codigo(gravar('incluirLeito', { ...chave, leito: 'A', andar: 2 }))).toBe('leito-existente');
    const l = await leito('A');
    expect(l).toMatchObject({ ...chave, ativo: true, ocupado: false, ramal: 2010, andar: 2, versao: 1 });
    const linha = () =>
      um(
        `SELECT s.situacao_base, l.sexo_permitido, l.data_ativacao IS NOT NULL AS ativado, l.data_desativacao IS NOT NULL AS desativado
           FROM leito_hospitalar l JOIN situacao_leito s ON s.id = l.situacao_leito_id WHERE l.id = ?`,
        [l.id],
      );
    expect(await linha()).toMatchObject({ situacao_base: 'livre', sexo_permitido: 'feminino' });

    // O leito novo chega à leitura da internação (mapa de leitos), ativo e sem paciente.
    const painel = await new FonteInternacaoPropria(nucleo as never).leiturasPainel({
      porta: { cliente: CLIENTE, estabelecimento: ids.est, correlacao: 'teste-estrl' },
    } as never);
    expect(painel.leitos).toEqual([
      expect.objectContaining({ bloco: 'B1', acomodacao: '201', leito: 'A', status: 'A', reg: 0 }),
    ]);

    await gravar('alterarLeito', { id: l.id, versao: '1', ramal: null });
    expect(await leito('A')).toMatchObject({ ramal: null, andar: 2, versao: 2 });
    expect(await codigo(gravar('inativarAcomodacao', { ...chave, versao: '2' }))).toBe(
      'acomodacao-com-leitos',
    );
    const u = await cadastro('unidade_internacao');
    expect(await codigo(u.situacao('U1', 2, false))).toBe('unidade-com-leitos');
    await gravar('inativarLeito', { id: l.id, versao: '2' });
    expect(await linha()).toMatchObject({ situacao_base: 'inativo', desativado: 1 });
    expect(await codigo(gravar('inativarLeito', { id: l.id, versao: '3' }))).toBe('ja-inativo');
    await gravar('inativarAcomodacao', { ...chave, versao: '2' });
    expect(await acomodacao('201')).toMatchObject({ ativa: false, versao: 3 });
    expect(await codigo(gravar('reativarLeito', { id: l.id, versao: '3' }))).toBe('acomodacao-inativa');
    expect(await codigo(gravar('incluirLeito', { ...chave, leito: 'B', andar: 2 }))).toBe(
      'acomodacao-inativa',
    );
    await gravar('reativarAcomodacao', { ...chave, versao: '3' });
    await gravar('reativarLeito', { id: l.id, versao: '3' });
    expect(await linha()).toMatchObject({ situacao_base: 'livre', desativado: 0 });
  });

  it('mudar o sexo da acomodação muda o dos leitos que a seguiam; o leito com sexo próprio fica como está', async () => {
    const chave = { bloco: 'B1', unidade: ids.unidade, acomodacao: '201' };
    await gravar('incluirLeito', { ...chave, leito: 'B', andar: 2 });
    const b = await leito('B');
    await nucleo.escrever({ cliente: CLIENTE, correlacao: 'teste-estrl' }, (e) =>
      e.executar("UPDATE leito_hospitalar SET sexo_permitido = 'qualquer' WHERE id = ?", [b.id]),
    );
    const sexos = async () => {
      const r: Record<string, string> = {};
      for (const c of ['A', 'B'])
        r[c] = String(
          (await um('SELECT sexo_permitido AS s FROM leito_hospitalar WHERE id = ?', [(await leito(c)).id]))![
            's'
          ],
        );
      return r;
    };
    const mudar = async (sexo: string) =>
      gravar('alterarAcomodacao', { ...chave, versao: String((await acomodacao('201')).versao), sexo });
    expect(await sexos()).toEqual({ A: 'feminino', B: 'qualquer' });
    await mudar('masculino');
    expect(await sexos()).toEqual({ A: 'masculino', B: 'qualquer' });
    await mudar('indiferente');
    expect(await sexos()).toEqual({ A: 'qualquer', B: 'qualquer' });
    await mudar('feminino');
    expect(await sexos()).toEqual({ A: 'feminino', B: 'feminino' });
  });

  it('acomodação não é reativada em bloco ou unidade inativos', async () => {
    const chave = { bloco: 'B1', unidade: ids.unidade, acomodacao: '201' };
    const b = await cadastro('bloco_internacao');
    const u = await cadastro('unidade_internacao');
    const situacao = async (c: typeof b, item: string, ativo: boolean) =>
      c.situacao(item, Number((await c.item(item))!.versao), ativo);
    const reativar = async () =>
      codigo(gravar('reativarAcomodacao', { ...chave, versao: String((await acomodacao('201')).versao) }));
    for (const c of ['A', 'B']) {
      const l = await leito(c);
      await gravar('inativarLeito', { id: l.id, versao: String(l.versao) });
    }
    await gravar('inativarAcomodacao', { ...chave, versao: String((await acomodacao('201')).versao) });
    await situacao(u, 'U1', false);
    await situacao(b, 'B1', false);
    expect(await reativar()).toBe('bloco-inativo');
    await situacao(b, 'B1', true);
    expect(await reativar()).toBe('unidade-inativa');
    await situacao(u, 'U1', true);
    expect(await reativar()).toBe('gravou');
    expect(await acomodacao('201')).toMatchObject({ ativa: true });
  });

  it('unidade que muda de tipo leva a marca de terapia intensiva, mesmo com a tela reenviando a antiga', async () => {
    const u = await cadastro('unidade_internacao');
    await u.incluir({
      codigo: 'U3',
      descricao: 'Ala nova',
      tipo: 'enfermaria',
      unidadeAssistencialId: ids.ua,
      intensiva: 'nao',
    });
    await u.alterar('U3', 1, { tipo: 'uti_adulto', intensiva: 'nao', semiIntensiva: 'nao' });
    expect((await u.item('U3'))!.valores).toMatchObject({ tipo: 'uti_adulto', intensiva: 'sim' });
    await u.alterar('U3', 2, { tipo: 'semi_intensiva', intensiva: 'sim', semiIntensiva: 'nao' });
    expect((await u.item('U3'))!.valores).toMatchObject({ intensiva: 'nao', semiIntensiva: 'sim' });
    // Sem mudar o tipo, vale o que a pessoa marcou.
    await u.alterar('U3', 3, { tipo: 'semi_intensiva', intensiva: 'sim' });
    expect((await u.item('U3'))!.valores).toMatchObject({ intensiva: 'sim', semiIntensiva: 'sim' });
  });

  it('setor de diagnóstico: inclui, lê igual, altera, inativa com a data e reativa', async () => {
    const s = await cadastro('setor_diagnostico');
    const novo = {
      codigo: 'LAB',
      nome: 'Laboratório de análises clínicas',
      tipo: 'laboratorio',
      unidadeAssistencialId: ids.ua,
      usaLaboratorioApoio: 'sim',
    };
    await s.incluir(novo);
    expect((await s.item('LAB'))!.valores).toMatchObject({ ...novo, numeracaoAutomatica: 'sim' });
    await s.alterar('LAB', 1, { nome: 'Laboratório central', email: 'lab@exemplo.test' });
    expect((await s.item('LAB'))!.valores).toMatchObject({
      nome: 'Laboratório central',
      email: 'lab@exemplo.test',
    });
    await s.situacao('LAB', 2, false);
    const linha = () =>
      um(
        'SELECT ativo, desativado_em, desativado_por_usuario_id AS por FROM setor_diagnostico WHERE estabelecimento_id = ?',
        [ids.est],
      );
    const inativo = await linha();
    expect(inativo!['desativado_em']).toBeInstanceOf(Date);
    expect(Number(inativo!['por'])).toBe(ids.gestor);
    await s.situacao('LAB', 3, true);
    expect(await linha()).toMatchObject({ desativado_em: null, por: null });
  });
});
