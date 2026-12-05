import { describe, expect, it } from 'vitest';
import { ehSituacaoRpa, rpaAposBaixaDoTitulo, situacaoAoInformarEsocial } from './rpa-situacao.js';

describe('P10 P02: situação do RPA (eSocial e baixa do título)', () => {
  it('informar ao eSocial: emitido vira enviado_esocial; pago fica pago; cancelado recusa', () => {
    expect(situacaoAoInformarEsocial('emitido')).toEqual({ ok: true, valor: 'enviado_esocial' });
    expect(situacaoAoInformarEsocial('enviado_esocial')).toEqual({ ok: true, valor: 'enviado_esocial' });
    expect(situacaoAoInformarEsocial('pago')).toEqual({ ok: true, valor: 'pago' });
    expect(situacaoAoInformarEsocial('cancelado').ok).toBe(false);
  });
  it('baixa: só a que quita o título marca pago com a data', () => {
    expect(rpaAposBaixaDoTitulo('emitido', true, '2026-11-10')).toEqual({
      situacao: 'pago',
      pagoEm: '2026-11-10',
    });
    expect(rpaAposBaixaDoTitulo('enviado_esocial', true, '2026-11-10')).toEqual({
      situacao: 'pago',
      pagoEm: '2026-11-10',
    });
    expect(rpaAposBaixaDoTitulo('emitido', false, '2026-11-10')).toBeNull();
    expect(rpaAposBaixaDoTitulo('pago', true, '2026-11-10')).toBeNull();
    expect(rpaAposBaixaDoTitulo('cancelado', true, '2026-11-10')).toBeNull();
    expect(rpaAposBaixaDoTitulo('emitido', true, '10/11/2026')).toBeNull();
  });
  it('situações do modelo', () => {
    expect(ehSituacaoRpa('pago')).toBe(true);
    expect(ehSituacaoRpa('S')).toBe(false);
  });
});
