// Regras puras do cadastro das regras de cobertura do rol e das alçadas do autorizador da operadora (08-SGO L103, P10):
//   - a regra de cobertura do rol por procedimento (regra_cobertura_rol): vigência, faixa de idade, sexo permitido,
//     limites de quantidade e nível mínimo do autorizador; é o que a autorização lê para as críticas automáticas;
//   - a alçada do autorizador (alcada_autorizador_plano): nível de 1 a 99, tipo do autorizador, valor máximo por guia,
//     vigência e o que a alçada libera (ao menos autorizar ou negar);
//   - a ligação da alçada ao auditor (auditor_plano.alcada_autorizador_plano_id e valor_limite_alcada): a alçada vigente,
//     o tipo compatível com a categoria do auditor e o limite do auditor nunca acima do limite da alçada.
// Nada é apagado: regra e alçada são encerradas pelo fim da vigência; o histórico fica.

export interface ProblemaCadastroRol {
  readonly codigo: string;
  readonly campo: string;
}

export const SEXOS_REGRA_ROL = ['feminino', 'masculino'] as const;
export type SexoRegraRol = (typeof SEXOS_REGRA_ROL)[number];

export const TIPOS_AUTORIZADOR = [
  'administrativo',
  'medico',
  'enfermagem',
  'odontologico',
  'atendimento',
] as const;
export type TipoAutorizador = (typeof TIPOS_AUTORIZADOR)[number];

const DATA = /^\d{4}-\d{2}-\d{2}$/;
const dataValida = (v: string) => DATA.test(v) && !Number.isNaN(Date.parse(`${v}T00:00:00Z`));

/** A regra de cobertura do rol de um procedimento, como a tela a grava (null nos limites: sem limite). */
export interface RegraRolCadastro {
  readonly procedimento: number;
  readonly exigeAutorizacao: boolean;
  readonly exigeAuditoria: boolean;
  readonly exigePericia: boolean;
  readonly exigeJunta: boolean;
  readonly nivelAutorizacao: number | null;
  readonly sexoPermitido: SexoRegraRol | null;
  readonly idadeMinima: number | null;
  readonly idadeMaxima: number | null;
  readonly quantidadeMaximaSolicitacao: number | null;
  readonly quantidadeMaximaDia: number | null;
  readonly quantidadeMaximaMes: number | null;
  readonly quantidadeMaximaAno: number | null;
  readonly intervaloMinimoDias: number | null;
  readonly inicio: string;
  readonly fim: string | null;
}

function vigencia(p: ProblemaCadastroRol[], inicio: string, fim: string | null): void {
  if (!dataValida(inicio)) p.push({ codigo: 'inicio-invalido', campo: 'inicio' });
  else if (fim !== null && (!dataValida(fim) || fim < inicio))
    p.push({ codigo: 'fim-antes-do-inicio', campo: 'fim' });
}

function inteiroEntre(v: number | null, min: number, max: number): boolean {
  return v === null || (Number.isInteger(v) && v >= min && v <= max);
}

/** Os problemas da regra do rol (vazio: pode gravar). */
export function problemasDaRegraRol(e: RegraRolCadastro): ProblemaCadastroRol[] {
  const p: ProblemaCadastroRol[] = [];
  if (!Number.isInteger(e.procedimento) || e.procedimento <= 0)
    p.push({ codigo: 'procedimento-obrigatorio', campo: 'procedimento' });
  if (e.sexoPermitido !== null && !SEXOS_REGRA_ROL.includes(e.sexoPermitido))
    p.push({ codigo: 'sexo-invalido', campo: 'sexoPermitido' });
  if (!inteiroEntre(e.idadeMinima, 0, 130)) p.push({ codigo: 'idade-invalida', campo: 'idadeMinima' });
  if (!inteiroEntre(e.idadeMaxima, 0, 130)) p.push({ codigo: 'idade-invalida', campo: 'idadeMaxima' });
  if (e.idadeMinima !== null && e.idadeMaxima !== null && e.idadeMaxima < e.idadeMinima)
    p.push({ codigo: 'idade-maxima-abaixo-da-minima', campo: 'idadeMaxima' });
  if (!inteiroEntre(e.nivelAutorizacao, 1, 99))
    p.push({ codigo: 'nivel-invalido', campo: 'nivelAutorizacao' });
  const quantidades = [
    ['quantidadeMaximaSolicitacao', e.quantidadeMaximaSolicitacao],
    ['quantidadeMaximaDia', e.quantidadeMaximaDia],
    ['quantidadeMaximaMes', e.quantidadeMaximaMes],
    ['quantidadeMaximaAno', e.quantidadeMaximaAno],
  ] as const;
  for (const [campo, v] of quantidades)
    if (!inteiroEntre(v, 1, 65535)) p.push({ codigo: 'quantidade-invalida', campo });
  // Os limites do período mais curto não podem passar dos do mais longo (dia ≤ mês ≤ ano).
  const ordem = [e.quantidadeMaximaDia, e.quantidadeMaximaMes, e.quantidadeMaximaAno];
  const campos = ['quantidadeMaximaDia', 'quantidadeMaximaMes', 'quantidadeMaximaAno'] as const;
  for (let i = 0; i < ordem.length; i++)
    for (let j = i + 1; j < ordem.length; j++) {
      const a = ordem[i];
      const b = ordem[j];
      if (a != null && b != null && a > b)
        p.push({ codigo: 'quantidade-periodo-incoerente', campo: campos[i]! });
    }
  if (!inteiroEntre(e.intervaloMinimoDias, 1, 3650))
    p.push({ codigo: 'intervalo-invalido', campo: 'intervaloMinimoDias' });
  if (e.exigeJunta && !e.exigeAuditoria) p.push({ codigo: 'junta-sem-auditoria', campo: 'exigeAuditoria' });
  vigencia(p, e.inicio, e.fim);
  return p;
}

