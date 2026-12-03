// Leitura das marcas gravadas da conta (F3.7, vocabulário neutro): a marca de uma letra que o banco e a porta de
// memória guardam vira palavra aqui, na leitura, e só a palavra entra nas regras puras de @sgh/contratos. Nenhum estado
// se perde: a marca vazia ou desconhecida vira "erro-de-dado" / "desconhecido", nunca aberta ou fora de pacote por engano.
import type { PacoteConta, PacoteItem, SituacaoConta, TipoConta } from '@sgh/contratos/regras-faturamento';

const marca = (v: string | null | undefined): string => (v ?? '').trim().toUpperCase();

/** Situação de base: N aberta, S fechada, A apresentada; F, vazio e outro são erro de dado (regra 2 do M30). */
export function situacaoDaMarca(v: string | null | undefined): SituacaoConta {
  switch (marca(v)) {
    case 'N':
      return 'aberta';
    case 'S':
      return 'fechada';
    case 'A':
      return 'apresentada';
    default:
      return 'erro-de-dado';
  }
}

/** A marca gravada da situação que o novo grava (só aberta e fechada). */
export const marcaDaSituacao = (s: 'aberta' | 'fechada'): 'N' | 'S' => (s === 'aberta' ? 'N' : 'S');

/** Marca de emissão: T emitida; qualquer outra, não emitida. */
export const emitidaDaMarca = (v: string | null | undefined): boolean => marca(v) === 'T';

/** Tipo da conta: I internação, E externa; outra marca fica nula (não vai em lote nenhum). */
export function tipoContaDaMarca(v: string | null | undefined): TipoConta | null {
  const m = marca(v);
  return m === 'I' ? 'internacao' : m === 'E' ? 'externa' : null;
}

/** Pacote da conta: vazio ou N sem pacote, C por pacote, P/D/F a confirmar (DP-46.5), outra desconhecida. */
export function pacoteContaDaMarca(v: string | null | undefined): PacoteConta {
  const m = marca(v);
  if (m === '' || m === 'N') return 'sem-pacote';
  if (m === 'C') return 'por-pacote';
  if (m === 'P' || m === 'D' || m === 'F') return 'a-confirmar';
  return 'desconhecido';
}

/** Pacote do item: vazio ou N fora, S incluso, X excluído (cobrado à parte), outra a confirmar. */
export function pacoteItemDaMarca(v: string | null | undefined): PacoteItem {
  const m = marca(v);
  if (m === '' || m === 'N') return 'fora';
  if (m === 'S') return 'incluso';
  if (m === 'X') return 'excluido';
  return 'a-confirmar';
}
