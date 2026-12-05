// Limite de utilização por período (C2-116, 08-SGO L98): quanto o beneficiário pode usar de um procedimento, grupo,
// especialidade ou grupo de carência numa janela de tempo, em quantidade ou em valor, e o que fazer com o excedente
// (bloquear, alertar ou mandar para a auditoria). O consumo da janela vem do saldo do beneficiário; aqui só a regra:
//   - a validação do cadastro (problemasDoLimite), igual na tela e no servidor;
//   - a janela que contém a data do atendimento (janelaDoLimite): corrida, pelo mês do atendimento ou pelo aniversário
//     do contrato;
//   - quais limites valem para o evento (limitesDoEvento), do mais específico ao mais geral;
//   - a avaliação do pedido contra o consumo (avaliarLimite / avaliarLimites) e o novo saldo (consumirSaldo).
// Sem dado presumido: limite sem consumo conhecido não é inventado; o chamador passa zero só quando sabe que é zero.

export type UnidadePeriodoLimite = 'dia' | 'mes' | 'ano' | 'vigencia_contrato';
export const UNIDADES_PERIODO_LIMITE: readonly UnidadePeriodoLimite[] = [
  'dia',
  'mes',
  'ano',
  'vigencia_contrato',
];

export type AcaoExcedente = 'bloquear' | 'alertar' | 'auditar';
export const ACOES_EXCEDENTE: readonly AcaoExcedente[] = ['bloquear', 'alertar', 'auditar'];

export type AbrangenciaLimite =
  | 'procedimento'
  | 'grupo_procedimento'
  | 'especialidade'
  | 'especialidade_procedimento'
  | 'grupo_carencia'
  | 'volume_total';
export const ABRANGENCIAS_LIMITE: readonly AbrangenciaLimite[] = [
  'procedimento',
  'grupo_procedimento',
  'especialidade',
  'especialidade_procedimento',
  'grupo_carencia',
  'volume_total',
];

export interface RegraLimiteUtilizacao {
  readonly abrangencia: AbrangenciaLimite;
  /** Alvos (ao menos um preenchido). */
  readonly procedimento: number | null;
  readonly grupo: number | null;
  readonly especialidade: number | null;
  readonly grupoCarencia: number | null;
  /** Escopo: nulo vale para todos. O do contrato é mais específico que o do plano. */
  readonly plano: number | null;
  readonly contrato: number | null;
  readonly prestador: number | null;
  readonly tipo: 'quantidade' | 'valor';
  readonly quantidadeMaxima: number | null;
  readonly valorMaximo: number | null;
  readonly periodoQuantidade: number;
  readonly periodoUnidade: UnidadePeriodoLimite;
  /** Conta pelo mês (ou ano) civil do atendimento, e não pela data corrida. */
  readonly consideraMesAtendimento: boolean;
  /** O período recomeça no aniversário do contrato. */
  readonly reiniciaAniversarioContrato: boolean;
  readonly acaoExcedente: AcaoExcedente;
  /** Vigência (AAAA-MM-DD, inclusiva). */
  readonly inicio: string;
  readonly fim: string | null;
}

export interface EventoLimite {
  readonly data: string;
  readonly procedimento: number | null;
  readonly grupo: number | null;
  readonly especialidade: number | null;
  readonly grupoCarencia: number | null;
  readonly plano: number | null;
  readonly contrato: number | null;
  readonly prestador: number | null;
}

export interface ConsumoLimite {
  readonly quantidade: number;
  readonly valor: number;
}

export interface AvaliacaoLimite {
  /** 'dentro': cabe no saldo; 'excedido': passa do limite. */
  readonly situacao: 'dentro' | 'excedido';
  /** Pode seguir: dentro do limite, ou excedido com ação 'alertar' ou 'auditar'. */
  readonly permitido: boolean;
  /** A ação do excedente (nula quando cabe). */
  readonly acao: AcaoExcedente | null;
  /** O limite na unidade da regra (quantidade ou valor). */
  readonly limite: number;
  /** O saldo antes do pedido (nunca negativo). */
  readonly saldoAntes: number;
  /** O quanto o pedido passa do saldo (zero quando cabe). */
  readonly excedente: number;
  /** O consumo da janela depois do pedido, se ele seguir. */
  readonly consumoDepois: ConsumoLimite;
}

const data = /^\d{4}-\d{2}-\d{2}$/;
const arred = (v: number, casas: number) => Math.round(v * 10 ** casas) / 10 ** casas;

