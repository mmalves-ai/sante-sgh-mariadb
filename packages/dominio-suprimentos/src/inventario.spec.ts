// Regra 14 (ficha do M28): contagem cega; divergência acima do limite exige recontagem; ajuste aprovado pelo supervisor.
import { describe, expect, it } from 'vitest';
import {
  ajusteDoInventario,
  avaliarItem,
  conferirAprovacao,
  conferirRecontagem,
  divergenciaPct,
  visaoCega,
} from '@sgh/contratos/regras-suprimentos';

const item = (saldo: number, ...cs: [number, string][]) => ({
  item: 1,
  saldoSistema: saldo,
  contagens: cs.map(([quantidade, contador]) => ({ quantidade, contador })),
});

describe('inventário (regra 14)', () => {
  it('divergência em percentual', () => {
    expect(divergenciaPct(100, 95)).toBe(5);
    expect(divergenciaPct(0, 0)).toBe(0);
    expect(divergenciaPct(0, 3)).toBe(100);
  });
  it('pendente, ok, recontar e confirmado', () => {
    expect(avaliarItem(item(100), 2).situacao).toBe('pendente');
    expect(avaliarItem(item(100, [99, 'A']), 2).situacao).toBe('ok');
    expect(avaliarItem(item(100, [90, 'A']), 2).situacao).toBe('recontar');
    expect(avaliarItem(item(100, [90, 'A'], [90, 'B']), 2).situacao).toBe('divergente-confirmado');
    expect(avaliarItem(item(100, [90, 'A'], [91, 'B']), 2).situacao).toBe('recontar');
  });
  it('troca entre lotes: o total confere, mas a divergência é a do lote; a recontagem confirma lote a lote', () => {
    const de = (...c: [number, string, number, number][]) => ({
      item: 1,
      saldoSistema: 13,
      contagens: c.map(([quantidade, contador, a, b]) => ({
        quantidade,
        contador,
        lotes: [
          { chave: 'A', diferenca: a },
          { chave: 'B', diferenca: b },
        ],
      })),
    });
    expect(avaliarItem(de([13, 'A', 3, -3]), 5)).toMatchObject({
      situacao: 'recontar',
      diferenca: 0,
      divergenciaPct: 23.08,
    });
    expect(avaliarItem(de([13, 'A', 3, -3], [13, 'B', 3, -3]), 5).situacao).toBe('divergente-confirmado');
    expect(avaliarItem(de([13, 'A', 3, -3], [13, 'B', 2, -2]), 5).situacao).toBe('recontar');
    expect(avaliarItem(de([13, 'A', 3, -3], [13, 'B', 0, 0]), 5).situacao).toBe('ok');
    // Parte do saldo sem lote: os lotes não explicam a diferença, vale a do item.
    expect(avaliarItem(de([13, 'A', 9, 0]), 5).situacao).toBe('ok');
  });
  it('recontagem por outra pessoa; o contador não vê o saldo', () => {
    expect(conferirRecontagem(item(100, [90, 'A']), 'A')?.codigo).toBe('mesmo-contador');
    expect(conferirRecontagem(item(100, [90, 'A']), 'B')).toBeNull();
    expect(visaoCega(item(100, [90, 'A']))).toEqual({ item: 1, contagens: 1 });
  });
  it('o ajuste só com tudo resolvido, com as diferenças', () => {
    expect(ajusteDoInventario([item(100, [90, 'A'])], 2).recusa?.codigo).toBe('inventario-incompleto');
    expect(
      ajusteDoInventario([item(100, [90, 'A'], [90, 'B']), { ...item(5, [5, 'A']), item: 2 }], 2),
    ).toEqual({
      linhas: [{ item: 1, quantidade: 90, diferenca: -10 }],
      recusa: null,
    });
  });
  it('aprovação: supervisor e não quem contou', () => {
    const its = [item(100, [90, 'A'])];
    expect(conferirAprovacao(its, 'S', false)?.codigo).toBe('sem-permissao-aprovar');
    expect(conferirAprovacao(its, 'A', true)?.codigo).toBe('aprovador-contou');
    expect(conferirAprovacao(its, 'S', true)).toBeNull();
  });
});
