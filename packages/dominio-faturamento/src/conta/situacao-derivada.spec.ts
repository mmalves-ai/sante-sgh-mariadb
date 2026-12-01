// Regra 3 (ficha do M30): a situação na tela, derivada de FECHADA, IND_EMI, lote, protocolo, retorno, recurso e SGH_.
import { describe, expect, it } from 'vitest';
import { type FatosSituacao, ROTULO_SITUACAO, SITUACOES_DERIVADAS, situacaoDerivada } from '../index.js';

const f = (x: Partial<FatosSituacao>): FatosSituacao => ({
  situacao: 'aberta',
  emitida: false,
  emLote: false,
  protocolada: false,
  valorRetorno: 0,
  valorRecurso: 0,
  etapaNovo: null,
  ...x,
});

describe('situação derivada (regra 3)', () => {
  it('aberta, em conferência, em auditoria e emitida', () => {
    expect(situacaoDerivada(f({})).situacao).toBe('aberta');
    expect(situacaoDerivada(f({ etapaNovo: 'conferencia' })).situacao).toBe('em-conferencia');
    expect(situacaoDerivada(f({ etapaNovo: 'auditoria' })).situacao).toBe('em-auditoria');
    expect(situacaoDerivada(f({ emitida: true })).situacao).toBe('emitida');
  });
  it('fechada e fechada em lote (inferida)', () => {
    expect(situacaoDerivada(f({ situacao: 'fechada' }))).toMatchObject({
      situacao: 'fechada',
      inferida: false,
    });
    const l = situacaoDerivada(f({ situacao: 'fechada', emLote: true }));
    expect(l).toMatchObject({ situacao: 'em-lote', inferida: true });
    expect(l.rotulo).toContain('(inferida)');
  });
  it('depois da apresentação, só o outro sistema move: inferida', () => {
    expect(situacaoDerivada(f({ situacao: 'apresentada' }))).toMatchObject({
      situacao: 'apresentada',
      inferida: false,
    });
    expect(situacaoDerivada(f({ situacao: 'apresentada', protocolada: true })).situacao).toBe('protocolada');
    expect(
      situacaoDerivada(f({ situacao: 'apresentada', protocolada: true, valorRetorno: 10 })).situacao,
    ).toBe('com-retorno');
    expect(situacaoDerivada(f({ situacao: 'apresentada', valorRetorno: 10, valorRecurso: 5 }))).toMatchObject(
      {
        situacao: 'em-recurso',
        inferida: true,
        base: 'apresentada',
      },
    );
  });
  it('a conta F é erro de dado e só é mostrada', () => {
    expect(situacaoDerivada(f({ situacao: 'erro-de-dado' })).situacao).toBe('erro-de-dado');
  });
  it('toda situação tem rótulo', () => {
    for (const s of SITUACOES_DERIVADAS) expect(ROTULO_SITUACAO[s].length).toBeGreaterThan(3);
  });
});
