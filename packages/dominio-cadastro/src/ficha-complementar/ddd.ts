// Telefone brasileiro conferido pela área de DDD do plano de numeração (02-CAD linha 14). A área vem do catálogo
// (area_ddd, carregado do plano nacional); código que o catálogo não tem é conferido pela lista vigente daqui, para o
// telefone não depender de carga. DDD fora do plano, ou inativo no catálogo, é recusado. O número, sem o DDD, tem
// o comprimento do fixo (começa de 2 a 5) ou do móvel (começa por 9) da área.

export interface AreaDdd {
  readonly ativa: boolean;
  readonly digitosFixo: number;
  readonly digitosMovel: number;
}

/** Os 67 códigos de área vigentes do plano nacional de numeração (Anatel), os mesmos do carregador catalogos/ddd. */
export const DDDS_VIGENTES: ReadonlySet<string> = new Set(
  (
    '11 12 13 14 15 16 17 18 19 21 22 24 27 28 31 32 33 34 35 37 38 41 42 43 44 45 46 47 48 49 51 53 54 55 ' +
    '61 62 63 64 65 66 67 68 69 71 73 74 75 77 79 81 82 83 84 85 86 87 88 89 91 92 93 94 95 96 97 98 99'
  ).split(' '),
);

/** A área do telefone: a do catálogo quando ele a tem (inclusive inativa); sem ela, a do plano vigente. */
export function areaDoDdd(ddd: string | null, doCatalogo: AreaDdd | null): AreaDdd | null {
  if (doCatalogo) return doCatalogo;
  return ddd !== null && DDDS_VIGENTES.has(ddd) ? { ativa: true, digitosFixo: 8, digitosMovel: 9 } : null;
}

export type ClasseNumero = 'fixo' | 'movel';

/** Classe do número pela área (fixo ou móvel), ou null quando não cabe em nenhuma. */
export function classeDoNumero(numero: string, area: AreaDdd): ClasseNumero | null {
  if (!/^\d+$/.test(numero)) return null;
  if (numero.length === area.digitosMovel && numero.startsWith('9')) return 'movel';
  if (numero.length === area.digitosFixo && /^[2-5]/.test(numero)) return 'fixo';
  return null;
}

/**
 * Campos recusados de um telefone do Brasil (DDI 55) pela área de DDD: `ddd` quando a área não existe ou está
 * inativa; `numero` quando o número não tem a forma de fixo nem de móvel da área, ou quando o campo exige uma classe
 * (o celular da ficha do paciente exige móvel) e o número é da outra. Fora do Brasil, nada a conferir.
 */
export function errosTelefoneNaArea(
  t: { readonly ddi: string; readonly ddd: string | null; readonly numero: string },
  area: AreaDdd | null,
  classeExigida?: ClasseNumero,
): string[] {
  if (t.ddi !== '55') return [];
  if (!area || !area.ativa) return ['ddd'];
  const classe = classeDoNumero(t.numero, area);
  if (!classe) return ['numero'];
  return classeExigida && classe !== classeExigida ? ['numero'] : [];
}

/** Frase da recusa do telefone da ficha, pelo campo recusado (`ddd` ou `numero`). */
export function mensagemTelefoneRecusado(erro: string, classeExigida?: ClasseNumero): string {
  if (erro === 'ddd') return 'O DDD informado não existe no plano de numeração.';
  return classeExigida === 'movel'
    ? 'O celular precisa de 9 dígitos depois do DDD, começando por 9.'
    : 'O número não tem a forma de telefone fixo (8 dígitos, começando de 2 a 5) nem de celular (9 dígitos, começando por 9).';
}
