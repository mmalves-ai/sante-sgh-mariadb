// Ajustes de valor na conta do paciente (F3.7, 06-FAT linhas 17, 18 e 20). Regra pura, sem banco: a API lê, confere
// por aqui e grava; a tela usa as mesmas funções para validar enquanto se digita.
// - Linha 17: acréscimo por horário especial (noturno, fim de semana, feriado, fora do expediente da tabela). Vale a
//   faixa mais específica (do acordo da operadora antes da geral) e, entre as do mesmo nível, a de maior percentual:
//   os acréscimos não se somam (prática de mercado da urgência).
// - Linha 18: acréscimo ou desconto na conta com motivo, justificativa e alçada (quem pede não aprova; a decisão fica
//   na trilha). O total da conta só muda com o ajuste aprovado.
// - Linha 20: pacote na conta. Versão vigente na data, itens inclusos, exceções (cobrar à parte ou descaracterizar),
//   tetos e diárias por acomodação. Teto superado só gera alerta: quem descaracteriza é a pessoa, com motivo.

const r2 = (x: number) => Math.round(x * 100) / 100;

// ── Linha 17: horário especial ──────────────────────────────────────────────────────────────────────

export type TipoHorarioEspecial = 'noturno' | 'fim_de_semana' | 'feriado' | 'apos_horario' | 'outro';

export interface FaixaHorarioEspecial {
  readonly id: number;
  readonly codigo: string;
  readonly tipoHorario: TipoHorarioEspecial;
  /** 1 = domingo a 7 = sábado; nulo: todos os dias. */
  readonly diaSemana: number | null;
  readonly aplicaFeriado: boolean;
  /** 'HH:MM' ou 'HH:MM:SS'; a faixa pode virar a meia-noite (fim menor que início). */
  readonly horaInicio: string | null;
  readonly horaFim: string | null;
  readonly percentual: number;
  readonly percentualHonorario: number | null;
  readonly vigenciaInicio: string;
  readonly vigenciaFim: string | null;
  /** Nulo: vale para todas as fontes pagadoras. */
  readonly fontePagadoraId: number | null;
  /** Acordo (contrato da fonte) que define a faixa: vale antes da faixa só da fonte e da geral. */
  readonly contratoId?: number | null;
  /** Percentuais por componente do item; nulo: o componente segue o percentual geral. */
  readonly percentualCustoOperacional?: number | null;
  readonly percentualFilme?: number | null;
  /** Percentual do item de anestesia (grupo de faturamento de anestesia); nulo: o geral. */
  readonly percentualAnestesia?: number | null;
  /** A faixa só vale no atendimento de caráter urgência ou emergência (TISS: caráter do atendimento). */
  readonly exigeUrgencia?: boolean;
  /** O acréscimo do item principal vale também para os itens acoplados a ele (o mesmo ato). */
  readonly aplicaProcedimentosVinculados?: boolean;
  readonly ativo: boolean;
}

/** Expediente da tabela de preço: 0 = domingo a 6 = sábado. */
export interface ExpedienteTabela {
  readonly diaSemana: number;
  readonly horaInicio: string;
  readonly horaFim: string;
}

const minutos = (h: string) => {
  const [hh, mm] = h.split(':');
  return Number(hh) * 60 + Number(mm ?? 0);
};

/** Dia da semana de 'AAAA-MM-DD' (0 = domingo), sem fuso. */
export function diaDaSemana(data: string): number {
  const [a, m, d] = data.slice(0, 10).split('-').map(Number);
  return new Date(Date.UTC(a!, (m ?? 1) - 1, d ?? 1)).getUTCDay();
}

function naFaixa(min: number, inicio: string, fim: string): boolean {
  const i = minutos(inicio);
  const f = minutos(fim);
  return i <= f ? min >= i && min < f : min >= i || min < f;
}

export interface HorarioDoItem {
  /** 'AAAA-MM-DDTHH:MM' no relógio do hospital. */
  readonly quando: string;
  readonly feriado: boolean;
  readonly fontePagadoraId: number;
  /** Acordo da conta; a faixa do acordo vence a da fonte, que vence a geral. */
  readonly contratoId?: number | null;
  /** O atendimento é de caráter urgência ou emergência; nulo ou falso: eletivo. */
  readonly urgencia?: boolean;
}

