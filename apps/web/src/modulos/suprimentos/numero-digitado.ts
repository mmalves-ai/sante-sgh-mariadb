// O número que a pessoa digita nas telas do estoque e das compras, e o número do sistema posto no campo para alterar.

/** "1.500" ou "1.234.567": sem vírgula, os grupos de três algarismos são milhar (como em custos). */
const SO_MILHAR = /^[1-9]\d{0,2}(\.\d{3})+$/;

/** O texto digitado com o ponto como decimal: "1.234,56" → "1234.56"; "1.500" → "1500"; "1.5" fica "1.5". */
export const normalizarNumero = (texto: string): string => {
  const b = texto.trim();
  return b.includes(',') || SO_MILHAR.test(b) ? b.replace(/\./g, '').replace(',', '.') : b;
};

/** Número digitado com vírgula decimal ("1,5"), ponto ("1.5") ou milhar ("1.500", "1.234,56"). Já numérico, volta igual. */
export const numero = (t: string | number): number =>
  typeof t === 'number' ? t : Number(normalizarNumero(t));

/** O número do sistema no campo de digitação, com vírgula decimal: 1.125 → "1,125" (com ponto, seria lido como milhar). */
export const paraCampo = (v: number | null | undefined): string =>
  v === null || v === undefined ? '' : String(v).replace('.', ',');
