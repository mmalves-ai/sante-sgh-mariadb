// P10-08a (08-SGO L98, C2-116): a coparticipação e a franquia lançadas a partir da conta médica recebida.
// Regra de negócio pura (sem banco): quais eventos da conta analisada viram cobrança ao beneficiário, com o escopo do
// evento (procedimento, grupo, tipo de guia, regime) para a regra mais específica, o que já foi lançado (idempotência
// por conta: a chave do evento é a do item para a coparticipação e a da guia para a franquia), o destino de cada
// cálculo e o evento do consumo do limite de utilização de cada guia. Sem dado presumido: o critério que a conta não
// traz fica nulo (só a regra que não o exige casa), e a guia sem beneficiário identificado não gera cobrança.
import type { CalculoCoparticipacao } from './coparticipacao.js';
import type { EventoCoparticipacao } from './regra-coparticipacao.js';

/** A conta só gera cobrança ao beneficiário depois da análise (liberada ou já paga ao prestador). */
export const SITUACOES_CONTA_COBRAVEL = ['analisada', 'paga'] as const;

export type TipoCobrancaConta = 'coparticipacao' | 'franquia';

/** Um item da conta como a porta o lê (valores em reais; nulo: a conta não informa). */
export interface ItemContaCobranca {
  readonly item: number;
  readonly guia: number;
  readonly descricao: string;
  readonly data: string;
  readonly apresentado: number;
  readonly glosado: number;
  /** O liberado gravado na análise; nulo: o liberado é o apresentado menos o glosado. */
  readonly liberado: number | null;
  /** O procedimento do cadastro (item faturável) do código do item, quando um só casa; senão nulo. */
  readonly procedimento: number | null;
  /** O grupo de procedimento da operadora do item, quando o cadastro o liga; senão nulo. */
  readonly grupo: number | null;
}

/** Uma guia da conta como a porta a lê. */
export interface GuiaContaCobranca {
  readonly guia: number;
  readonly numero: string;
  /** Nulo: a carteirinha não foi identificada (a guia não gera cobrança). */
  readonly beneficiario: number | null;
  readonly contrato: number | null;
  /**
   * A contratação do produto do contrato (decide o pagador); nula: o cadastro não a classifica, e a guia não gera
   * cobrança (vai para os ignorados com o motivo, sem presumir individual).
   */
  readonly contratacao: ContratacaoCobranca | null;
  /** O titular do beneficiário no contrato (nulo: o próprio beneficiário é o titular). */
  readonly titular: number | null;
  readonly tipoGuia: number | null;
  readonly regime: number | null;
  readonly prestador: number | null;
  readonly inicio: string;
  readonly fim: string;
  /** A guia é de internação (resumo de internação): a franquia considera os dias internados. */
  readonly internacao: boolean;
}

/** A contratação do produto do plano, que decide quem paga a cobrança. */
export type ContratacaoCobranca = 'individual_familiar' | 'coletivo_empresarial' | 'coletivo_adesao';

/**
 * O pagador da cobrança da guia: no contrato individual ou familiar, o titular (o próprio beneficiário quando é ele o
 * titular); no coletivo, nulo (a cobrança vai à fatura do contrato, como no lançamento comum).
 */
export function pagadorDaCobranca(
  contratacao: ContratacaoCobranca,
  beneficiario: number,
  titular: number | null,
): number | null {
  return contratacao === 'individual_familiar' ? (titular ?? beneficiario) : null;
}

/** Um evento da conta a cobrar do beneficiário. */
export interface EventoCobrancaConta {
  readonly tipo: TipoCobrancaConta;
  readonly chave: string;
  readonly guia: number;
  readonly item: number | null;
  readonly beneficiario: number;
  readonly contrato: number;
  /** Quem paga (pagadorDaCobranca): o titular no contrato individual ou familiar; nulo no coletivo. */
  readonly pagador: number | null;
  readonly data: string;
  readonly valor: number;
  readonly descricao: string;
  readonly escopo: EventoCoparticipacao;
  readonly diasInternacao: number | null;
}

