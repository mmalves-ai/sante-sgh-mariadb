// P10-08 (08-SGO L98): os textos da tela do limite de utilização cobrem todo alvo, unidade e ação do domínio e todo
// motivo de consumo não apurado, e não citam o sistema anterior nem nome de tabela.
import {
  ABRANGENCIAS_LIMITE,
  ACOES_EXCEDENTE,
  problemasDoLimite,
  type RegraLimiteUtilizacao,
  UNIDADES_PERIODO_LIMITE,
} from '@sgh/dominio-operadora';
import { describe, expect, it } from 'vitest';
import { ABRANGENCIAS, ACOES, esquemaSaldo, UNIDADES } from './api-limites-utilizacao';
import { mensagensLimitesUtilizacao as m } from './i18n-limites-utilizacao';

describe('textos do limite de utilização', () => {
  it('o vocabulário da tela é o do domínio, e todo valor tem texto', () => {
    expect([...ABRANGENCIAS]).toEqual([...ABRANGENCIAS_LIMITE]);
    expect([...UNIDADES]).toEqual([...UNIDADES_PERIODO_LIMITE]);
    expect([...ACOES]).toEqual([...ACOES_EXCEDENTE]);
    for (const a of ABRANGENCIAS) expect(m.abrangencias[a]).toBeTruthy();
    for (const u of UNIDADES) expect(m.unidades[u]).toBeTruthy();
    for (const a of ACOES) expect(m.acoesExcedente[a]).toBeTruthy();
    for (const k of esquemaSaldo.shape.motivoNaoApurado.unwrap().options)
      expect(m.naoApurado[k]).toBeTruthy();
  });

  it('todo problema do cadastro no domínio tem texto na tela (a tela usa problemasDoLimite)', () => {
    const chave = (c: string) =>
      c.replace(/^limite-/, '').replace(/-(.)/g, (_, l: string) => l.toUpperCase());
    const vazio = {
      abrangencia: null,
      procedimento: null,
      grupo: null,
      especialidade: null,
      grupoCarencia: null,
      tipo: null,
      quantidadeMaxima: null,
      valorMaximo: null,
      periodoQuantidade: Number.NaN,
      periodoUnidade: null,
      acaoExcedente: null,
      inicio: '',
      fim: 'x',
    } as unknown as RegraLimiteUtilizacao;
    const codigos = new Set(problemasDoLimite(vazio));
    for (const abrangencia of ABRANGENCIAS_LIMITE)
      for (const tipo of ['quantidade', 'valor'] as const)
        for (const c of problemasDoLimite({ ...vazio, abrangencia, tipo })) codigos.add(c);
    expect(codigos.size).toBeGreaterThanOrEqual(15);
    for (const c of codigos) expect((m.faltas as Record<string, string>)[chave(c)], c).toBeTruthy();
  });

  it('não cita o sistema anterior nem nome de tabela', () => {
    const tudo = JSON.stringify(m);
    expect(tudo).not.toMatch(/spdata|legado|limite_utilizacao|saldo_utilizacao|consumo_limite/i);
  });
});
