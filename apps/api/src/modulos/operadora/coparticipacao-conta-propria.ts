// Porta própria do lançamento da coparticipação e da franquia a partir da conta médica recebida (P10-08a, 08-SGO L98,
// C2-116) sobre o banco do cliente. Numa transação só, com o lote da conta travado (a análise repetida ou simultânea
// espera e não lança de novo):
//   - lê a conta analisada do estabelecimento da sessão (lote_conta_recebida), as guias e os itens com o escopo do evento:
//     tipo de guia (guia_conta_recebida.tipo_guia_plano_id), regime (o regime contratado do prestador executante, ou do
//     que cobra), procedimento (o item faturável do termo do item, quando um só casa); o grupo de procedimento da
//     operadora não tem ligação com o item no cadastro e fica nulo (só a regra sem grupo casa; sem presumir);
//   - monta o plano pelo domínio (planoCobrancaDaConta: o que já tem lançamento sai pela chave do evento);
//   - para cada evento, a regra e o cálculo são os do lançamento comum da cobrança (o gravador da porta da cobrança:
//     coparticipacaoTravada/franquiaTravada, calcularCoparticipacao/calcularFranquia, incluir) e o lançamento fica em
//     lancamento_coparticipacao com a guia, o item, a regra, os valores e o item da fatura (UNIQUE pela chave do evento).
// O consumo do limite de utilização é da porta do limite (limites-utilizacao-propria.ts), chamado pelo controller depois.
import {
  calcularCoparticipacao,
  calcularFranquia,
  destinoDaCoparticipacao,
  type ContratacaoCobranca,
  type GuiaContaCobranca,
  type ItemContaCobranca,
  planoCobrancaDaConta,
  type PlanoCobrancaConta,
  problemasDaContaParaCobranca,
} from '@sgh/dominio-operadora';
import { recusa, type TxOperacao } from '@sgh/nucleo';
import type { ContextoPorta } from '../cadastro/porta.js';
import type { RegistroTrilhaTela } from '../cadastro/tipos.js';
import {
  BasePortaOperadoraPropria,
  data,
  inexistente,
  num,
  numOuNulo,
  primeiroDia,
  txt,
} from './apoio-porta-propria.js';
import type { GravadorCobranca } from './cobranca-porta.js';
import type { ContextoGravacaoOperadora } from './contexto-gravacao.js';
import { CONTRATACAO, PortaCobrancaOperadoraPropria, TABELAS_COBRANCA } from './cobranca-porta-propria.js';

export const PORTA_COPARTICIPACAO_CONTA = Symbol('PORTA_COPARTICIPACAO_CONTA_OPERADORA');
export const TABELAS_COPARTICIPACAO_CONTA = [...TABELAS_COBRANCA, 'lancamento_coparticipacao'] as const;

export interface LancarDaContaEntrada {
  readonly conta: number;
  /** Competência da cobrança (AAAA-MM). */
  readonly competencia: string;
  /** Vencimento da cobrança (AAAA-MM-DD). */
  readonly vencimento: string;
  readonly por: string;
}

export interface LancamentoDaConta {
  readonly tipo: 'coparticipacao' | 'franquia';
  readonly guia: number;
  readonly item: number | null;
  readonly beneficiario: number;
  readonly valorEvento: number;
  readonly cobrado: number;
  /** A cobrança gerada (nula quando o teto já foi atingido e nada se cobrou). */
  readonly cobranca: number | null;
  readonly limitadoPor: string | null;
}

export interface ResultadoLancamentoConta {
  readonly id: number;
  readonly versao: number;
  readonly lancados: LancamentoDaConta[];
  readonly semRegra: number;
  readonly jaLancados: number;
  readonly ignorados: PlanoCobrancaConta['ignorados'];
  /** As guias e os itens lidos da conta (o controller monta o consumo do limite com eles). */
  readonly guias: GuiaContaCobranca[];
  readonly itens: ItemContaCobranca[];
}

