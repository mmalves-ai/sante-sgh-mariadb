// Porta própria do limite de utilização por período (P10-08, 08-SGO L98, C2-116) sobre o banco do cliente:
//   - o cadastro do limite (limite_utilizacao_periodo): incluir com a validação do domínio e encerrar pela vigência;
//   - o saldo do beneficiário na data (o limite, o consumo da janela e o que sobra);
//   - a avaliação de um evento (sem gravar) e o consumo (grava cada limite alcançado em consumo_limite_utilizacao e
//     soma o saldo mensal em saldo_utilizacao_beneficiario; o excedente com ação 'bloquear' recusa e nada grava).
// A regra é do domínio (limite-utilizacao.ts: janela, alcance, avaliação, soma do saldo); aqui só a leitura e a gravação.
// O consumo da janela é a soma exata dos registros de consumo entre o início e o fim dela, no nível de acúmulo do limite
// (P08b, domínio nivelDoAcumulo/grupoDoAcumulo): o beneficiário, a família (titular e dependentes do mesmo titular no
// contrato) ou o contrato inteiro. Sem dado presumido: o nível de acúmulo ainda não classificado como beneficiário,
// família ou contrato, ou o limite contado por prestador sem o prestador do evento, sai como 'nao_apurado' (não bloqueia
// e não inventa consumo). O consumo trava o contrato (a família e o contrato inteiro ficam serializados). Cada gravação é uma operação do Executor (trilha na mesma
// transação). O escopo é a operadora ligada ao estabelecimento da sessão; fora dele, 404 sem dizer se existe.
import {
  type AcaoExcedente,
  acaoDosRegistrados,
  type AvaliacaoLimite,
  avaliarLimites,
  type ConsumoLimiteRegistrado,
  consumirSaldo,
  type EventoLimite,
  grupoDoAcumulo,
  janelaDoLimite,
  limitesDoEvento,
  type NivelAcumulo,
  nivelDoAcumulo,
  problemasDoLimite,
  type RegraLimiteUtilizacao,
  repeticaoDoConsumo,
} from '@sgh/dominio-operadora';
import {
  definirOperacao,
  ErroOperacao,
  type Executor,
  type Leitor,
  type NucleoProprio,
  recusa,
  type TxOperacao,
} from '@sgh/nucleo';
import { z } from 'zod';
import type { ContextoPorta } from '../cadastro/porta.js';
import type { RegistroTrilhaTela } from '../cadastro/tipos.js';
import {
  booleano,
  contextoDireto,
  dataIso,
  estabelecimentoDaSessao,
  inteiro,
  type NucleoOperadora,
  numero,
  semEstabelecimento,
  texto,
  textoObrigatorio,
} from './apoio-banco.js';
import { HOJE_SQL } from './dia-do-hospital-sql.js';

export const PORTA_LIMITES_UTILIZACAO = Symbol('PORTA_LIMITES_UTILIZACAO_OPERADORA');
export const TABELAS_LIMITES_UTILIZACAO = [
  'limite_utilizacao_periodo',
  'consumo_limite_utilizacao',
  'saldo_utilizacao_beneficiario',
] as const;

export type Gravado = { readonly id: number; readonly versao: number };
type Trilha = (r: Gravado) => RegistroTrilhaTela;

/** O limite como a porta o lê: a regra do domínio mais o que só a porta usa. */
export interface LimiteLido extends RegraLimiteUtilizacao {
  id: number;
  versao: number;
  consideraPrestador: boolean;
  /** O nível de acúmulo cadastrado (nulo: o consumo é do beneficiário). */
  nivelAcumulo: number | null;
  nivelAcumuloDescricao: string | null;
  /** De quem se soma o consumo (domínio nivelDoAcumulo); nulo: nível não classificado, consumo não apurado. */
  acumulo?: NivelAcumulo | null;
  alvoDescricao: string | null;
  vigente: boolean;
}

export interface LimiteCadastro extends RegraLimiteUtilizacao {
  consideraPrestador: boolean;
  /** O nível de acúmulo (nivel_acumulo_limite); ausente ou nulo: o consumo é do beneficiário. */
  nivelAcumulo?: number | null;
}

export interface EventoConsumo {
  beneficiario: number;
  data: string;
  procedimento: number | null;
  grupo: number | null;
  especialidade: number | null;
  grupoCarencia: number | null;
  prestador: number | null;
  quantidade: number;
  valor: number;
}
export interface ConsumoEntrada extends EventoConsumo {
  descricao: string;
  guiaContaRecebida: number | null;
  pedidoAutorizacao: number | null;
}

