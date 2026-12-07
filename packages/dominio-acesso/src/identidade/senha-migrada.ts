// Senha migrada (dono, 07/12/2026): o usuário migrado entra com a senha que usava no sistema de origem e escolhe uma
// nova na entrada. Regras puras:
//   - A origem guardava o SHA-1 (40 hex) da senha com um sal de texto. A carga NUNCA guarda esse SHA-1 solto: guarda
//     o argon2id do hex MINÚSCULO do SHA-1 (o "embrulho", ALGORITMO_SENHA_MIGRADA), com o sal da origem à parte.
//   - No login, a senha digitada vira o hex do SHA-1 por uma fórmula da origem e esse hex é conferido contra o embrulho
//     pelo mesmo conferirSenha do argon2id. Devolve só o NOME da fórmula que casou (nunca valor).
//   - A fórmula exata da origem não estava confirmada na carga; as candidatas abaixo cobrem as combinações de sal e
//     caixa. Fixada (FORMULA_SENHA_MIGRADA no ambiente, depois de um login real conferido), só ela vale: com todas
//     valendo, uma senha guardada em maiúsculas aceitaria outra caixa e cada tentativa custa um argon2id por fórmula.
//   - Bytes da senha em CP1252, como o sistema de origem gravava (o hex não depende da caixa).
import { createHash } from 'node:crypto';
import { cifrarSenha, conferirSenha } from '../cifra-plataforma.js';

/** Valor de credencial_usuario.algoritmo (e historico_senha.algoritmo) da senha migrada embrulhada. */
export const ALGORITMO_SENHA_MIGRADA = 'sha1_argon2id';

/** Fórmulas candidatas do resumo da origem. O nome é o único dado que pode ir a trilha ou log. */
export const FORMULAS_SENHA_MIGRADA = [
  'sha1-sal-senha',
  'sha1-senha-sal',
  'sha1-senha',
  'sha1-sal-senha-maiuscula',
  'sha1-senha-maiuscula',
] as const;
export type FormulaSenhaMigrada = (typeof FORMULAS_SENHA_MIGRADA)[number];

/** Nome do parâmetro de ambiente que fixa a fórmula confirmada. */
export const PARAMETRO_FORMULA_SENHA_MIGRADA = 'FORMULA_SENHA_MIGRADA';

/** Os 32 caracteres de 0x80 a 0x9F do CP1252 (os indefinidos não têm byte). */
const CP1252_ALTO: Readonly<Record<string, number>> = {
  '€': 0x80,
  '‚': 0x82,
  ƒ: 0x83,
  '„': 0x84,
  '…': 0x85,
  '†': 0x86,
  '‡': 0x87,
  ˆ: 0x88,
  '‰': 0x89,
  Š: 0x8a,
  '‹': 0x8b,
  Œ: 0x8c,
  Ž: 0x8e,
  '‘': 0x91,
  '’': 0x92,
  '“': 0x93,
  '”': 0x94,
  '•': 0x95,
  '–': 0x96,
  '—': 0x97,
  '˜': 0x98,
  '™': 0x99,
  š: 0x9a,
  '›': 0x9b,
  œ: 0x9c,
  ž: 0x9e,
  Ÿ: 0x9f,
};

/** Bytes CP1252 do texto; null quando algum caractere não existe no CP1252 (a senha não pode ter vindo da origem). */
export function bytesCp1252(texto: string): Buffer | null {
  const saida: number[] = [];
  for (const c of texto) {
    const p = c.codePointAt(0) as number;
    if (p < 0x80 || (p >= 0xa0 && p <= 0xff)) saida.push(p);
    else if (CP1252_ALTO[c] !== undefined) saida.push(CP1252_ALTO[c]);
    else return null;
  }
  return Buffer.from(saida);
}

/** O hex minúsculo do SHA-1 da senha pela fórmula; null se a senha não cabe no CP1252. */
export function resumoDaOrigem(
  senha: string,
  sal: string | null,
  formula: FormulaSenhaMigrada,
): string | null {
  const maiuscula = formula.endsWith('-maiuscula');
  const s = bytesCp1252(maiuscula ? senha.toUpperCase() : senha);
  const salB = bytesCp1252(sal ?? '');
  if (!s || !salB) return null;
  const partes =
    formula === 'sha1-sal-senha' || formula === 'sha1-sal-senha-maiuscula'
      ? [salB, s]
      : formula === 'sha1-senha-sal'
        ? [s, salB]
        : [s];
  return createHash('sha1').update(Buffer.concat(partes)).digest('hex');
}

/** Normaliza o resumo da origem para o que vai ao embrulho: 40 hex minúsculos; null fora do formato. */
export function hexDaOrigem(resumo: string | null | undefined): string | null {
  const t = (resumo ?? '').trim().toLowerCase();
  return /^[0-9a-f]{40}$/.test(t) ? t : null;
}

/**
 * Fórmulas a conferir: só a fixada no ambiente, quando houver; sem ela, todas as candidatas. Valor fora da lista é
 * erro (nunca cai em "todas").
 */
export function formulasSenhaMigrada(
  env: Readonly<Record<string, string | undefined>>,
): readonly FormulaSenhaMigrada[] {
  const v = env[PARAMETRO_FORMULA_SENHA_MIGRADA]?.trim();
  if (!v) return FORMULAS_SENHA_MIGRADA;
  if (!(FORMULAS_SENHA_MIGRADA as readonly string[]).includes(v))
    throw new Error(`${PARAMETRO_FORMULA_SENHA_MIGRADA} fora da lista: ${FORMULAS_SENHA_MIGRADA.join(', ')}`);
  return [v as FormulaSenhaMigrada];
}

/**
 * Confere a senha digitada contra o embrulho (PHC argon2id do hex do SHA-1) pelas fórmulas dadas. Devolve o NOME da
 * fórmula que casou, ou null. Embrulho ausente ou fora do formato: null, com o custo de uma conferência.
 */
export async function conferirSenhaMigrada(
  senha: string,
  sal: string | null,
  embrulho: string | null,
  formulas: readonly FormulaSenhaMigrada[],
): Promise<FormulaSenhaMigrada | null> {
  if (!embrulho || formulas.length === 0) {
    await conferirSenha(senha, null);
    return null;
  }
  for (const f of formulas) {
    const hex = resumoDaOrigem(senha, sal, f);
    // Senha fora do CP1252: confere um valor que nunca casa, para o tempo não depender da senha.
    if (await conferirSenha(hex ?? '-', embrulho)) return hex ? f : null;
  }
  return null;
}

let ficticio: Promise<string> | null = null;

/**
 * A recusa sem conferir (conta impedida) com o MESMO custo da conferência real: as mesmas fórmulas contra um embrulho
 * fictício com os parâmetros da carga. Sempre null; o tempo não diz se a conta existe nem se está impedida.
 */
export async function recusarSenhaMigrada(
  senha: string,
  sal: string | null,
  formulas: readonly FormulaSenhaMigrada[],
): Promise<null> {
  ficticio ??= cifrarSenha('0'.repeat(40));
  await conferirSenhaMigrada(senha, sal, await ficticio, formulas);
  return null;
}
