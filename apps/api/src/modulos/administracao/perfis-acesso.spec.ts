// Perfis de acesso pela HTTP (sessão real sobre a fonte sintética, perfis em memória): quem não gere acessos recebe
// 403, a gravação pede a senha de novo, e ninguém dá a um perfil a ação que não tem.
import type { NestFastifyApplication } from '@nestjs/platform-fastify';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { criarApp } from '../../app.js';
import { RegistradorTrilhaMemoria } from '../../autorizacao/trilha.js';
import { lerConfiguracao } from '../../configuracao.js';
import { envTeste, SENHA } from '../../sessao/teste.spec-util.js';
import { modulo } from './modulo.js';

const A = '/api/administracao/acesso';
let app: NestFastifyApplication;
let n = 0;

beforeAll(async () => {
  const env = { ...envTeste, AMBIENTE: 'dev', API_MODULOS: 'administracao' };
  app = await criarApp(lerConfiguracao(env), null, env, {
    trilha: new RegistradorTrilhaMemoria(),
    registro: { administracao: async () => ({ modulo: (ctx) => modulo(ctx) }) },
  });
  await app.init();
  await app.getHttpAdapter().getInstance().ready();
});
afterAll(async () => {
  await app.close();
});

async function entrar(login: string) {
  const r = await app.inject({
    method: 'POST',
    url: '/api/sessao',
    payload: { estabelecimento: 'aa', login, senha: SENHA },
  });
  const set = (r.headers['set-cookie'] as string[]).map((c) => c.split(';')[0]!);
  const cookie = set.join('; ');
  const csrf = set.find((c) => c.startsWith('sgh_csrf='))!.slice(9);
  return {
    get: (url: string) => app.inject({ method: 'GET', url: A + url, headers: { cookie } }),
    post: (url: string, payload: object) =>
      app.inject({
        method: 'POST',
        url: A + url,
        payload,
        headers: { cookie, 'x-csrf': csrf, 'idempotency-key': `perfis-${++n}-${Date.now()}` },
      }),
  };
}

describe('perfis de acesso pela API', () => {
  it('sem acesso.perfil.gerir: 403 em toda rota', async () => {
    const s = await entrar('SINT.FATURISTA');
    for (const u of ['/perfis-acesso', '/perfis-acesso/acoes?modulo=agenda', '/perfis-acesso/2'])
      expect((await s.get(u)).statusCode).toBe(403);
    expect((await s.get('/usuarios/SINT.SAME/profissional')).statusCode).toBe(403);
    for (const u of [
      '/perfis-acesso',
      '/perfis-acesso/2',
      '/perfis-acesso/2/situacao',
      '/usuarios/SINT.SAME/profissional',
      '/usuarios/SINT.SAME/profissional/encerrar',
    ])
      expect((await s.post(u, {})).statusCode).toBe(403);
  });

  it('cria com o que tem, altera e recusa o que não tem, a senha ausente e o próprio vínculo', async () => {
    const s = await entrar('SINT.GESTOR');
    const lista = (await s.get('/perfis-acesso')).json();
    expect(lista.podeParaTodos).toBe(false);
    const acoes: { codigo: string; tenho: boolean }[] = [];
    for (const m of lista.modulos.slice(0, 40) as { modulo: string }[])
      acoes.push(...(await s.get(`/perfis-acesso/acoes?modulo=${m.modulo}`)).json());
    const tem = acoes.find((a) => a.tenho)!.codigo;
    const falta = acoes.find((a) => !a.tenho)!.codigo;
    const corpo = { codigo: 'NOITE', nome: 'Recepção à noite', descricao: null, deTodos: false };
    expect((await s.post('/perfis-acesso', { ...corpo, acoes: [tem] })).statusCode).toBe(401);
    const recusa = await s.post('/perfis-acesso', { ...corpo, acoes: [tem, falta], senha: SENHA });
    expect(recusa.statusCode).toBe(409);
    expect(recusa.json().codigo).toBe('acao-que-nao-tem');
    const ok = await s.post('/perfis-acesso', { ...corpo, acoes: [tem], senha: SENHA });
    expect(ok.statusCode).toBe(201);
    const id = ok.json().id as number;
    expect((await s.get(`/perfis-acesso/${id}`)).json()).toMatchObject({ nome: corpo.nome, acoes: [tem] });
    const mudar = (x: object) =>
      s.post(`/perfis-acesso/${id}`, {
        versao: 1,
        nome: corpo.nome,
        descricao: null,
        incluir: [],
        retirar: [],
        motivo: 'teste',
        senha: SENHA,
        ...x,
      });
    expect((await mudar({ incluir: [falta] })).json().codigo).toBe('acao-que-nao-tem');
    expect((await mudar({ retirar: [tem] })).statusCode).toBe(200);
    expect((await mudar({ nome: 'Outro' })).statusCode).toBe(409);
    expect(
      (await s.post('/usuarios/SINT.GESTOR/profissional', { profissional: 1, senha: SENHA })).json().codigo,
    ).toBe('a-si-mesmo');
  });
});