export interface LimiteApurado {
  limite: number;
  descricao: string;
  janela: { inicio: string; fim: string };
  situacao: 'dentro' | 'excedido' | 'nao_apurado';
  motivoNaoApurado: 'nivel-acumulo' | 'prestador-ausente' | null;
  /** De quem se somou o consumo (nulo quando não apurado pelo nível). */
  nivel: NivelAcumulo | null;
  acao: AcaoExcedente | null;
  avaliacao: AvaliacaoLimite | null;
}
export interface ResultadoLimites {
  permitido: boolean;
  acao: AcaoExcedente | null;
  limites: LimiteApurado[];
}
export interface SaldoLimite {
  limite: number;
  descricao: string;
  tipo: 'quantidade' | 'valor';
  maximo: number;
  janela: { inicio: string; fim: string };
  /** Nulo quando o consumo não é apurável aqui (motivo em motivoNaoApurado). */
  consumido: number | null;
  restante: number | null;
  acaoExcedente: AcaoExcedente;
  motivoNaoApurado: 'nivel-acumulo' | 'prestador' | null;
  /** De quem se soma o consumo (beneficiário, família, contrato); nulo quando o nível não está classificado. */
  nivel: NivelAcumulo | null;
}
export interface Opcao {
  id: number;
  rotulo: string;
}
export interface OpcoesLimite {
  produtos: Opcao[];
  contratos: Opcao[];
  prestadores: Opcao[];
  grupos: Opcao[];
  especialidades: Opcao[];
  gruposCarencia: Opcao[];
  /** Os níveis de acúmulo ativos, com a classificação (beneficiário, família, contrato ou outra, não apurada). */
  niveisAcumulo: (Opcao & { nivel: NivelAcumulo | null })[];
}

const naoEncontrado = () =>
  new ErroOperacao(
    404,
    'nao-encontrado',
    'Registro não encontrado',
    'O registro não existe neste estabelecimento.',
  );
const esquemaEntrada = z.record(z.string(), z.unknown());
const MENSAGEM_PROBLEMA: Record<string, string> = {
  'limite-sem-alvo': 'Informe o procedimento, o grupo, a especialidade ou o grupo de carência.',
  'limite-quantidade-invalida': 'A quantidade máxima precisa ser maior que zero.',
  'limite-valor-invalido': 'O valor máximo precisa ser maior que zero.',
  'limite-fim-invalido': 'O fim da vigência precisa ser depois do início.',
};
function exigir(problemas: readonly string[]): void {
  const p = problemas[0];
  if (p) throw recusa(p, MENSAGEM_PROBLEMA[p] ?? 'O cadastro do limite está incompleto ou inválido.');
}

const SELECT_LIMITE = `SELECT l.id, l.versao, l.abrangencia, l.item_faturavel_id, l.grupo_procedimento_operadora_id,
       l.especialidade_medica_id, l.grupo_prazo_carencia_id, l.produto_plano_id, l.contrato_plano_id, l.prestador_rede_id,
       l.nivel_acumulo_limite_id, n.descricao AS nivel_descricao, n.abrangencia AS nivel_abrangencia, l.tipo_limite, l.quantidade_maxima, l.valor_maximo,
       l.periodo_quantidade, l.periodo_unidade, l.considera_prestador, l.considera_mes_atendimento,
       l.reinicia_aniversario_contrato, l.acao_excedente, l.vigencia_inicio, l.vigencia_fim,
       COALESCE(i.descricao, g.descricao, e.descricao, c.descricao) AS alvo_descricao,
       (l.ativo = TRUE AND l.vigencia_inicio <= ${HOJE_SQL} AND (l.vigencia_fim IS NULL OR l.vigencia_fim >= ${HOJE_SQL})) AS vigente
  FROM limite_utilizacao_periodo l
  LEFT JOIN nivel_acumulo_limite n ON n.id = l.nivel_acumulo_limite_id
  LEFT JOIN item_faturavel i ON i.id = l.item_faturavel_id
  LEFT JOIN grupo_procedimento_operadora g ON g.id = l.grupo_procedimento_operadora_id
  LEFT JOIN especialidade_medica e ON e.id = l.especialidade_medica_id
  LEFT JOIN grupo_prazo_carencia c ON c.id = l.grupo_prazo_carencia_id`;

/** A linha do banco no formato do domínio (exportada para o teste unitário). */
export function limiteDaLinha(r: Record<string, unknown>): LimiteLido {
  return {
    id: Number(r['id']),
    versao: Number(r['versao']),
    abrangencia: textoObrigatorio(r['abrangencia']) as LimiteLido['abrangencia'],
    procedimento: inteiro(r['item_faturavel_id']),
    grupo: inteiro(r['grupo_procedimento_operadora_id']),
    especialidade: inteiro(r['especialidade_medica_id']),
    grupoCarencia: inteiro(r['grupo_prazo_carencia_id']),
    plano: inteiro(r['produto_plano_id']),
    contrato: inteiro(r['contrato_plano_id']),
    prestador: inteiro(r['prestador_rede_id']),
    tipo: textoObrigatorio(r['tipo_limite']) === 'valor' ? 'valor' : 'quantidade',
    quantidadeMaxima: numero(r['quantidade_maxima']),
    valorMaximo: numero(r['valor_maximo']),
    periodoQuantidade: Number(r['periodo_quantidade']),
    periodoUnidade: textoObrigatorio(r['periodo_unidade']) as LimiteLido['periodoUnidade'],
    consideraMesAtendimento: booleano(r['considera_mes_atendimento']),
    reiniciaAniversarioContrato: booleano(r['reinicia_aniversario_contrato']),
    consideraPrestador: booleano(r['considera_prestador']),
    acaoExcedente: textoObrigatorio(r['acao_excedente']) as AcaoExcedente,
    inicio: dataIso(r['vigencia_inicio']) ?? '',
    fim: dataIso(r['vigencia_fim']),
    nivelAcumulo: inteiro(r['nivel_acumulo_limite_id']),
    nivelAcumuloDescricao: texto(r['nivel_descricao']),
    acumulo:
      inteiro(r['nivel_acumulo_limite_id']) === null
        ? 'beneficiario'
        : nivelDoAcumulo({ abrangencia: texto(r['nivel_abrangencia']) }),
    alvoDescricao: texto(r['alvo_descricao']),
    vigente: Number(r['vigente']) === 1,
  };
}

