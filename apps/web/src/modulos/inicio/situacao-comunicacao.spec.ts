// @vitest-environment jsdom
// A barra pergunta o que está ligado antes de ler os avisos e as mensagens: com o recurso desligado, nenhuma chamada
// que o servidor recusaria (403) em cada tela; ligado ou sem resposta da situação, a leitura segue.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { codigoDaRecusa, lerAvisos, lerCaixa } from './api-inicio.js';

function simular(situacao: { status: number; corpo: unknown }): string[] {
  const urls: string[] = [];
  vi.stubGlobal('fetch', async (url: string) => {
    urls.push(String(url));
    const r = String(url).endsWith('/situacao') ? situacao : { status: 503, corpo: {} };
    return new Response(JSON.stringify(r.corpo), { status: r.status });
  });
  return urls;
}
afterEach(() => vi.unstubAllGlobals());

describe('avisos e mensagens só com o recurso ligado', () => {
  it('desligados: uma pergunta só, a recusa conhecida e nenhuma leitura negada', async () => {
    const urls = simular({ status: 200, corpo: { avisos: false, mensagens: false } });
    const r = await Promise.allSettled([lerAvisos(), lerCaixa()]);
    expect(r.map((x) => x.status === 'rejected' && codigoDaRecusa(x.reason))).toEqual([
      'recurso-desligado',
      'recurso-desligado',
    ]);
    expect(urls).toEqual(['/api/acesso/comunicacao/situacao']);
  });

  it('um ligado, ou a situação sem resposta: a leitura vai ao servidor', async () => {
    const urls = simular({ status: 200, corpo: { avisos: true, mensagens: false } });
    await Promise.allSettled([lerAvisos(), lerCaixa()]);
    expect(urls).toEqual(['/api/acesso/comunicacao/situacao', '/api/acesso/avisos']);
    const sem = simular({ status: 500, corpo: {} });
    await Promise.allSettled([lerCaixa()]);
    expect(sem).toContain('/api/acesso/mensagens');
  });
});
