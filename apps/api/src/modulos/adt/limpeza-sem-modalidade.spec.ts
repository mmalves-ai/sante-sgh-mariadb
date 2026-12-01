import { describe, expect, it } from 'vitest';
import { prazoDaLimpeza } from './porta-propria';

// G3 (R1-1 da revisão L'): a limpeza migrada sem modalidade não tem tempo previsto; o prazo fica nulo ("sem prazo"),
// nunca 0 minutos, e a consulta usa LEFT JOIN para não esconder a solicitação.
describe('prazo da limpeza sem modalidade', () => {
  const solicitada = new Date('2026-11-30T10:00:00Z');
  it('com a modalidade, soma o tempo previsto', () => {
    expect(prazoDaLimpeza(solicitada, 45)).toBe('2026-11-30T10:45:00.000Z');
    expect(prazoDaLimpeza(solicitada, '30')).toBe('2026-11-30T10:30:00.000Z');
  });
  it('sem a modalidade (tempo nulo), o prazo é nulo e não o próprio instante da solicitação', () => {
    expect(prazoDaLimpeza(solicitada, null)).toBeNull();
    expect(prazoDaLimpeza(solicitada, undefined)).toBeNull();
  });
  it('sem o instante da solicitação, não há prazo', () => {
    expect(prazoDaLimpeza(null, 45)).toBeNull();
  });
});
