import { describe, expect, it } from 'vitest';
import { LimitadorTaxa } from './limitador-taxa.js';

describe('LimitadorTaxa (janela deslizante em memória)', () => {
  it('aceita até o máximo na janela, recusa a seguinte e volta a aceitar quando a mais antiga sai', () => {
    let t = 1_000;
    const l = new LimitadorTaxa({ maximo: 3, janelaMs: 60_000 }, () => t);
    expect([l.tentar('a'), l.tentar('a'), l.tentar('a')]).toEqual([true, true, true]);
    expect(l.tentar('a')).toBe(false);
    expect(l.tentar('b')).toBe(true);
    expect(l.esperaMs('a')).toBe(60_000);
    t += 59_999;
    expect(l.livre('a')).toBe(false);
    t += 1;
    expect(l.esperaMs('a')).toBe(0);
    expect(l.tentar('a')).toBe(true);
  });

  it('a recusa não conta (quem insiste não estende a própria espera)', () => {
    let t = 0;
    const l = new LimitadorTaxa({ maximo: 1, janelaMs: 10 }, () => t);
    expect(l.tentar('x')).toBe(true);
    t = 5;
    expect(l.tentar('x')).toBe(false);
    t = 10;
    expect(l.tentar('x')).toBe(true);
  });

  it('memória limitada: passando do teto, as chaves expiradas e depois as mais antigas saem', () => {
    let t = 0;
    const l = new LimitadorTaxa({ maximo: 1, janelaMs: 100 }, () => t, 3);
    for (const k of ['a', 'b', 'c']) l.contar(k);
    t = 200;
    l.contar('d');
    expect(l.tamanho).toBe(1);
    for (const k of ['e', 'f', 'g']) l.contar(k);
    expect(l.tamanho).toBe(3);
    expect(l.livre('d')).toBe(true);
  });

  it('recusa regra sem sentido', () => {
    expect(() => new LimitadorTaxa({ maximo: 0, janelaMs: 1 })).toThrow();
  });
});
