// Formatos comuns das telas do faturamento: o número digitado e o rótulo do código.
import { describe, expect, it } from 'vitest';
import { numero, rotuloCodigo } from './usar-faturamento.js';

describe('formatos do faturamento', () => {
  it.each([
    ['1.234,56', 1234.56],
    ['12,50', 12.5],
    ['12.50', 12.5],
    ['150.00', 150],
    ['1.500', 1500],
    ['1.234.567', 1234567],
    ['0.125', 0.125],
    ['0', 0],
    [' 7 ', 7],
    [12.5, 12.5],
  ])('número digitado %s → %d', (texto, valor) => expect(numero(texto)).toBe(valor));
  it('texto que não é número não vira número', () => {
    expect(numero('1.2.3')).toBeNaN();
    expect(numero('abc')).toBeNaN();
  });
  it('código cru vira rótulo', () => {
    expect(rotuloCodigo('em_analise')).toBe('Em análise');
    expect(rotuloCodigo('paga_parcial')).toBe('Paga parcial');
    expect(rotuloCodigo('em-auditoria')).toBe('Em auditoria');
    expect(rotuloCodigo(null)).toBe('—');
  });
});