/** O gravador da cobrança sobre a mesma transação (a regra, o cálculo e a fatura do lançamento comum). */
class CobrancaNaTransacao extends PortaCobrancaOperadoraPropria {
  gravadorDe(tx: TxOperacao): GravadorCobranca {
    return this.gravador(tx);
  }
}

interface GravadorContaCobranca {
  readonly tx: TxOperacao;
  readonly est: number;
  readonly cobranca: GravadorCobranca;
}

const valor = (v: unknown) => Math.round(num(v) * 100) / 100;

export class PortaCoparticipacaoContaPropria extends BasePortaOperadoraPropria<GravadorContaCobranca> {
  private readonly cobrancaTx: CobrancaNaTransacao;

  constructor(nucleo: ConstructorParameters<typeof PortaCobrancaOperadoraPropria>[0], cliente: string) {
    super(nucleo, cliente, 'operadora.coparticipacao_conta', TABELAS_COPARTICIPACAO_CONTA);
    this.cobrancaTx = new CobrancaNaTransacao(nucleo, cliente);
  }

  protected gravador(tx: TxOperacao): GravadorContaCobranca {
    return { tx, est: tx.contexto.estabelecimento ?? 0, cobranca: this.cobrancaTx.gravadorDe(tx) };
  }

  /** Os lançamentos já feitos a partir da conta (leitura da tela e da conferência). */
  lancamentos(c: ContextoPorta, conta: number): Promise<Record<string, unknown>[]> {
    return this.ler(c, (l) =>
      l.consultar(
        `SELECT lc.id, lc.tipo_cobranca, lc.guia_conta_recebida_id, lc.guia_conta_recebida_item_id,
                lc.beneficiario_plano_id, lc.valor_base, lc.valor_calculado, lc.valor_cobrado, lc.teto_aplicado,
                lc.situacao, lc.fatura_plano_item_id
           FROM lancamento_coparticipacao lc
           JOIN guia_conta_recebida g ON g.id = lc.guia_conta_recebida_id
          WHERE g.lote_conta_recebida_id = ? AND lc.estabelecimento_id = ? AND lc.excluido_em IS NULL
          ORDER BY lc.id`,
        [conta, c.estabelecimento],
        { teto: 5000 },
      ),
    );
  }

  /** O lançamento da conta numa transação (idempotente pela chave do evento). */
  lancarDaConta(
    c: ContextoGravacaoOperadora,
    e: LancarDaContaEntrada,
    trilha: (r: ResultadoLancamentoConta) => RegistroTrilhaTela,
  ): Promise<ResultadoLancamentoConta> {
    return this.gravar(c, trilha, (g) => lancar(g, e));
  }
}

