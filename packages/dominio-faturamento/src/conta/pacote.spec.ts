// Regra 10 (ficha do M30): conta por pacote; item incluso ou excluído; marcas em aberto "a confirmar" (DP-46.5).
// As legendas recebem só a palavra (a leitura da marca gravada é da porta).
import { describe, expect, it } from 'vitest';
import {
  PACOTES_CONTA,
  PACOTES_ITEM,
  conferirContaPacote,
  ehContaPacote,
  legendaPacoteConta,
  legendaPacoteItem,
} from '../index.js';

describe('pacote (regra 10)', () => {
  it('legenda da conta', () => {
    expect(legendaPacoteConta('por-pacote')).toEqual({ rotulo: 'Conta por pacote', aConfirmar: false });
    expect(legendaPacoteConta('sem-pacote')).toEqual({ rotulo: 'Sem pacote', aConfirmar: false });
    expect(legendaPacoteConta('a-confirmar').aConfirmar).toBe(true);
    expect(legendaPacoteConta('desconhecido').rotulo).toContain('a confirmar');
    for (const x of PACOTES_CONTA) expect(legendaPacoteConta(x).rotulo).not.toMatch(/\b[A-Z]\b/);
    expect(ehContaPacote('por-pacote')).toBe(true);
    for (const x of ['sem-pacote', 'a-confirmar', 'desconhecido'] as const)
      expect(ehContaPacote(x)).toBe(false);
  });
  it('legenda do item', () => {
    expect(legendaPacoteItem('incluso').rotulo).toBe('Incluso no pacote');
    expect(legendaPacoteItem('excluido').rotulo).toContain('Excluído');
    expect(legendaPacoteItem('fora').rotulo).toBe('Fora de pacote');
    expect(legendaPacoteItem('a-confirmar').aConfirmar).toBe(true);
    for (const x of PACOTES_ITEM) expect(legendaPacoteItem(x).rotulo).not.toMatch(/\b[A-Z]\b/);
  });
  it('confere a conta pacote contra o pacote vigente (sem mudar o cálculo)', () => {
    const itens = [
      { codigo: 1, pacote: 'incluso' as const },
      { codigo: 2, pacote: 'excluido' as const },
    ];
    expect(conferirContaPacote({ totalConta: 500 }, itens, { valor: 500, inclusos: [1] })).toEqual({
      confere: true,
      avisos: [],
    });
    const r = conferirContaPacote(
      { totalConta: 450 },
      [...itens, { codigo: 3, pacote: 'incluso' as const }, { codigo: 4, pacote: 'fora' as const }],
      {
        valor: 500,
        inclusos: [1, 4],
      },
    );
    expect(r.confere).toBe(false);
    expect(r.avisos).toHaveLength(3);
    expect(conferirContaPacote({ totalConta: 1 }, itens, null).avisos[0]).toContain('Nenhum pacote');
  });
});
