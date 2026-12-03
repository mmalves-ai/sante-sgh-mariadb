// E2E @C2-045 (F7, 07-FIN linha 90): o aviso do prestador Pix sem sessão, POST /api/financeiro/pix/webhook/pix.
// A rota é pública por decisão explícita (@Publica): nem sessão, nem CSRF, nem permissão de tela; quem autentica é o
// TLS mútuo na borda (produção) e o segredo do aviso. Fora de produção o segredo é o do ambiente
// (PIX_AVISO_SEGREDO_SIMULADO, o mesmo da API); sem ele a rota não existe (404). A baixa que o aviso grava é a mesma
// operação do retorno manual, provada no contrato de efeito cobranca-pix.int.spec.ts; a autenticação e o contexto
// (estabelecimento e conta de integração da central) estão em apps/api/src/modulos/financeiro/pix-aviso.spec.ts.
// Massa SINTÉTICA. Escrito em completar-12 (01/12), não rodado.
import { expect, test } from '@playwright/test';

const ROTA = '/api/financeiro/pix/webhook/pix';
const AVISO = {
  pix: [{ endToEndId: 'E0000000020261201000000000000045', txid: 'SINTETICO045', valor: '1.00' }],
};
const SEGREDO = process.env['PIX_AVISO_SEGREDO_SIMULADO'] ?? '';

test.describe('@C2-045 aviso Pix do prestador (sem sessão)', () => {
  test('sem sessão e sem segredo, a rota nunca grava nem pede login de tela', async ({ request }) => {
    const r = await request.post(ROTA, { data: AVISO });
    // 404 quando o aviso está desligado no ambiente; 401 quando ligado e o segredo falta. Nunca 403 (CSRF ou
    // permissão de tela) nem 200.
    expect([401, 404]).toContain(r.status());
    expect(r.headers()['content-type'] ?? '').toContain('problem+json');
  });

  test('com o aviso ligado no ambiente: segredo errado 401, certo passa da autenticação', async ({
    request,
  }) => {
    test.skip(!SEGREDO, 'PIX_AVISO_SEGREDO_SIMULADO não definido para este ambiente');
    const errado = await request.post(`${ROTA}?segredo=errado-${Date.now()}`, { data: AVISO });
    expect(errado.status()).toBe(401);
    const certo = await request.post(ROTA, {
      data: AVISO,
      headers: { 'x-aviso-pix-segredo': SEGREDO },
    });
    // Na fonte sintética não há banco do cliente (503); no banco do cliente, 200 com só contagens, ou 503 se a
    // central ainda não tem o estabelecimento e a conta de integração do aviso (nada presumido).
    expect([200, 503]).toContain(certo.status());
    if (certo.status() === 200) {
      const corpo = (await certo.json()) as Record<string, unknown>;
      expect(Object.keys(corpo).sort()).toEqual(
        ['baixados', 'naoLocalizados', 'paraDevolucao', 'recebidos', 'repetidos'].sort(),
      );
      expect(corpo['recebidos']).toBe(1);
    }
  });
});
