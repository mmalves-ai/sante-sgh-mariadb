// Contrato de efeito dos perfis de acesso, da ligação da conta com o profissional (pela ficha do usuário e pela aba
// "Login do sistema" do profissional) e da senha provisória dada pelo administrador da plataforma, no MariaDB real,
// com massa sintética (prefixo PACE). Só ids, códigos e contagens. SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { randomUUID } from 'node:crypto';
import { ErroOperacao, executarComoPlataforma, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { ErroProblema } from '../../problema.filter.js';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { portaSenhaDoNucleo } from '../acesso/senha/porta-senha.js';
import { cpfSintetico } from '../cadastro/massa.spec-util.js';
import { PortaCadastroPropria } from '../cadastro/porta-propria.js';
import { PortaRepassePropria } from '../repasse/porta-propria.js';
import { FonteAdministracaoPropria } from './fonte-propria.js';
import { PerfisAcessoPropria } from './perfis-acesso.js';
import type { ContextoGestao, Ctx } from './tipos.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o2';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const P = 'PACE';
const LER = 'acesso.usuario.ler';
const GERIR = 'acesso.perfil.gerir';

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

describe.skipIf(SEM_BANCO)('perfis de acesso e profissional da conta (MariaDB)', () => {
  const nucleo = new NucleoProprio();
  let fonte: FonteAdministracaoPropria;
  let porta: PerfisAcessoPropria;
  let est = 0;
  let gestor = 0;
  let medico = 0;
  let perfilGestor = 0;
  const prof: number[] = [];
  const registro: number[] = [];
  const c: Ctx = { rede: 'rede-sint', hospital: P, traceId: 'teste-pace' };
  const ctx = (usuario: number | null = gestor): ContextoGestao => ({
    rede: 'rede-sint',
    hospital: P,
    correlacao: 'teste-pace',
    login: `${P}.GESTOR`,
    usuario,
    chaveIdempotencia: `pace-${randomUUID()}`,
    estacao: 'teste',
    reautenticadoEm: Date.now(),
  });
  const um = (sql: string, p: unknown[]) =>
    nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'teste-pace' }, (l) => l.uma(sql, p));
  const escrever = (sql: string, p: unknown[]) =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 'preparo-pace' }, (e) => e.executar(sql, p));
  const exec = (nome: string, entrada: unknown, x = ctx()) => porta.executar(nome, entrada, x);
  const perfil = async (id: number) => (await porta.listar(c)).perfis.find((p) => p.id === id)!;

  async function limpar(): Promise<void> {
    await nucleo.escrever({ cliente: CLIENTE, correlacao: 'limpeza-pace' }, async (e) => {
      const u = `SELECT id FROM (SELECT id FROM usuario WHERE login LIKE '${P}.%') x`;
      const pf = `SELECT id FROM (SELECT id FROM perfil_acesso WHERE codigo LIKE '${P}%') x`;
      const pr = `SELECT id FROM (SELECT pr.id FROM profissional pr JOIN pessoa_fisica f ON f.id = pr.pessoa_fisica_id WHERE f.nome LIKE '${P} %') x`;
      await limparTrilhaDaMassa(e, { codigos: [P] });
      for (const t of [
        'usuario_vinculo_profissional',
        'usuario_profissional',
        'historico_senha',
        'credencial_usuario',
      ])
        await e.executar(`DELETE FROM ${t} WHERE usuario_id IN (${u})`, []);
      await e.executar(`DELETE FROM usuario_perfil WHERE usuario_id IN (${u})`, []);
      await e.executar(`DELETE FROM usuario_estabelecimento WHERE usuario_id IN (${u})`, []);
      await e.executar(`DELETE FROM perfil_acao WHERE perfil_acesso_id IN (${pf})`, []);
      await e.executar(`DELETE FROM perfil_acesso WHERE codigo LIKE '${P}%'`, []);
      await e.executar(`DELETE FROM inscricao_conselho WHERE profissional_id IN (${pr})`, []);
      await e.executar(`DELETE FROM profissional WHERE id IN (${pr})`, []);
      await e.executar(`DELETE FROM pessoa_fisica WHERE nome LIKE '${P} %'`, []);
      await e.executar(`DELETE FROM usuario WHERE login LIKE '${P}.%'`, []);
    });
  }

  beforeAll(async () => {
    if ((await nucleo.cliente(CLIENTE)).banco !== `cliente_${CLIENTE}`)
      throw new Error('Cliente inesperado.');
    await limpar();
    await nucleo.escrever({ cliente: CLIENTE, correlacao: 'preparo-pace' }, async (e) => {
      const agora = new Date();
      const x = await e.uma('SELECT id FROM estabelecimento WHERE codigo = ?', [P]);
      est = x
        ? Number(x['id'])
        : await e.inserir(
            'INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, criado_em) VALUES (?, ?, ?, ?)',
            [P, 'ESTAB PACE SINTETICO', 'ESTAB PACE SINTETICO', agora],
          );
      const conta = async (login: string, cpf: string | null) => {
        const id = await e.inserir(
          `INSERT INTO usuario (login, nome, cpf, dispensa_cpf, tipo_conta, situacao, criado_em) VALUES (?, 'CONTA SINTETICA', ?, ?, 'pessoa', 'ativo', ?)`,
          [login, cpf, cpf === null, agora],
        );
        await e.inserir(
          "INSERT INTO usuario_estabelecimento (usuario_id, estabelecimento_id, padrao, vigencia_inicio, criado_em) VALUES (?, ?, TRUE, '2020-01-01', ?)",
          [id, est, agora],
        );
        return id;
      };
      gestor = await conta(`${P}.GESTOR`, null);
      medico = await conta(`${P}.MEDICO`, cpfSintetico('990115001'));
      await conta(`${P}.OUTRO`, null);
      perfilGestor = await e.inserir(
        'INSERT INTO perfil_acesso (codigo, nome, estabelecimento_id, criado_em) VALUES (?, ?, ?, ?)',
        [`${P}-GESTOR`, 'GESTOR PACE', est, agora],
      );
      await e.executar(
        'INSERT INTO perfil_acao (perfil_acesso_id, acao_sistema_id, criado_em) SELECT ?, id, ? FROM acao_sistema WHERE codigo = ?',
        [perfilGestor, agora, GERIR],
      );
      await e.inserir(
        "INSERT INTO usuario_perfil (usuario_id, perfil_acesso_id, estabelecimento_id, vigencia_inicio, criado_em) VALUES (?, ?, ?, '2020-01-01', ?)",
        [gestor, perfilGestor, est, agora],
      );
      const conselho = Number(
        (await e.uma('SELECT id FROM conselho_classe ORDER BY id LIMIT 1', []))?.['id'],
      );
      const uf = Number((await e.uma('SELECT id FROM unidade_federativa ORDER BY id LIMIT 1', []))?.['id']);
      const sexo = Number((await e.uma("SELECT id FROM sexo WHERE sigla = 'F'", []))?.['id']);
      for (const [i, cpf] of ['990115001', '990115002'].entries()) {
        const pessoa = await e.inserir(
          "INSERT INTO pessoa_fisica (nome, cpf, data_nascimento, sexo_id, criado_em) VALUES (?, ?, '1980-01-31', ?, ?)",
          [`${P} PROFISSIONAL ${i}`, cpfSintetico(cpf), sexo, agora],
        );
        prof[i] = await e.inserir(
          "INSERT INTO profissional (pessoa_fisica_id, tipo, criado_em) VALUES (?, 'assistencial', ?)",
          [pessoa, agora],
        );
        registro[i] = await e.inserir(
          'INSERT INTO inscricao_conselho (profissional_id, sequencia, conselho_classe_id, unidade_federativa_id, numero_inscricao, principal, criado_em) VALUES (?, 1, ?, ?, ?, TRUE, ?)',
          [prof[i], conselho, uf, `99011${i}`, agora],
        );
      }
    });
    fonte = new FonteAdministracaoPropria(nucleo, CLIENTE, { rede: 'rede-sint' });
    await fonte.carregar();
    porta = new PerfisAcessoPropria(nucleo, CLIENTE, fonte);
  });
  afterAll(async () => {
    await limpar();
    await nucleo.encerrar();
  });

  it('cria, lê, renomeia, troca as ações, inativa e reativa, com a trilha', async () => {
    const novo = {
      codigo: `${P} NOITE`,
      nome: 'Recepção da noite — atenção',
      descricao: 'Plantão à noite',
      deTodos: false,
      acoes: [LER, 'acesso.usuario.editar'],
    };
    const id = Number((await exec('acesso.criarPerfilAcesso', novo))['id']);
    expect(await perfil(id)).toMatchObject({
      codigo: novo.codigo,
      nome: novo.nome,
      descricao: novo.descricao,
      ativo: true,
      deTodos: false,
      administracao: false,
      usuarios: 0,
      acoes: 2,
    });
    expect(await porta.acoesDoPerfil(c, id)).toEqual(['acesso.usuario.editar', LER]);
    expect(await codigo(exec('acesso.criarPerfilAcesso', novo))).toBe('codigo-repetido');
    const alterar = (x: object) =>
      exec('acesso.alterarPerfilAcesso', {
        id,
        versao: 1,
        nome: novo.nome,
        descricao: null,
        incluir: [],
        retirar: [],
        motivo: 'teste',
        ...x,
      });
    await alterar({ nome: 'Recepção 24 h', incluir: ['acesso.usuario.criar'], retirar: [LER] });
    expect(await perfil(id)).toMatchObject({ nome: 'Recepção 24 h', descricao: null, versao: 2 });
    expect(await porta.acoesDoPerfil(c, id)).toEqual(['acesso.usuario.criar', 'acesso.usuario.editar']);
    // Tela velha: conflito. Voltar a ação retirada reabre a mesma linha.
    expect(await codigo(alterar({ incluir: [LER] }))).toBe('conflito-versao');
    await alterar({ versao: 2, nome: 'Recepção 24 h', incluir: [LER] });
    expect((await porta.acoesDoPerfil(c, id)).length).toBe(3);
    expect(await codigo(alterar({ versao: 3, incluir: ['nao.existe.mesmo'] }))).toBe('acao-inexistente');
    await exec('acesso.situacaoPerfilAcesso', { id, versao: 3, ativo: false, motivo: 'não se usa' });
    expect((await perfil(id)).ativo).toBe(false);
    expect((await fonte.grupos(c)).find((g) => g.nome === novo.codigo)?.ativo).toBe(false);
    await exec('acesso.situacaoPerfilAcesso', { id, versao: 4, ativo: true, motivo: 'voltou' });
    expect((await perfil(id)).ativo).toBe(true);
    const t = await um(
      `SELECT COUNT(*) AS n FROM trilha_auditoria WHERE estabelecimento_id = ? AND entidade = 'perfil_acesso'`,
      [est],
    );
    expect(Number(t?.['n'])).toBeGreaterThanOrEqual(5);
  });

  it('travas: próprio perfil, último gestor, perfil em uso, de todos e código reservado', async () => {
    const v = (await perfil(perfilGestor)).versao;
    const mudar = (x: object, quem = ctx()) =>
      exec(
        'acesso.alterarPerfilAcesso',
        {
          id: perfilGestor,
          versao: v,
          nome: 'GESTOR PACE',
          descricao: null,
          incluir: [],
          retirar: [],
          motivo: 'teste',
          ...x,
        },
        quem,
      );
    expect(await codigo(mudar({ incluir: [LER] }))).toBe('proprio-perfil');
    expect(await codigo(mudar({ retirar: [GERIR] }, ctx(medico)))).toBe('ultimo-gestor');
    expect(
      await codigo(
        exec('acesso.situacaoPerfilAcesso', { id: perfilGestor, versao: v, ativo: false, motivo: 'teste' }),
      ),
    ).toBe('perfil-em-uso');
    const base = { nome: 'Perfil', descricao: null, acoes: [] };
    expect(await codigo(exec('acesso.criarPerfilAcesso', { ...base, codigo: `${P}-T`, deTodos: true }))).toBe(
      'perfil-de-todos',
    );
    expect(
      await codigo(exec('acesso.criarPerfilAcesso', { ...base, codigo: 'Gestor-Acessos', deTodos: false })),
    ).toBe('codigo-reservado');
    const feito = await executarComoPlataforma({ login: 'plataforma:teste' }, () =>
      exec('acesso.criarPerfilAcesso', { ...base, codigo: `${P}-T`, deTodos: true }, ctx(null)),
    );
    expect((await perfil(Number(feito['id']))).deTodos).toBe(true);
  });

  it('liga a conta ao profissional nas duas tabelas, recusa outra pessoa e encerra', async () => {
    const ligar = (login: string, p: number) =>
      exec('acesso.ligarProfissionalUsuario', { login, profissional: p });
    const estado = async () => ({
      ficha: (await fonte.fichaUsuario(c, `${P}.MEDICO`, false))?.profissionalVinculado?.id ?? null,
      cliente: Number(
        (
          await um(
            'SELECT profissional_id AS p FROM usuario_profissional WHERE usuario_vigente_id = ? AND excluido_em IS NULL',
            [medico],
          )
        )?.['p'] ?? 0,
      ),
    });
    expect(await codigo(ligar(`${P}.MEDICO`, prof[1]!))).toBe('pessoas-diferentes');
    await ligar(`${P}.MEDICO`, prof[0]!);
    expect(await estado()).toEqual({ ficha: prof[0], cliente: prof[0] });
    expect((await porta.profissionalDaConta(c, `${P}.MEDICO`)).atual).toMatchObject({ id: prof[0] });
    expect((await porta.candidatos(c, `${P} PROF`)).map((x) => x.login)).toEqual([`${P}.MEDICO`, null]);
    expect(await codigo(ligar(`${P}.OUTRO`, prof[0]!))).toBe('outro-login-no-profissional');
    const encerrar = () =>
      exec('acesso.encerrarProfissionalUsuario', { login: `${P}.MEDICO`, motivo: 'saiu' });
    await encerrar();
    expect(await estado()).toEqual({ ficha: null, cliente: 0 });
    expect(await codigo(encerrar())).toBe('sem-vinculo');
    // De novo no mesmo dia (a chave única cobre a linha anulada).
    await ligar(`${P}.MEDICO`, prof[0]!);
    expect(await estado()).toEqual({ ficha: prof[0], cliente: prof[0] });
    // Ligação de outro dia: encerra pela vigência (nada é apagado).
    for (const t of ['usuario_vinculo_profissional', 'usuario_profissional'])
      await escrever(
        `UPDATE ${t} SET vigencia_inicio = '2026-01-31' WHERE usuario_id = ? AND excluido_em IS NULL`,
        [medico],
      );
    await encerrar();
    expect(await estado()).toEqual({ ficha: null, cliente: 0 });
    // Quem lê pela ligação do cliente também deixa de ver a pessoa como o profissional.
    const repasse = new PortaRepassePropria(nucleo);
    const cr = { cliente: CLIENTE, estabelecimento: est, usuario: gestor, correlacao: 'teste-pace' } as never;
    expect(await repasse.prestadoresDoUsuario(cr, `${P}.MEDICO`)).toEqual([]);
    const fechada = await um(
      'SELECT COUNT(*) AS n FROM usuario_vinculo_profissional WHERE usuario_id = ? AND excluido_em IS NULL AND vigencia_fim < CURRENT_DATE',
      [medico],
    );
    expect(Number(fechada?.['n'])).toBe(1);
  });

  it('sem CPF para comparar, só liga com a confirmação expressa, que fica na trilha', async () => {
    const ligar = (extra: object) =>
      exec('acesso.ligarProfissionalUsuario', { login: `${P}.OUTRO`, profissional: prof[1], ...extra });
    expect(await codigo(ligar({}))).toBe('pessoa-nao-conferida');
    expect((await porta.profissionalDaConta(c, `${P}.OUTRO`)).atual).toBeNull();
    // A conta aponta para outra pessoa do cadastro: nem com a confirmação.
    const pessoa = (login: string, p: number | null) =>
      escrever(
        `UPDATE usuario SET pessoa_fisica_id = (SELECT pessoa_fisica_id FROM profissional WHERE id = ?) WHERE login = ?`,
        [p, login],
      );
    await pessoa(`${P}.OUTRO`, prof[0]!);
    expect(await codigo(ligar({ pessoaConferida: true }))).toBe('pessoas-diferentes');
    await pessoa(`${P}.OUTRO`, null);
    await ligar({ pessoaConferida: true });
    expect((await porta.profissionalDaConta(c, `${P}.OUTRO`)).atual).toMatchObject({ id: prof[1] });
    await exec('acesso.encerrarProfissionalUsuario', { login: `${P}.OUTRO`, motivo: 'saiu' });
  });

  it('a conta que só tem a ligação do cliente (base importada) aparece ligada, não troca de pessoa e encerra', async () => {
    await escrever(
      "INSERT INTO usuario_profissional (usuario_id, profissional_id, vigencia_inicio, criado_em) VALUES (?, ?, '2026-01-31', ?)",
      [medico, prof[1], new Date()],
    );
    const ficha = async () =>
      (await fonte.fichaUsuario(c, `${P}.MEDICO`, false))?.profissionalVinculado?.id ?? null;
    expect(await ficha()).toBe(prof[1]);
    expect((await porta.profissionalDaConta(c, `${P}.MEDICO`)).atual).toMatchObject({
      id: prof[1],
      desde: '2026-01-31',
    });
    expect((await porta.candidatos(c, `${P} PROF`)).map((x) => x.login)).toEqual([null, `${P}.MEDICO`]);
    expect(
      await codigo(exec('acesso.ligarProfissionalUsuario', { login: `${P}.MEDICO`, profissional: prof[0] })),
    ).toBe('login-de-outro-profissional');
    const encerrar = () =>
      exec('acesso.encerrarProfissionalUsuario', { login: `${P}.MEDICO`, motivo: 'saiu' });
    await encerrar();
    expect(await ficha()).toBeNull();
    expect(await codigo(encerrar())).toBe('sem-vinculo');
  });

  it('a aba "Login do sistema" do profissional grava a mesma ligação', async () => {
    const cadastro = new PortaCadastroPropria(nucleo, CLIENTE);
    const cc = { rede: 'rede-sint', hospital: P, estabelecimento: est, traceId: 'teste-pace' } as never;
    const gravar = (login: string | null, versao: string) =>
      cadastro.gravarProfissional(
        cc,
        'cadastro.vincularLoginProfissional',
        { profissional: prof[0], registro: registro[0], login, versao, justificativa: 'Prova sintética' },
        { ...ctx(), estabelecimento: est } as never,
      );
    await gravar(`${P}.MEDICO`, '');
    expect(await cadastro.loginsDosRegistros(cc, prof[0]!)).toEqual([
      { registro: registro[0], login: `${P}.MEDICO` },
    ]);
    expect(await codigo(gravar(null, ''))).toBe('conflito-login');
    await gravar(null, `${P}.MEDICO`);
    expect(await cadastro.loginsDosRegistros(cc, prof[0]!)).toEqual([]);
  });

  it('o administrador da plataforma dá a senha provisória; sem autor nenhum, recusa', async () => {
    const senha = portaSenhaDoNucleo(nucleo, () => nucleo.criarExecutor(), CLIENTE);
    const gravar = () =>
      senha.gravar(
        P,
        `${P}.MEDICO`,
        '$argon2id$v=19$m=19456,t=2,p=1$c2ludGV0aWNvMTIzNA$c2ludGV0aWNvc2ludGV0aWNvc2ludGV0aWNvMTIzNDU',
        {
          autor: 'plataforma:teste',
          correlacao: 'teste-pace',
          chaveIdempotencia: `pace-${randomUUID()}`,
          reautenticadoEm: Date.now(),
        } as never,
        'redefinicao',
      );
    expect(await codigo(gravar())).toBe('autor-inexistente');
    expect(await executarComoPlataforma({ login: 'plataforma:teste' }, gravar)).toBe(medico);
    const x = await um('SELECT troca_obrigatoria FROM credencial_usuario WHERE usuario_id = ?', [medico]);
    expect(Number(x?.['troca_obrigatoria'])).toBe(1);
  });
});
