// Regra 2 (ficha do M30): a situação de base em palavras; o novo grava só aberta e fechada. A leitura da marca
// gravada (N, S, A) fica na porta: apps/api/src/modulos/faturamento/marcas-conta.spec.ts.
import { describe, expect, it } from 'vitest';
import { aceitaLancamento, SITUACAO_GRAVAVEL, SITUACOES_CONTA } from '../index.js';

describe('situação da conta (regra 2)', () => {
  it('quatro situações de base, nenhuma perdida', () => {
    expect([...SITUACOES_CONTA]).toEqual(['aberta', 'fechada', 'apresentada', 'erro-de-dado']);
  });
  it('o novo só grava aberta e fechada', () => {
    expect([...SITUACAO_GRAVAVEL]).toEqual(['aberta', 'fechada']);
  });
  it('regra 5: só a conta aberta e não emitida aceita lançamento', () => {
    expect(aceitaLancamento('aberta', false)).toBe(true);
    expect(aceitaLancamento('aberta', true)).toBe(false);
    expect(aceitaLancamento('fechada', false)).toBe(false);
    expect(aceitaLancamento('apresentada', true)).toBe(false);
    expect(aceitaLancamento('erro-de-dado', false)).toBe(false);
  });
});
