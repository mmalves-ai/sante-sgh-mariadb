// L'3 (G3, decisões 72 e 80): a conta migrada sem competência ou sem início aparece como não informada e não fecha.
import { describe, expect, it } from 'vitest';
import { dadosNaoInformadosDaConta, recusaContaSemDadoInformado } from '../index.js';

describe("conta migrada sem competência ou início (L'3)", () => {
  it('conta completa não tem falta nem trava', () => {
    const c = { competencia: '2026-10-01', inicioEm: '2026-10-03T08:00:00' };
    expect(dadosNaoInformadosDaConta(c)).toEqual([]);
    expect(recusaContaSemDadoInformado(c)).toBeNull();
  });

  it('sem início (conta externa sem data de baixa): mostra a falta e barra o fechamento', () => {
    const c = { competencia: '2026-10-01', inicioEm: null };
    expect(dadosNaoInformadosDaConta(c)).toEqual(['inicio']);
    expect(recusaContaSemDadoInformado(c)).toMatchObject({ codigo: 'conta-sem-dado-informado' });
  });

  it('sem competência e sem início: as duas faltas na mensagem, nada presumido', () => {
    const r = recusaContaSemDadoInformado({ competencia: null, inicioEm: undefined });
    expect(r?.mensagem).toContain('a competência e o início da conta');
  });
});
