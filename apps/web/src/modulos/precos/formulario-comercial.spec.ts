// Formulários dos cadastros comerciais: o número digitado à brasileira, o que falta e o que vai para a API.
import { describe, expect, it } from 'vitest';
import {
  type CampoComercial,
  doRegistro,
  errosDeDigitacao,
  numeroDigitado,
  paraEnvio,
} from './formulario-comercial.js';

const campos: CampoComercial[] = [
  { campo: 'nome', tipo: 'texto', rotulo: 'Nome', obrigatorio: true },
  { campo: 'valor', tipo: 'decimal', rotulo: 'Valor' },
  { campo: 'dias', tipo: 'inteiro', rotulo: 'Dias', maximo: 31 },
  { campo: 'plano', tipo: 'opcao', numerica: true, rotulo: 'Plano' },
  { campo: 'exige', tipo: 'sim', rotulo: 'Exige' },
];

describe('formulário comercial', () => {
  it.each([
    ['1.234,56', 1234.56],
    ['1234.56', 1234.56],
    ['1.234', 1234],
    ['0.125', 0.125],
    ['12,5', 12.5],
    ['', null],
    ['abc', Number.NaN],
  ])('lê %s', (digitado, valor) => expect(numeroDigitado(digitado)).toEqual(valor));

  it('o registro lido volta igual para a API', () => {
    const r = { nome: 'Sintético', valor: 1234.567, dias: 5, plano: null, exige: true };
    expect(paraEnvio(campos, doRegistro(campos, r))).toEqual(r);
  });

  it('aponta o obrigatório vazio, o que não é número e o que passa do máximo', () => {
    const e = errosDeDigitacao(campos, { nome: ' ', valor: 'x', dias: '32', plano: '', exige: false });
    expect(Object.keys(e)).toEqual(['nome', 'valor', 'dias']);
  });
});