export type MotivoIgnorado = 'sem-beneficiario' | 'contratacao-nao-classificada' | 'sem-valor-liberado';

export interface PlanoCobrancaConta {
  readonly eventos: readonly EventoCobrancaConta[];
  /** Eventos que já têm lançamento (a análise repetida não lança de novo). */
  readonly jaLancados: number;
  readonly ignorados: readonly {
    readonly guia: number;
    readonly item: number | null;
    readonly motivo: MotivoIgnorado;
  }[];
}

const centavos = (v: number) => Math.round(v * 100);
const reais = (c: number) => c / 100;

/** A chave do evento na conta (a mesma da coluna única do lançamento no banco). */
export function chaveEventoConta(tipo: TipoCobrancaConta, guia: number, item: number | null): string {
  return item !== null ? `${tipo}:i${item}` : `${tipo}:g${guia}`;
}

/** O liberado do item: o gravado na análise, senão o apresentado menos o glosado (nunca negativo), em reais. */
export function liberadoDoItem(i: Pick<ItemContaCobranca, 'apresentado' | 'glosado' | 'liberado'>): number {
  const c = i.liberado !== null ? centavos(i.liberado) : centavos(i.apresentado) - centavos(i.glosado);
  return reais(Math.max(0, c));
}

/** Os dias internados da guia (a data de saída menos a de entrada; a mesma data conta 1 dia). */
export function diasDeInternacao(inicio: string, fim: string): number {
  const d = (Date.parse(`${fim}T00:00:00Z`) - Date.parse(`${inicio}T00:00:00Z`)) / 86_400_000;
  return Number.isFinite(d) && d >= 1 ? Math.round(d) : 1;
}

/** A recusa do lançamento pela situação da conta (vazia: pode lançar). */
export function problemasDaContaParaCobranca(situacao: string): 'conta-nao-analisada'[] {
  return (SITUACOES_CONTA_COBRAVEL as readonly string[]).includes(situacao) ? [] : ['conta-nao-analisada'];
}

/**
 * O plano de lançamento da conta: a coparticipação de cada item com valor liberado e a franquia de cada guia (sobre a
 * soma liberada dos itens), da guia com beneficiário e contrato identificados e com a contratação do produto
 * classificada (sem ela, o pagador seria presumido: a guia vai para os ignorados); o evento que já tem lançamento (pela
 * chave) sai do plano e conta em `jaLancados`.
 */
export function planoCobrancaDaConta(
  guias: readonly GuiaContaCobranca[],
  itens: readonly ItemContaCobranca[],
  lancadas: ReadonlySet<string>,
): PlanoCobrancaConta {
  const eventos: EventoCobrancaConta[] = [];
  const ignorados: { guia: number; item: number | null; motivo: MotivoIgnorado }[] = [];
  let jaLancados = 0;
  const ordenadas = [...guias].sort((a, b) => a.guia - b.guia);
  for (const g of ordenadas) {
    const daGuia = itens.filter((i) => i.guia === g.guia).sort((a, b) => a.item - b.item);
    if (g.beneficiario === null || g.contrato === null) {
      ignorados.push({ guia: g.guia, item: null, motivo: 'sem-beneficiario' });
      continue;
    }
    if (g.contratacao === null) {
      ignorados.push({ guia: g.guia, item: null, motivo: 'contratacao-nao-classificada' });
      continue;
    }
    const base = {
      guia: g.guia,
      beneficiario: g.beneficiario,
      contrato: g.contrato,
      pagador: pagadorDaCobranca(g.contratacao, g.beneficiario, g.titular),
    };
    let somaGuia = 0;
    for (const i of daGuia) {
      const valor = liberadoDoItem(i);
      if (valor <= 0) {
        ignorados.push({ guia: g.guia, item: i.item, motivo: 'sem-valor-liberado' });
        continue;
      }
      somaGuia += centavos(valor);
      const chave = chaveEventoConta('coparticipacao', g.guia, i.item);
      if (lancadas.has(chave)) {
        jaLancados += 1;
        continue;
      }
      eventos.push({
        ...base,
        tipo: 'coparticipacao',
        chave,
        item: i.item,
        data: i.data,
        valor,
        descricao: `Guia ${g.numero}: ${i.descricao}`.slice(0, 200),
        escopo: { procedimento: i.procedimento, grupo: i.grupo, tipoGuia: g.tipoGuia, regime: g.regime },
        diasInternacao: null,
      });
    }
    if (somaGuia <= 0) continue;
    const chave = chaveEventoConta('franquia', g.guia, null);
    if (lancadas.has(chave)) {
      jaLancados += 1;
      continue;
    }
    eventos.push({
      ...base,
      tipo: 'franquia',
      chave,
      item: null,
      data: g.inicio,
      valor: reais(somaGuia),
      descricao: `Guia ${g.numero}`.slice(0, 200),
      escopo: { procedimento: null, grupo: null, tipoGuia: g.tipoGuia, regime: g.regime },
      diasInternacao: g.internacao ? diasDeInternacao(g.inicio, g.fim) : null,
    });
  }
  return { eventos, jaLancados, ignorados };
}

