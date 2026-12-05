// P10 P02 (F3.7, 06-FAT linha 45): a situação do RPA emitido ao longo da vida. O RPA nasce `emitido`; a geração dos
// eventos do autônomo no eSocial (S-1200) o marca `enviado_esocial` com o instante; a baixa que quita o título a pagar
// do RPA o marca `pago` com a data do pagamento (o S-1210 sai com ela). O pago não volta a `enviado_esocial` (o
// instante do envio é gravado à parte). O cancelado não muda e recusa o envio ao eSocial. Regras puras.
import type { Leitura } from './rpa.js';

export const SITUACOES_RPA = ['emitido', 'enviado_esocial', 'pago', 'cancelado'] as const;
export type SituacaoRpa = (typeof SITUACOES_RPA)[number];

export const ehSituacaoRpa = (v: unknown): v is SituacaoRpa =>
  typeof v === 'string' && (SITUACOES_RPA as readonly string[]).includes(v);

/** A situação do RPA depois de gerar os eventos do eSocial; o cancelado recusa. */
export function situacaoAoInformarEsocial(atual: SituacaoRpa): Leitura<SituacaoRpa> {
  if (atual === 'cancelado') return { ok: false, motivo: 'O RPA está cancelado: não se informa ao eSocial.' };
  return { ok: true, valor: atual === 'pago' ? 'pago' : 'enviado_esocial' };
}

/**
 * A mudança do RPA na baixa do título a pagar dele: só a baixa que quita o título (todas as parcelas pagas) o marca
 * `pago` com a data do pagamento (AAAA-MM-DD). Nada muda no pago parcial, no já pago nem no cancelado (nulo).
 */
export function rpaAposBaixaDoTitulo(
  atual: SituacaoRpa,
  tituloQuitado: boolean,
  dataPagamento: string,
): { readonly situacao: 'pago'; readonly pagoEm: string } | null {
  if (!tituloQuitado || atual === 'pago' || atual === 'cancelado') return null;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dataPagamento)) return null;
  return { situacao: 'pago', pagoEm: dataPagamento };
}

/**
 * P10-corr (encontro de contas e estorno da baixa): a pendência do RPA no eSocial quando o pagamento dele é desfeito
 * depois de o S-1210 existir. `descartar_s1210`: o S-1210 foi gerado e ainda não saiu (descarte-o antes de
 * transmitir); `retificar_s1210`: o S-1210 já foi transmitido ou aceito (retifique com a nova data, ou exclua se o RPA
 * não for mais pago); `aguardando_exclusao`: o S-3000 que exclui o S-1210 foi gerado e a pendência espera o aceite
 * dele no eSocial (rejeitado ou descartado, volta a `retificar_s1210`); `enviar_s1210`: o S-1210 foi excluído no eSocial
 * (S-3000 aceito) e o RPA foi pago de novo: o pagamento novo é informado por um S-1210 NOVO (o excluído não se retifica).
 */
export const PENDENCIAS_ESOCIAL_RPA = [
  'descartar_s1210',
  'retificar_s1210',
  'aguardando_exclusao',
  'enviar_s1210',
] as const;
export type PendenciaEsocialRpa = (typeof PENDENCIAS_ESOCIAL_RPA)[number];

/** O S-1210 deste RPA no eSocial: nenhum (ou descartado/rejeitado), gerado sem sair, ou transmitido/aceito. */
export type S1210DoRpa = 'nenhum' | 'gerado' | 'transmitido';

/**
 * A mudança do RPA quando o título a pagar dele é reaberto (estorno da baixa ou do encontro de contas): o pago volta
 * a `enviado_esocial` se o S-1200 já foi informado (enviado_esocial_em), senão a `emitido`, sem a data do pagamento.
 * Com o S-1210 já existente, a volta nunca é silenciosa: leva a pendência (descartar ou retificar). Nada muda se o
 * título continua quitado ou se o RPA não está pago (nulo).
 */
export function rpaAoReabrirTitulo(
  atual: SituacaoRpa,
  tituloQuitado: boolean,
  informadoEsocial: boolean,
  s1210: S1210DoRpa,
): {
  readonly situacao: 'emitido' | 'enviado_esocial';
  readonly pagoEm: null;
  readonly pendenciaEsocial: PendenciaEsocialRpa | null;
} | null {
  if (tituloQuitado || atual !== 'pago') return null;
  return {
    situacao: informadoEsocial ? 'enviado_esocial' : 'emitido',
    pagoEm: null,
    pendenciaEsocial:
      s1210 === 'transmitido' ? 'retificar_s1210' : s1210 === 'gerado' ? 'descartar_s1210' : null,
  };
}

/**
 * P10-resto P02: a pendência do RPA no eSocial quando o S-1210 dele é desfeito sem um novo pagamento. O descarte do
 * S-1210 gerado e não enviado resolve `descartar_s1210` (nada saiu ao eSocial). A exclusão gerada (S-3000 do S-1210
 * aceito) NÃO resolve `retificar_s1210`: a pendência passa a `aguardando_exclusao` e só se resolve no aceite do S-3000
 * (pendenciaRpaAoConcluirS3000). Só muda com o RPA fora de `pago`: pago de novo, o pagamento ainda precisa do S-1210
 * novo, e a pendência fica até ele. O S-1200 não muda nada (a pendência é do evento do pagamento). Nulo: nada muda.
 */
export function pendenciaRpaAoDesfazerS1210(
  atual: SituacaoRpa,
  pendencia: string | null,
  evento: string,
  como: 'exclusao' | 'descarte',
): { readonly pendenciaEsocial: PendenciaEsocialRpa | null } | null {
  if (evento !== 'S-1210' || atual === 'pago') return null;
  if (como === 'descarte') return pendencia === 'descartar_s1210' ? { pendenciaEsocial: null } : null;
  return pendencia === 'retificar_s1210' ? { pendenciaEsocial: 'aguardando_exclusao' } : null;
}

/**
 * P10-resto-corr: o desfecho do S-3000 que exclui o S-1210 do RPA com a pendência `aguardando_exclusao`. Aceito: a
 * exclusão valeu e a pendência se resolve; com o RPA pago de novo nesse meio tempo, o pagamento novo ainda precisa do
 * S-1210, e como o anterior foi excluído no eSocial (não se retifica evento excluído), a pendência passa a
 * `enviar_s1210` (um S-1210 novo, sem recibo anterior; a geração dele a resolve). Rejeitado ou descartado: o S-1210 continua valendo no eSocial, e a
 * pendência volta a `retificar_s1210`. Outro evento excluído, ou outra pendência: nada muda (nulo).
 */
export function pendenciaRpaAoConcluirS3000(
  atual: SituacaoRpa,
  pendencia: string | null,
  eventoExcluido: string,
  desfecho: 'aceito' | 'rejeitado' | 'descartado',
): { readonly pendenciaEsocial: PendenciaEsocialRpa | null } | null {
  if (eventoExcluido !== 'S-1210' || pendencia !== 'aguardando_exclusao') return null;
  if (desfecho === 'aceito') return { pendenciaEsocial: atual === 'pago' ? 'enviar_s1210' : null };
  return { pendenciaEsocial: 'retificar_s1210' };
}
