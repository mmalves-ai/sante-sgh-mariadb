// O administrador da plataforma pode tudo (ADR 0002), pela HTTP e contra o MariaDB real (cliente de teste): grava em
// módulos diferentes pela conta técnica do cliente, lê de volta, e a trilha leva o login real dele em dados.ator. O ato
// de um profissional segue recusado, e a conta técnica não aparece nem recebe nada. A credencial da plataforma é de
// mentira (fonte em memória). Massa SINTÉTICA com o prefixo do teste. SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { randomUUID } from 'node:crypto';
import type { NestFastifyApplication } from '@nestjs/platform-fastify';
import { COLUNAS_PAINEL } from '@sgh/contratos';
import { type Escritor, LOGIN_CONTA_PLATAFORMA, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { criarApp } from '../app.js';
import { lerConfiguracao } from '../configuracao.js';
import { limparTrilhaDaMassa } from '../teste/limpar-trilha.spec-util.js';
import { ContaPlataforma } from './conta-plataforma.js';
import { REDE } from './teste.spec-util.js';
import type { FontePlataforma } from './tipos-acesso.js';

const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o4';
const P = 'ctaplat';
const h = { host: 'localhost' };

const plataforma: FontePlataforma = {
  clientes: () => Promise.resolve([CLIENTE]),
  autenticar: (login, senha, cliente) =>
    Promise.resolve(
      senha === 'Sintetica#2026'
        ? {
            desfecho: 'ok',
            ator: {
              tipo: 'plataforma',
              idAdministrador: login === `${P}.um` ? 9_001 : 9_002,
              nomeExibicao: 'Administrador sintético',
              cliente,
              trocaObrigatoria: false,
              senhaAlteradaEm: 1,
            },
          }
        : { desfecho: 'credencial-invalida' },
    ),
  conferir: (_id, senha) => Promise.resolve(senha === 'Sintetica#2026'),
  gravarSenha: () => Promise.reject(new Error('fora do teste')),
  situacao: () => Promise.resolve({ ativo: true, senhaAlteradaEm: 1 }),
};

async function limpar(e: Escritor): Promise<void> {
  const est = `(SELECT id FROM estabelecimento WHERE codigo = '${P}')`;
  await e.executar(`DELETE FROM item_agendavel WHERE codigo LIKE '${P}%'`);
  for (const t of ['local_atendimento', 'ponto_recepcao'])
    await e.executar(`DELETE FROM ${t} WHERE estabelecimento_id IN ${est}`).catch(() => 0);
  await e.executar(
    `DELETE i FROM recertificacao_acesso_item i JOIN recertificacao_acesso c ON c.id = i.recertificacao_acesso_id
      WHERE c.estabelecimento_id IN ${est}`,
  );
  await e.executar(`DELETE FROM recertificacao_acesso WHERE estabelecimento_id IN ${est}`);
  await e.executar(`DELETE FROM usuario_estabelecimento WHERE estabelecimento_id IN ${est}`);
  await e.executar(`DELETE FROM usuario WHERE login = '${P}.pessoa'`);
  await e.executar(`DELETE FROM perfil_acesso WHERE codigo = '${P}'`);
  await limparTrilhaDaMassa(e, { codigos: [P] });
  await e.executar('DELETE FROM estabelecimento WHERE codigo = ?', [P]);
}

describe.skipIf(SEM_BANCO)('conta técnica do administrador da plataforma', () => {
  let nucleo: NucleoProprio;
  let app: NestFastifyApplication;
  const ids = { est: 0, perfil: 0 };
  const ctx = { cliente: CLIENTE, correlacao: P };
  const linhas = (sql: string, p: unknown[] = []) =>
    nucleo.lerSomente(ctx, (l) => l.consultar<Record<string, unknown>>(sql, p));

  async function entrar(login: string) {
    const r = await app.inject({
      method: 'POST',
      url: '/api/sessao/plataforma',
      headers: h,
      payload: { login, senha: 'Sintetica#2026', estabelecimento: P },
    });
    expect(r.statusCode, r.body).toBe(201);
    const c = [r.headers['set-cookie']].flat().map((x) => String(x).split(';')[0] ?? '');
    const csrf = decodeURIComponent(
      c
        .find((x) => x.includes('csrf='))
        ?.split('=')
        .slice(1)
        .join('=') ?? '',
    );
    return async (method: 'GET' | 'POST' | 'PUT', url: string, payload?: object) => {
      const x = await app.inject({
        method,
        url: `/api/${url}`,
        headers: { ...h, cookie: c.join('; '), 'x-csrf': csrf, 'idempotency-key': randomUUID() },
        ...(payload ? { payload } : {}),
      });
      return { status: x.statusCode, corpo: x.body ? x.json() : null, texto: x.body };
    };
  }

  /** A última linha da trilha do estabelecimento da massa para a tabela. */
  async function trilha(entidade: string) {
    const [t] = await linhas(
      `SELECT u.login, JSON_VALUE(t.dados_depois, '$.dados.ator') AS ator FROM trilha_auditoria t
         LEFT JOIN usuario u ON u.id = t.usuario_id
        WHERE t.estabelecimento_id = ? AND t.entidade = ? ORDER BY t.id DESC LIMIT 1`,
      [ids.est, entidade],
    );
    return { ...t };
  }
  const doUm = { login: LOGIN_CONTA_PLATAFORMA, ator: `plataforma:${P}.um` };

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    await nucleo.escrever(ctx, async (e) => {
      await limpar(e);
      const agora = new Date();
      ids.est = await e.inserir(
        `INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, fuso_horario, criado_em)
         VALUES (?, ?, ?, 'America/Sao_Paulo', ?)`,
        [P, `Hospital sintético ${P}`, `Hospital sintético ${P} (fictício)`, agora],
      );
      ids.perfil = await e.inserir(
        'INSERT INTO perfil_acesso (codigo, nome, estabelecimento_id, criado_em) VALUES (?, ?, ?, ?)',
        [P, `Perfil sintético ${P}`, ids.est, agora],
      );
      const pessoa = await e.inserir(
        'INSERT INTO usuario (login, nome, dispensa_cpf, criado_em) VALUES (?, ?, TRUE, ?)',
        [`${P}.pessoa`, 'Pessoa sintética do hospital', agora],
      );
      await e.inserir(
        'INSERT INTO usuario_estabelecimento (usuario_id, estabelecimento_id, vigencia_inicio, criado_em) VALUES (?, ?, ?, ?)',
        [pessoa, ids.est, '2026-01-01', agora],
      );
    });
    const env = {
      AMBIENTE: 'dev',
      PRODUTO_NOME: 'Produto de teste',
      REDE_PADRAO: REDE,
      CLIENTE_PADRAO: CLIENTE,
      ACESSO_FONTE_DEV: 'propria',
      API_MODULOS: 'config,cadastro,acesso,administracao,recepcao,atendimento,agenda,pep',
    };
    app = await criarApp(lerConfiguracao(env), nucleo, env, { plataforma });
    await app.init();
    await app.getHttpAdapter().getInstance().ready();
  }, 180_000);

  afterAll(async () => {
    await app?.close();
    if (!nucleo) return;
    await nucleo.escrever(ctx, limpar);
    await nucleo.encerrar();
  }, 60_000);

  it('duas aberturas ao mesmo tempo criam uma conta só, inativa e sem senha, perfil nem vínculo', async () => {
    const login = `${P}.tecnica`;
    const apagar = () =>
      nucleo.escrever(ctx, (e) => e.executar('DELETE FROM usuario WHERE login = ?', [login]));
    await apagar();
    try {
      const abrir = () =>
        new ContaPlataforma(nucleo, CLIENTE, undefined, undefined, login).id(`plataforma:${P}.um`);
      const r = await Promise.all([abrir(), abrir(), abrir(), abrir()]);
      expect(r[0]).toBeGreaterThan(0);
      expect(new Set(r).size).toBe(1);
      const contas = await linhas(
        `SELECT tipo_conta, situacao, origem,
                (SELECT COUNT(*) FROM credencial_usuario c WHERE c.usuario_id = u.id) AS senhas,
                (SELECT COUNT(*) FROM usuario_perfil p WHERE p.usuario_id = u.id) AS perfis,
                (SELECT COUNT(*) FROM usuario_estabelecimento v WHERE v.usuario_id = u.id) AS vinculos,
                (SELECT COUNT(*) FROM trilha_auditoria t WHERE t.entidade = 'usuario' AND t.entidade_id = u.id
                    AND t.acao = 'inclusao' AND JSON_VALUE(t.dados_depois, '$.dados.ator') = ?) AS criacoes
           FROM usuario u WHERE login = ?`,
        [`plataforma:${P}.um`, login],
      );
      expect(contas.map((c) => ({ ...c, senhas: Number(c['senhas']), perfis: Number(c['perfis']) }))).toEqual(
        [
          expect.objectContaining({
            tipo_conta: 'servico',
            situacao: 'inativo',
            origem: 'sistema',
            senhas: 0,
            perfis: 0,
          }),
        ],
      );
      expect([Number(contas[0]?.['vinculos']), Number(contas[0]?.['criacoes'])]).toEqual([0, 1]);
    } finally {
      await apagar();
    }
  });

  it('grava em quatro módulos, lê de volta, e a trilha leva quem gravou', async () => {
    const [um, dois] = await Promise.all([entrar(`${P}.um`), entrar(`${P}.dois`)]);

    const ponto = await um('POST', 'recepcao/estrutura/pontos', {
      codigo: P,
      descricao: 'Recepção sintética',
      textoSenha: null,
    });
    expect(ponto.status, ponto.texto).toBe(201);
    const estrutura = await um('GET', 'recepcao/estrutura');
    expect(estrutura.texto).toContain('Recepção sintética');
    expect(await trilha('ponto_recepcao')).toEqual(doUm);

    const item = await um('POST', 'agenda/itens-agendaveis', {
      codigo: P,
      descricao: 'Consulta sintética',
      tipoItem: 'consulta',
      duracaoMinutos: 20,
    });
    expect(item.status, item.texto).toBe(200);
    const lido = await um('GET', `agenda/itens-agendaveis/${item.corpo.resultado.item}`);
    expect(lido.texto).toContain('Consulta sintética');
    expect(await trilha('item_agendavel')).toEqual(doUm);

    const local = await um('POST', 'atendimento/locais', {
      acao: 'incluir',
      codigo: P,
      descricao: 'Local sintético',
      recepcao: ponto.corpo.id,
      permiteEncaminhamento: true,
    });
    expect(local.status, local.texto).toBe(200);
    expect((await um('GET', 'atendimento/locais')).texto).toContain('Local sintético');
    expect(await trilha('local_atendimento')).toEqual(doUm);

    const colunas = await um('PUT', 'pep/painel/colunas', { colunas: COLUNAS_PAINEL.slice(0, 2) });
    expect(colunas.status, colunas.texto).toBe(200);
    expect(await trilha('painel_coluna_usuario')).toEqual(doUm);

    // Outra pessoa da plataforma, na mesma conta técnica: a trilha separa as duas.
    const outro = await dois('POST', 'agenda/itens-agendaveis', {
      codigo: `${P}2`,
      descricao: 'Retorno sintético',
      tipoItem: 'consulta',
      duracaoMinutos: 20,
    });
    expect(outro.status, outro.texto).toBe(200);
    expect(await trilha('item_agendavel')).toEqual({ ...doUm, ator: `plataforma:${P}.dois` });
  });

  it('decisão pessoal do hospital: recertificação e restrição de prontuário recusadas, sem gravar nada', async () => {
    const um = await entrar(`${P}.um`);
    const abrir = await um('POST', 'acesso/gestao/recertificacoes', {
      escopo: 'todos',
      alvo: null,
      prazo: new Date(Date.now() + 15 * 86_400_000).toISOString().slice(0, 10),
      motivo: 'Revisão semestral dos acessos',
      senha: 'Sintetica#2026',
    });
    expect(abrir.corpo?.codigo, abrir.texto).toBe('conta-da-plataforma');
    const encerrar = await um('POST', 'pep/prontuario-restrito/restricoes/encerrar', {
      restricao: 1,
      versao: 1,
    });
    expect(encerrar.corpo?.codigo, encerrar.texto).toBe('usuario-sem-conta');
    const restringir = await um('POST', 'pep/prontuario-restrito/restricoes', {});
    expect(restringir.corpo?.codigo, restringir.texto).toBe('usuario-sem-conta');
    const [n] = await linhas(
      `SELECT (SELECT COUNT(*) FROM recertificacao_acesso WHERE estabelecimento_id = ?)
            + (SELECT COUNT(*) FROM restricao_prontuario WHERE estabelecimento_id = ?) AS n`,
      [ids.est, ids.est],
    );
    expect(Number(n?.['n'])).toBe(0);
  });

  it('ato de um profissional: recusado com o motivo, e a recusa fica na trilha com o login real', async () => {
    const um = await entrar(`${P}.um`);
    const r = await um('POST', 'pa/classificacao/1', {});
    expect(r.status).toBe(403);
    expect(r.corpo.title).toBe('Ato de um profissional do hospital');
    expect(await trilha('sessao')).toEqual(doUm);
  });

  it('a conta técnica não aparece nas listas, não entra e não recebe perfil, senha nem reativação', async () => {
    const um = await entrar(`${P}.um`);
    for (const u of [
      'administracao/usuarios',
      'atendimento/locais/usuarios-candidatos?termo=administrador',
      'agenda/usuarios/candidatos?termo=administrador',
    ])
      expect((await um('GET', u)).texto, u).not.toContain(LOGIN_CONTA_PLATAFORMA);
    const entrada = await app.inject({
      method: 'POST',
      url: '/api/sessao',
      headers: h,
      payload: { estabelecimento: P, login: LOGIN_CONTA_PLATAFORMA, senha: 'Qualquer#2026' },
    });
    expect([400, 401]).toContain(entrada.statusCode);
    const conta = await linhas('SELECT tipo_conta, situacao FROM usuario WHERE login = ?', [
      LOGIN_CONTA_PLATAFORMA,
    ]);
    expect(conta.map((c) => ({ ...c }))).toEqual([{ tipo_conta: 'servico', situacao: 'inativo' }]);
  });
});
