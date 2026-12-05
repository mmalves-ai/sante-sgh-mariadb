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

  it('memória limitada: no teto, as expiradas saem e a chave nova é recusada (nunca despeja chave viva)', () => {
    let t = 0;
    const l = new LimitadorTaxa({ maximo: 1, janelaMs: 100 }, () => t, 3);
    for (const k of ['a', 'b', 'c']) l.contar(k);
    t = 200;
    l.contar('d');
    expect(l.tamanho).toBe(1);
    for (const k of ['e', 'f']) l.contar(k);
    expect(l.tamanho).toBe(3);
    // Teto cheio de chaves vivas: a nova é recusada (falha fechada) e não é guardada.
    expect(l.livre('g')).toBe(false);
    expect(l.tentar('g')).toBe(false);
    l.contar('g');
    expect(l.tamanho).toBe(3);
    expect(l.esperaMs('g')).toBe(100);
    // A chave viva que está no limite continua barrada (inundar com chaves novas não a libera).
    expect(l.livre('d')).toBe(false);
    // Quando uma expira, a nova cabe.
    t = 300;
    expect(l.tentar('g')).toBe(true);
    expect(l.livre('d')).toBe(true);
  });

  it('recusa regra sem sentido', () => {
    expect(() => new LimitadorTaxa({ maximo: 0, janelaMs: 1 })).toThrow();
  });
});
