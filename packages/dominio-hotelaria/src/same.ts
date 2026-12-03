// SAME e arquivo (M21): a localização é o destino do último movimento não excluído, o movimento não se apaga (exclusão
// lógica, só o último), a cobrança da devolução pelo prazo e a leitura do código de barras da etiqueta. As regras do
// movimento (tipo, sentido, setor, recebimento, descarte com a comissão) são as da guarda, em same-guarda.ts.
export interface MovimentoArquivo {
  readonly id: number;
  /** 1 Registro, 2 Saída, 3 Devolução, 4 Descarte, 5 Transferência, 6 Recebimento. */
  readonly operacao: number;
  readonly origem: number;
  readonly destino: number;
  /** Instante (ms). */
  readonly em: number;
  readonly excluido: boolean;
}

/** O último movimento válido (não excluído) da conta: a localização atual. */
export function localizacaoAtual(movs: readonly MovimentoArquivo[]): MovimentoArquivo | null {
  const validos = movs.filter((m) => !m.excluido).sort((a, b) => a.em - b.em || a.id - b.id);
  return validos.at(-1) ?? null;
}

/** Só o último movimento válido se desfaz (exclusão lógica). */
export function podeExcluir(movs: readonly MovimentoArquivo[], id: number): boolean {
  return localizacaoAtual(movs)?.id === id;
}

/** O volume está fora do SAME além do prazo de devolução (dias desde a saída)? */
export function devolucaoAtrasada(
  atual: Pick<MovimentoArquivo, 'operacao' | 'destino' | 'em'> | null,
  setorSame: number,
  prazoDias: number,
  agora: number,
): boolean {
  if (!atual || atual.operacao === 4 || atual.destino === setorSame) return false;
  return agora - atual.em > prazoDias * 86_400_000;
}

/** A leitura do código de barras da etiqueta: o número da conta (só dígitos, até 12). */
export function contaDoCodigoDeBarras(lido: string): number | null {
  const d = lido.replace(/\D/g, '');
  if (d.length < 1 || d.length > 12) return null;
  const n = Number(d);
  return Number.isSafeInteger(n) && n > 0 ? n : null;
}