/** A faixa de horário especial que vale para o momento do item, ou nulo (horário normal). */
export function faixaDoHorario(
  h: HorarioDoItem,
  faixas: readonly FaixaHorarioEspecial[],
  expediente: readonly ExpedienteTabela[] = [],
): FaixaHorarioEspecial | null {
  const data = h.quando.slice(0, 10);
  const min = minutos(h.quando.slice(11, 16) || '00:00');
  const dow = diaDaSemana(data);
  const fimDeSemana = dow === 0 || dow === 6;
  const doDia = expediente.filter((x) => x.diaSemana === dow);
  const foraDoExpediente = expediente.length > 0 && !doDia.some((x) => naFaixa(min, x.horaInicio, x.horaFim));
  const valem = faixas.filter((f) => {
    if (!f.ativo || f.vigenciaInicio > data || (f.vigenciaFim !== null && f.vigenciaFim < data)) return false;
    if (f.fontePagadoraId !== null && f.fontePagadoraId !== h.fontePagadoraId) return false;
    if ((f.contratoId ?? null) !== null && f.contratoId !== (h.contratoId ?? null)) return false;
    if (f.exigeUrgencia && !h.urgencia) return false;
    if (h.feriado && (f.aplicaFeriado || f.tipoHorario === 'feriado')) return true;
    if (f.diaSemana !== null && f.diaSemana !== dow + 1) return false;
    const naHora = f.horaInicio === null || f.horaFim === null || naFaixa(min, f.horaInicio, f.horaFim);
    switch (f.tipoHorario) {
      case 'feriado':
        return false;
      case 'fim_de_semana':
        return (f.diaSemana !== null || fimDeSemana) && naHora;
      case 'apos_horario':
        return foraDoExpediente && naHora;
      default:
        return f.horaInicio !== null && naHora;
    }
  });
  if (!valem.length) return null;
  return [...valem].sort(
    (a, b) =>
      Number((b.contratoId ?? null) !== null) - Number((a.contratoId ?? null) !== null) ||
      Number(b.fontePagadoraId !== null) - Number(a.fontePagadoraId !== null) ||
      b.percentual - a.percentual ||
      a.id - b.id,
  )[0]!;
}

/** Item com a faixa que valeu pelo próprio horário e o principal a que está acoplado (nulo: é principal). */
export interface ItemComFaixa<F extends FaixaHorarioEspecial = FaixaHorarioEspecial> {
  readonly id: number;
  readonly principalId: number | null;
  readonly faixa: F | null;
}

/**
 * A faixa que vale para cada item, considerando o mesmo ato: quando a faixa do item principal replica o acréscimo nos
 * procedimentos vinculados, o item acoplado segue a faixa do principal (o ato é um só, mesmo que o acoplado tenha sido
 * registrado minutos depois, fora da faixa). Sem acúmulo: o acoplado nunca fica com duas faixas. O principal que não
 * replica deixa o acoplado com a faixa do próprio horário.
 */
export function faixasDoAto<F extends FaixaHorarioEspecial>(
  itens: readonly ItemComFaixa<F>[],
): Map<number, F | null> {
  const porId = new Map(itens.map((i) => [i.id, i]));
  const r = new Map<number, F | null>();
  for (const i of itens) {
    const principal = i.principalId === null ? undefined : porId.get(i.principalId);
    const doPrincipal = principal?.faixa ?? null;
    r.set(i.id, doPrincipal && doPrincipal.aplicaProcedimentosVinculados ? doPrincipal : i.faixa);
  }
  return r;
}

/** Graus de participação TISS (tabela 35) de anestesia: 06 anestesista e 07 auxiliar de anestesista. */
export const GRAUS_TISS_ANESTESIA: readonly string[] = ['06', '07'];

/** O item é de anestesia: a função do profissional na equipe é de anestesista ou o grau TISS dela é de anestesia. */
export function itemDeAnestesia(tipoFuncao: string | null, grauTiss: string | null): boolean {
  return (
    tipoFuncao === 'anestesista' || (grauTiss !== null && GRAUS_TISS_ANESTESIA.includes(grauTiss.trim()))
  );
}

/** Componentes do valor do item (a parte que não é nenhum deles segue o percentual geral). */
export interface ComponentesItem {
  readonly honorario: number;
  readonly custoOperacional?: number;
  readonly filme?: number;
  /** O item é de anestesia: o valor inteiro segue o percentual de anestesia da faixa (quando há). */
  readonly anestesia?: boolean;
}

/**
 * O acréscimo de horário especial do item, por componente: honorário, custo operacional e filme pelos percentuais
 * próprios da faixa (quando há) e o resto pelo percentual geral; item de anestesia pelo percentual de anestesia.
 * Os componentes nunca passam da base (o que sobra deles é cortado na ordem honorário, custo, filme).
 */
