// C2-122: as regras da liberação manual da crítica gravada e do registro da entrega da negativa formal (RN 395).
import { describe, expect, it } from 'vitest';
import { problemasDaEntregaNegativa, problemasDaLiberacaoCritica } from './autorizacao.js';

const codigos = (p: readonly { codigo: string }[]) => p.map((x) => x.codigo);

describe('liberação manual da crítica gravada', () => {
  it('o auditor designado libera a crítica ainda não liberada do pedido em aberto', () => {
    for (const situacao of ['em-analise', 'pendente', 'em-junta'] as const)
      expect(
        problemasDaLiberacaoCritica({ situacao, auditorDesignado: true, critica: { liberada: false } }),
      ).toEqual([]);
  });

  it('recusa quem não é auditor, o pedido encerrado, a crítica inexistente e a já liberada', () => {
    expect(
      codigos(problemasDaLiberacaoCritica({ situacao: 'negada', auditorDesignado: false, critica: null })),
    ).toEqual(['auditor-nao-designado', 'liberacao-situacao-nao-permite', 'critica-inexistente']);
    expect(
      codigos(
        problemasDaLiberacaoCritica({
          situacao: 'em-analise',
          auditorDesignado: true,
          critica: { liberada: true },
        }),
      ),
    ).toEqual(['critica-ja-liberada']);
  });
});

describe('entrega da negativa formal', () => {
  const emitida = { situacao: 'emitida', emitidaEm: '2026-10-23T10:00:00' };
  const agora = '2026-10-26T09:30:00';

  it('registra a entrega entre a emissão e agora (o mesmo minuto da emissão vale)', () => {
    expect(problemasDaEntregaNegativa({ entregueEm: '2026-10-23T10:00' }, emitida, agora)).toEqual([]);
    expect(problemasDaEntregaNegativa({ entregueEm: '2026-10-26T09:30' }, emitida, agora)).toEqual([]);
  });

  it('recusa a entrega no futuro e a anterior à emissão', () => {
    expect(codigos(problemasDaEntregaNegativa({ entregueEm: '2026-10-26T09:31' }, emitida, agora))).toEqual([
      'entrega-no-futuro',
    ]);
    expect(codigos(problemasDaEntregaNegativa({ entregueEm: '2026-10-23T09:59' }, emitida, agora))).toEqual([
      'entrega-antes-da-emissao',
    ]);
  });

  it('recusa sem negativa, a já entregue e a cancelada', () => {
    const e = { entregueEm: '2026-10-24T08:00' };
    expect(codigos(problemasDaEntregaNegativa(e, null, agora))).toEqual(['negativa-inexistente']);
    expect(codigos(problemasDaEntregaNegativa(e, { ...emitida, situacao: 'entregue' }, agora))).toEqual([
      'negativa-ja-entregue',
    ]);
    expect(codigos(problemasDaEntregaNegativa(e, { ...emitida, situacao: 'cancelada' }, agora))).toEqual([
      'negativa-cancelada',
    ]);
  });
});
