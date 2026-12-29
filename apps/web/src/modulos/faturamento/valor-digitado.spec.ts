import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { previaBaixa } from '../financeiro/regras-baixa.js';
import { centesimosDoTexto, numeroDoTexto } from '../orcamento/api-premissas-cenarios.js';
import { centavosDe, numeroDe } from './componentes/contratualizacao-tela.js';
import { lerValor, textoDoValor } from './valor-digitado.js';

const MODULOS = join(dirname(fileURLToPath(import.meta.url)), '..');

describe('valor digitado em português', () => {
  it.each([
    ['1.234,56', 1234.56],
    ['1.234.567,8', 1234567.8],
    ['1234,56', 1234.56],
    ['R$ 1.234,56', 1234.56],
    ['10.5', 10.5],
    ['1234.56', 1234.56],
    ['1.500', 1500],
    ['0.500', 0.5],
    ['-1.234,56', -1234.56],
    ['', 0],
    [10.5, 10.5],
  ])('%s vale %s', (t, v) => expect(lerValor(t)).toBe(v));
  it('o que não é número não vira zero', () => {
    for (const t of ['abc', '1,2,3', '10,5x']) expect(lerValor(t)).toBeNaN();
  });

  it('o número gravado volta igual do campo que a tela preencheu', () => {
    for (const v of [1.125, 33.125, 1125, 0.5, 10.5, 1234.5678, -2.125, 0])
      expect(lerValor(textoDoValor(v))).toBe(v);
    expect([textoDoValor(33.125), textoDoValor(null)]).toEqual(['33,125', '']);
  });

  it('a baixa do título, a meta contratada e a premissa do orçamento leem igual', () => {
    expect(
      previaBaixa(5000, { valorPago: '1.234,56', desconto: '10.5', juros: '', multa: '', acrescimo: '' })
        .corpo,
    ).toEqual({ valorPago: 1234.56, desconto: 10.5 });
    expect([centavosDe('1.234,56'), centavosDe('10.5'), centavosDe('1.500')]).toEqual([123456, 1050, 150000]);
    expect([numeroDe('1.500'), numeroDe('10.5')]).toEqual([1500, 10.5]);
    expect([centesimosDoTexto('10.5'), centesimosDoTexto('4,50%')]).toEqual([1050, 450]);
    expect([numeroDoTexto('10.5'), numeroDoTexto('1.825,5'), numeroDoTexto('1.825')]).toEqual([
      10.5, 1825.5, 1825,
    ]);
  });

  it('nenhuma tela de dinheiro troca a vírgula por conta própria', () => {
    const fora: string[] = [];
    for (const m of ['faturamento', 'financeiro', 'repasse', 'orcamento', 'contabil'])
      for (const a of readdirSync(join(MODULOS, m), { recursive: true, encoding: 'utf8' })) {
        if (!/\.(vue|ts)$/.test(a) || a.includes('.spec.') || a.endsWith('valor-digitado.ts')) continue;
        if (/replace\(',', '\.'\)/.test(readFileSync(join(MODULOS, m, a), 'utf8'))) fora.push(`${m}/${a}`);
      }
    // O lançamento contábil tem leitor próprio em centavos inteiros, com a mesma regra do ponto.
    expect(fora).toEqual(['contabil/comum-lancamentos.ts']);
  });
});