async function lerConta(
  g: GravadorContaCobranca,
  conta: number,
): Promise<{ guias: GuiaContaCobranca[]; itens: ItemContaCobranca[]; cobranca: Map<number, DaGuia> }> {
  const { tx, est } = g;
  // O lote travado serializa as análises da mesma conta: a segunda lê o que a primeira gravou.
  const [lote] = await tx.consultarParaAtualizar(
    'SELECT id, situacao, tipo_guia FROM lote_conta_recebida WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
    [conta, est],
    { teto: 1 },
  );
  if (!lote) throw inexistente('A conta médica');
  const [problema] = problemasDaContaParaCobranca(txt(lote['situacao']));
  if (problema)
    throw recusa(problema, 'A coparticipação e a franquia só são lançadas da conta médica analisada.');
  const internacao = txt(lote['tipo_guia']) === 'resumo_internacao';
  const linhasGuias = await tx.consultar(
    `SELECT g.id, g.numero_guia_prestador, g.beneficiario_plano_id, b.contrato_plano_id, g.tipo_guia_plano_id,
            COALESCE(g.executante_prestador_rede_id, g.prestador_rede_id) AS prestador, p.regime_atendimento_rede_id,
            DATE(g.inicio_atendimento) AS inicio, DATE(g.fim_atendimento) AS fim,
            b.titular_beneficiario_plano_id AS titular, k.operadora_saude_id, pp.tipo_contratacao
       FROM guia_conta_recebida g
       LEFT JOIN beneficiario_plano b ON b.id = g.beneficiario_plano_id AND b.excluido_em IS NULL
       LEFT JOIN contrato_plano k ON k.id = b.contrato_plano_id AND k.estabelecimento_id = g.estabelecimento_id
       LEFT JOIN produto_plano pp ON pp.id = k.produto_plano_id
       LEFT JOIN prestador_rede p ON p.id = COALESCE(g.executante_prestador_rede_id, g.prestador_rede_id)
      WHERE g.lote_conta_recebida_id = ? AND g.estabelecimento_id = ? AND g.excluido_em IS NULL
      ORDER BY g.id`,
    [conta, est],
    { teto: 5000 },
  );
  // A operadora do contrato; o pagador sai do plano do domínio (pagadorDaCobranca), pela contratação classificada.
  const cobranca = new Map<number, DaGuia>(
    linhasGuias.map((x) => [num(x['id']), { operadora: num(x['operadora_saude_id']) }]),
  );
  const guias: GuiaContaCobranca[] = linhasGuias.map((x) => ({
    guia: num(x['id']),
    // Sem o contrato no estabelecimento da sessão, a guia não gera cobrança (escopo por estabelecimento).
    contrato: x['operadora_saude_id'] == null ? null : numOuNulo(x['contrato_plano_id']),
    // A contratação não classificada fica nula: a guia vai para os ignorados (nunca presumida individual).
    contratacao: contratacaoDe(x['tipo_contratacao']),
    titular: numOuNulo(x['titular']),
    numero: txt(x['numero_guia_prestador']),
    beneficiario: numOuNulo(x['beneficiario_plano_id']),
    tipoGuia: numOuNulo(x['tipo_guia_plano_id']),
    regime: numOuNulo(x['regime_atendimento_rede_id']),
    prestador: numOuNulo(x['prestador']),
    inicio: data(x['inicio']) ?? '',
    fim: data(x['fim']) ?? data(x['inicio']) ?? '',
    internacao,
  }));
  // O procedimento do cadastro: o item faturável ativo do termo do item, só quando um único casa.
  const linhasItens = await tx.consultar(
    `SELECT i.id, i.guia_conta_recebida_id, i.descricao, i.data_execucao, i.valor_apresentado, i.valor_glosado,
            i.valor_liberado,
            (SELECT CASE WHEN COUNT(*) = 1 THEN MIN(f.id) END FROM item_faturavel f
              WHERE f.termo_terminologia_id = i.procedimento_termo_terminologia_id AND f.situacao = 'ativo'
                AND f.excluido_em IS NULL) AS procedimento
       FROM guia_conta_recebida_item i
       JOIN guia_conta_recebida g ON g.id = i.guia_conta_recebida_id
      WHERE g.lote_conta_recebida_id = ? AND g.estabelecimento_id = ? AND g.excluido_em IS NULL
        AND i.excluido_em IS NULL
      ORDER BY i.id`,
    [conta, est],
    { teto: 20000 },
  );
  const itens: ItemContaCobranca[] = linhasItens.map((x) => ({
    item: num(x['id']),
    guia: num(x['guia_conta_recebida_id']),
    descricao: txt(x['descricao']),
    data: data(x['data_execucao']) ?? '',
    apresentado: valor(x['valor_apresentado']),
    glosado: valor(x['valor_glosado']),
    liberado: x['valor_liberado'] == null ? null : valor(x['valor_liberado']),
    procedimento: numOuNulo(x['procedimento']),
    grupo: null,
  }));
  return { guias, itens, cobranca };
}

