// Formulários dos cadastros comerciais descritos por campo: o que a tela mostra, o que lê do registro e o que envia.
export interface CampoComercial {
  readonly campo: string;
  readonly tipo: 'texto' | 'area' | 'data' | 'inteiro' | 'decimal' | 'sim' | 'opcao';
  readonly rotulo: string;
  readonly obrigatorio?: boolean;
  readonly maximo?: number;
  readonly opcoes?: readonly { readonly valor: string; readonly rotulo: string }[];
  /** A opção escolhida é um número (id): vazia vira nulo. */
  readonly numerica?: boolean;
}
export type FormularioComercial = Record<string, string | boolean>;

/** "1.234,56" e "1234.56" viram 1234.56, "1.234" é mil duzentos e trinta e quatro; vazio, nulo; texto, NaN. */
export function numeroDigitado(v: unknown): number | null {
  const s = String(v ?? '').trim();
  if (s === '') return null;
  const milhar = /^[1-9]\d{0,2}(\.\d{3})+$/.test(s);
  return Number(s.includes(',') || milhar ? s.replace(/\./g, '').replace(',', '.') : s);
}

export function doRegistro(
  campos: readonly CampoComercial[],
  r: Record<string, unknown>,
): FormularioComercial {
  return Object.fromEntries(
    campos.map((c) => {
      const v = r[c.campo];
      if (c.tipo === 'sim') return [c.campo, v === true];
      if (v === null || v === undefined) return [c.campo, ''];
      return [c.campo, c.tipo === 'decimal' ? String(v).replace('.', ',') : String(v)];
    }),
  );
}

export function paraEnvio(
  campos: readonly CampoComercial[],
  f: FormularioComercial,
): Record<string, unknown> {
  return Object.fromEntries(
    campos.map((c) => {
      const v = f[c.campo];
      if (c.tipo === 'sim') return [c.campo, v === true];
      if (c.tipo === 'inteiro' || c.tipo === 'decimal' || c.numerica) return [c.campo, numeroDigitado(v)];
      return [c.campo, String(v ?? '').trim() || null];
    }),
  );
}

/** O que falta ou não é número, por campo (as regras entre campos são do domínio). */
export function errosDeDigitacao(
  campos: readonly CampoComercial[],
  f: FormularioComercial,
): Record<string, string> {
  const e: Record<string, string> = {};
  for (const c of campos) {
    if (c.tipo === 'sim') continue;
    const vazio = String(f[c.campo] ?? '').trim() === '';
    if (vazio) {
      if (c.obrigatorio) e[c.campo] = 'Preencha este campo.';
      continue;
    }
    if (c.tipo !== 'inteiro' && c.tipo !== 'decimal') continue;
    const n = numeroDigitado(f[c.campo]) as number;
    if (!Number.isFinite(n) || n < 0) e[c.campo] = 'Informe um número de zero para cima.';
    else if (c.tipo === 'inteiro' && !Number.isInteger(n)) e[c.campo] = 'Informe um número inteiro.';
    else if (c.maximo !== undefined && n > c.maximo) e[c.campo] = `O máximo é ${c.maximo}.`;
  }
  return e;
}