export function acrescimoDoItem(
  base: number,
  componentes: number | ComponentesItem,
  faixa: FaixaHorarioEspecial,
): number {
  const c: ComponentesItem = typeof componentes === 'number' ? { honorario: componentes } : componentes;
  const geral = c.anestesia ? (faixa.percentualAnestesia ?? faixa.percentual) : faixa.percentual;
  let resto = Math.max(base, 0);
  const parte = (v: number | undefined) => {
    const x = Math.min(Math.max(v ?? 0, 0), resto);
    resto -= x;
    return x;
  };
  const hon = parte(c.honorario);
  const co = parte(c.custoOperacional);
  const fi = parte(c.filme);
  return r2(
    (hon * (faixa.percentualHonorario ?? geral) +
      co * (faixa.percentualCustoOperacional ?? geral) +
      fi * (faixa.percentualFilme ?? geral) +
      resto * geral) /
      100,
  );
}

export interface EntradaFaixaHorario {
  readonly codigo: string;
  readonly descricao: string;
  readonly tipoHorario: string;
  readonly diaSemana: number | null;
  readonly aplicaFeriado: boolean;
  readonly horaInicio: string | null;
  readonly horaFim: string | null;
  readonly percentual: number;
  readonly percentualHonorario: number | null;
  readonly percentualCustoOperacional?: number | null;
  readonly percentualFilme?: number | null;
  readonly percentualAnestesia?: number | null;
  readonly vigenciaInicio: string;
  readonly vigenciaFim: string | null;
}

const HORA = /^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$/;

/** Confere a faixa de acréscimo antes de gravar (mesmas regras na tela e na API). */
export function validarFaixaHorario(e: EntradaFaixaHorario): Record<string, string> {
  const erros: Record<string, string> = {};
  if (!e.codigo.trim()) erros['codigo'] = 'Informe o código.';
  if (!e.descricao.trim()) erros['descricao'] = 'Informe a descrição.';
  if (!['noturno', 'fim_de_semana', 'feriado', 'apos_horario', 'outro'].includes(e.tipoHorario))
    erros['tipoHorario'] = 'Tipo de horário desconhecido.';
  if (e.diaSemana !== null && (e.diaSemana < 1 || e.diaSemana > 7))
    erros['diaSemana'] = 'O dia vai de 1 (domingo) a 7 (sábado).';
  if ((e.horaInicio === null) !== (e.horaFim === null))
    erros['horaFim'] = 'Informe o início e o fim da faixa, ou nenhum dos dois.';
  if (e.horaInicio !== null && !HORA.test(e.horaInicio)) erros['horaInicio'] = 'Hora inválida.';
  if (e.horaFim !== null && !HORA.test(e.horaFim)) erros['horaFim'] = 'Hora inválida.';
  if ((e.tipoHorario === 'noturno' || e.tipoHorario === 'outro') && e.horaInicio === null)
    erros['horaInicio'] = 'A faixa noturna precisa do horário.';
  if (e.horaInicio !== null && e.horaFim !== null && e.horaInicio === e.horaFim)
    erros['horaFim'] = 'O fim tem de ser diferente do início.';
  if (!(e.percentual > 0) || e.percentual > 300) erros['percentual'] = 'O percentual vai de 0,01 a 300.';
  if (e.percentualHonorario !== null && (e.percentualHonorario < 0 || e.percentualHonorario > 300))
    erros['percentualHonorario'] = 'O percentual do honorário vai de 0 a 300.';
  for (const k of ['percentualCustoOperacional', 'percentualFilme', 'percentualAnestesia'] as const) {
    const v = e[k];
    if (v !== null && v !== undefined && (v < 0 || v > 300)) erros[k] = 'O percentual vai de 0 a 300.';
  }
  if (e.vigenciaFim !== null && e.vigenciaFim < e.vigenciaInicio)
    erros['vigenciaFim'] = 'O fim da vigência é anterior ao início.';
  return erros;
}

// ── Linha 18: acréscimo e desconto na conta ─────────────────────────────────────────────────────────

export type SituacaoAjuste = 'pendente_aprovacao' | 'aprovado' | 'recusado' | 'cancelado';

export interface EntradaAjusteConta {
  readonly tipo: 'acrescimo' | 'desconto';
  readonly forma: 'valor' | 'percentual';
  readonly valor: number | null;
  readonly percentual: number | null;
  readonly justificativa: string;
}

export interface MotivoAjuste {
  readonly tipoAjuste: 'acrescimo' | 'desconto';
  readonly ativo: boolean;
}