/** A alçada do autorizador, como a tela a grava. */
export interface AlcadaCadastro {
  readonly usuario: number;
  readonly nivel: number;
  readonly tipoAutorizador: TipoAutorizador;
  readonly superior: number | null;
  readonly valorLimite: number | null;
  readonly autorizaGuia: boolean;
  readonly autorizaProcedimento: boolean;
  readonly autorizaProrrogacao: boolean;
  readonly negaItem: boolean;
  readonly inicio: string;
  readonly fim: string | null;
}

/** Os problemas da alçada (vazio: pode gravar); o nível da superior vem do banco quando houver. */
export function problemasDoCadastroDaAlcada(
  e: AlcadaCadastro,
  nivelDaSuperior: number | null = null,
): ProblemaCadastroRol[] {
  const p: ProblemaCadastroRol[] = [];
  if (!Number.isInteger(e.usuario) || e.usuario <= 0)
    p.push({ codigo: 'usuario-obrigatorio', campo: 'usuario' });
  if (!Number.isInteger(e.nivel) || e.nivel < 1 || e.nivel > 99)
    p.push({ codigo: 'nivel-invalido', campo: 'nivel' });
  if (!TIPOS_AUTORIZADOR.includes(e.tipoAutorizador))
    p.push({ codigo: 'tipo-autorizador-invalido', campo: 'tipoAutorizador' });
  if (e.valorLimite !== null && !(Number.isFinite(e.valorLimite) && e.valorLimite >= 0))
    p.push({ codigo: 'valor-limite-invalido', campo: 'valorLimite' });
  if (!e.autorizaGuia && !e.autorizaProcedimento && !e.autorizaProrrogacao && !e.negaItem)
    p.push({ codigo: 'alcada-sem-poder', campo: 'autorizaGuia' });
  if (nivelDaSuperior !== null && nivelDaSuperior <= e.nivel)
    p.push({ codigo: 'superior-de-nivel-menor', campo: 'superior' });
  vigencia(p, e.inicio, e.fim);
  return p;
}

/** A alçada e o auditor a ligar (o limite do auditor é o valor_limite_alcada; null: o da alçada). */
export interface LigacaoAlcadaAuditor {
  readonly categoriaAuditor: 'medico' | 'enfermeiro';
  readonly alcada: {
    readonly tipoAutorizador: TipoAutorizador;
    readonly valorLimite: number | null;
    readonly ativo: boolean;
    readonly inicio: string;
    readonly fim: string | null;
  };
  readonly limiteDoAuditor: number | null;
  readonly hoje: string;
}

/** Os problemas da ligação da alçada ao auditor (vazio: pode ligar). */
export function problemasDaLigacaoAlcada(l: LigacaoAlcadaAuditor): ProblemaCadastroRol[] {
  const p: ProblemaCadastroRol[] = [];
  const a = l.alcada;
  if (!a.ativo || a.inicio > l.hoje || (a.fim !== null && a.fim < l.hoje))
    p.push({ codigo: 'alcada-fora-da-vigencia', campo: 'alcada' });
  const compativel =
    l.categoriaAuditor === 'medico' ? a.tipoAutorizador === 'medico' : a.tipoAutorizador === 'enfermagem';
  if (!compativel) p.push({ codigo: 'alcada-de-outra-categoria', campo: 'alcada' });
  if (l.limiteDoAuditor !== null) {
    if (!(Number.isFinite(l.limiteDoAuditor) && l.limiteDoAuditor >= 0))
      p.push({ codigo: 'valor-limite-invalido', campo: 'limite' });
    else if (a.valorLimite !== null && l.limiteDoAuditor > a.valorLimite)
      p.push({ codigo: 'limite-acima-da-alcada', campo: 'limite' });
  }
  return p;
}

/** Período de vigência em datas ISO (AAAA-MM-DD); fim null = em aberto. */
export interface VigenciaRol {
  readonly inicio: string;
  readonly fim: string | null;
}

/** Duas vigências se sobrepõem quando cada uma começa antes (ou no dia) do fim da outra; fim aberto vale para sempre. */
export function vigenciasSobrepoem(a: VigenciaRol, b: VigenciaRol): boolean {
  return (a.fim === null || a.fim >= b.inicio) && (b.fim === null || b.fim >= a.inicio);
}

/**
 * Regra do rol (mesmo procedimento) ou alçada (mesmo usuário) nova contra as vigentes já gravadas do mesmo alvo na
 * operadora: só uma vigente por dia. Devolve o problema com o código da recusa ('regra-sobreposta' ou 'alcada-sobreposta').
 */
export function problemasDeSobreposicao(
  tipo: 'regra' | 'alcada',
  nova: VigenciaRol,
  existentes: readonly VigenciaRol[],
): ProblemaCadastroRol[] {
  return existentes.some((x) => vigenciasSobrepoem(nova, x))
    ? [{ codigo: tipo === 'regra' ? 'regra-sobreposta' : 'alcada-sobreposta', campo: 'inicio' }]
    : [];
}