/** Os problemas do cadastro do limite, para a recusa no servidor e a validação na hora na tela. */
export function problemasDoLimite(r: RegraLimiteUtilizacao): string[] {
  const p: string[] = [];
  if (!ABRANGENCIAS_LIMITE.includes(r.abrangencia)) p.push('limite-abrangencia-invalida');
  if (r.procedimento === null && r.grupo === null && r.especialidade === null && r.grupoCarencia === null)
    p.push('limite-sem-alvo');
  if (r.abrangencia === 'procedimento' && r.procedimento === null) p.push('limite-sem-procedimento');
  if (r.abrangencia === 'grupo_procedimento' && r.grupo === null) p.push('limite-sem-grupo');
  if (r.abrangencia === 'especialidade' && r.especialidade === null) p.push('limite-sem-especialidade');
  if (r.abrangencia === 'especialidade_procedimento' && (r.especialidade === null || r.procedimento === null))
    p.push('limite-sem-especialidade-procedimento');
  if (r.abrangencia === 'grupo_carencia' && r.grupoCarencia === null) p.push('limite-sem-grupo-carencia');
  if (r.tipo !== 'quantidade' && r.tipo !== 'valor') p.push('limite-tipo-invalido');
  if (r.tipo === 'quantidade' && !(r.quantidadeMaxima !== null && r.quantidadeMaxima > 0))
    p.push('limite-quantidade-invalida');
  if (r.tipo === 'valor' && !(r.valorMaximo !== null && r.valorMaximo > 0)) p.push('limite-valor-invalido');
  if (!Number.isInteger(r.periodoQuantidade) || r.periodoQuantidade < 1) p.push('limite-periodo-invalido');
  if (!UNIDADES_PERIODO_LIMITE.includes(r.periodoUnidade)) p.push('limite-unidade-invalida');
  if (!ACOES_EXCEDENTE.includes(r.acaoExcedente)) p.push('limite-acao-invalida');
  if (!data.test(r.inicio)) p.push('limite-inicio-invalido');
  if (r.fim !== null && (!data.test(r.fim) || r.fim < r.inicio)) p.push('limite-fim-invalido');
  return p;
}

// ── Datas (UTC, sem fuso) ─────────────────────────────────────────────────────────────────────────────────────────

const paraData = (s: string) => new Date(`${s}T00:00:00Z`);
const texto = (d: Date) => d.toISOString().slice(0, 10);
const maisDias = (s: string, n: number) => {
  const d = paraData(s);
  d.setUTCDate(d.getUTCDate() + n);
  return texto(d);
};
/** Soma meses mantendo o dia (o dia que não existe no mês vai para o último dia dele). */
const maisMeses = (s: string, n: number) => {
  const [a, m, d] = s.split('-').map(Number) as [number, number, number];
  const alvo = new Date(Date.UTC(a, m - 1 + n, 1));
  const ultimo = new Date(Date.UTC(alvo.getUTCFullYear(), alvo.getUTCMonth() + 1, 0)).getUTCDate();
  alvo.setUTCDate(Math.min(d, ultimo));
  return texto(alvo);
};
const mesesDaUnidade = (u: UnidadePeriodoLimite) => (u === 'ano' ? 12 : 1);

/**
 * A janela do limite que contém a data do atendimento (AAAA-MM-DD, inclusiva):
 *   - 'vigencia_contrato': a vigência do contrato;
 *   - 'dia': os N dias corridos que terminam no atendimento;
 *   - mês ou ano com aniversário do contrato: blocos de N meses (ou anos) a partir do início do contrato;
 *   - mês ou ano pelo mês do atendimento: os N meses (ou anos) civis que terminam no do atendimento;
 *   - senão, corrida: os N meses (ou anos) que terminam no atendimento.
 */
