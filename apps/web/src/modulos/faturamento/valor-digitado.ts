// O leitor único do valor digitado em português: dinheiro, percentual e quantidade das telas da conta, do financeiro, do
// repasse, do orçamento e da contabilidade.

/**
 * O número digitado, em texto com ponto decimal ("1234.56"), ainda sem conferir se é número. Com vírgula, o ponto é
 * milhar (1.234,56). Sem vírgula, o ponto só é milhar em grupos de três (1.500); senão é o decimal (10.5), para o valor
 * digitado com ponto não virar dez ou cem vezes maior.
 */
export function normalizarValor(t: string | number | null | undefined): string {
  if (typeof t === 'number') return String(t);
  const s = String(t ?? '')
    .replace(/R\$|\s/g, '')
    .trim();
  if (s.includes(',')) return s.replace(/\./g, '').replace(',', '.');
  return /^-?[1-9]\d{0,2}(\.\d{3})+$/.test(s) ? s.replace(/\./g, '') : s;
}

/**
 * O número gravado, no texto do campo que lerValor vai ler de volta: com vírgula. Com ponto, 1.125 (um inteiro e cento e
 * vinte e cinco milésimos) voltaria como mil cento e vinte e cinco.
 */
export const textoDoValor = (v: number | null | undefined): string =>
  v === null || v === undefined ? '' : String(v).replace('.', ',');

/** O número digitado; vazio é 0 e o que não é número é NaN, como em Number(). */
export const lerValor = (t: string | number | null | undefined): number => Number(normalizarValor(t));
