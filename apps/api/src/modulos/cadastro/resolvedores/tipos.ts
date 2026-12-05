// Registro extensível dos resolvedores do acesso restrito (C2-011): cada fatia (um arquivo por módulo) declara os
// recursos que levam ao paciente (o SELECT do paciente pelo id), as rotas cujo id genérico é um desses recursos e as
// rotas sem dado de paciente (catálogo, cadastro, configuração), estas sempre com o motivo. O index junta as fatias e
// recusa o registro inconsistente ao carregar (a API não sobe com resolvedor errado).

/** Rota cujo parâmetro genérico (:id, :reg...) é um recurso com paciente. */
export interface ResolvedorDeRota {
  readonly rota: RegExp;
  readonly param: string;
  readonly recurso: string;
}

/** Rota clínica sem dado de paciente: conta como tratada, mas só com o motivo. */
export interface RotaSemPaciente {
  readonly rota: RegExp;
  readonly motivo: string;
}

export interface FatiaResolvedores {
  /** Tipo do recurso → SELECT paciente_id (ou COALESCE de paciente_id) ... WHERE id = ? (um só parâmetro: o id da rota). */
  readonly recursos: Readonly<Record<string, string>>;
  readonly rotas: readonly ResolvedorDeRota[];
  readonly semPaciente: readonly RotaSemPaciente[];
}

const FORMATO_TIPO = /^[a-z][a-z0-9-]{1,59}$/;
const FORMATO_PARAM = /^[A-Za-z]{1,40}$/;
/**
 * Só a leitura do paciente pelo id: SELECT [x.]paciente_id FROM ... WHERE [x.]id = ? (junções permitidas), ou o primeiro
 * paciente achado entre caminhos alternativos: SELECT COALESCE(a.paciente_id, b.paciente_id...) AS paciente_id FROM ...
 * LEFT JOIN ... WHERE x.id = ? (só colunas paciente_id no COALESCE).
 */
const COLUNA_PACIENTE = '(?:[a-z_][a-z0-9_]*\\.)?paciente_id';
const FORMATO_SQL = new RegExp(
  `^SELECT (?:${COLUNA_PACIENTE}|COALESCE\\(${COLUNA_PACIENTE}(?:, ${COLUNA_PACIENTE})+\\) AS paciente_id) ` +
    'FROM [a-z_][\\s\\S]* WHERE (?:[a-z_][a-z0-9_]*\\.)?id = \\?$',
);
const PROIBIDO_NO_SQL =
  /\b(?:INSERT|UPDATE|DELETE|REPLACE|UNION|INTO|FOR|LOCK|SLEEP|BENCHMARK|CALL|SET|DROP|ALTER|CREATE|LOAD|OUTFILE)\b|;|--|\/\*|#/i;
const INICIO_ROTA = '^\\/api\\/';

/** O SQL é só a leitura do paciente pelo id (um parâmetro, sem escrita, trava nem união)? */
export function sqlDeResolvedorValido(sql: string): boolean {
  return (
    sql.length <= 400 &&
    FORMATO_SQL.test(sql) &&
    !PROIBIDO_NO_SQL.test(sql) &&
    (sql.match(/\?/g) ?? []).length === 1
  );
}

/** Os erros do registro (vazio: consistente). `base`: os tipos e as rotas já resolvidos pelo interceptor. */
export function validarRegistro(
  fatias: Readonly<Record<string, FatiaResolvedores>>,
  base: { readonly recursos: readonly string[]; readonly rotas: readonly RegExp[] } = {
    recursos: [],
    rotas: [],
  },
): string[] {
  const erros: string[] = [];
  const tipos = new Map<string, string>(base.recursos.map((t) => [t, 'base']));
  const rotas = new Map<string, string>(base.rotas.map((r) => [r.source, 'base']));
  const marcarRota = (rota: RegExp, onde: string) => {
    if (!rota.source.startsWith(INICIO_ROTA)) erros.push(`${onde}: rota ${rota.source} não começa em ^/api/`);
    const ja = rotas.get(rota.source);
    if (ja) erros.push(`${onde}: rota ${rota.source} duplicada (já em ${ja})`);
    else rotas.set(rota.source, onde);
  };
  for (const [nome, f] of Object.entries(fatias))
    for (const [tipo, sql] of Object.entries(f.recursos)) {
      if (!FORMATO_TIPO.test(tipo)) erros.push(`${nome}: tipo "${tipo}" fora do formato`);
      const ja = tipos.get(tipo);
      if (ja) erros.push(`${nome}: tipo "${tipo}" duplicado (já em ${ja})`);
      else tipos.set(tipo, nome);
      if (!sqlDeResolvedorValido(sql))
        erros.push(`${nome}: SQL do tipo "${tipo}" não é SELECT paciente_id ... WHERE id = ?`);
    }
  for (const [nome, f] of Object.entries(fatias)) {
    for (const r of f.rotas) {
      marcarRota(r.rota, nome);
      if (!FORMATO_PARAM.test(r.param) || !r.rota.source.includes(`:${r.param}`))
        erros.push(`${nome}: parâmetro "${r.param}" fora da rota ${r.rota.source}`);
      if (!tipos.has(r.recurso)) erros.push(`${nome}: recurso "${r.recurso}" sem SQL no registro`);
    }
    for (const s of f.semPaciente) {
      marcarRota(s.rota, nome);
      if (typeof s.motivo !== 'string' || s.motivo.trim().length < 5)
        erros.push(`${nome}: rota sem paciente ${s.rota.source} sem motivo`);
    }
  }
  return erros;
}