/** De quem se soma o consumo do limite: sem nível, do beneficiário; com nível, a classificação lida (nulo: não apura). */
export function nivelDoLimite(l: Pick<LimiteLido, 'nivelAcumulo' | 'acumulo'>): NivelAcumulo | null {
  return l.nivelAcumulo === null ? 'beneficiario' : (l.acumulo ?? null);
}

/** Por que o consumo da janela não é apurável aqui (nulo quando é). */
export function motivoNaoApurado(
  l: Pick<LimiteLido, 'nivelAcumulo' | 'acumulo' | 'consideraPrestador'>,
  prestador: number | null,
): 'nivel-acumulo' | 'prestador-ausente' | null {
  if (nivelDoLimite(l) === null) return 'nivel-acumulo';
  if (l.consideraPrestador && prestador === null) return 'prestador-ausente';
  return null;
}

/** O consumo registrado (consumo_limite_utilizacao) no formato do domínio (exportada para o teste unitário). */
export function consumoRegistradoDaLinha(r: Record<string, unknown>): ConsumoLimiteRegistrado {
  return {
    limite: Number(r['limite_utilizacao_periodo_id']),
    data: dataIso(r['data_evento']) ?? '',
    quantidade: numero(r['quantidade']) ?? 0,
    valor: numero(r['valor']) ?? 0,
    guiaContaRecebida: inteiro(r['guia_conta_recebida_id']),
    pedidoAutorizacao: inteiro(r['pedido_autorizacao_plano_id']),
    situacao: texto(r['situacao']) as ConsumoLimiteRegistrado['situacao'],
    acaoExcedente: (texto(r['acao_excedente']) as AcaoExcedente | null) ?? null,
  };
}

/**
 * O resultado do evento repetido, refeito do que ficou registrado (exportada para o teste unitário): seguiu (o
 * bloqueado não grava), a ação mais forte registrada, e cada limite com a janela da data registrada. A avaliação
 * detalhada (saldo antes, excedente) não é guardada e vem nula: não se recalcula contra o consumo de agora.
 */
export function resultadoDoRepetido(
  registrados: readonly ConsumoLimiteRegistrado[],
  limites: ReadonlyMap<number, LimiteLido>,
  contrato: { inicio: string; fim: string | null },
  prestador: number | null,
): ResultadoLimites & { repetido: true } {
  return {
    permitido: true,
    acao: acaoDosRegistrados(registrados),
    repetido: true,
    limites: registrados.map((r) => {
      const l = limites.get(r.limite);
      return {
        limite: r.limite,
        descricao: l ? descricaoDe(l) : '',
        janela: l ? janelaDoLimite(l, r.data, contrato) : { inicio: r.data, fim: r.data },
        situacao: r.situacao,
        motivoNaoApurado:
          r.situacao === 'nao_apurado' ? ((l && motivoNaoApurado(l, prestador)) ?? 'nivel-acumulo') : null,
        nivel: r.situacao === 'nao_apurado' || !l ? null : nivelDoLimite(l),
        acao: r.acaoExcedente,
        avaliacao: null,
      };
    }),
  };
}

const descricaoDe = (l: LimiteLido) => `${l.abrangencia}${l.alvoDescricao ? ` — ${l.alvoDescricao}` : ''}`;

/**
 * Junta a avaliação do domínio aos limites não apuráveis (exportada para o teste unitário). `consumos` traz o consumo
 * da janela de cada limite apurável, pelo id; o pedido é avaliado só contra esses. O não apurável não bloqueia.
 */
export function apurarLimites(
  limites: readonly LimiteLido[],
  janelas: ReadonlyMap<number, { inicio: string; fim: string }>,
  consumos: ReadonlyMap<number, { quantidade: number; valor: number }>,
  prestador: number | null,
  pedido: { quantidade: number; valor: number },
): ResultadoLimites {
  const apuraveis = limites.filter((l) => motivoNaoApurado(l, prestador) === null && consumos.has(l.id));
  const r = avaliarLimites(
    apuraveis.map((l) => ({ regra: l, consumo: consumos.get(l.id)! })),
    pedido,
  );
  const porId = new Map(r.avaliacoes.map((a) => [a.regra.id, a.avaliacao]));
  return {
    permitido: r.permitido,
    acao: r.acao,
    limites: limites.map((l) => {
      const a = porId.get(l.id) ?? null;
      const motivo = motivoNaoApurado(l, prestador);
      return {
        limite: l.id,
        descricao: descricaoDe(l),
        janela: janelas.get(l.id)!,
        situacao: a ? a.situacao : 'nao_apurado',
        motivoNaoApurado: a ? null : (motivo ?? 'nivel-acumulo'),
        nivel: a ? nivelDoLimite(l) : null,
        acao: a?.acao ?? null,
        avaliacao: a,
      };
    }),
  };
}

interface Beneficiario {
  id: number;
  operadora: number;
  contrato: number;
  /** O titular do dependente ou agregado (nulo no titular): define a família. */
  titular: number | null;
  produto: number | null;
  contratoInicio: string;
  contratoFim: string | null;
}

export class PortaLimitesUtilizacaoPropria {
  readonly destino = 'banco' as const;
  private readonly executor: Executor;

