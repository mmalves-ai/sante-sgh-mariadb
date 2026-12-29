// O número digitado no estoque: milhar com e sem vírgula, e a ida e volta do número posto no campo para alterar.
import { describe, expect, it } from 'vitest';
import { lerDinheiro } from './componentes/contrato-tela.js';
import { lerNumero } from './componentes/licitacao-tela.js';
import { numero, paraCampo } from './numero-digitado.js';

const CASOS: [string, number][] = [
  ['1.500', 1500],
  ['12.345.678', 12_345_678],
  ['1.234,56', 1234.56],
  ['1.500,5', 1500.5],
  ['1500', 1500],
  ['1,5', 1.5],
  ['1.5', 1.5],
  ['12.50', 12.5],
  ['0.125', 0.125],
  ['1,125', 1.125],
];

describe('número digitado nas telas do estoque', () => {
  it.each(CASOS)('%s vale %d nas três leituras do módulo', (texto, valor) => {
    expect(numero(texto)).toBe(valor);
    expect(lerDinheiro(texto)).toBe(valor);
    expect(lerNumero(texto)).toBe(valor);
  });

  it('texto que não é número continua inválido e o já numérico volta igual', () => {
    expect(numero('1.50.0')).toBeNaN();
    expect(numero('abc')).toBeNaN();
    expect(numero(1.125)).toBe(1.125);
  });

  it('o número posto no campo volta igual na leitura', () => {
    for (const v of [1.125, 1500, 0.001, 12.5, 1234.567, 0]) expect(numero(paraCampo(v))).toBe(v);
    expect(paraCampo(1.125)).toBe('1,125');
    expect(paraCampo(null)).toBe('');
  });
});