interface DaGuia {
  readonly operadora: number;
}

/** A contratação do produto como o domínio a conhece; o valor fora da lista fica nulo (não classificada). */
function contratacaoDe(v: unknown): ContratacaoCobranca | null {
  const t = v == null ? '' : txt(v);
  return t in CONTRATACAO ? (t as ContratacaoCobranca) : null;
}

async function tipoLancamento(tx: TxOperacao, codigo: string): Promise<number> {
  const t = await tx.uma('SELECT id FROM tipo_lancamento_fatura WHERE codigo = ? AND ativo = TRUE LIMIT 1', [
    codigo,
  ]);
  if (!t)
    throw recusa(
      'tipo-lancamento-ausente',
      `O tipo de lançamento "${codigo}" não está cadastrado. Cadastre-o na configuração da cobrança.`,
    );
  return num(t['id']);
}

async function lancar(g: GravadorContaCobranca, e: LancarDaContaEntrada): Promise<ResultadoLancamentoConta> {
  const { tx, est } = g;
  const { guias, itens, cobranca } = await lerConta(g, e.conta);
  const lidas = await tx.consultar(
    `SELECT lc.chave_evento_conta FROM lancamento_coparticipacao lc
       JOIN guia_conta_recebida gr ON gr.id = lc.guia_conta_recebida_id
      WHERE gr.lote_conta_recebida_id = ? AND lc.estabelecimento_id = ? AND lc.chave_evento_conta IS NOT NULL
        AND lc.excluido_em IS NULL`,
    [e.conta, est],
    { teto: 20000 },
  );
  const plano = planoCobrancaDaConta(guias, itens, new Set(lidas.map((x) => txt(x['chave_evento_conta']))));
  const lancados: LancamentoDaConta[] = [];
  let semRegra = 0;
  const competencia = primeiroDia(e.competencia);
  for (const ev of plano.eventos) {
    const daGuia = cobranca.get(ev.guia)!;
    const comum = {
      estabelecimento_id: est,
      beneficiario_plano_id: ev.beneficiario,
      contrato_plano_id: ev.contrato,
      tipo_cobranca: ev.tipo,
      guia_conta_recebida_id: ev.guia,
      guia_conta_recebida_item_id: ev.item,
      data_evento: ev.data,
      competencia,
      quantidade: 1,
      valor_base: ev.valor,
      origem: 'sistema',
    };
    const itemDaFatura = async (fatura: number) =>
      tx.uma(
        'SELECT id, tipo_lancamento_fatura_id FROM fatura_plano_item WHERE fatura_plano_id = ? ORDER BY id LIMIT 1',
        [fatura],
      );
    if (ev.tipo === 'coparticipacao') {
      const { regra, acumulado } = await g.cobranca.coparticipacaoTravada({
        contrato: ev.contrato,
        beneficiario: ev.beneficiario,
        competencia: e.competencia,
        evento: ev.escopo,
      });
      const x = calcularCoparticipacao(regra, ev.valor, acumulado);
      const destino = destinoDaCoparticipacao(x);
      if (destino === 'sem-regra' || destino === 'zero') {
        semRegra += 1;
        continue;
      }
      let fatura: number | null = null;
      let fi: Record<string, unknown> | null = null;
      if (destino === 'lancar') {
        fatura = (
          await g.cobranca.incluir({
            operadora: daGuia.operadora,
            contrato: ev.contrato,
            beneficiario: ev.pagador,
            tipo: 2,
            competencia: e.competencia,
            descricao: `Coparticipação: ${ev.descricao}`.slice(0, 200),
            valor: x.valor!,
            vencimento: e.vencimento,
            acordoOrigem: null,
            parcela: null,
            parcelas: null,
            itens: [
              {
                beneficiario: ev.beneficiario,
                descricao: ev.descricao,
                idade: null,
                faixa: null,
                valorBase: ev.valor,
                valor: x.valor!,
              },
            ],
            por: e.por,
          })
        ).id;
        fi = await itemDaFatura(fatura);
      }
      await tx.incluir('lancamento_coparticipacao', {
        ...comum,
        tipo_lancamento_fatura_id: fi
          ? num(fi['tipo_lancamento_fatura_id'])
          : await tipoLancamento(tx, 'coparticipacao'),
        valor_calculado: x.calculado ?? 0,
        valor_cobrado: destino === 'lancar' ? x.valor! : 0,
        teto_aplicado: x.limitadoPor !== null,
        fatura_plano_item_id: fi ? num(fi['id']) : null,
        situacao: destino === 'lancar' ? 'apurada' : 'isenta',
        observacao:
          destino === 'teto' ? `Teto ${x.limitadoPor ?? ''} atingido: nada a cobrar.`.slice(0, 500) : null,
      });
      lancados.push({
        tipo: 'coparticipacao',
        guia: ev.guia,
        item: ev.item,
        beneficiario: ev.beneficiario,
        valorEvento: ev.valor,
        cobrado: destino === 'lancar' ? x.valor! : 0,
        cobranca: fatura,
        limitadoPor: x.limitadoPor,
      });
      continue;
    }
    const f = await g.cobranca.franquiaTravada({
      contrato: ev.contrato,
      beneficiario: ev.beneficiario,
      dataEvento: ev.data,
    });
    if (!f) {
      semRegra += 1;
      continue;
    }
    const x = calcularFranquia(
      f.regra,
      {
        valor: ev.valor,
        data: ev.data,
        diasInternacao: ev.diasInternacao,
        ambulatorialDuranteInternacao: false,
      },
      f.acumulado,
    );
    if (x.cobrado <= 0 && x.motivo !== 'limite-atingido') {
      semRegra += 1;
      continue;
    }
    let fatura: number | null = null;
    let fi: Record<string, unknown> | null = null;
    if (x.cobrado > 0) {
      fatura = (
        await g.cobranca.incluir({
          operadora: daGuia.operadora,
          contrato: ev.contrato,
          beneficiario: ev.pagador,
          tipo: 2,
          competencia: e.competencia,
          descricao: `Franquia: ${ev.descricao}`.slice(0, 200),
          valor: x.cobrado,
          vencimento: e.vencimento,
          acordoOrigem: null,
          parcela: null,
          parcelas: null,
          lancamento: f.lancamento,
          itens: [
            {
              beneficiario: ev.beneficiario,
              descricao: `Franquia: ${ev.descricao}`.slice(0, 200),
              idade: null,
              faixa: null,
              valorBase: ev.valor,
              valor: x.cobrado,
            },
          ],
          por: e.por,
        })
      ).id;
      fi = await itemDaFatura(fatura);
    }
    await tx.incluir('lancamento_coparticipacao', {
      ...comum,
      tipo_lancamento_fatura_id: f.lancamento,
      valor_calculado: x.cobrado,
      valor_cobrado: x.cobrado,
      teto_aplicado: x.motivo === 'limite-atingido' || x.motivo === 'teto-por-guia',
      fatura_plano_item_id: fi ? num(fi['id']) : null,
      situacao: x.cobrado > 0 ? 'apurada' : 'isenta',
      observacao: x.cobrado > 0 ? null : 'Limite da franquia na janela atingido: nada a cobrar.',
    });
    lancados.push({
      tipo: 'franquia',
      guia: ev.guia,
      item: null,
      beneficiario: ev.beneficiario,
      valorEvento: ev.valor,
      cobrado: x.cobrado,
      cobranca: fatura,
      limitadoPor: x.motivo === 'cobrada' ? null : x.motivo,
    });
  }
  return {
    id: e.conta,
    versao: 1,
    lancados,
    semRegra,
    jaLancados: plano.jaLancados,
    ignorados: plano.ignorados,
    guias,
    itens,
  };
}