export interface ContextoAjuste {
  /** Soma dos itens cobrados da conta. */
  readonly valorItens: number;
  /** Descontos já aprovados ou pendentes (o pendente reserva a margem). */
  readonly descontosEmVigor: number;
  readonly acrescimosEmVigor: number;
}

/** Confere o ajuste e devolve o valor calculado (percentual sobre os itens). */
export function validarAjusteConta(
  e: EntradaAjusteConta,
  motivo: MotivoAjuste | null,
  c: ContextoAjuste,
): { erros: Record<string, string>; valor: number } {
  const erros: Record<string, string> = {};
  if (!motivo) erros['motivoId'] = 'Escolha o motivo.';
  else if (!motivo.ativo) erros['motivoId'] = 'O motivo está inativo.';
  else if (motivo.tipoAjuste !== e.tipo)
    erros['motivoId'] = `O motivo é de ${motivo.tipoAjuste === 'desconto' ? 'desconto' : 'acréscimo'}.`;
  if (e.justificativa.trim().length < 10) erros['justificativa'] = 'Justifique (ao menos 10 letras).';
  let valor = 0;
  if (e.forma === 'percentual') {
    if (e.percentual === null || !(e.percentual > 0) || e.percentual > 100)
      erros['percentual'] = 'O percentual vai de 0,01 a 100.';
    else valor = r2((c.valorItens * e.percentual) / 100);
  } else if (e.valor === null || !(e.valor > 0)) erros['valor'] = 'Informe um valor maior que zero.';
  else valor = r2(e.valor);
  if (!erros['percentual'] && !erros['valor'] && !(valor > 0))
    erros[e.forma === 'percentual' ? 'percentual' : 'valor'] =
      'O ajuste dá zero: a conta não tem itens cobrados.';
  if (
    e.tipo === 'desconto' &&
    valor > 0 &&
    r2(c.descontosEmVigor + valor) > r2(c.valorItens + c.acrescimosEmVigor)
  )
    erros['valor'] = 'O desconto passa do valor da conta.';
  return { erros, valor };
}

/** Quem pode decidir o ajuste: só o pendente e nunca quem pediu (alçada separada de quem lança). */
export function conferirDecisaoAjuste(
  situacao: SituacaoAjuste,
  solicitante: number,
  decisor: number | null,
  decisao: 'aprovar' | 'recusar' | 'cancelar',
  /** A alçada vigente permite que quem pediu aprove o próprio pedido (a faixa de valor continua valendo). */
  permiteAutoaprovacao = false,
): string | null {
  if (situacao !== 'pendente_aprovacao') return 'O ajuste já foi decidido.';
  if (decisor === null) return 'Decisão sem usuário identificado.';
  if (decisao === 'cancelar') return decisor === solicitante ? null : 'Só quem pediu cancela o pedido.';
  if (decisor === solicitante && !(permiteAutoaprovacao && decisao === 'aprovar'))
    return 'Quem pediu o ajuste não pode decidi-lo: peça a outro usuário com a alçada.';
  return null;
}

/** Um nível da alçada de aprovação do ajuste: quem (perfil ou usuário) aprova até que valor. */
export interface NivelAlcadaAjuste {
  readonly id: number;
  readonly nivel: number;
  readonly perfilId: number | null;
  readonly usuarioId: number | null;
  readonly valorMinimo: number;
  /** Nulo: sem teto. */
  readonly valorMaximo: number | null;
  /** Falso: o nível pode ser pulado quando outro nível exigido cobre o valor (padrão: obrigatório). */
  readonly obrigatorio?: boolean;
}

/**
 * Alçada por valor: o decisor só aprova o ajuste se um nível da alçada vigente o cobre (pelo usuário ou por um dos
 * perfis dele) e o valor cabe na faixa do nível. Sem alçada cadastrada no estabelecimento, vale só a separação de
 * quem pede e quem decide (conferirDecisaoAjuste). Recusar não exige alçada de valor: só a permissão de decidir.
 * Devolve o nível que cobre o valor, ou o motivo da recusa.
 */