export function janelaDoLimite(
  r: Pick<
    RegraLimiteUtilizacao,
    'periodoQuantidade' | 'periodoUnidade' | 'consideraMesAtendimento' | 'reiniciaAniversarioContrato'
  >,
  dataEvento: string,
  contrato: { inicio: string; fim: string | null },
): { inicio: string; fim: string } {
  const n = Math.max(1, Math.trunc(r.periodoQuantidade));
  if (r.periodoUnidade === 'vigencia_contrato')
    return { inicio: contrato.inicio, fim: contrato.fim ?? '9999-12-31' };
  if (r.periodoUnidade === 'dia') return { inicio: maisDias(dataEvento, -(n - 1)), fim: dataEvento };
  const meses = n * mesesDaUnidade(r.periodoUnidade);
  if (r.reiniciaAniversarioContrato && dataEvento >= contrato.inicio) {
    const [ai, mi] = contrato.inicio.split('-').map(Number) as [number, number];
    const [ae, me] = dataEvento.split('-').map(Number) as [number, number];
    let blocos = Math.floor(((ae - ai) * 12 + (me - mi)) / meses);
    let inicio = maisMeses(contrato.inicio, blocos * meses);
    if (inicio > dataEvento) inicio = maisMeses(contrato.inicio, --blocos * meses);
    return { inicio, fim: maisDias(maisMeses(contrato.inicio, (blocos + 1) * meses), -1) };
  }
  if (r.consideraMesAtendimento) {
    const [a, m] = dataEvento.split('-');
    const primeiro = `${a}-${m}-01`;
    if (r.periodoUnidade === 'ano') return { inicio: `${Number(a) - (n - 1)}-01-01`, fim: `${a}-12-31` };
    return { inicio: maisMeses(primeiro, -(n - 1)), fim: maisDias(maisMeses(primeiro, 1), -1) };
  }
  return { inicio: maisDias(maisMeses(dataEvento, -meses), 1), fim: dataEvento };
}

const vigente = (r: RegraLimiteUtilizacao, d: string) => r.inicio <= d && (r.fim === null || r.fim >= d);
const casa = (alvo: number | null, valor: number | null) => alvo === null || alvo === valor;

/** O limite alcança o evento (vigência, escopo e alvo da abrangência). */
export function limiteAlcancaEvento(r: RegraLimiteUtilizacao, e: EventoLimite): boolean {
  if (!vigente(r, e.data)) return false;
  if (!casa(r.plano, e.plano) || !casa(r.contrato, e.contrato) || !casa(r.prestador, e.prestador))
    return false;
  switch (r.abrangencia) {
    case 'procedimento':
      return r.procedimento !== null && r.procedimento === e.procedimento;
    case 'grupo_procedimento':
      return r.grupo !== null && r.grupo === e.grupo;
    case 'especialidade':
      return r.especialidade !== null && r.especialidade === e.especialidade;
    case 'especialidade_procedimento':
      return (
        r.especialidade === e.especialidade && r.procedimento === e.procedimento && r.procedimento !== null
      );
    case 'grupo_carencia':
      return r.grupoCarencia !== null && r.grupoCarencia === e.grupoCarencia;
    case 'volume_total':
      return (
        casa(r.procedimento, e.procedimento) &&
        casa(r.grupo, e.grupo) &&
        casa(r.especialidade, e.especialidade) &&
        casa(r.grupoCarencia, e.grupoCarencia)
      );
    default:
      return false;
  }
}

const especificidade = (r: RegraLimiteUtilizacao) =>
  (r.contrato !== null ? 4 : r.plano !== null ? 2 : 0) + (r.prestador !== null ? 1 : 0);

/**
 * Os limites que valem para o evento. Todos se aplicam (o pedido tem de caber em cada um), mas no mesmo alvo o do
 * contrato prevalece sobre o do plano, que prevalece sobre o da operadora: fica só o mais específico de cada alvo.
 */
export function limitesDoEvento<T extends RegraLimiteUtilizacao>(regras: readonly T[], e: EventoLimite): T[] {
  const porAlvo = new Map<string, T>();
  for (const r of regras) {
    if (!limiteAlcancaEvento(r, e)) continue;
    const alvo = [r.abrangencia, r.procedimento, r.grupo, r.especialidade, r.grupoCarencia, r.tipo].join(':');
    const atual = porAlvo.get(alvo);
    if (!atual || especificidade(r) > especificidade(atual)) porAlvo.set(alvo, r);
  }
  return [...porAlvo.values()];
}

/** Avalia o pedido contra o consumo da janela: cabe, ou o excedente e a ação da regra. */
export function avaliarLimite(
  r: Pick<RegraLimiteUtilizacao, 'tipo' | 'quantidadeMaxima' | 'valorMaximo' | 'acaoExcedente'>,
  consumo: ConsumoLimite,
  pedido: ConsumoLimite,
): AvaliacaoLimite {
  const porValor = r.tipo === 'valor';
  const casas = porValor ? 2 : 4;
  const limite = (porValor ? r.valorMaximo : r.quantidadeMaxima) ?? 0;
  const usado = porValor ? consumo.valor : consumo.quantidade;
  const pede = porValor ? pedido.valor : pedido.quantidade;
  const saldoAntes = arred(Math.max(0, limite - usado), casas);
  const excedente = arred(Math.max(0, pede - saldoAntes), casas);
  const excedido = excedente > 0;
  return {
    situacao: excedido ? 'excedido' : 'dentro',
    permitido: !excedido || r.acaoExcedente !== 'bloquear',
    acao: excedido ? r.acaoExcedente : null,
    limite,
    saldoAntes,
    excedente,
    consumoDepois: {
      quantidade: arred(consumo.quantidade + pedido.quantidade, 4),
      valor: arred(consumo.valor + pedido.valor, 2),
    },
  };
}

