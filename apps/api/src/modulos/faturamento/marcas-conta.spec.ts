import { describe, expect, it } from 'vitest';
import {
  emitidaDaMarca,
  marcaDaSituacao,
  pacoteContaDaMarca,
  pacoteItemDaMarca,
  situacaoDaMarca,
  tipoContaDaMarca,
} from './marcas-conta.js';

describe('leitura das marcas da conta (F3.7, vocabulário neutro)', () => {
  it('situação: N aberta, S fechada, A apresentada; F, vazio e outro são erro de dado', () => {
    expect(situacaoDaMarca('N')).toBe('aberta');
    expect(situacaoDaMarca(' s ')).toBe('fechada');
    expect(situacaoDaMarca('A')).toBe('apresentada');
    for (const v of ['F', '', null, undefined, 'Z']) expect(situacaoDaMarca(v)).toBe('erro-de-dado');
    expect([marcaDaSituacao('aberta'), marcaDaSituacao('fechada')]).toEqual(['N', 'S']);
  });
  it('emissão, tipo da conta e pacotes, sem perder estado', () => {
    expect([emitidaDaMarca('T'), emitidaDaMarca('F'), emitidaDaMarca(null)]).toEqual([true, false, false]);
    expect([tipoContaDaMarca('I'), tipoContaDaMarca('e'), tipoContaDaMarca('X')]).toEqual([
      'internacao',
      'externa',
      null,
    ]);
    expect(['', 'N', 'C', 'P', 'D', 'F', 'Z'].map(pacoteContaDaMarca)).toEqual([
      'sem-pacote',
      'sem-pacote',
      'por-pacote',
      'a-confirmar',
      'a-confirmar',
      'a-confirmar',
      'desconhecido',
    ]);
    expect(['', 'N', 'S', 'X', 'P'].map(pacoteItemDaMarca)).toEqual([
      'fora',
      'fora',
      'incluso',
      'excluido',
      'a-confirmar',
    ]);
  });
});