export function conferirAlcadaDoValor(
  valor: number,
  niveis: readonly NivelAlcadaAjuste[],
  decisor: number,
  perfisDoDecisor: readonly number[],
): { nivel: NivelAlcadaAjuste | null; motivo: string | null } {
  if (!niveis.length) return { nivel: null, motivo: null };
  const meus = niveis.filter(
    (n) =>
      (n.usuarioId !== null && n.usuarioId === decisor) ||
      (n.perfilId !== null && perfisDoDecisor.includes(n.perfilId)),
  );
  if (!meus.length)
    return { nivel: null, motivo: 'O seu cargo não está na alçada de aprovação de ajustes da conta.' };
  const cobre = meus
    .filter((n) => valor >= n.valorMinimo && (n.valorMaximo === null || valor <= n.valorMaximo))
    .sort((a, b) => a.nivel - b.nivel)[0];
  if (cobre) return { nivel: cobre, motivo: null };
  const teto = Math.max(...meus.map((n) => n.valorMaximo ?? Number.POSITIVE_INFINITY));
  return {
    nivel: null,
    motivo: `O ajuste de ${valor.toFixed(2)} passa a sua alçada (até ${teto.toFixed(2)}): peça a quem tem alçada maior.`,
  };
}

/** Regra da alçada vigente: níveis um após o outro (série) ou em qualquer ordem (paralelo). */
export interface RegraAlcadaAjuste {
  readonly modo: 'serie' | 'paralelo';
  readonly permiteAutoaprovacao: boolean;
}

/** Uma aprovação já gravada no pedido: o nível e quem aprovou. */
export interface AprovacaoDoNivel {
  readonly nivel: number;
  readonly usuarioId: number;
}

/**
 * Alçada com vários níveis: os níveis exigidos são os que têm uma faixa que contém o valor (um nível cuja faixa não
 * alcança o valor fica de fora; o não obrigatório também, se houver um obrigatório). Em série, só o primeiro nível
 * que falta pode decidir; em paralelo, qualquer um que falte. A mesma pessoa não aprova dois níveis do mesmo pedido.
 * O ajuste só fica aprovado quando o último nível exigido aprova (`conclui`); antes disso o pedido avança de nível.
 */
export function etapaDaAlcada(
  valor: number,
  niveis: readonly NivelAlcadaAjuste[],
  regra: RegraAlcadaAjuste,
  aprovacoes: readonly AprovacaoDoNivel[],
  decisor: number,
  perfisDoDecisor: readonly number[],
): {
  nivel: NivelAlcadaAjuste | null;
  motivo: string | null;
  conclui: boolean;
  faltam: readonly number[];
} {
  if (!niveis.length) return { nivel: null, motivo: null, conclui: true, faltam: [] };
  const contem = (n: NivelAlcadaAjuste) =>
    valor >= n.valorMinimo && (n.valorMaximo === null || valor <= n.valorMaximo);
  const comFaixa = niveis.filter(contem);
  if (!comFaixa.length) {
    const teto = Math.max(...niveis.map((n) => n.valorMaximo ?? Number.POSITIVE_INFINITY));
    return {
      nivel: null,
      motivo: `O ajuste de ${valor.toFixed(2)} passa a alçada cadastrada (até ${teto.toFixed(2)}): ninguém o aprova.`,
      conclui: false,
      faltam: [],
    };
  }
  const obrigatorios = comFaixa.filter((n) => n.obrigatorio !== false);
  const exigidos = [...new Set((obrigatorios.length ? obrigatorios : comFaixa).map((n) => n.nivel))].sort(
    (a, b) => a - b,
  );
  const aprovados = new Set(aprovacoes.map((a) => a.nivel));
  const faltam = exigidos.filter((x) => !aprovados.has(x));
  const decide = (n: NivelAlcadaAjuste) =>
    (n.usuarioId !== null && n.usuarioId === decisor) ||
    (n.perfilId !== null && perfisDoDecisor.includes(n.perfilId));
  if (aprovacoes.some((a) => a.usuarioId === decisor))
    return {
      nivel: null,
      motivo: 'Você já aprovou um nível deste pedido: o próximo nível é de outra pessoa.',
      conclui: false,
      faltam,
    };
  const podem = regra.modo === 'serie' ? faltam.slice(0, 1) : faltam;
  const nivel =
    comFaixa.filter((n) => podem.includes(n.nivel) && decide(n)).sort((a, b) => a.nivel - b.nivel)[0] ?? null;
  if (!nivel) {
    const meus = niveis.filter(decide);
    const motivo = !meus.length
      ? 'O seu cargo não está na alçada de aprovação de ajustes da conta.'
      : regra.modo === 'serie' && faltam.length
        ? `O pedido está no nível ${faltam[0]} da alçada: o seu cargo não decide esse nível para este valor.`
        : `O ajuste de ${valor.toFixed(2)} não cabe na sua faixa da alçada: peça a quem tem a alçada desse valor.`;
    return { nivel: null, motivo, conclui: false, faltam };
  }
  return { nivel, motivo: null, conclui: faltam.length === 1, faltam };
}

