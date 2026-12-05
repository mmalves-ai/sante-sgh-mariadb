import { describe, expect, it } from 'vitest';
import {
  ehSituacaoRpa,
  pendenciaRpaAoDesfazerS1210,
  rpaAoReabrirTitulo,
  rpaAposBaixaDoTitulo,
  situacaoAoInformarEsocial,
} from './rpa-situacao.js';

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
  it('reabrir o título: o pago volta sem a data; com o S-1210 existente leva a pendência, nunca em silêncio', () => {
    expect(rpaAoReabrirTitulo('pago', false, false, 'nenhum')).toEqual({
      situacao: 'emitido',
      pagoEm: null,
      pendenciaEsocial: null,
    });
    expect(rpaAoReabrirTitulo('pago', false, true, 'nenhum')).toEqual({
      situacao: 'enviado_esocial',
      pagoEm: null,
      pendenciaEsocial: null,
    });
    expect(rpaAoReabrirTitulo('pago', false, true, 'gerado')?.pendenciaEsocial).toBe('descartar_s1210');
    expect(rpaAoReabrirTitulo('pago', false, true, 'transmitido')?.pendenciaEsocial).toBe('retificar_s1210');
    expect(rpaAoReabrirTitulo('pago', true, true, 'transmitido')).toBeNull();
    expect(rpaAoReabrirTitulo('enviado_esocial', false, true, 'nenhum')).toBeNull();
    expect(rpaAoReabrirTitulo('cancelado', false, false, 'nenhum')).toBeNull();
  });
  it('S-1210 desfeito sem novo pagamento: a exclusão resolve retificar, o descarte resolve descartar', () => {
    expect(pendenciaRpaAoDesfazerS1210('enviado_esocial', 'retificar_s1210', 'S-1210', 'exclusao')).toEqual({
      pendenciaEsocial: null,
    });
    expect(pendenciaRpaAoDesfazerS1210('emitido', 'descartar_s1210', 'S-1210', 'descarte')).toEqual({
      pendenciaEsocial: null,
    });
    expect(pendenciaRpaAoDesfazerS1210('cancelado', 'retificar_s1210', 'S-1210', 'exclusao')).toEqual({
      pendenciaEsocial: null,
    });
    // Pago de novo: a pendência fica até o S-1210 novo.
    expect(pendenciaRpaAoDesfazerS1210('pago', 'retificar_s1210', 'S-1210', 'exclusao')).toBeNull();
    // O S-1200 não resolve a pendência do pagamento.
    expect(
      pendenciaRpaAoDesfazerS1210('enviado_esocial', 'retificar_s1210', 'S-1200', 'exclusao'),
    ).toBeNull();
    // A via que não corresponde à pendência não a resolve; sem pendência, nada muda.
    expect(
      pendenciaRpaAoDesfazerS1210('enviado_esocial', 'retificar_s1210', 'S-1210', 'descarte'),
    ).toBeNull();
    expect(
      pendenciaRpaAoDesfazerS1210('enviado_esocial', 'descartar_s1210', 'S-1210', 'exclusao'),
    ).toBeNull();
    expect(pendenciaRpaAoDesfazerS1210('enviado_esocial', null, 'S-1210', 'exclusao')).toBeNull();
  });
});
