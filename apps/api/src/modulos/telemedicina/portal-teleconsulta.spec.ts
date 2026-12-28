// A teleconsulta do paciente usa a sessão do portal, que mora no módulo do portal: com os dois montados, a rota pede a
// entrada (401); antes, o serviço do portal não chegava à telemedicina e o paciente recebia 503 sempre.
import type { NestFastifyApplication } from '@nestjs/platform-fastify';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { criarApp } from '../../app.js';
import { RegistradorTrilhaMemoria } from '../../autorizacao/trilha.js';
import { lerConfiguracao } from '../../configuracao.js';
import { envTeste } from '../../sessao/teste.spec-util.js';

describe('teleconsulta no portal do paciente', () => {
  let app: NestFastifyApplication;
  beforeAll(async () => {
    const env: Record<string, string> = {
      ...envTeste,
      AMBIENTE: 'dev',
      API_MODULOS: 'portal-paciente,telemedicina',
    };
    app = await criarApp(lerConfiguracao(env), null, env, { trilha: new RegistradorTrilhaMemoria() });
    await app.init();
    await app.getHttpAdapter().getInstance().ready();
  }, 120_000);
  afterAll(async () => {
    await app?.close();
  });

  it('sem sessão do portal: 401, e não 503', async () => {
    const r = await app.inject({ method: 'GET', url: '/api/paciente/teleconsultas' });
    expect(r.statusCode, r.body).toBe(401);
  });
});
