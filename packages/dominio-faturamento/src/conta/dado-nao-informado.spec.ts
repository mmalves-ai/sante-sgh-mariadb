// L'3 (G3, decisões 72 e 80): a conta migrada sem competência ou sem início aparece como não informada e não fecha.
import { describe, expect, it } from 'vitest';
import {
  dadosNaoInformadosDaConta,
  recusaContaSemDadoInformado,
  validarDadoInformadoConta,
} from '../index.js';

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

describe('informar o dado que a conta migrada não tem (R1-3)', () => {
  const semNada = { competencia: null, inicioEm: null, fimEm: '2026-03-10T12:00:00.000' };
  it('grava só o que falta, no formato do banco', () => {
    expect(
      validarDadoInformadoConta(semNada, { competencia: '2026-03', inicio: '2026-03-01T08:30' }),
    ).toEqual({
      recusa: null,
      valores: { competencia: '2026-03-01', inicio_em: '2026-03-01 08:30:00' },
    });
  });
  it('nunca sobrescreve o dado que a conta já tem', () => {
    const r = validarDadoInformadoConta(
      { ...semNada, competencia: '2026-03-01' },
      { competencia: '2026-04' },
    );
    expect(r.recusa).toMatchObject({ codigo: 'dado-ja-informado' });
    expect(r.valores).toEqual({});
  });
  it('recusa competência inválida, início depois do fim e entrada vazia', () => {
    expect(validarDadoInformadoConta(semNada, { competencia: '2026-13' }).recusa?.codigo).toBe(
      'entrada-invalida',
    );
    expect(validarDadoInformadoConta(semNada, { inicio: '2026-03-11T00:00' }).recusa?.codigo).toBe(
      'entrada-invalida',
    );
    expect(validarDadoInformadoConta(semNada, {}).recusa?.codigo).toBe('entrada-invalida');
  });
  it('depois de informado, a trava do fechamento sai', () => {
    const { valores } = validarDadoInformadoConta(semNada, {
      competencia: '2026-03',
      inicio: '2026-03-01T08:30',
    });
    expect(
      recusaContaSemDadoInformado({ competencia: valores.competencia, inicioEm: valores.inicio_em }),
    ).toBeNull();
  });
});