  constructor(
    private readonly nucleo: NucleoOperadora & Pick<NucleoProprio, 'escrever'>,
    private readonly cliente: string,
    executor?: Executor,
  ) {
    this.executor = executor ?? nucleo.criarExecutor();
  }

  private ler<T>(c: ContextoPorta, fn: (l: Leitor, est: number) => Promise<T>): Promise<T> {
    return this.nucleo.lerSomente(
      { cliente: this.cliente, correlacao: c.correlacao || 'operadora-limite-utilizacao' },
      async (l) => {
        const est = await estabelecimentoDaSessao(c, l);
        if (est === null) throw semEstabelecimento();
        return fn(l, est);
      },
    );
  }

  private async gravar<R extends Gravado>(
    c: ContextoPorta,
    nome: string,
    tabela: string,
    trilha: Trilha,
    fn: (tx: TxOperacao, est: number) => Promise<R>,
  ): Promise<R> {
    const est = await this.ler(c, async (_l, e) => e);
    const operacao = definirOperacao<Record<string, unknown>, R>({
      nome,
      tabelas: TABELAS_LIMITES_UTILIZACAO,
      entrada: esquemaEntrada,
      acao: 'operacao',
      gravar: (tx) => fn(tx, est),
      alvo: (_e, r) => ({ tabela, id: r.id }),
      trilha: (_e, r) => {
        const l = trilha(r);
        return { dados: l.dadosDepois, motivo: l.motivo ?? null };
      },
    });
    const ctx = contextoDireto(this.cliente, est, c, null);
    const r = await this.executor.executar(operacao, this.cliente, {}, ctx);
    return r.resultado;
  }

  private static async operadoraDoEst(l: Leitor, est: number, op: number): Promise<void> {
    const r = await l.uma(
      'SELECT 1 AS ok FROM operadora_saude_estabelecimento WHERE operadora_saude_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
      [op, est],
    );
    if (!r) throw naoEncontrado();
  }

  private static async beneficiario(
    l: Leitor,
    est: number,
    id: number,
    travar = false,
  ): Promise<Beneficiario> {
    // Com a trava, o FOR UPDATE da junção trava também a linha do contrato: é a trava do grupo inteiro (a família e o
    // contrato estão dentro do contrato), e consumos simultâneos de beneficiários do mesmo contrato passam um por vez.
    const sql = `SELECT b.id, b.titular_beneficiario_plano_id, k.id AS contrato, k.operadora_saude_id, k.produto_plano_id, k.inicio_vigencia, k.fim_vigencia
        FROM beneficiario_plano b JOIN contrato_plano k ON k.id = b.contrato_plano_id
       WHERE b.id = ? AND k.estabelecimento_id = ? AND b.excluido_em IS NULL AND k.excluido_em IS NULL`;
    const [r] = travar
      ? await (l as TxOperacao).consultarParaAtualizar(sql, [id, est], { teto: 1 })
      : await l.consultar(sql, [id, est], { teto: 1 });
    if (!r) throw naoEncontrado();
    return {
      id: Number(r['id']),
      operadora: Number(r['operadora_saude_id']),
      contrato: Number(r['contrato']),
      titular: inteiro(r['titular_beneficiario_plano_id']),
      produto: inteiro(r['produto_plano_id']),
      contratoInicio: dataIso(r['inicio_vigencia']) ?? '',
      contratoFim: dataIso(r['fim_vigencia']),
    };
  }

  private static async limitesDaOperadora(l: Leitor, op: number): Promise<LimiteLido[]> {
    const rs = await l.consultar(`${SELECT_LIMITE} WHERE l.operadora_saude_id = ? AND l.ativo = TRUE`, [op], {
      teto: 5000,
    });
    return rs.map(limiteDaLinha);
  }

  /**
   * A soma dos consumos do grupo de acúmulo do limite (beneficiário, família ou contrato, pelo domínio) dentro da janela,
   * por prestador quando o limite pede. Na transação do consumo, a primeira leitura é a trava do beneficiário e do
   * contrato; a fotografia da transação (leitura consistente) nasce depois dela e já vê o consumo de quem soltou a trava.
   * A soma não trava linhas de consumo: travar a faixa do limite pegaria consumos de outros contratos e abriria impasse.
   */
  private static async consumoDaJanela(
    l: Leitor,
    b: Beneficiario,
    lim: LimiteLido,
    janela: { inicio: string; fim: string },
    prestador: number | null,
  ): Promise<{ quantidade: number; valor: number }> {
    const g = grupoDoAcumulo(nivelDoLimite(lim) ?? 'beneficiario', {
      id: b.id,
      contrato: b.contrato,
      titular: b.titular,
    });
    const sql = `SELECT COALESCE(SUM(c.quantidade), 0) AS q, COALESCE(SUM(c.valor), 0) AS v
        FROM consumo_limite_utilizacao c JOIN beneficiario_plano b ON b.id = c.beneficiario_plano_id
       WHERE b.contrato_plano_id = ? AND (? IS NULL OR b.id = ?)
         AND (? IS NULL OR b.id = ? OR b.titular_beneficiario_plano_id = ?)
         AND c.limite_utilizacao_periodo_id = ? AND c.data_evento BETWEEN ? AND ?
         AND (? = 0 OR c.prestador_rede_id <=> ?)`;
    const p = [
      g.contrato,
      g.beneficiario,
      g.beneficiario,
      g.titular,
      g.titular,
      g.titular,
      lim.id,
      janela.inicio,
      janela.fim,
      lim.consideraPrestador ? 1 : 0,
      prestador,
    ];
    const [r] = await l.consultar(sql, p, { teto: 1 });
    return { quantidade: numero(r?.['q']) ?? 0, valor: numero(r?.['v']) ?? 0 };
  }