/** Totais de acréscimo e desconto da conta: só os ajustes aprovados mudam o valor. */
export function totaisDosAjustes(ajustes: readonly { tipo: string; situacao: string; valor: number }[]): {
  acrescimo: number;
  desconto: number;
} {
  let acrescimo = 0;
  let desconto = 0;
  for (const a of ajustes)
    if (a.situacao === 'aprovado') {
      if (a.tipo === 'acrescimo') acrescimo += a.valor;
      else desconto += a.valor;
    }
  return { acrescimo: r2(acrescimo), desconto: r2(desconto) };
}

// ── Linha 20: pacote na conta ──────────────────────────────────────────────────────────────────────

export interface VersaoPacote {
  readonly id: number;
  readonly numero: number;
  readonly vigenciaInicio: string;
  readonly vigenciaFim: string | null;
  readonly valor: number | null;
}

/** A versão do pacote vigente na data (a de maior número entre as que cobrem a data). */
export function versaoVigente(versoes: readonly VersaoPacote[], data: string): VersaoPacote | null {
  const d = data.slice(0, 10);
  return (
    [...versoes]
      .filter((v) => v.vigenciaInicio <= d && (v.vigenciaFim === null || v.vigenciaFim >= d))
      .sort((a, b) => b.numero - a.numero)[0] ?? null
  );
}

/** Nova versão: começa depois da vigente e a fecha na véspera. */
export function validarNovaVersao(
  versoes: readonly VersaoPacote[],
  inicio: string,
  valor: number | null,
): Record<string, string> {
  const erros: Record<string, string> = {};
  if (!/^\d{4}-\d{2}-\d{2}$/.test(inicio)) erros['vigenciaInicio'] = 'Data inválida.';
  const ultima = [...versoes].sort((a, b) => b.numero - a.numero)[0];
  if (ultima && inicio <= ultima.vigenciaInicio)
    erros['vigenciaInicio'] =
      `A nova versão começa depois de ${ultima.vigenciaInicio.split('-').reverse().join('/')} (início da versão ${ultima.numero}).`;
  if (valor !== null && valor < 0) erros['valor'] = 'O valor não pode ser negativo.';
  return erros;
}

export const vespera = (d: string): string => {
  const [a, m, dd] = d.split('-').map(Number);
  return new Date(Date.UTC(a!, m! - 1, dd! - 1)).toISOString().slice(0, 10);
};

export interface RegraInclusao {
  readonly itemId: number | null;
  readonly grupoId: number | null;
  readonly setorId: number | null;
  readonly quantidadeLimite: number | null;
}
export interface RegraExcecao {
  readonly itemId: number | null;
  readonly grupoId: number | null;
  readonly setorId: number | null;
  readonly categoriaAcomodacaoId: number | null;
  readonly efeito: 'cobrar_a_parte' | 'descaracteriza';
}
export interface ItemParaPacote {
  readonly id: number;
  readonly itemId: number;
  readonly grupoId: number | null;
  readonly setorId: number | null;
  readonly quantidade: number;
  readonly valor: number;
}
export type Classe = 'incluso' | 'a_parte' | 'descaracteriza';

/** Composição do pacote (inclusões, exceções, tetos e diárias), como a API lê e como o retrato da versão guarda. */
export interface ComposicaoPacote<I = RegraInclusao, E = RegraExcecao, T = TetoPacote, D = unknown> {
  readonly inclusoes: readonly I[];
  readonly excecoes: readonly E[];
  readonly tetos: readonly T[];
  readonly diarias: readonly D[];
}

/**
 * A composição que governa a conta: a versão já encerrada (com sucessora) vale pelo retrato guardado ao encerrar; a
 * versão aberta vale pela composição atual. Retrato ilegível ou ausente: a composição atual.
 */
export function composicaoDaVersao<C extends ComposicaoPacote<unknown, unknown, unknown, unknown>>(
  versao: { vigenciaFim: string | null } | null,
  retrato: unknown,
  atual: C,
): C {
  if (!versao || versao.vigenciaFim === null || retrato === null || retrato === undefined) return atual;
  let r: unknown = retrato;
  if (typeof r === 'string')
    try {
      r = JSON.parse(r);
    } catch {
      return atual;
    }
  const o = r as Partial<C> | null;
  if (!o || !Array.isArray(o.inclusoes) || !Array.isArray(o.excecoes)) return atual;
  return {
    ...atual,
    inclusoes: o.inclusoes,
    excecoes: o.excecoes,
    tetos: Array.isArray(o.tetos) ? o.tetos : atual.tetos,
    diarias: Array.isArray(o.diarias) ? o.diarias : atual.diarias,
  };
}