const PESO_ACAO: Record<AcaoExcedente, number> = { alertar: 1, auditar: 2, bloquear: 3 };

/**
 * Avalia o pedido em todos os limites do evento. O resultado geral é o mais grave: bloqueia se algum bloquear; senão
 * vai para a auditoria se algum pedir; senão alerta. Sem limite, o pedido segue.
 */
export function avaliarLimites<T extends RegraLimiteUtilizacao>(
  limites: readonly { readonly regra: T; readonly consumo: ConsumoLimite }[],
  pedido: ConsumoLimite,
): {
  permitido: boolean;
  acao: AcaoExcedente | null;
  avaliacoes: { regra: T; avaliacao: AvaliacaoLimite }[];
} {
  const avaliacoes = limites.map((l) => ({
    regra: l.regra,
    avaliacao: avaliarLimite(l.regra, l.consumo, pedido),
  }));
  let acao: AcaoExcedente | null = null;
  for (const { avaliacao } of avaliacoes)
    if (avaliacao.acao && (acao === null || PESO_ACAO[avaliacao.acao] > PESO_ACAO[acao]))
      acao = avaliacao.acao;
  return { permitido: acao !== 'bloquear', acao, avaliacoes };
}

/** O saldo do beneficiário depois do consumo (o que a porta grava em saldo_utilizacao_beneficiario). */
export function consumirSaldo(
  saldo: { readonly quantidadeUtilizada: number; readonly valorAcumulado: number },
  pedido: ConsumoLimite,
): { quantidadeUtilizada: number; valorAcumulado: number } {
  if (pedido.quantidade < 0 || pedido.valor < 0) throw new Error('limite-consumo-negativo');
  return {
    quantidadeUtilizada: arred(saldo.quantidadeUtilizada + pedido.quantidade, 4),
    valorAcumulado: arred(saldo.valorAcumulado + pedido.valor, 2),
  };
}

/** Um consumo já registrado do limite (o que a porta lê de consumo_limite_utilizacao para a mesma guia ou pedido). */
export interface ConsumoLimiteRegistrado {
  readonly limite: number;
  readonly data: string;
  readonly quantidade: number;
  readonly valor: number;
  readonly guiaContaRecebida: number | null;
  readonly pedidoAutorizacao: number | null;
  readonly situacao: 'dentro' | 'excedido' | 'nao_apurado';
  readonly acaoExcedente: AcaoExcedente | null;
}

/** O evento que chega para consumir, identificado pela conta médica e/ou pela autorização que o trouxe. */
export interface EventoConsumoIdentificado {
  readonly data: string;
  readonly quantidade: number;
  readonly valor: number;
  readonly guiaContaRecebida: number | null;
  readonly pedidoAutorizacao: number | null;
}

/**
 * O consumo é idempotente por evento: a mesma conta médica ou a mesma autorização consome o limite uma vez só.
 *   - 'novo': nada registrado para a guia nem para o pedido (ou o evento não traz nenhum dos dois);
 *   - 'repetido': já registrado com a mesma data, quantidade, valor, guia e pedido: devolve o resultado, sem somar;
 *   - 'divergente': a guia ou o pedido já consumiram com outros dados: recusa (não se soma nem se corrige aqui).
 */
export function repeticaoDoConsumo(
  registrados: readonly ConsumoLimiteRegistrado[],
  e: EventoConsumoIdentificado,
): 'novo' | 'repetido' | 'divergente' {
  if (e.guiaContaRecebida === null && e.pedidoAutorizacao === null) return 'novo';
  const doEvento = registrados.filter(
    (r) =>
      (e.guiaContaRecebida !== null && r.guiaContaRecebida === e.guiaContaRecebida) ||
      (e.pedidoAutorizacao !== null && r.pedidoAutorizacao === e.pedidoAutorizacao),
  );
  if (doEvento.length === 0) return 'novo';
  const igual = (r: ConsumoLimiteRegistrado) =>
    r.data === e.data &&
    arred(r.quantidade, 4) === arred(e.quantidade, 4) &&
    arred(r.valor, 2) === arred(e.valor, 2) &&
    r.guiaContaRecebida === e.guiaContaRecebida &&
    r.pedidoAutorizacao === e.pedidoAutorizacao;
  return doEvento.every(igual) ? 'repetido' : 'divergente';
}

