// A hora do hospital: a trilha é gravada em UTC; na tela e no arquivo da auditoria, a data e a hora são as do fuso do
// cadastro do estabelecimento (estabelecimento.fuso_horario).
import { FUSO_PADRAO } from '@sgh/contratos';

export { FUSO_PADRAO };

const DIA_MS = 86_400_000;
const instanteDe = (v: unknown): Date => (v instanceof Date ? v : v ? new Date(String(v)) : new Date(0));

/** O instante do banco (UTC) na hora do hospital, "AAAA-MM-DDTHH:MM:SS". */
export const naHoraDoHospital = (v: unknown, fuso: string): string =>
  new Intl.DateTimeFormat('sv-SE', { timeZone: fuso, dateStyle: 'short', timeStyle: 'medium' })
    .format(instanteDe(v))
    .replace(' ', 'T');

/** O instante (UTC) de uma data e hora do hospital ("AAAA-MM-DDTHH:MM:SS"). */
function instanteDaHoraLocal(dataHora: string, fuso: string): Date {
  const alvo = Date.parse(`${dataHora}Z`);
  let t = alvo;
  // Duas voltas: a segunda acerta o dia em que o fuso muda.
  for (let i = 0; i < 2; i++) t += alvo - Date.parse(`${naHoraDoHospital(new Date(t), fuso)}Z`);
  return new Date(t);
}

/** O começo do dia do hospital, no instante (UTC) que o banco guarda. */
export const comecoDoDia = (dia: string, fuso: string): Date =>
  instanteDaHoraLocal(`${dia.slice(0, 10)}T00:00:00`, fuso);

/** O dia seguinte ("AAAA-MM-DD"): o limite, fora do período, de um "até" inclusivo. */
export const diaSeguinte = (dia: string): string =>
  new Date(Date.parse(`${dia.slice(0, 10)}T00:00:00Z`) + DIA_MS).toISOString().slice(0, 10);

/** Quantos minutos o fuso do hospital está à frente de UTC no instante (São Paulo: -180). */
export const deslocamentoMinutos = (d: Date, fuso: string): number =>
  Math.round((Date.parse(`${naHoraDoHospital(d, fuso)}Z`) - d.getTime()) / 60_000);

/** A data e hora do hospital com o fuso escrito (RFC 3339); a que já traz o fuso volta igual. */
export function comFusoEscrito(dataHora: string, fuso: string): string {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/.test(dataHora)) return dataHora;
  const m = deslocamentoMinutos(instanteDaHoraLocal(dataHora, fuso), fuso);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${dataHora}${m < 0 ? '-' : '+'}${p(Math.floor(Math.abs(m) / 60))}:${p(Math.abs(m) % 60)}`;
}

/**
 * O primeiro e o último dia da cadeia de hash (dias de UTC, os do relógio do banco) que cobrem os dias `inicio` a `fim`
 * do hospital. Em São Paulo, o evento das 21h em diante está na cadeia do dia seguinte.
 */
export function diasUtcDoPeriodo(inicio: string, fim: string, fuso: string): { inicio: string; fim: string } {
  return {
    inicio: comecoDoDia(inicio, fuso).toISOString().slice(0, 10),
    fim: new Date(comecoDoDia(diaSeguinte(fim), fuso).getTime() - 1).toISOString().slice(0, 10),
  };
}