const casa = (
  r: { itemId: number | null; grupoId: number | null; setorId: number | null },
  i: ItemParaPacote,
) =>
  (r.itemId !== null ? r.itemId === i.itemId : r.grupoId !== null && r.grupoId === i.grupoId) &&
  (r.setorId === null || r.setorId === i.setorId);

/**
 * Classifica os itens da conta frente ao pacote: exceção vence inclusão; o item incluso por regra com limite cobre a
 * quantidade até o limite (o resto vai à parte); sem regra que o inclua, vai à parte. Pacote sem nenhuma inclusão
 * cadastrada cobre tudo o que não é exceção (pacote "fechado").
 */
export function classificarItens(
  itens: readonly ItemParaPacote[],
  inclusoes: readonly RegraInclusao[],
  excecoes: readonly RegraExcecao[],
  categoriaAcomodacaoId: number | null,
): Map<number, Classe> {
  const usado = new Map<RegraInclusao, number>();
  const r = new Map<number, Classe>();
  for (const i of [...itens].sort((a, b) => a.id - b.id)) {
    const ex = excecoes.find(
      (x) =>
        casa(x, i) && (x.categoriaAcomodacaoId === null || x.categoriaAcomodacaoId === categoriaAcomodacaoId),
    );
    if (ex) {
      r.set(i.id, ex.efeito === 'descaracteriza' ? 'descaracteriza' : 'a_parte');
      continue;
    }
    if (!inclusoes.length) {
      r.set(i.id, 'incluso');
      continue;
    }
    const inc = inclusoes.find((x) => casa(x, i));
    if (!inc) {
      r.set(i.id, 'a_parte');
      continue;
    }
    const ja = usado.get(inc) ?? 0;
    if (inc.quantidadeLimite !== null && ja + i.quantidade > inc.quantidadeLimite) {
      r.set(i.id, 'a_parte');
      continue;
    }
    usado.set(inc, ja + i.quantidade);
    r.set(i.id, 'incluso');
  }
  return r;
}

/** A parte de cada item que fica no pacote: a classe e a quantidade inclusa (menor que a lançada quando passa do limite). */
export interface PartilhaItem {
  readonly classe: Classe;
  readonly quantidadeInclusa: number;
}

/**
 * Como `classificarItens`, mas o item que passa do limite de inclusão é partido: a quantidade que ainda cabe no limite
 * fica inclusa (classe "incluso" com `quantidadeInclusa` menor que a lançada) e só o resto vai à parte. O item que não
 * cabe em nada vai inteiro à parte. Ordem: a do lançamento (id), para a partilha ser estável entre as aplicações.
 */
export function partilharItens(
  itens: readonly ItemParaPacote[],
  inclusoes: readonly RegraInclusao[],
  excecoes: readonly RegraExcecao[],
  categoriaAcomodacaoId: number | null,
): Map<number, PartilhaItem> {
  const usado = new Map<RegraInclusao, number>();
  const r = new Map<number, PartilhaItem>();
  for (const i of [...itens].sort((a, b) => a.id - b.id)) {
    const ex = excecoes.find(
      (x) =>
        casa(x, i) && (x.categoriaAcomodacaoId === null || x.categoriaAcomodacaoId === categoriaAcomodacaoId),
    );
    if (ex) {
      r.set(i.id, {
        classe: ex.efeito === 'descaracteriza' ? 'descaracteriza' : 'a_parte',
        quantidadeInclusa: 0,
      });
      continue;
    }
    if (!inclusoes.length) {
      r.set(i.id, { classe: 'incluso', quantidadeInclusa: i.quantidade });
      continue;
    }
    const inc = inclusoes.find((x) => casa(x, i));
    if (!inc) {
      r.set(i.id, { classe: 'a_parte', quantidadeInclusa: 0 });
      continue;
    }
    const ja = usado.get(inc) ?? 0;
    const cabe =
      inc.quantidadeLimite === null
        ? i.quantidade
        : Math.max(0, Math.min(i.quantidade, r4(inc.quantidadeLimite - ja)));
    if (cabe <= 0) {
      r.set(i.id, { classe: 'a_parte', quantidadeInclusa: 0 });
      continue;
    }
    usado.set(inc, r4(ja + cabe));
    r.set(i.id, { classe: 'incluso', quantidadeInclusa: cabe });
  }
  return r;
}
const r4 = (v: number) => Math.round(v * 10_000) / 10_000;