/** A ação do resultado repetido: a mais forte entre os excedentes registrados (nula quando tudo coube). */
export function acaoDosRegistrados(registrados: readonly ConsumoLimiteRegistrado[]): AcaoExcedente | null {
  let acao: AcaoExcedente | null = null;
  for (const r of registrados)
    if (r.acaoExcedente && (acao === null || PESO_ACAO[r.acaoExcedente] > PESO_ACAO[acao]))
      acao = r.acaoExcedente;
  return acao;
}

// ── Nível de acúmulo: de quem se soma o consumo (beneficiário, família ou contrato) ─────────────────────────────────

/**
 * O nível em que o consumo do limite se soma (prática das operadoras):
 *   - 'beneficiario': só o consumo do próprio beneficiário;
 *   - 'familia': o titular e os dependentes e agregados do mesmo titular, no mesmo contrato (limite familiar);
 *   - 'contrato': todos os beneficiários do contrato (limite do contrato, comum no coletivo empresarial).
 */
export type NivelAcumulo = 'beneficiario' | 'familia' | 'contrato';
export const NIVEIS_ACUMULO: readonly NivelAcumulo[] = ['beneficiario', 'familia', 'contrato'];

/**
 * O nível de acúmulo do limite a partir da classificação do nível cadastrado (a abrangência do nível de acúmulo):
 *   - sem nível cadastrado: o consumo é do beneficiário;
 *   - 'beneficiario', 'familia' ou 'contrato': o mesmo nível;
 *   - outra classificação ('grupo', 'subgrupo', 'procedimento': dizem o que se conta, não de quem, e a importação as
 *     usa enquanto o cliente não classifica): nulo, o consumo não é apurado (sem dado presumido) até a classificação.
 */
export function nivelDoAcumulo(nivel: { readonly abrangencia: string | null } | null): NivelAcumulo | null {
  if (nivel === null) return 'beneficiario';
  return NIVEIS_ACUMULO.find((n) => n === nivel.abrangencia) ?? null;
}

/** Um beneficiário como o acúmulo o vê: o contrato e o titular (nulo no próprio titular). */
export interface MembroAcumulo {
  readonly id: number;
  readonly contrato: number;
  readonly titular: number | null;
}

/**
 * O grupo cujo consumo se soma, a partir do beneficiário do evento. Os campos nulos não filtram:
 *   - beneficiário: o contrato e o próprio beneficiário;
 *   - família: o contrato e o titular (o do dependente, ou o próprio beneficiário quando é o titular);
 *   - contrato: só o contrato.
 */
export interface GrupoAcumulo {
  readonly nivel: NivelAcumulo;
  readonly contrato: number;
  readonly titular: number | null;
  readonly beneficiario: number | null;
}

export function grupoDoAcumulo(nivel: NivelAcumulo, b: MembroAcumulo): GrupoAcumulo {
  if (nivel === 'contrato') return { nivel, contrato: b.contrato, titular: null, beneficiario: null };
  if (nivel === 'familia')
    return { nivel, contrato: b.contrato, titular: b.titular ?? b.id, beneficiario: null };
  return { nivel, contrato: b.contrato, titular: null, beneficiario: b.id };
}

/**
 * O beneficiário entra na soma do grupo: mesmo contrato e, conforme o nível, o próprio beneficiário ou a família do
 * titular. A situação de hoje não tira ninguém: o consumo registrado na janela aconteceu e continua contando.
 */
export function pertenceAoGrupo(g: GrupoAcumulo, m: MembroAcumulo): boolean {
  if (m.contrato !== g.contrato) return false;
  if (g.beneficiario !== null && m.id !== g.beneficiario) return false;
  if (g.titular !== null && m.id !== g.titular && m.titular !== g.titular) return false;
  return true;
}

/** O consumo do grupo: a soma só dos consumos dos membros (zero quando nenhum é do grupo). */
export function consumoDoGrupo(
  g: GrupoAcumulo,
  consumos: readonly (ConsumoLimite & { readonly membro: MembroAcumulo })[],
): ConsumoLimite {
  let quantidade = 0;
  let valor = 0;
  for (const c of consumos)
    if (pertenceAoGrupo(g, c.membro)) {
      quantidade += c.quantidade;
      valor += c.valor;
    }
  return { quantidade: arred(quantidade, 4), valor: arred(valor, 2) };
}
