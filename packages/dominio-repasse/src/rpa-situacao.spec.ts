import { describe, expect, it } from 'vitest';
import {
  ehSituacaoRpa,
  pendenciaRpaAoConcluirS3000,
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
  it('S-1210 desfeito sem novo pagamento: a exclusão gerada aguarda o aceite, o descarte resolve descartar', () => {
    expect(pendenciaRpaAoDesfazerS1210('enviado_esocial', 'retificar_s1210', 'S-1210', 'exclusao')).toEqual({
      pendenciaEsocial: 'aguardando_exclusao',
    });
    expect(pendenciaRpaAoDesfazerS1210('emitido', 'descartar_s1210', 'S-1210', 'descarte')).toEqual({
      pendenciaEsocial: null,
    });
    expect(pendenciaRpaAoDesfazerS1210('cancelado', 'retificar_s1210', 'S-1210', 'exclusao')).toEqual({
      pendenciaEsocial: 'aguardando_exclusao',
    });
    // Uma segunda exclusão gerada com a primeira ainda aguardando não muda nada.
    expect(
      pendenciaRpaAoDesfazerS1210('enviado_esocial', 'aguardando_exclusao', 'S-1210', 'exclusao'),
    ).toBeNull();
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
  it('S-3000 do S-1210: só o aceite resolve; rejeitado ou descartado volta a retificar', () => {
    expect(pendenciaRpaAoConcluirS3000('enviado_esocial', 'aguardando_exclusao', 'S-1210', 'aceito')).toEqual(
      {
        pendenciaEsocial: null,
      },
    );
    expect(pendenciaRpaAoConcluirS3000('emitido', 'aguardando_exclusao', 'S-1210', 'rejeitado')).toEqual({
      pendenciaEsocial: 'retificar_s1210',
    });
    expect(
      pendenciaRpaAoConcluirS3000('enviado_esocial', 'aguardando_exclusao', 'S-1210', 'descartado'),
    ).toEqual({
      pendenciaEsocial: 'retificar_s1210',
    });
    // Pago de novo enquanto o S-3000 corria: o S-1210 antigo foi excluído no eSocial, então o pagamento novo pede um
    // S-1210 NOVO (não a retificação do excluído).
    expect(pendenciaRpaAoConcluirS3000('pago', 'aguardando_exclusao', 'S-1210', 'aceito')).toEqual({
      pendenciaEsocial: 'enviar_s1210',
    });
    // Pago de novo e a exclusão rejeitada: o S-1210 antigo continua valendo e se retifica.
    expect(pendenciaRpaAoConcluirS3000('pago', 'aguardando_exclusao', 'S-1210', 'rejeitado')).toEqual({
      pendenciaEsocial: 'retificar_s1210',
    });
    // Outro evento excluído ou outra pendência: nada muda.
    expect(
      pendenciaRpaAoConcluirS3000('enviado_esocial', 'aguardando_exclusao', 'S-1200', 'aceito'),
    ).toBeNull();
    expect(
      pendenciaRpaAoConcluirS3000('enviado_esocial', 'retificar_s1210', 'S-1210', 'rejeitado'),
    ).toBeNull();
    expect(pendenciaRpaAoConcluirS3000('enviado_esocial', null, 'S-1210', 'aceito')).toBeNull();
  });
});