/** As classes de uma partilha (o item partido conta como incluso: a parte cobrada vira outro lançamento). */
export const classesDaPartilha = (p: ReadonlyMap<number, PartilhaItem>): Map<number, Classe> =>
  new Map([...p].map(([k, v]) => [k, v.classe]));

export interface TetoPacote {
  readonly id: number;
  readonly grupoId: number | null;
  readonly diasTeto: number | null;
  readonly quantidadeTeto: number | null;
  readonly valorTeto: number | null;
  readonly descaracteriza: boolean;
}
export interface AlertaPacote {
  readonly tipo: 'teto' | 'excecao' | 'diarias';
  readonly descaracteriza: boolean;
  readonly mensagem: string;
  /** Diárias além das incluídas: a proposta de lançamento pelo item e valor da composição (quando cadastrados). */
  readonly proposta?: { itemId: number | null; quantidade: number; valorUnitario: number | null };
}
export interface DiariaAdicional {
  readonly itemId: number | null;
  readonly valor: number | null;
}

/** Confere os tetos e as exceções que descaracterizam: devolve alertas, nunca descaracteriza sozinho. */
export function alertasDoPacote(
  itens: readonly ItemParaPacote[],
  classes: ReadonlyMap<number, Classe>,
  tetos: readonly TetoPacote[],
  dias: number,
  diariasIncluidas: number | null,
  adicional: DiariaAdicional | null = null,
  /** Diárias além das incluídas que a apuração da conta já lançou à parte. */
  diariasLancadas = 0,
): AlertaPacote[] {
  const a: AlertaPacote[] = [];
  const inclusos = itens.filter((i) => classes.get(i.id) === 'incluso');
  for (const t of tetos) {
    const doGrupo = t.grupoId === null ? inclusos : inclusos.filter((i) => i.grupoId === t.grupoId);
    const alvo = t.grupoId === null ? 'do pacote' : `do grupo ${t.grupoId}`;
    if (t.diasTeto !== null && dias > t.diasTeto)
      a.push({
        tipo: 'teto',
        descaracteriza: t.descaracteriza,
        mensagem: `Permanência de ${dias} dias passa o teto de ${t.diasTeto} dias ${alvo}.`,
      });
    const q = doGrupo.reduce((s, i) => s + i.quantidade, 0);
    if (t.quantidadeTeto !== null && q > t.quantidadeTeto)
      a.push({
        tipo: 'teto',
        descaracteriza: t.descaracteriza,
        mensagem: `Quantidade ${q} passa o teto de ${t.quantidadeTeto} ${alvo}.`,
      });
    const v = r2(doGrupo.reduce((s, i) => s + i.valor, 0));
    if (t.valorTeto !== null && v > t.valorTeto)
      a.push({
        tipo: 'teto',
        descaracteriza: t.descaracteriza,
        mensagem: `Consumo de ${v.toFixed(2)} passa o teto de ${t.valorTeto.toFixed(2)} ${alvo}.`,
      });
  }
  const d = itens.filter((i) => classes.get(i.id) === 'descaracteriza').length;
  if (d)
    a.push({
      tipo: 'excecao',
      descaracteriza: true,
      mensagem: `${d} item(ns) lançado(s) descaracterizam o pacote pela exceção cadastrada.`,
    });
  if (diariasIncluidas !== null && dias > diariasIncluidas) {
    const alem = dias - diariasIncluidas;
    const falta = Math.max(0, alem - diariasLancadas);
    const cada = adicional?.valor != null ? ` a ${adicional.valor.toFixed(2)} cada` : '';
    a.push({
      tipo: 'diarias',
      descaracteriza: false,
      mensagem:
        falta === 0
          ? `${alem} diária(s) além das ${diariasIncluidas} incluídas: já lançada(s) à parte${cada}.`
          : `${diariasLancadas ? `${diariasLancadas} de ` : ''}${alem} diária(s) além das ${diariasIncluidas} incluídas: ` +
            `cobradas à parte${cada}.`,
      ...(adicional && falta > 0
        ? { proposta: { itemId: adicional.itemId, quantidade: falta, valorUnitario: adicional.valor } }
        : {}),
    });
  }
  return a;
}

/** Dias de permanência entre o início e o fim (ou a data de referência), contando o dia de entrada. */
export function diasDePermanenciaPacote(inicio: string, fim: string): number {
  const a = Date.parse(`${inicio.slice(0, 10)}T00:00:00Z`);
  const b = Date.parse(`${fim.slice(0, 10)}T00:00:00Z`);
  return Math.max(1, Math.round((b - a) / 86_400_000) + (b > a ? 0 : 1));
}
