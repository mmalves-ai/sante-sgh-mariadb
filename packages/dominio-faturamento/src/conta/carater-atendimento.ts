// Caráter do atendimento informado pelo faturista (decisão 72): só preenche o que a migração deixou vazio (nunca troca
// um caráter já gravado) e só com um código vigente da terminologia TISS. O padrão da fonte pagadora não preenche
// sozinho o migrado: é ação do faturista.

export type ErroInformarCarater = 'carater-ja-informado' | 'carater-invalido';

/** Erros da ação; vazio quando pode gravar. `atual` é o código gravado (null quando a migração o deixou vazio). */
export function errosInformarCarater(
  atual: string | null,
  codigo: string,
  validos: readonly string[],
): ErroInformarCarater[] {
  const erros: ErroInformarCarater[] = [];
  if (atual !== null && atual.trim() !== '') erros.push('carater-ja-informado');
  if (!validos.includes(codigo.trim())) erros.push('carater-invalido');
  return erros;
}
