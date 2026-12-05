// P09: a regra da resposta do prestador ao complemento pelo portal (a mesma nas portas de memória e do banco).
import { describe, expect, it } from 'vitest';
import { conferirRespostaComplementoPortal } from './regras-portas.js';

const PDF = new Uint8Array([...Buffer.from('%PDF-1.4\n'), 1, 2, 3]);
const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0]);
const codigo = (f: () => unknown): string | undefined => {
  try {
    f();
    return undefined;
  } catch (e) {
    return (e as { problema?: { codigo?: string } }).problema?.codigo;
  }
};

describe('conferirRespostaComplementoPortal', () => {
  it('confere cada anexo pelo conteúdo, numera na ordem do envio e põe os nomes no texto do histórico', () => {
    const r = conferirRespostaComplementoPortal({
      resposta: '  Segue o laudo  ',
      anexos: [
        { nome: 'laudo.pdf', bytes: PDF },
        { nome: 'exame.png', bytes: PNG },
      ],
    });
    expect(r.resposta).toBe('Segue o laudo');
    expect(r.texto).toBe('Segue o laudo [anexos: laudo.pdf, exame.png]');
    expect(r.anexos.map((a) => [a.ordem, a.tipo, a.tamanho])).toEqual([
      [1, 'application/pdf', PDF.length],
      [2, 'image/png', PNG.length],
    ]);
    expect(r.anexos[0]?.sha256).toMatch(/^[0-9a-f]{64}$/);
  });

  it('sem anexo, o texto do histórico é a resposta', () => {
    expect(conferirRespostaComplementoPortal({ resposta: 'Sem laudo novo', anexos: [] }).texto).toBe(
      'Sem laudo novo',
    );
  });

  it('recusa mais de 5 anexos, texto curto, anexo vazio e tipo fora de PDF/PNG/JPEG', () => {
    const seis = Array.from({ length: 6 }, (_, i) => ({ nome: `a${i}.pdf`, bytes: PDF }));
    expect(codigo(() => conferirRespostaComplementoPortal({ resposta: 'ok ok', anexos: seis }))).toBe(
      'anexos-demais',
    );
    expect(codigo(() => conferirRespostaComplementoPortal({ resposta: ' a ', anexos: [] }))).toBe(
      'texto-curto',
    );
    expect(
      codigo(() =>
        conferirRespostaComplementoPortal({
          resposta: 'laudo',
          anexos: [{ nome: 'v.pdf', bytes: new Uint8Array() }],
        }),
      ),
    ).toBe('anexo-vazio');
    expect(
      codigo(() =>
        conferirRespostaComplementoPortal({
          resposta: 'laudo',
          anexos: [{ nome: 'x.exe', bytes: new Uint8Array([0x4d, 0x5a, 1, 2]) }],
        }),
      ),
    ).toBe('anexo-tipo');
  });
});