/**
 * O destino do cálculo da coparticipação de um evento da conta:
 *   - 'lancar': a cobrança sai com o valor (com o teto que o reduziu, se algum);
 *   - 'teto': o teto do mês ou do ano já foi atingido: o evento fica registrado com valor cobrado zero (não se lança
 *     de novo na repetição);
 *   - 'sem-regra' e 'zero': nada a cobrar; nada se grava (uma regra cadastrada depois vale na próxima análise).
 */
export function destinoDaCoparticipacao(c: CalculoCoparticipacao): 'lancar' | 'teto' | 'sem-regra' | 'zero' {
  if (c.valor === null) return 'sem-regra';
  if (c.calculado !== null && c.calculado <= 0) return 'zero';
  return c.valor <= 0 ? 'teto' : 'lancar';
}

/** O evento do consumo do limite de utilização da guia (um por guia: o consumo é idempotente pela guia). */
export interface ConsumoDaGuia {
  readonly beneficiario: number;
  readonly data: string;
  readonly procedimento: number | null;
  readonly grupo: number | null;
  readonly especialidade: null;
  readonly grupoCarencia: null;
  readonly prestador: number | null;
  readonly quantidade: number;
  readonly valor: number;
  readonly descricao: string;
  readonly guiaContaRecebida: number;
  readonly pedidoAutorizacao: null;
}

/**
 * O consumo do limite de cada guia com beneficiário e valor liberado: quantidade 1 (um atendimento) e o valor liberado
 * da guia; o procedimento e o grupo só quando todos os itens liberados da guia têm o mesmo (senão nulo, sem presumir).
 */
export function consumosDaConta(
  guias: readonly GuiaContaCobranca[],
  itens: readonly ItemContaCobranca[],
): ConsumoDaGuia[] {
  const unico = (vs: (number | null)[]) => {
    const s = new Set(vs);
    return s.size === 1 ? ([...s][0] ?? null) : null;
  };
  const r: ConsumoDaGuia[] = [];
  for (const g of [...guias].sort((a, b) => a.guia - b.guia)) {
    if (g.beneficiario === null) continue;
    const liberados = itens.filter((i) => i.guia === g.guia && liberadoDoItem(i) > 0);
    const valor = reais(liberados.reduce((s, i) => s + centavos(liberadoDoItem(i)), 0));
    if (valor <= 0) continue;
    r.push({
      beneficiario: g.beneficiario,
      data: g.inicio,
      procedimento: unico(liberados.map((i) => i.procedimento)),
      grupo: unico(liberados.map((i) => i.grupo)),
      especialidade: null,
      grupoCarencia: null,
      prestador: g.prestador,
      quantidade: 1,
      valor,
      descricao: `Conta médica, guia ${g.numero}`.slice(0, 150),
      guiaContaRecebida: g.guia,
      pedidoAutorizacao: null,
    });
  }
  return r;
}
