// SAME (M21): a localização pelo último movimento, só o último se desfaz, a cobrança da devolução e o código de barras.
import { describe, expect, it } from 'vitest';
import { contaDoCodigoDeBarras, devolucaoAtrasada, localizacaoAtual, podeExcluir } from './same.js';

const dia = 86_400_000;
const movs = [
  { id: 1, operacao: 1, origem: 1, destino: 1, em: 0, excluido: false },
  { id: 2, operacao: 2, origem: 1, destino: 5, em: dia, excluido: false },
  { id: 3, operacao: 5, origem: 5, destino: 9, em: 2 * dia, excluido: true },
];

describe('SAME', () => {
  it('a localização é o destino do último movimento não excluído', () => {
    expect(localizacaoAtual(movs)?.id).toBe(2);
    expect(localizacaoAtual([])).toBeNull();
    expect(podeExcluir(movs, 2)).toBe(true);
    expect(podeExcluir(movs, 1)).toBe(false);
  });

  it('a devolução cobrada pelo prazo e o código de barras', () => {
    expect(devolucaoAtrasada({ operacao: 2, destino: 5, em: 0 }, 8, 7, 8 * dia)).toBe(true);
    expect(devolucaoAtrasada({ operacao: 2, destino: 5, em: 0 }, 8, 7, 6 * dia)).toBe(false);
    expect(devolucaoAtrasada({ operacao: 6, destino: 8, em: 0 }, 8, 7, 30 * dia)).toBe(false);
    expect(devolucaoAtrasada({ operacao: 4, destino: 5, em: 0 }, 8, 7, 30 * dia)).toBe(false);
    expect(devolucaoAtrasada(null, 8, 7, 30 * dia)).toBe(false);
    expect(contaDoCodigoDeBarras(' 7131-50 ')).toBe(713150);
    expect(contaDoCodigoDeBarras('abc')).toBeNull();
    expect(contaDoCodigoDeBarras('1234567890123')).toBeNull();
  });
});
