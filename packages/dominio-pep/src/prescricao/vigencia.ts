// Vigência da prescrição (regra 1 da ficha do M24; cap-05b §5.7; ref 04 §6.1): 24 horas pela regra do horário de
// medicação da unidade, que vale para os dois sistemas. Medido na cópia (2025-10 a 2026-07): internados nos blocos da
// regra 4 ("1601") começam às 16:01 e terminam às 16:00 do dia seguinte (1.439 minutos; 1.898 de 1.897 recentes);
// atendimento externo (regra "considerar a partir da prescrição", 3) começa no minuto da prescrição. Antes da virada,
// o médico prescreve o período atual (o que já começou ontem) ou o seguinte (o que começa hoje): 411 e 1.195 casos.
// Uma prescrição ativa por atendimento e período; vencida não gera horários novos.
import { DIA, inicioDoDia, localDe, minutoDoDia, minLocal } from './tempo.js';

export interface RegraVigencia {
  /** Horário inicial do período (HH:MM do cadastro). */
  readonly horarioInicial: string;
  /** 0: virada diária no horário inicial; 3: o período começa no minuto da prescrição (externo). */
  readonly considerar: number;
}

export interface Periodo {
  readonly inicio: string;
  readonly fim: string;
}

/** Duração do período: 24 horas menos 1 minuto (16:01 às 16:00). */
export const DURACAO_MINUTOS = DIA - 1;

export function periodoDe(inicioMin: number): Periodo {
  return { inicio: localDe(inicioMin), fim: localDe(inicioMin + DURACAO_MINUTOS) };
}

/**
 * O período vigente agora e o seguinte. Na regra que começa no minuto da prescrição, o seguinte começa no fim da
 * prescrição ativa de agora (`ativas`): renovar antes de vencer não deixa o paciente sem prescrição.
 */
export function periodos(
  regra: RegraVigencia,
  agora: string,
  ativas: readonly Periodo[] = [],
): { atual: Periodo; seguinte: Periodo } {
  const a = minLocal(agora);
  if (regra.considerar === 3) {
    const fins = ativas.filter((p) => situacaoVigencia(p, agora) === 'vigente').map((p) => minLocal(p.fim));
    return {
      atual: periodoDe(a),
      seguinte: periodoDe(fins.length > 0 ? Math.max(...fins) + 1 : a + DIA),
    };
  }
  const virada = minutoDoDia(regra.horarioInicial);
  const hoje = inicioDoDia(a) + virada;
  const inicio = a >= hoje ? hoje : hoje - DIA;
  return { atual: periodoDe(inicio), seguinte: periodoDe(inicio + DIA) };
}

export type SituacaoVigencia = 'futura' | 'vigente' | 'vencida';

export function situacaoVigencia(p: Periodo, agora: string): SituacaoVigencia {
  const a = minLocal(agora);
  if (a < minLocal(p.inicio)) return 'futura';
  if (a > minLocal(p.fim)) return 'vencida';
  return 'vigente';
}

export const sobrepoe = (x: Periodo, y: Periodo): boolean =>
  minLocal(x.inicio) <= minLocal(y.fim) && minLocal(y.inicio) <= minLocal(x.fim);

/**
 * Período sugerido: o atual quando não há prescrição ativa nele; senão o seguinte. Recusa (null) quando os dois
 * já têm prescrição ativa (uma por atendimento e período).
 */
export function periodoSugerido(
  regra: RegraVigencia,
  agora: string,
  ativas: readonly Periodo[],
): { periodo: 'atual' | 'seguinte'; vigencia: Periodo } | null {
  const { atual, seguinte } = periodos(regra, agora);
  if (!ativas.some((p) => sobrepoe(p, atual))) return { periodo: 'atual', vigencia: atual };
  if (regra.considerar !== 3 && !ativas.some((p) => sobrepoe(p, seguinte)))
    return { periodo: 'seguinte', vigencia: seguinte };
  return null;
}

/** O período pedido está livre (nenhuma prescrição ativa do atendimento se sobrepõe)? */
export function periodoLivre(vigencia: Periodo, ativas: readonly Periodo[]): boolean {
  return !ativas.some((p) => sobrepoe(p, vigencia));
}

/** Sem nenhuma regra de horário cadastrada no hospital, a prescrição vale 24 horas a partir do minuto em que é feita. */
export const REGRA_SEM_CADASTRO = { id: 0, horarioInicial: '0000', considerar: 3 } as const;

/**
 * Regra do atendimento, sempre do mesmo tipo de atendimento: a da própria unidade (`daUnidade`); senão a do bloco do
 * leito; senão a marcada como padrão (a de menor código). A unidade e o bloco podem ter uma regra para cada tipo: as
 * listas vêm na ordem de preferência.
 */
export function regraDaUnidade(
  regras: readonly {
    readonly id: number;
    readonly tipoAtendimento: string;
    readonly horarioInicial: string | null;
    readonly considerar: number | null;
    readonly padrao: boolean;
  }[],
  porBloco: ReadonlyMap<string, readonly number[]>,
  bloco: string | null,
  tipoAtendimento: string,
  daUnidade: readonly number[] = [],
): (RegraVigencia & { readonly id: number }) | null {
  const doTipo = regras.filter((x) => x.tipoAtendimento === tipoAtendimento);
  const doBloco = (bloco && porBloco.get(bloco.trim())) || [];
  const r =
    [...daUnidade, ...doBloco].map((id) => doTipo.find((x) => x.id === id)).find((x) => x !== undefined) ??
    doTipo.filter((x) => x.padrao).sort((x, y) => x.id - y.id)[0];
  if (!r) return null;
  return { id: r.id, horarioInicial: r.horarioInicial ?? '0000', considerar: r.considerar ?? 0 };
}