  private static async apurar(l: Leitor, b: Beneficiario, e: EventoConsumo): Promise<ResultadoLimites> {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(e.data))
      throw recusa('limite-data-invalida', 'Informe a data do atendimento.');
    if (e.quantidade < 0 || e.valor < 0 || (e.quantidade === 0 && e.valor === 0))
      throw recusa('limite-consumo-invalido', 'Informe a quantidade ou o valor do evento (sem negativos).');
    const evento: EventoLimite = {
      data: e.data,
      procedimento: e.procedimento,
      grupo: e.grupo,
      especialidade: e.especialidade,
      grupoCarencia: e.grupoCarencia,
      plano: b.produto,
      contrato: b.contrato,
      prestador: e.prestador,
    };
    const limites = limitesDoEvento(
      await PortaLimitesUtilizacaoPropria.limitesDaOperadora(l, b.operadora),
      evento,
    );
    const janelas = new Map<number, { inicio: string; fim: string }>();
    const consumos = new Map<number, { quantidade: number; valor: number }>();
    for (const lim of limites) {
      const j = janelaDoLimite(lim, e.data, { inicio: b.contratoInicio, fim: b.contratoFim });
      janelas.set(lim.id, j);
      if (motivoNaoApurado(lim, e.prestador) === null)
        consumos.set(lim.id, await PortaLimitesUtilizacaoPropria.consumoDaJanela(l, b, lim, j, e.prestador));
    }
    return apurarLimites(limites, janelas, consumos, e.prestador, {
      quantidade: e.quantidade,
      valor: e.valor,
    });
  }

  /** Os produtos, contratos, prestadores e alvos do estabelecimento (para a tela montar as listas). */
  opcoes(c: ContextoPorta, op: number): Promise<OpcoesLimite> {
    return this.ler(c, async (l, est) => {
      await PortaLimitesUtilizacaoPropria.operadoraDoEst(l, est, op);
      const o = (rs: Record<string, unknown>[]) =>
        rs.map((r) => ({ id: Number(r['id']), rotulo: textoObrigatorio(r['rotulo']) }));
      const [produtos, contratos, prestadores, grupos, especialidades, gruposCarencia, niveis] =
        await Promise.all([
          l.consultar(
            `SELECT id, CONCAT(codigo, ' — ', nome) AS rotulo FROM produto_plano
            WHERE estabelecimento_id = ? AND excluido_em IS NULL ORDER BY codigo`,
            [est],
            { teto: 500 },
          ),
          l.consultar(
            `SELECT id, numero AS rotulo FROM contrato_plano
            WHERE estabelecimento_id = ? AND operadora_saude_id = ? AND excluido_em IS NULL ORDER BY numero`,
            [est, op],
            { teto: 2000 },
          ),
          l.consultar(
            `SELECT id, CONCAT(codigo, ' — ', nome) AS rotulo FROM prestador_rede
            WHERE estabelecimento_id = ? AND excluido_em IS NULL ORDER BY nome`,
            [est],
            { teto: 2000 },
          ),
          l.consultar(
            `SELECT id, CONCAT(codigo, ' — ', descricao) AS rotulo FROM grupo_procedimento_operadora
            WHERE ativo = TRUE ORDER BY codigo`,
            [],
            { teto: 2000 },
          ),
          l.consultar(
            `SELECT id, CONCAT(codigo, ' — ', descricao) AS rotulo FROM especialidade_medica
            WHERE ativo = TRUE ORDER BY descricao`,
            [],
            { teto: 2000 },
          ),
          l.consultar(
            `SELECT id, CONCAT(codigo, ' — ', descricao) AS rotulo FROM grupo_prazo_carencia
            WHERE ativo = TRUE ORDER BY codigo`,
            [],
            { teto: 500 },
          ),
          l.consultar(
            `SELECT id, CONCAT(codigo, ' — ', descricao) AS rotulo, abrangencia FROM nivel_acumulo_limite
            WHERE ativo = TRUE ORDER BY ordem, codigo`,
            [],
            { teto: 500 },
          ),
        ]);
      return {
        produtos: o(produtos),
        contratos: o(contratos),
        prestadores: o(prestadores),
        grupos: o(grupos),
        especialidades: o(especialidades),
        gruposCarencia: o(gruposCarencia),
        niveisAcumulo: niveis.map((r) => ({
          id: Number(r['id']),
          rotulo: textoObrigatorio(r['rotulo']),
          nivel: nivelDoAcumulo({ abrangencia: texto(r['abrangencia']) }),
        })),
      };
    });
  }

  /** Os limites da operadora, vigentes e encerrados (o histórico fica à vista), filtrados pelo produto ou contrato. */
  limites(
    c: ContextoPorta,
    op: number,
    alvo: { produto: number | null; contrato: number | null },
  ): Promise<LimiteLido[]> {
    return this.ler(c, async (l, est) => {
      await PortaLimitesUtilizacaoPropria.operadoraDoEst(l, est, op);
      const rs = await l.consultar(
        `${SELECT_LIMITE}
          WHERE l.operadora_saude_id = ? AND (? IS NULL OR l.produto_plano_id = ?) AND (? IS NULL OR l.contrato_plano_id = ?)
          ORDER BY l.vigencia_fim IS NOT NULL, l.vigencia_inicio DESC, l.id DESC`,
        [op, alvo.produto, alvo.produto, alvo.contrato, alvo.contrato],
        { teto: 1000 },
      );
      return rs.map(limiteDaLinha);
    });
  }

  /** Inclui o limite; o cadastro validado pelo domínio, as referências conferidas no estabelecimento. */
  async incluir(c: ContextoPorta, op: number, e: LimiteCadastro, trilha: Trilha): Promise<Gravado> {
    // A recusa do cadastro volta como promessa rejeitada (quem chama trata igual às recusas do banco).
    exigir(problemasDoLimite(e));
    return this.gravar(
      c,
      'operadora.limite-utilizacao.incluir',
      'limite_utilizacao_periodo',
      trilha,
      async (tx, est) => {
        await PortaLimitesUtilizacaoPropria.operadoraDoEst(tx, est, op);
        const existe = async (sql: string, id: number | null, campo: string, extra: unknown[] = []) => {
          if (id === null) return;
          if (!(await tx.uma(sql, [id, ...extra])))
            throw recusa('referencia-inexistente', 'O item escolhido não existe neste estabelecimento.', {
              campos: [campo],
            });
        };
        await existe(
          'SELECT 1 AS ok FROM produto_plano WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
          e.plano,
          'produto',
          [est],
        );
        await existe(
          'SELECT 1 AS ok FROM contrato_plano WHERE id = ? AND estabelecimento_id = ? AND operadora_saude_id = ? AND excluido_em IS NULL',
          e.contrato,
          'contrato',
          [est, op],
        );
        await existe(
          'SELECT 1 AS ok FROM prestador_rede WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
          e.prestador,
          'prestador',
          [est],
        );
        await existe(
          'SELECT 1 AS ok FROM item_faturavel WHERE id = ? AND excluido_em IS NULL',
          e.procedimento,
          'procedimento',
        );
        await existe('SELECT 1 AS ok FROM grupo_procedimento_operadora WHERE id = ?', e.grupo, 'grupo');
        await existe(
          'SELECT 1 AS ok FROM nivel_acumulo_limite WHERE id = ? AND ativo = TRUE',
          e.nivelAcumulo ?? null,
          'nivelAcumulo',
        );
        await existe(
          'SELECT 1 AS ok FROM especialidade_medica WHERE id = ?',
          e.especialidade,
          'especialidade',
        );
        await existe(
          'SELECT 1 AS ok FROM grupo_prazo_carencia WHERE id = ?',
          e.grupoCarencia,
          'grupoCarencia',
        );
        // Dois limites do mesmo alvo e escopo com vigência sobreposta deixariam a escolha ambígua: recusa.
        const sobreposto = await tx.consultarParaAtualizar(
          `SELECT id FROM limite_utilizacao_periodo
          WHERE operadora_saude_id = ? AND ativo = TRUE AND abrangencia = ? AND tipo_limite = ?
            AND produto_plano_id <=> ? AND contrato_plano_id <=> ? AND prestador_rede_id <=> ?
            AND item_faturavel_id <=> ? AND grupo_procedimento_operadora_id <=> ? AND especialidade_medica_id <=> ?
            AND grupo_prazo_carencia_id <=> ?
            AND (vigencia_fim IS NULL OR vigencia_fim >= ?) AND (? IS NULL OR vigencia_inicio <= ?)`,
          [
            op,
            e.abrangencia,
            e.tipo,
            e.plano,
            e.contrato,
            e.prestador,
            e.procedimento,
            e.grupo,
            e.especialidade,
            e.grupoCarencia,
            e.inicio,
            e.fim,
            e.fim,
          ],
          { teto: 1 },
        );
        if (sobreposto.length)
          throw recusa(
            'limite-sobreposto',
            'Já existe limite deste alvo e escopo vigente no período; encerre o anterior antes do início do novo.',
            { campos: ['inicio'] },
          );
        const id = await tx.incluir('limite_utilizacao_periodo', {
          operadora_saude_id: op,
          produto_plano_id: e.plano,
          contrato_plano_id: e.contrato,
          prestador_rede_id: e.prestador,
          nivel_acumulo_limite_id: e.nivelAcumulo ?? null,
          abrangencia: e.abrangencia,
          item_faturavel_id: e.procedimento,
          grupo_procedimento_operadora_id: e.grupo,
          especialidade_medica_id: e.especialidade,
          grupo_prazo_carencia_id: e.grupoCarencia,
          tipo_limite: e.tipo,
          quantidade_maxima: e.tipo === 'quantidade' ? e.quantidadeMaxima : null,
          valor_maximo: e.tipo === 'valor' ? e.valorMaximo : null,
          periodo_quantidade: e.periodoQuantidade,
          periodo_unidade: e.periodoUnidade,
          considera_prestador: e.consideraPrestador,
          considera_mes_atendimento: e.consideraMesAtendimento,
          reinicia_aniversario_contrato: e.reiniciaAniversarioContrato,
          acao_excedente: e.acaoExcedente,
          vigencia_inicio: e.inicio,
          vigencia_fim: e.fim,
          ativo: true,
        });
        return { id, versao: 1 };
      },
    );
  }

  /** Encerra o limite na data (fim da vigência); a linha e os consumos ficam para o histórico. */
  encerrar(
    c: ContextoPorta,
    id: number,
    x: { versao: number; fim: string },
    trilha: Trilha,
  ): Promise<Gravado> {
    return this.gravar(
      c,
      'operadora.limite-utilizacao.encerrar',
      'limite_utilizacao_periodo',
      trilha,
      async (tx, est) => {
        const [r] = await tx.consultarParaAtualizar(
          `SELECT l.id, l.vigencia_inicio FROM limite_utilizacao_periodo l
          WHERE l.id = ? AND l.operadora_saude_id IN
            (SELECT o.operadora_saude_id FROM operadora_saude_estabelecimento o WHERE o.estabelecimento_id = ? AND o.excluido_em IS NULL)`,
          [id, est],
          { teto: 1 },
        );
        if (!r) throw naoEncontrado();
        if (!/^\d{4}-\d{2}-\d{2}$/.test(x.fim) || x.fim < (dataIso(r['vigencia_inicio']) ?? ''))
          throw recusa('limite-fim-invalido', MENSAGEM_PROBLEMA['limite-fim-invalido']!, { campos: ['fim'] });
        const versao = await tx.alterar('limite_utilizacao_periodo', id, x.versao, { vigencia_fim: x.fim });
        return { id, versao };
      },
    );
  }

  /** O saldo do beneficiário na data: cada limite vigente do contrato ou do produto, a janela, o consumo e o resto. */
  saldo(c: ContextoPorta, beneficiario: number, data: string): Promise<SaldoLimite[]> {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(data)) throw recusa('limite-data-invalida', 'Informe a data do saldo.');
    return this.ler(c, async (l, est) => {
      const b = await PortaLimitesUtilizacaoPropria.beneficiario(l, est, beneficiario);
      const todos = await PortaLimitesUtilizacaoPropria.limitesDaOperadora(l, b.operadora);
      const doBenef = todos.filter(
        (x) =>
          x.inicio <= data &&
          (x.fim === null || x.fim >= data) &&
          (x.plano === null || x.plano === b.produto) &&
          (x.contrato === null || x.contrato === b.contrato),
      );
      const saida: SaldoLimite[] = [];
      for (const x of doBenef) {
        const janela = janelaDoLimite(x, data, { inicio: b.contratoInicio, fim: b.contratoFim });
        const maximo = (x.tipo === 'valor' ? x.valorMaximo : x.quantidadeMaxima) ?? 0;
        const nivel = nivelDoLimite(x);
        const motivo = nivel === null ? 'nivel-acumulo' : x.consideraPrestador ? 'prestador' : null;
        let consumido: number | null = null;
        if (motivo === null) {
          const k = await PortaLimitesUtilizacaoPropria.consumoDaJanela(l, b, x, janela, null);
          consumido = x.tipo === 'valor' ? k.valor : k.quantidade;
        }
        saida.push({
          limite: x.id,
          descricao: descricaoDe(x),
          tipo: x.tipo,
          maximo,
          janela,
          consumido,
          restante:
            consumido === null ? null : Math.max(0, Math.round((maximo - consumido) * 10_000) / 10_000),
          acaoExcedente: x.acaoExcedente,
          motivoNaoApurado: motivo,
          nivel,
        });
      }
      return saida;
    });
  }

  /** Avalia o evento contra os limites, sem gravar (para a autorização e a tela). */
  avaliar(c: ContextoPorta, e: EventoConsumo): Promise<ResultadoLimites> {
    return this.ler(c, async (l, est) => {
      const b = await PortaLimitesUtilizacaoPropria.beneficiario(l, est, e.beneficiario);
      return PortaLimitesUtilizacaoPropria.apurar(l, b, e);
    });
  }

  /**
   * Registra o consumo do evento: o beneficiário travado (consumos simultâneos não passam juntos do limite), a
   * avaliação refeita na transação; excedido com 'bloquear' recusa sem gravar; senão grava cada limite alcançado e
   * soma o saldo mensal (competência do atendimento).
   */
  consumir(
    c: ContextoPorta,
    e: ConsumoEntrada,
    trilha: Trilha,
  ): Promise<Gravado & ResultadoLimites & { repetido: boolean }> {
    return this.gravar(
      c,
      'operadora.limite-utilizacao.consumir',
      'beneficiario_plano',
      trilha,
      async (tx, est) => {
        const b = await PortaLimitesUtilizacaoPropria.beneficiario(tx, est, e.beneficiario, true);
        // A conta médica e a autorização do evento são do estabelecimento da sessão e do mesmo beneficiário.
        const referencias = [
          ['guia_conta_recebida', e.guiaContaRecebida, 'guiaContaRecebida', 'A conta médica'],
          ['pedido_autorizacao_plano', e.pedidoAutorizacao, 'pedidoAutorizacao', 'A autorização'],
        ] as const;
        for (const [tabela, id, campo, nome] of referencias) {
          if (id === null) continue;
          const ref = await tx.uma(
            `SELECT beneficiario_plano_id FROM ${tabela} WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL`,
            [id, est],
          );
          if (!ref)
            throw recusa('referencia-inexistente', `${nome} não existe neste estabelecimento.`, {
              campos: [campo],
            });
          if (inteiro(ref['beneficiario_plano_id']) !== b.id)
            throw recusa('referencia-outro-beneficiario', `${nome} não é deste beneficiário.`, {
              campos: [campo],
            });
        }
        // Idempotente por evento: a mesma guia ou o mesmo pedido consome uma vez só (UNIQUE por limite no banco).
        if (e.guiaContaRecebida !== null || e.pedidoAutorizacao !== null) {
          const linhas = await tx.consultar(
            `SELECT beneficiario_plano_id, limite_utilizacao_periodo_id, data_evento, quantidade, valor,
                    guia_conta_recebida_id, pedido_autorizacao_plano_id, situacao, acao_excedente
               FROM consumo_limite_utilizacao WHERE guia_conta_recebida_id = ? OR pedido_autorizacao_plano_id = ?`,
            [e.guiaContaRecebida, e.pedidoAutorizacao],
            { teto: 1000 },
          );
          const registrados = linhas.map(consumoRegistradoDaLinha);
          const rep = linhas.some((x) => Number(x['beneficiario_plano_id']) !== b.id)
            ? 'divergente'
            : repeticaoDoConsumo(registrados, e);
          if (rep === 'divergente')
            throw recusa(
              'limite-consumo-divergente',
              'A conta médica ou a autorização já consumiu o limite com outros dados; o consumo não se soma de novo.',
            );
          if (rep === 'repetido') {
            const ids = [...new Set(registrados.map((x) => x.limite))];
            const lidas = await tx.consultar(
              `${SELECT_LIMITE} WHERE l.operadora_saude_id = ? AND l.id IN (${ids.map(() => '?').join(', ')})`,
              [b.operadora, ...ids],
              { teto: ids.length },
            );
            const porId = new Map(lidas.map(limiteDaLinha).map((x) => [x.id, x]));
            return {
              id: b.id,
              versao: 1,
              ...resultadoDoRepetido(
                registrados,
                porId,
                { inicio: b.contratoInicio, fim: b.contratoFim },
                e.prestador,
              ),
            };
          }
        }
        const r = await PortaLimitesUtilizacaoPropria.apurar(tx, b, e);
        if (!r.permitido) {
          const x = r.limites.find((y) => y.acao === 'bloquear');
          throw recusa(
            'limite-excedido',
            `O evento passa do limite de utilização (${x?.descricao ?? 'limite'}, janela ${x?.janela.inicio} a ${x?.janela.fim}).`,
          );
        }
        const [ano, mes] = e.data.split('-').map(Number) as [number, number];
        for (const x of r.limites) {
          await tx.incluir('consumo_limite_utilizacao', {
            beneficiario_plano_id: b.id,
            limite_utilizacao_periodo_id: x.limite,
            data_evento: e.data,
            prestador_rede_id: e.prestador,
            quantidade: e.quantidade,
            valor: e.valor,
            situacao: x.situacao,
            acao_excedente: x.situacao === 'excedido' ? x.acao : null,
            guia_conta_recebida_id: e.guiaContaRecebida,
            pedido_autorizacao_plano_id: e.pedidoAutorizacao,
            descricao: e.descricao.trim().slice(0, 150),
          });
          const [s] = await tx.consultarParaAtualizar(
            `SELECT id, versao, quantidade_utilizada, valor_acumulado FROM saldo_utilizacao_beneficiario
            WHERE beneficiario_plano_id = ? AND ano = ? AND mes = ? AND limite_utilizacao_periodo_id = ? AND excluido_em IS NULL`,
            [b.id, ano, mes, x.limite],
            { teto: 1 },
          );
          const antes = s
            ? {
                quantidadeUtilizada: numero(s['quantidade_utilizada']) ?? 0,
                valorAcumulado: numero(s['valor_acumulado']) ?? 0,
              }
            : { quantidadeUtilizada: 0, valorAcumulado: 0 };
          const depois = consumirSaldo(antes, { quantidade: e.quantidade, valor: e.valor });
          const campos = {
            quantidade_utilizada: depois.quantidadeUtilizada,
            valor_acumulado: depois.valorAcumulado,
            ultima_guia_conta_recebida_id: e.guiaContaRecebida,
            ultimo_pedido_autorizacao_plano_id: e.pedidoAutorizacao,
          };
          if (s)
            await tx.alterar('saldo_utilizacao_beneficiario', Number(s['id']), Number(s['versao']), campos);
          else {
            const seq = await tx.uma(
              'SELECT COALESCE(MAX(sequencia), 0) + 1 AS n FROM saldo_utilizacao_beneficiario WHERE beneficiario_plano_id = ? AND ano = ? AND mes = ?',
              [b.id, ano, mes],
            );
            const lim = (await PortaLimitesUtilizacaoPropria.limitesDaOperadora(tx, b.operadora)).find(
              (y) => y.id === x.limite,
            );
            await tx.incluir('saldo_utilizacao_beneficiario', {
              beneficiario_plano_id: b.id,
              sequencia: Number(seq?.['n'] ?? 1),
              ano,
              mes,
              tipo_controle: 'limite_utilizacao',
              limite_utilizacao_periodo_id: x.limite,
              valor_limite: lim?.tipo === 'valor' ? lim.valorMaximo : null,
              origem: 'sistema',
              ...campos,
            });
          }
        }
        return { id: b.id, versao: 1, ...r, repetido: false };
      },
    );
  }
}

export const METODOS_LIMITES_UTILIZACAO: ReadonlySet<string> = new Set([
  'opcoes',
  'limites',
  'incluir',
  'encerrar',
  'saldo',
  'avaliar',
  'consumir',
]);
