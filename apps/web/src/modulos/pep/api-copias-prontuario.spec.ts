// Anexo da cópia do prontuário (03-PEP L131): procuração e autorização direto pela porta de armazenamento.
import { describe, expect, it } from 'vitest';
import {
  anexarDocumentoCopia,
  faltaNoAnexo,
  paraBase64,
  TAMANHO_MAXIMO_ANEXO_COPIA,
} from './api-copias-prontuario.js';

describe('anexo da cópia do prontuário', () => {
  it('confere formato e tamanho na hora', () => {
    expect(faltaNoAnexo({ type: 'application/pdf', size: 2000 })).toBeNull();
    expect(faltaNoAnexo({ type: 'image/png', size: 2000 })).toBeNull();
    expect(faltaNoAnexo({ type: 'text/plain', size: 2000 })).toBe('formato');
    expect(faltaNoAnexo({ type: 'image/jpeg', size: 0 })).toBe('tamanho');
    expect(faltaNoAnexo({ type: 'image/jpeg', size: TAMANHO_MAXIMO_ANEXO_COPIA + 1 })).toBe('tamanho');
  });

  it('base64 igual ao do Node, também acima do bloco', () => {
    const b = new Uint8Array(70_000).map((_, i) => (i * 31) % 256);
    expect(paraBase64(b)).toBe(Buffer.from(b).toString('base64'));
  });

  it('envia documento, formato e conteúdo ao /anexo e devolve o id do arquivo', async () => {
    const pdf = new TextEncoder().encode('%PDF-1.7 sintetico com mais de dezesseis bytes');
    const chamadas: { url: string; init: RequestInit }[] = [];
    const buscar = (async (url: string, init: RequestInit) => {
      chamadas.push({ url, init });
      return new Response(
        JSON.stringify({ arquivo: 41, documento: 'procuracao', tamanho: pdf.length, reaproveitado: false }),
        {
          status: 201,
          headers: { 'content-type': 'application/json' },
        },
      );
    }) as unknown as typeof fetch;
    const r = await anexarDocumentoCopia('procuracao', new Blob([pdf], { type: 'application/pdf' }), buscar);
    expect(r.arquivo).toBe(41);
    expect(chamadas).toHaveLength(1);
    expect(chamadas[0]!.url).toBe('/api/pep/copias-prontuario/anexo');
    const corpo = JSON.parse(String(chamadas[0]!.init.body)) as Record<string, string>;
    expect(corpo).toEqual({
      documento: 'procuracao',
      tipoMime: 'application/pdf',
      conteudo: Buffer.from(pdf).toString('base64'),
    });
    const h = chamadas[0]!.init.headers as Record<string, string>;
    expect(h['idempotency-key']).toBeTruthy();
  });

  it('a recusa do servidor vira erro (nada é preenchido)', async () => {
    const buscar = (async () =>
      new Response(JSON.stringify({ type: 'entrada-invalida', title: 'Anexo recusado', status: 400 }), {
        status: 400,
        headers: { 'content-type': 'application/problem+json' },
      })) as unknown as typeof fetch;
    await expect(
      anexarDocumentoCopia('autorizacao', new Blob([new Uint8Array(32)], { type: 'image/png' }), buscar),
    ).rejects.toBeTruthy();
  });
});
