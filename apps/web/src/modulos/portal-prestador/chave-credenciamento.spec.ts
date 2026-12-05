// P10: a chave de idempotência do credenciamento público usa só o gerador criptográfico (randomUUID ou, sem ele,
// getRandomValues em hex de 16 bytes); nunca um gerador previsível.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { aleatorioHex16, chaveParaOsDados, novaChaveCredenciamento } from './chave-credenciamento.js';

afterEach(() => vi.restoreAllMocks());

describe('chave do credenciamento', () => {
  it('aleatorioHex16: 16 bytes do getRandomValues em hex', () => {
    const c = {
      getRandomValues: <T extends ArrayBufferView | null>(a: T): T => {
        (a as unknown as Uint8Array).set(Array.from({ length: 16 }, (_, i) => i * 17));
        return a;
      },
    } as Pick<Crypto, 'getRandomValues'>;
    expect(aleatorioHex16(c)).toBe('00112233445566778899aabbccddeeff');
    expect(aleatorioHex16()).toMatch(/^[0-9a-f]{32}$/);
  });

  it('sem gerador criptográfico: falha em vez de usar um previsível', () => {
    expect(() => aleatorioHex16(null)).toThrow();
    expect(() => aleatorioHex16({} as Pick<Crypto, 'getRandomValues'>)).toThrow();
  });

  it('sem randomUUID: usa getRandomValues e nunca Math.random', () => {
    const aleatorio = vi.spyOn(Math, 'random');
    const original = globalThis.crypto.randomUUID;
    Object.defineProperty(globalThis.crypto, 'randomUUID', { value: undefined, configurable: true });
    try {
      const a = novaChaveCredenciamento();
      const b = novaChaveCredenciamento();
      expect(a).toMatch(/^p10\.cred\.[0-9a-z]+\.[0-9a-z]+\.[0-9a-f]{32}$/);
      expect(a).not.toBe(b);
      expect(aleatorio).not.toHaveBeenCalled();
    } finally {
      Object.defineProperty(globalThis.crypto, 'randomUUID', { value: original, configurable: true });
    }
  });

  it('a mesma chave para os mesmos dados; nova quando mudam', () => {
    const k = chaveParaOsDados(null, 'a', () => 'k1');
    expect(chaveParaOsDados(k, 'a', () => 'k2')).toBe(k);
    expect(chaveParaOsDados(k, 'b', () => 'k2').chave).toBe('k2');
  });
});
