// Porta PRÓPRIA do patrimônio (M54, etapa 6) sobre o MariaDB do cliente, pelo @sgh/nucleo: bem_patrimonial,
// movimento_bem, inventario_bem e inventario_bem_item, grupo_bem e cota_depreciacao; os domínios de origem_bem,
// tipo_responsavel_bem, coeficiente_turno e centro_custo; a nota de entrada de nota_entrada e nota_entrada_item.
// Leituras somente leitura; gravações pelo Executor (trilha, outbox e idempotência na mesma transação), com a trava
// otimista pela `versao`. Toda leitura do estabelecimento filtra `estabelecimento_id` e `excluido_em IS NULL`; o grupo
// do bem, a origem, o tipo de responsável e o coeficiente são cadastros do cliente (rede inteira).
// Melhoria: as versões anteriores do grupo do bem vêm da trilha de auditoria (o retrato relido pela trava vai em
// dados_antes, com o motivo), sem tabela de versões à parte.
// Melhoria: a transferência grava o setor de origem e de destino (o setor do centro de custo), e o aceite move o bem
// de centro na mesma transação, relendo a versão do pedido e do bem.
// Melhoria: o número do inventário vem da sequencia_negocio do estabelecimento; a plaqueta gerada também, no formato
// do domínio (`formatarPlaqueta`, chamado com o número da sequência) e partindo da maior plaqueta já cadastrada no
// formato (o cliente migrado não colide); uma plaqueta já usada é pulada, nunca recusada.
// Melhoria: a baixa grava o motivo de baixa do cadastro (motivo_baixa_bem, pela FK), não o motivo em texto livre; o
// texto fica como a justificativa.
// Melhoria: a semente dos grupos (IN RFB) entra no cadastro do cliente na primeira gravação, na mesma transação.
// O laudo do bem grava em laudo_bem (o PDF fica no armazenamento, pela chave do SHA-256).
// O cálculo da depreciação grava o cabeçalho em calculo_depreciacao (uma rodada vigente por competência, pela chave
// gerada `vigente_chave`) e as cotas em cota_depreciacao ligadas a ele; o estorno marca o cálculo como estornado (com
// quem, quando, motivo e origem) e exclui as cotas dele, de modo que o acumulado e o recálculo leem só as vigentes. O
// ajuste de valor do bem (revisão de estimativa, recuperabilidade, reavaliação) e o seu estorno gravam em
// ajuste_valor_bem; o último ajuste vigente (fora a reavaliação) é o marco da depreciação seguinte. Os lotes contábeis
// liberados do patrimônio (lote_contabil) travam o estorno da competência; a conta da perda por recuperabilidade vem do
// grupo do bem. O responsável pelo bem é um usuário (responsavel_usuario_id), achado pelo login ou pelo nome exato; o
// doador e a data do termo de doação ficam no próprio bem.
import { GRUPOS_BEM, type VersaoGrupoBem } from '@sgh/contratos';
import {
  type ContextoOperacao,
  definirOperacao,
  ErroOperacao,
  type Executor,
  garantirSequencia,
  type Leitor,
  type Operacao,
  recusa,
  restricaoUnicaViolada,
  type ResultadoOperacao,
  travarEConferir,
  type TxOperacao,
} from '@sgh/nucleo';
import { ultimoDiaDaCompetencia } from '@sgh/dominio-contabil';
import { z } from 'zod';
import { registrarArquivoGuardado, retencaoAte } from '../tiss/armazem-xml.js';
import { ErroProblema } from '../../problema.filter.js';
import type { RegistroTrilhaTela } from '../cadastro/tipos.js';
import {
  estornarFatosDaOrigem,
  publicarFatos,
  TABELAS_PUBLICACAO_FATO,
} from '../contabil/publicacao-fato.js';
import type { ContextoPatrimonio, PortaPatrimonio } from './porta.js';
import type {
  AjusteDoBem,
  AjusteNovo,
  MarcoDoAjuste,
  PlanoDepreciacao,
  SituacaoParaAjuste,
  SituacaoParaEstorno,
  SituacaoParaEstornoAjuste,
  TipoAjusteBem,
  AlteracaoDoBem,
  BemDaCompetencia,
  BemEsperado,
  BemRegistrado,
  CadastroDeBens,
  CalculoRegistrado,
  CotaRegistrada,
  DominiosPatrimonio,
  EstornoDeCalculo,
  FiltroBens,
  GrupoBemNovo,
  GrupoDoBem,
  InventarioRegistrado,
  ItemDaNota,
  LaudoDoBem,
  LeituraNova,
  LeituraRegistrada,
  MovimentoNovo,
  MovimentoRegistrado,
  NotaDeEntrada,
  SituacaoBem,
} from './tipos.js';

/** O que a porta usa do NucleoProprio (os testes trocam). */
export interface NucleoPatrimonio {
  lerSomente<T>(
    contexto: { readonly cliente: string; readonly correlacao: string },
    fn: (l: Leitor) => Promise<T>,
  ): Promise<T>;
  criarExecutor(): Executor;
}

const TETO_DOMINIO = 2000;
const TETO_NOTAS_MES = 300;
const TETO_ITENS_NOTA = 500;
const TETO_MOVIMENTOS = 500;
const TETO_INVENTARIOS = 100;
const TETO_BENS_LEITURA = 20_000;
/** O patrimônio é do estabelecimento: uma só "empresa" no contrato da tela. */
const EMPRESA_UNICA = 1;
const BASE_COTA = 'societaria';

const texto = (v: unknown): string | null => {
  if (v === null || v === undefined) return null;
  const t = String(v).trim();
  return t === '' ? null : t;
};
const inteiro = (v: unknown): number => {
  const n = Number(v ?? 0);
  return Number.isFinite(n) ? Math.trunc(n) : 0;
};
const inteiroOuNulo = (v: unknown): number | null =>
  v === null || v === undefined || v === '' ? null : inteiro(v);
const booleano = (v: unknown): boolean => v === true || v === 1 || v === '1' || v === 1n;
/** DECIMAL do banco em centavos, sem erro de ponto flutuante. */
function centavos(v: unknown): number {
  if (v === null || v === undefined || v === '') return 0;
  const m = /^(-?)(\d+)(?:\.(\d{1,2})\d*)?$/.exec(String(v).trim());
  if (!m) return Math.round(Number(v) * 100);
  const c = Number(m[2]) * 100 + Number((m[3] ?? '').padEnd(2, '0'));
  return m[1] ? -c : c;
}
const decimal = (c: number): string =>
  `${c < 0 ? '-' : ''}${Math.trunc(Math.abs(c) / 100)}.${String(Math.abs(c) % 100).padStart(2, '0')}`;
const dataIso = (v: unknown): string | null => {
  if (v instanceof Date) return Number.isNaN(v.getTime()) ? null : v.toISOString().slice(0, 10);
  const t = texto(v);
  return t ? t.slice(0, 10) : null;
};
const instante = (v: unknown): string | null => {
  if (v instanceof Date) return Number.isNaN(v.getTime()) ? null : v.toISOString().slice(0, 23);
  const t = texto(v);
  return t ? t.replace(' ', 'T').slice(0, 23) : null;
};
const codigoNumerico = (v: unknown): number | null => {
  const t = texto(v);
  return t && /^\d{1,15}$/.test(t) ? Number(t) : null;
};
/** "AAAA-MM" → primeiro dia do mês. */
const primeiroDia = (competencia: string) => `${competencia.slice(0, 7)}-01`;

const SITUACOES_BEM: Readonly<Record<string, SituacaoBem>> = {
  ativo: 'ativo',
  emprestado: 'emprestado',
  comodato: 'emprestado',
  em_manutencao: 'ativo',
  baixado: 'baixado',
};
const RESULTADO_PARA_BANCO: Readonly<Record<string, string>> = {
  conforme: 'conforme',
  'outro-local': 'outro_local',
  'nao-cadastrado': 'nao_cadastrado',
  baixado: 'baixado',
  emprestado: 'emprestado',
  repetida: 'repetida',
};
const RESULTADO_DO_BANCO: Readonly<Record<string, string>> = Object.fromEntries(
  Object.entries(RESULTADO_PARA_BANCO).map(([k, v]) => [v, k]),
);

const desatualizado = (o = 'O bem') =>
  recusa('desatualizado', `${o} mudou depois que você abriu. Abra de novo.`);
const naoEncontrado = (o: string) =>
  new ErroOperacao(404, 'nao-encontrado', `${o} não encontrado`, `${o} não existe neste estabelecimento.`);

const SQL_LAUDO = `
  SELECT d.id, d.bem_patrimonial_id, d.nome_arquivo, d.descricao, d.chave_armazenamento, d.sha256, d.tamanho_bytes,
         d.criado_em, u.login
    FROM laudo_bem d
    JOIN bem_patrimonial b ON b.id = d.bem_patrimonial_id
    LEFT JOIN usuario u ON u.id = d.criado_por
   WHERE b.estabelecimento_id = ? AND d.excluido_em IS NULL`;

function laudoDe(x: Record<string, unknown>): LaudoDoBem {
  return {
    id: inteiro(x['id']),
    bem: inteiro(x['bem_patrimonial_id']),
    nome: texto(x['nome_arquivo']) ?? '',
    descricao: texto(x['descricao']) ?? '',
    chave: texto(x['chave_armazenamento']) ?? '',
    sha256: texto(x['sha256']) ?? '',
    tamanho: inteiro(x['tamanho_bytes']),
    enviadoPor: texto(x['login']) ?? '',
    enviadoEm: instante(x['criado_em']) ?? '',
  };
}

// ── Leituras: SQL ─────────────────────────────────────────────────────────────────────────────────────────────────

const COLUNAS_BEM = `b.id, b.plaqueta, b.descricao, g.codigo AS grupo, b.origem_bem_id, o.descricao AS onome,
  b.nota_entrada_id, b.nota_entrada_item_id, n.numero_documento AS nf, n.serie, n.data_entrada AS ndata,
  f.razao_social AS fnome, ni.insumo_id AS item_cod, i.nome AS inome, b.termo_doacao_numero, b.termo_doacao_data, b.termo_doacao_doador, b.data_aquisicao,
  b.valor_aquisicao, b.valor_residual, b.vida_util_meses, b.coeficiente_turno_id, k.descricao AS kdesc,
  k.coeficiente AS kperc, b.inicio_depreciacao, b.depreciavel, b.centro_custo_id, c.codigo AS ccod, c.nome AS cnome,
  b.local_detalhe, b.tipo_responsavel_bem_id, t.descricao AS tnome, ur.nome AS rnome, b.marca, b.modelo,
  b.numero_serie, b.situacao, b.data_baixa, b.versao, uc.login AS criado_login, b.criado_em,
  ua.login AS alterado_login, b.alterado_em,
  (SELECT COALESCE(SUM(d.valor_cota), 0) FROM cota_depreciacao d
    WHERE d.bem_patrimonial_id = b.id AND d.base = '${BASE_COTA}' AND d.excluido_em IS NULL) AS ac,
  (SELECT COUNT(*) FROM cota_depreciacao d
    WHERE d.bem_patrimonial_id = b.id AND d.base = '${BASE_COTA}' AND d.excluido_em IS NULL) AS nc,
  (SELECT MAX(d.competencia) FROM cota_depreciacao d
    WHERE d.bem_patrimonial_id = b.id AND d.base = '${BASE_COTA}' AND d.excluido_em IS NULL) AS uc,
  (SELECT m.id FROM movimento_bem m WHERE m.bem_patrimonial_id = b.id AND m.situacao = 'pendente'
    ORDER BY m.id LIMIT 1) AS mpid,
  (SELECT m.tipo_movimento FROM movimento_bem m WHERE m.bem_patrimonial_id = b.id AND m.situacao = 'pendente'
    ORDER BY m.id LIMIT 1) AS mptipo`;

const DE_BEM = `bem_patrimonial b
  JOIN grupo_bem g ON g.id = b.grupo_bem_id
  LEFT JOIN origem_bem o ON o.id = b.origem_bem_id
  LEFT JOIN nota_entrada n ON n.id = b.nota_entrada_id
  LEFT JOIN empresa_fornecedora f ON f.id = n.empresa_fornecedora_id
  LEFT JOIN nota_entrada_item ni ON ni.id = b.nota_entrada_item_id
  LEFT JOIN insumo i ON i.id = ni.insumo_id
  LEFT JOIN coeficiente_turno k ON k.id = b.coeficiente_turno_id
  LEFT JOIN centro_custo c ON c.id = b.centro_custo_id
  LEFT JOIN tipo_responsavel_bem t ON t.id = b.tipo_responsavel_bem_id
  LEFT JOIN usuario ur ON ur.id = b.responsavel_usuario_id
  LEFT JOIN usuario uc ON uc.id = b.criado_por
  LEFT JOIN usuario ua ON ua.id = b.alterado_por`;

function bemDaLinha(x: Record<string, unknown>): BemRegistrado {
  const temNota = x['nota_entrada_id'] != null;
  const coef = inteiroOuNulo(x['coeficiente_turno_id']);
  const tipo = inteiroOuNulo(x['tipo_responsavel_bem_id']);
  const mp = inteiroOuNulo(x['mpid']);
  const criadoEm = instante(x['criado_em']) ?? '';
  const uc = dataIso(x['uc']);
  return {
    id: inteiro(x['id']),
    plaqueta: texto(x['plaqueta']) ?? '',
    descricao: texto(x['descricao']) ?? '',
    grupo: texto(x['grupo']) ?? 'outros',
    origem: { id: inteiro(x['origem_bem_id']), nome: texto(x['onome']) ?? '' },
    documento: temNota ? 'nota' : 'termo',
    nota: temNota
      ? {
          id: inteiro(x['nota_entrada_id']),
          idItem: inteiro(x['nota_entrada_item_id']),
          numero: texto(x['nf']),
          serie: texto(x['serie']),
          data: dataIso(x['ndata']),
          fornecedor: texto(x['fnome']),
          item: inteiroOuNulo(x['item_cod']),
          itemNome: texto(x['inome']),
        }
      : null,
    termo: temNota
      ? null
      : {
          numero: texto(x['termo_doacao_numero']) ?? '',
          data: dataIso(x['termo_doacao_data']) ?? dataIso(x['data_aquisicao']) ?? '',
          doador: texto(x['termo_doacao_doador']) ?? '',
        },
    empresa: EMPRESA_UNICA,
    dataAquisicao: dataIso(x['data_aquisicao']) ?? '',
    valorCent: centavos(x['valor_aquisicao']),
    residualCent: centavos(x['valor_residual']),
    vidaUtilMeses: inteiro(x['vida_util_meses']) || 1,
    coeficiente:
      coef === null
        ? null
        : { id: coef, descricao: texto(x['kdesc']) ?? '', percentual: Number(x['kperc'] ?? 1) || 1 },
    inicioDepreciacao: (dataIso(x['inicio_depreciacao']) ?? '').slice(0, 7),
    depreciavel: booleano(x['depreciavel']),
    centro: {
      id: inteiro(x['centro_custo_id']),
      codigo: codigoNumerico(x['ccod']),
      nome: texto(x['cnome']) ?? '',
    },
    localDetalhe: texto(x['local_detalhe']),
    tipoResponsavel: tipo === null ? null : { id: tipo, nome: texto(x['tnome']) ?? '' },
    responsavel: texto(x['rnome']),
    marca: texto(x['marca']),
    modelo: texto(x['modelo']),
    numeroSerie: texto(x['numero_serie']),
    situacao: SITUACOES_BEM[String(x['situacao'])] ?? 'ativo',
    baixadoEm: dataIso(x['data_baixa']),
    acumuladaCent: centavos(x['ac']),
    cotas: inteiro(x['nc']),
    ultimaCompetencia: uc ? uc.slice(0, 7) : null,
    movimentoPendente: mp === null ? null : { id: mp, tipo: texto(x['mptipo']) ?? 'transferencia' },
    versao: inteiro(x['versao']),
    criadoPor: texto(x['criado_login']) ?? '',
    criadoEm,
    alteradoPor: texto(x['alterado_login']) ?? texto(x['criado_login']) ?? '',
    alteradoEm: instante(x['alterado_em']) ?? criadoEm,
  };
}

const COLUNAS_MOV = `m.id, m.bem_patrimonial_id, b.plaqueta, b.descricao, m.tipo_movimento, m.situacao, m.data_movimento,
  m.origem_centro_custo_id, co.codigo AS cocod, co.nome AS conome, m.destino_centro_custo_id, cd.codigo AS cdcod,
  cd.nome AS cdnome, m.destino_responsavel, m.terceiro, m.retorno_previsto, m.numero_termo, m.motivo, m.valor_venda,
  us.login AS solicitado_login, m.ocorrido_em, ud.login AS decidido_login, m.decidido_em, m.motivo_decisao, m.versao`;
const DE_MOV = `movimento_bem m
  JOIN bem_patrimonial b ON b.id = m.bem_patrimonial_id
  LEFT JOIN centro_custo co ON co.id = m.origem_centro_custo_id
  LEFT JOIN centro_custo cd ON cd.id = m.destino_centro_custo_id
  LEFT JOIN usuario us ON us.id = m.usuario_id
  LEFT JOIN usuario ud ON ud.id = m.decidido_por_usuario_id`;

function movDaLinha(x: Record<string, unknown>): MovimentoRegistrado {
  const destino = inteiroOuNulo(x['destino_centro_custo_id']);
  return {
    id: inteiro(x['id']),
    bem: {
      id: inteiro(x['bem_patrimonial_id']),
      plaqueta: texto(x['plaqueta']) ?? '',
      descricao: texto(x['descricao']) ?? '',
    },
    tipo: texto(x['tipo_movimento']) ?? '',
    situacao: texto(x['situacao']) ?? '',
    data: dataIso(x['data_movimento']) ?? '',
    origem: {
      id: inteiro(x['origem_centro_custo_id']),
      codigo: codigoNumerico(x['cocod']),
      nome: texto(x['conome']) ?? '',
    },
    destino:
      destino === null
        ? null
        : { id: destino, codigo: codigoNumerico(x['cdcod']), nome: texto(x['cdnome']) ?? '' },
    destinoResponsavel: texto(x['destino_responsavel']),
    terceiro: texto(x['terceiro']),
    retornoPrevisto: dataIso(x['retorno_previsto']),
    termoNumero: texto(x['numero_termo']),
    motivo: texto(x['motivo']) ?? '',
    valorVendaCent: x['valor_venda'] == null ? null : centavos(x['valor_venda']),
    referencia: null,
    solicitadoPor: texto(x['solicitado_login']) ?? '',
    solicitadoEm: instante(x['ocorrido_em']) ?? '',
    decididoPor: texto(x['decidido_login']),
    decididoEm: instante(x['decidido_em']),
    decisaoMotivo: texto(x['motivo_decisao']),
    versao: inteiro(x['versao']),
  };
}

const COLUNAS_INV = `v.id, v.descricao, v.centro_custo_id, c.codigo AS ccod, c.nome AS cnome, v.situacao,
  ua.login AS aberto_login, v.criado_em, v.encerrado_em, ue.login AS alterado_login, v.cancelado_em,
  uk.login AS cancelado_login, v.motivo_cancelamento`;
const DE_INV = `inventario_bem v
  LEFT JOIN centro_custo c ON c.id = v.centro_custo_id
  LEFT JOIN usuario ua ON ua.id = v.criado_por
  LEFT JOIN usuario ue ON ue.id = v.alterado_por
  LEFT JOIN usuario uk ON uk.id = v.cancelamento_usuario_id`;

function invDaLinha(x: Record<string, unknown>): InventarioRegistrado {
  const centro = inteiroOuNulo(x['centro_custo_id']);
  const situacao =
    x['situacao'] === 'encerrado' ? 'encerrado' : x['situacao'] === 'cancelado' ? 'cancelado' : 'aberto';
  return {
    id: inteiro(x['id']),
    descricao: texto(x['descricao']) ?? '',
    centro:
      centro === null
        ? null
        : { id: centro, codigo: codigoNumerico(x['ccod']), nome: texto(x['cnome']) ?? '' },
    situacao,
    // O número de esperados e o resumo do encerramento ainda não têm coluna (pedido): o serviço recalcula ao vivo.
    esperados: null,
    resumo: null,
    abertoPor: texto(x['aberto_login']) ?? '',
    abertoEm: instante(x['criado_em']) ?? '',
    encerradoPor: situacao === 'encerrado' ? texto(x['alterado_login']) : null,
    encerradoEm: instante(x['encerrado_em']),
    canceladoPor: texto(x['cancelado_login']),
    canceladoEm: instante(x['cancelado_em']),
    motivoCancelamento: texto(x['motivo_cancelamento']),
  };
}

const COLUNAS_NOTA = `n.id, YEAR(n.data_entrada) AS ano, MONTH(n.data_entrada) AS mes, n.numero, n.numero_documento,
  n.serie, n.data_entrada, f.razao_social, n.valor_total,
  (SELECT COUNT(*) FROM nota_entrada_item i WHERE i.nota_entrada_id = n.id AND i.excluido_em IS NULL) AS ni`;

function notaDaLinha(x: Record<string, unknown>): NotaDeEntrada {
  return {
    id: inteiro(x['id']),
    ano: inteiro(x['ano']),
    mes: inteiro(x['mes']),
    doc: inteiro(x['numero']),
    numero: texto(x['numero_documento']),
    serie: texto(x['serie']),
    data: dataIso(x['data_entrada']),
    fornecedor: texto(x['razao_social']),
    empresa: EMPRESA_UNICA,
    totalCent: centavos(x['valor_total']),
    itens: inteiro(x['ni']),
  };
}

const COLUNAS_ITEM = `i.id, i.nota_entrada_id, i.sequencia, i.insumo_id, s.nome, i.quantidade_estoque, i.valor_total,
  (SELECT COUNT(*) FROM bem_patrimonial b WHERE b.nota_entrada_item_id = i.id AND b.excluido_em IS NULL) AS ja`;

function itemDaLinha(x: Record<string, unknown>): ItemDaNota {
  return {
    id: inteiro(x['id']),
    nota: inteiro(x['nota_entrada_id']),
    seq: inteiroOuNulo(x['sequencia']),
    item: inteiro(x['insumo_id']),
    nome: texto(x['nome']) ?? '',
    quantidade: Math.trunc(Number(x['quantidade_estoque'] ?? 0)),
    valorTotalCent: centavos(x['valor_total']),
    jaCadastrados: inteiro(x['ja']),
  };
}

// ── Entradas das operações (Zod) ──────────────────────────────────────────────────────────────────────────────────

const dadosZ = z.unknown();
const bemNovoZ = z.object({
  plaqueta: z
    .string()
    .regex(/^[A-Z0-9-]{1,20}$/)
    .nullable(),
  descricao: z.string().trim().min(1).max(150),
  grupo: z.string().min(1).max(30),
  origem: z.number().int().positive(),
  documento: z.enum(['nota', 'termo']),
  nota: z.number().int().positive().nullable(),
  itemNota: z.number().int().positive().nullable(),
  termoNumero: z.string().max(40).nullable(),
  termoData: z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/)
    .nullable(),
  termoDoador: z.string().max(120).nullable(),
  responsavelUsuario: z.number().int().positive().nullable(),
  dataAquisicao: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  valorCent: z.number().int().min(0),
  residualCent: z.number().int().min(0),
  vidaUtilMeses: z.number().int().min(1).max(1200),
  coeficiente: z.number().int().positive().nullable(),
  inicioDepreciacao: z.string().regex(/^\d{4}-\d{2}$/),
  depreciavel: z.boolean(),
  centro: z.number().int().positive(),
  localDetalhe: z.string().max(80).nullable(),
  tipoResponsavel: z.number().int().positive().nullable(),
  marca: z.string().max(50).nullable(),
  modelo: z.string().max(50).nullable(),
  numeroSerie: z.string().max(50).nullable(),
});
const cadastrarZ = z.object({
  bens: z.array(bemNovoZ).min(1).max(500),
  item: z
    .object({
      id: z.number().int().positive(),
      unidades: z.number().int().min(1),
      jaCadastrados: z.number().int().min(0),
    })
    .nullable(),
  dados: dadosZ,
});
const alterarZ = z.object({
  id: z.number().int().positive(),
  versao: z.number().int().min(0),
  descricao: z.string().trim().min(1).max(150),
  grupo: z.string().min(1).max(30),
  localDetalhe: z.string().max(80).nullable(),
  tipoResponsavel: z.number().int().positive().nullable(),
  responsavelUsuario: z.number().int().positive().nullable(),
  marca: z.string().max(50).nullable(),
  modelo: z.string().max(50).nullable(),
  numeroSerie: z.string().max(50).nullable(),
  vidaUtilMeses: z.number().int().min(1).max(1200),
  residualCent: z.number().int().min(0),
  coeficiente: z.number().int().positive().nullable(),
  inicioDepreciacao: z.string().regex(/^\d{4}-\d{2}$/),
  depreciavel: z.boolean(),
  dados: dadosZ,
});
const movimentoZ = z.object({
  bem: z.number().int().positive(),
  versaoBem: z.number().int().min(0),
  tipo: z.enum(['transferencia', 'emprestimo', 'comodato', 'devolucao', 'baixa']),
  situacao: z.enum(['pendente', 'concluido']),
  data: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  origem: z.number().int().positive(),
  destino: z.number().int().positive().nullable(),
  destinoResponsavel: z.string().max(80).nullable(),
  terceiro: z.string().max(120).nullable(),
  retornoPrevisto: z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/)
    .nullable(),
  termoNumero: z.string().max(40).nullable(),
  motivo: z.string().max(400),
  motivoBaixa: z.number().int().positive().nullable().default(null),
  valorVendaCent: z.number().int().min(0).nullable(),
  efeito: z
    .object({ situacao: z.enum(['ativo', 'emprestado', 'baixado']), baixadoEm: z.string().nullable() })
    .nullable(),
  dados: dadosZ,
});
const decidirZ = z.object({
  id: z.number().int().positive(),
  versao: z.number().int().min(0),
  aceitar: z.boolean(),
  motivo: z.string().max(400).nullable(),
  dados: dadosZ,
});
const cancelarMovZ = z.object({
  id: z.number().int().positive(),
  versao: z.number().int().min(0),
  motivo: z.string().max(400),
  dados: dadosZ,
});
const abrirInvZ = z.object({
  descricao: z.string().trim().min(1).max(150),
  centro: z.number().int().positive().nullable(),
  dados: dadosZ,
});
const leituraZ = z.object({
  inventario: z.number().int().positive(),
  codigo: z.string().trim().min(1).max(30),
  bem: z.number().int().positive().nullable(),
  resultado: z.enum(['conforme', 'outro-local', 'nao-cadastrado', 'baixado', 'emprestado', 'repetida']),
  observacao: z.string().max(300).nullable(),
  dados: dadosZ,
});
const encerrarInvZ = z.object({ id: z.number().int().positive(), dados: dadosZ });
const cancelarInvZ = z.object({
  id: z.number().int().positive(),
  motivo: z.string().trim().min(1).max(500),
  dados: dadosZ,
});
const grupoZ = z.object({
  codigo: z.string().trim().min(1).max(30),
  nome: z.string().trim().min(1).max(150),
  vidaUtilMeses: z.number().int().min(1).max(1200),
  conta: z.string().max(40).nullable(),
  dados: dadosZ,
});
const grupoVersaoZ = grupoZ.extend({
  versaoVista: z.number().int().min(0),
  motivo: z.string().trim().min(1).max(500),
});
const situacaoGrupoZ = z.object({
  codigo: z.string().min(1).max(30),
  versaoVista: z.number().int().min(0),
  motivo: z.string().trim().min(1).max(500),
  ativo: z.boolean(),
  dados: dadosZ,
});
const excluirGrupoZ = z.object({
  codigo: z.string().min(1).max(30),
  versaoVista: z.number().int().min(0),
  motivo: z.string().trim().min(1).max(500),
  dados: dadosZ,
});

// ── Apoio das gravações ───────────────────────────────────────────────────────────────────────────────────────────

const TABELAS_GRUPO = ['grupo_bem'] as const;

/** A semente dos grupos (IN RFB) entra no cadastro do cliente na primeira gravação de grupo ou de bem. */
async function garantirSementeGrupos(tx: TxOperacao): Promise<void> {
  const um = await tx.uma('SELECT id FROM grupo_bem LIMIT 1');
  if (um) return;
  for (const [codigo, g] of Object.entries(GRUPOS_BEM))
    try {
      await tx.incluir('grupo_bem', {
        codigo,
        descricao: g.rotulo,
        depreciavel: true,
        vida_util_societaria_meses: g.vidaUtilMeses,
        taxa_depreciacao_societaria: Math.min(100, 1200 / g.vidaUtilMeses).toFixed(4),
        ativo: true,
      });
    } catch (e) {
      // Outra transação semeou ao mesmo tempo: o grupo já existe e vale.
      if (!restricaoUnicaViolada(e)) throw e;
    }
}

async function idDoGrupo(tx: TxOperacao | Leitor, codigo: string, ativo: boolean): Promise<number> {
  const g = await tx.uma<{ id: unknown; ativo: unknown }>(
    'SELECT id, ativo FROM grupo_bem WHERE codigo = ?',
    [codigo],
  );
  if (!g || (ativo && !booleano(g.ativo)))
    throw recusa('grupo-inexistente', `O grupo ${codigo} não existe ou está inativo.`);
  return inteiro(g.id);
}

async function idDaConta(tx: TxOperacao, conta: string | null): Promise<number | null> {
  if (conta === null) return null;
  const c = await tx.uma<{ id: unknown }>(
    "SELECT id FROM conta_contabil WHERE classificacao = ? AND tipo = 'analitica' AND ativo = TRUE AND excluido_em IS NULL",
    [conta],
  );
  if (!c) throw recusa('conta-inexistente', `A conta ${conta} não é analítica e ativa no plano de contas.`);
  return inteiro(c.id);
}

/** O centro de custo do estabelecimento, com o setor (a transferência grava o setor de origem e de destino). */
async function centroDoEstabelecimento(tx: TxOperacao, id: number): Promise<{ setor: number | null }> {
  const c = await tx.uma<{ setor_funcional_id: unknown }>(
    'SELECT setor_funcional_id FROM centro_custo WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
    [id, tx.contexto.estabelecimento],
  );
  if (!c) throw recusa('centro-inexistente', 'O centro de custo não é deste estabelecimento.');
  return { setor: inteiroOuNulo(c.setor_funcional_id) };
}

async function travarBem(tx: TxOperacao, id: number, versao: number): Promise<Record<string, unknown>> {
  const b = await travarEConferir(tx, {
    tabela: 'bem_patrimonial',
    id,
    colunas: ['estabelecimento_id', 'situacao', 'centro_custo_id', 'excluido_em'],
  });
  if (Number(b['estabelecimento_id']) !== tx.contexto.estabelecimento || b['excluido_em'] != null)
    throw naoEncontrado('Bem');
  if (inteiro(b['versao']) !== versao) throw desatualizado();
  return b;
}

const situacaoNoBanco = (s: SituacaoBem, tipo: string): string =>
  s === 'emprestado' && tipo === 'comodato' ? 'comodato' : s;

// ── Depreciação e ajuste de valor ─────────────────────────────────────────────────────────────────────────────────

const LOGIN_DE = (col: string) => `(SELECT u.login FROM usuario u WHERE u.id = ${col})`;

const SQL_CALCULO = `
  SELECT k.id, k.competencia, k.rodada, k.bens_calculados, k.bens_ignorados, k.valor_total, k.criado_em,
         k.estornado_em, k.motivo_estorno, k.origem_estorno, k.versao, ${LOGIN_DE('k.criado_por')} AS login,
         ${LOGIN_DE('k.estorno_usuario_id')} AS estornado_login
    FROM calculo_depreciacao k
   WHERE k.estabelecimento_id = ? AND k.base = '${BASE_COTA}' AND k.excluido_em IS NULL`;

function calculoDaLinha(x: Record<string, unknown>): CalculoRegistrado {
  return {
    id: inteiro(x['id']),
    empresa: EMPRESA_UNICA,
    competencia: (dataIso(x['competencia']) ?? '').slice(0, 7),
    bens: inteiro(x['bens_calculados']),
    ignorados: inteiro(x['bens_ignorados']),
    totalCent: centavos(x['valor_total']),
    calculadoPor: texto(x['login']) ?? '',
    calculadoEm: instante(x['criado_em']) ?? '',
    rodada: inteiro(x['rodada']) || 1,
  };
}

/** Tipo do ajuste: contrato → banco (e o inverso na leitura). */
const TIPO_AJUSTE_PARA_BANCO: Readonly<Record<TipoAjusteBem, string>> = {
  'revisao-estimativa': 'revisao_estimativa',
  impairment: 'impairment',
  reavaliacao: 'reavaliacao',
};
const TIPO_AJUSTE_DO_BANCO: Readonly<Record<string, TipoAjusteBem>> = Object.fromEntries(
  Object.entries(TIPO_AJUSTE_PARA_BANCO).map(([k, v]) => [v, k as TipoAjusteBem]),
);

const SQL_AJUSTE = `
  SELECT a.id, a.bem_patrimonial_id, a.tipo, a.competencia_marco, a.data_ajuste, a.valor_contabil_antes,
         a.valor_contabil_depois, a.depreciacao_acumulada_marco, a.valor_perda, a.valor_residual, a.vida_restante_meses,
         a.valor_justo, a.laudo_bem_id, a.motivo, a.origem_ajuste, a.criado_em, a.estornado_em, a.data_estorno,
         a.motivo_estorno, a.origem_estorno, a.versao, b.centro_custo_id, g.codigo AS grupo, b.plaqueta,
         ${LOGIN_DE('a.criado_por')} AS login, ${LOGIN_DE('a.estorno_usuario_id')} AS estornado_login
    FROM ajuste_valor_bem a JOIN bem_patrimonial b ON b.id = a.bem_patrimonial_id
    JOIN grupo_bem g ON g.id = b.grupo_bem_id
   WHERE b.estabelecimento_id = ? AND a.excluido_em IS NULL`;

function ajusteDaLinha(x: Record<string, unknown>): AjusteDoBem {
  return {
    id: inteiro(x['id']),
    bem: inteiro(x['bem_patrimonial_id']),
    empresa: EMPRESA_UNICA,
    tipo: TIPO_AJUSTE_DO_BANCO[String(x['tipo'])] ?? 'revisao-estimativa',
    competenciaMarco: (dataIso(x['competencia_marco']) ?? '').slice(0, 7),
    data: dataIso(x['data_ajuste']) ?? '',
    centro: inteiro(x['centro_custo_id']),
    grupo: texto(x['grupo']) ?? '',
    plaqueta: texto(x['plaqueta']) ?? '',
    valorContabilAntesCent: centavos(x['valor_contabil_antes']),
    valorContabilDepoisCent: centavos(x['valor_contabil_depois']),
    acumuladaMarcoCent: centavos(x['depreciacao_acumulada_marco']),
    perdaCent: centavos(x['valor_perda']),
    residualCent: centavos(x['valor_residual']),
    vidaRestanteMeses: inteiro(x['vida_restante_meses']),
    valorJustoCent: x['valor_justo'] == null ? null : centavos(x['valor_justo']),
    laudo: inteiroOuNulo(x['laudo_bem_id']),
    motivo: texto(x['motivo']) ?? '',
    origem: texto(x['origem_ajuste']) ?? '',
    registradoPor: texto(x['login']) ?? '',
    registradoEm: instante(x['criado_em']) ?? '',
    estorno: x['estornado_em']
      ? {
          data: dataIso(x['data_estorno']) ?? '',
          motivo: texto(x['motivo_estorno']) ?? '',
          origem: texto(x['origem_estorno']) ?? '',
          estornadoPor: texto(x['estornado_login']) ?? '',
          estornadoEm: instante(x['estornado_em']) ?? '',
        }
      : null,
  };
}

const marcoDaLinha = (x: Record<string, unknown>): MarcoDoAjuste => ({
  ajuste: inteiro(x['id']),
  competencia: (dataIso(x['competencia_marco']) ?? '').slice(0, 7),
  acumuladaCent: centavos(x['depreciacao_acumulada_marco']),
  baseCent: centavos(x['valor_contabil_depois']),
  residualCent: centavos(x['valor_residual']),
  vidaRestanteMeses: inteiro(x['vida_restante_meses']),
});

const SQL_MARCO = `
  SELECT a.id, a.bem_patrimonial_id, a.competencia_marco, a.depreciacao_acumulada_marco, a.valor_contabil_depois,
         a.valor_residual, a.vida_restante_meses
    FROM ajuste_valor_bem a JOIN bem_patrimonial b ON b.id = a.bem_patrimonial_id
   WHERE b.estabelecimento_id = ? AND a.excluido_em IS NULL AND a.estornado_em IS NULL AND a.tipo <> 'reavaliacao'`;

/** O marco vigente de um bem (o ajuste mais novo não estornado, fora a reavaliação), antes da competência se dada. */
async function marcoDoBem(
  l: Leitor,
  est: number,
  bem: number,
  antesDe: string | null,
): Promise<MarcoDoAjuste | null> {
  const x = await l.uma(
    `${SQL_MARCO} AND a.bem_patrimonial_id = ? ${antesDe ? 'AND a.competencia_marco < ?' : ''} ORDER BY a.id DESC LIMIT 1`,
    antesDe ? [est, bem, primeiroDia(antesDe)] : [est, bem],
  );
  return x ? marcoDaLinha(x) : null;
}

/** Os marcos vigentes antes da competência, por bem (o mais novo de cada um). */
async function marcosDaCompetencia(l: Leitor, est: number, dia: string): Promise<Map<number, MarcoDoAjuste>> {
  const m = new Map<number, MarcoDoAjuste>();
  for (const x of await l.consultar(`${SQL_MARCO} AND a.competencia_marco < ? ORDER BY a.id DESC`, [
    est,
    dia,
  ])) {
    const bem = inteiro(x['bem_patrimonial_id']);
    if (!m.has(bem)) m.set(bem, marcoDaLinha(x));
  }
  return m;
}

/** Lotes contábeis do patrimônio já liberados na competência (AAAA-MM) ou no exercício (AAAA) da data. */
async function lotesLiberados(
  l: Leitor,
  est: number,
  data: string,
): Promise<{ periodo: string; exportadoEm: string }[]> {
  const dia = primeiroDia(data);
  return (
    await l.consultar(
      `SELECT competencia, liberado_em FROM lote_contabil
        WHERE estabelecimento_id = ? AND modulo_origem = 'patrimonio' AND situacao = 'liberado' AND excluido_em IS NULL
          AND YEAR(competencia) = YEAR(?) ORDER BY competencia`,
      [est, dia],
    )
  )
    .map((x) => ({
      periodo: (dataIso(x['competencia']) ?? '').slice(0, 7),
      exportadoEm: instante(x['liberado_em']) ?? '',
    }))
    .filter((x) => x.periodo === dia.slice(0, 7))
    .concat([]);
}

const calcularZ = z.object({
  competencia: z.string().regex(/^\d{4}-\d{2}$/),
  ignorados: z.number().int().min(0),
  totalCent: z.number().int().min(0),
  cotas: z
    .array(
      z.object({
        bem: z.number().int().positive(),
        baseCent: z.number().int().min(0),
        vidaUtilMeses: z.number().int().min(1).max(1200),
        acumuladaAntesCent: z.number().int().min(0),
        valorCent: z.number().int().min(0),
      }),
    )
    .max(TETO_BENS_LEITURA),
  dados: dadosZ,
});

/** O bem como o fato contábil precisa: centro de custo onde está, grupo e plaqueta (ADR 0003: publicado na hora). */
async function fatosDosBens(
  tx: TxOperacao,
  bens: readonly number[],
): Promise<{ id: number; est: number; centro: number | null; grupo: string | null; plaqueta: string }[]> {
  if (bens.length === 0) return [];
  const rs = await tx.consultar(
    `SELECT b.id, b.estabelecimento_id, b.centro_custo_id, b.plaqueta, g.codigo AS grupo
       FROM bem_patrimonial b LEFT JOIN grupo_bem g ON g.id = b.grupo_bem_id
      WHERE b.id IN (${bens.map(() => '?').join(',')})`,
    [...bens],
  );
  return rs.map((r: Record<string, unknown>) => ({
    id: Number(r['id']),
    est: Number(r['estabelecimento_id']),
    centro: r['centro_custo_id'] == null ? null : Number(r['centro_custo_id']),
    grupo: r['grupo'] == null ? null : String(r['grupo']),
    plaqueta: String(r['plaqueta'] ?? ''),
  }));
}

/** Data de hoje no fuso do hospital (a data contábil do estorno da depreciação). */
function hojeNoBrasil(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(new Date());
}

/** Um fato `depreciacao` por cota, no último dia da competência, pelo centro de custo onde o bem está. */
async function publicarFatosDaDepreciacao(
  tx: TxOperacao,
  est: number,
  competencia: string,
  cotas: readonly { id: number; bem: number; valorCent: number }[],
): Promise<void> {
  const bens = new Map(
    (
      await fatosDosBens(
        tx,
        cotas.map((k) => k.bem),
      )
    ).map((b) => [b.id, b]),
  );
  const data = ultimoDiaDaCompetencia(competencia);
  await publicarFatos(
    tx,
    est,
    cotas.map((k) => {
      const b = bens.get(k.bem);
      return {
        tipo: 'depreciacao' as const,
        entidade: 'cota_depreciacao',
        entidadeId: k.id,
        data,
        valorCentavos: k.valorCent,
        centroCusto: b?.centro ?? null,
        documento: `depreciação ${competencia} bem ${b?.plaqueta ?? k.bem}`,
        campos: { grupoBem: b?.grupo ?? null, bem: k.bem },
      };
    }),
  );
}

const opCalcular = definirOperacao({
  nome: 'patrimonio.depreciacao.calcular',
  tabelas: ['calculo_depreciacao', 'cota_depreciacao', ...TABELAS_PUBLICACAO_FATO],
  entrada: calcularZ,
  async gravar(tx, x, ctx) {
    const dia = primeiroDia(x.competencia);
    const [ja] = await tx.consultarParaAtualizar(
      `SELECT id FROM calculo_depreciacao WHERE estabelecimento_id = ? AND competencia = ? AND base = '${BASE_COTA}'
          AND situacao = 'vigente' AND excluido_em IS NULL`,
      [ctx.estabelecimento, dia],
    );
    if (ja) throw recusa('ja-calculado', 'A depreciação desta competência já foi calculada.');
    const bens = [...new Set(x.cotas.map((k) => k.bem))];
    if (bens.length !== x.cotas.length)
      throw recusa('calculo-impedido', 'O cálculo traz o mesmo bem duas vezes.');
    if (bens.length > 0) {
      const achados = await tx.uma<{ n: unknown }>(
        `SELECT COUNT(*) AS n FROM bem_patrimonial WHERE estabelecimento_id = ? AND excluido_em IS NULL
            AND id IN (${bens.map(() => '?').join(',')})`,
        [ctx.estabelecimento, ...bens],
      );
      if (inteiro(achados?.n) !== bens.length) throw naoEncontrado('Bem');
    }
    const r = await tx.uma<{ n: unknown }>(
      `SELECT COALESCE(MAX(rodada), 0) + 1 AS n FROM calculo_depreciacao
        WHERE estabelecimento_id = ? AND competencia = ? AND base = '${BASE_COTA}'`,
      [ctx.estabelecimento, dia],
    );
    let id: number;
    try {
      id = await tx.incluir('calculo_depreciacao', {
        estabelecimento_id: ctx.estabelecimento,
        competencia: dia,
        base: BASE_COTA,
        rodada: inteiro(r?.n) || 1,
        bens_calculados: x.cotas.length,
        bens_ignorados: x.ignorados,
        valor_total: decimal(x.totalCent),
        situacao: 'vigente',
      });
    } catch (e) {
      if (restricaoUnicaViolada(e))
        throw recusa('ja-calculado', 'A depreciação desta competência já foi calculada.');
      throw e;
    }
    const cotasGravadas: { id: number; bem: number; valorCent: number }[] = [];
    for (const k of x.cotas) {
      const cota = await tx.incluir('cota_depreciacao', {
        bem_patrimonial_id: k.bem,
        calculo_depreciacao_id: id,
        competencia: dia,
        base: BASE_COTA,
        metodo: 'linear',
        valor_depreciavel: decimal(k.baseCent),
        taxa_anual_percentual: Math.min(100, Math.round((120_000 / k.vidaUtilMeses) * 100) / 10_000),
        valor_acumulado_anterior: decimal(k.acumuladaAntesCent),
        valor_cota: decimal(k.valorCent),
        valor_residual: decimal(Math.max(0, k.baseCent - k.acumuladaAntesCent - k.valorCent)),
      });
      cotasGravadas.push({ id: cota, bem: k.bem, valorCent: k.valorCent });
    }
    await publicarFatosDaDepreciacao(tx, Number(ctx.estabelecimento), x.competencia, cotasGravadas);
    return { id };
  },
  alvo: (_x, r) => ({ tabela: 'calculo_depreciacao', id: r.id }),
  trilha: (x) => ({ acao: 'inclusao', dados: x.dados }),
});

const opEstornarCalculo = definirOperacao({
  nome: 'patrimonio.depreciacao.estornar',
  tabelas: ['calculo_depreciacao', 'cota_depreciacao', 'ajuste_valor_bem', ...TABELAS_PUBLICACAO_FATO],
  entrada: z.object({
    calculo: z.number().int().positive(),
    motivo: z.string().trim().min(1).max(500),
    origem: z.string().min(1).max(30),
    dados: dadosZ,
  }),
  travar: (x) => ({
    tabela: 'calculo_depreciacao',
    id: x.calculo,
    colunas: ['estabelecimento_id', 'competencia', 'situacao', 'excluido_em'],
  }),
  async conferir(_tx, _x, ctx, relido) {
    if (
      !relido ||
      Number(relido['estabelecimento_id']) !== ctx.estabelecimento ||
      relido['excluido_em'] != null
    )
      throw naoEncontrado('Cálculo');
    if (relido['situacao'] !== 'vigente') throw desatualizado('O cálculo');
  },
  async gravar(tx, x, ctx) {
    const relido = await tx.uma<Record<string, unknown>>(
      'SELECT competencia, versao FROM calculo_depreciacao WHERE id = ?',
      [x.calculo],
    );
    const competencia = dataIso(relido?.['competencia']) ?? '';
    const posteriores = await tx.consultar(
      `SELECT DISTINCT b.plaqueta FROM ajuste_valor_bem a JOIN bem_patrimonial b ON b.id = a.bem_patrimonial_id
        WHERE b.estabelecimento_id = ? AND a.excluido_em IS NULL AND a.estornado_em IS NULL
          AND a.tipo <> 'reavaliacao' AND a.competencia_marco >= ? ORDER BY b.plaqueta`,
      [ctx.estabelecimento, competencia],
    );
    if (posteriores.length > 0)
      throw recusa(
        'ajuste-posterior',
        `Há ajuste de valor registrado depois desta depreciação (bens ${posteriores
          .map((p: Record<string, unknown>) => texto(p['plaqueta']))
          .join(', ')}): estorne o ajuste antes.`,
      );
    await tx.alterar('calculo_depreciacao', x.calculo, inteiro(relido?.['versao']), {
      situacao: 'estornado',
      estornado_em: new Date(),
      estorno_usuario_id: ctx.usuario,
      motivo_estorno: x.motivo,
      origem_estorno: x.origem,
    });
    const cotas = await tx.consultarParaAtualizar(
      'SELECT id, versao FROM cota_depreciacao WHERE calculo_depreciacao_id = ? AND excluido_em IS NULL',
      [x.calculo],
      { teto: TETO_BENS_LEITURA },
    );
    // O estorno da cota vira o estorno do fato contábil (o fato original fica; ITG 2000, item 32).
    await estornarFatosDaOrigem(
      tx,
      Number(ctx.estabelecimento),
      'cota_depreciacao',
      cotas.map((k) => Number(k['id'])),
      hojeNoBrasil(),
      x.motivo,
    );
    for (const k of cotas) await tx.excluir('cota_depreciacao', inteiro(k['id']), inteiro(k['versao']));
    return { id: x.calculo };
  },
  alvo: (x) => ({ tabela: 'calculo_depreciacao', id: x.calculo }),
  trilha: (x) => ({ acao: 'alteracao', dados: x.dados, motivo: x.motivo }),
});

const opRegistrarAjuste = definirOperacao({
  nome: 'patrimonio.ajuste.registrar',
  tabelas: ['ajuste_valor_bem', 'bem_patrimonial', ...TABELAS_PUBLICACAO_FATO],
  entrada: z.object({
    bem: z.number().int().positive(),
    versao: z.number().int().min(0),
    tipo: z.enum(['revisao_estimativa', 'impairment', 'reavaliacao']),
    competenciaMarco: z.string().regex(/^\d{4}-\d{2}$/),
    data: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    antesCent: z.number().int().min(0),
    depoisCent: z.number().int().min(0),
    acumuladaCent: z.number().int().min(0),
    perdaCent: z.number().int().min(0),
    residualCent: z.number().int().min(0),
    vidaRestanteMeses: z.number().int().min(0).max(1200),
    valorJustoCent: z.number().int().min(0).nullable(),
    laudo: z.number().int().positive().nullable(),
    motivo: z.string().trim().min(1).max(500),
    origem: z.string().min(1).max(30),
    dados: dadosZ,
  }),
  async gravar(tx, x) {
    await travarBem(tx, x.bem, x.versao);
    if (x.laudo !== null) {
      const l = await tx.uma(
        'SELECT id FROM laudo_bem WHERE id = ? AND bem_patrimonial_id = ? AND excluido_em IS NULL',
        [x.laudo, x.bem],
      );
      if (!l)
        throw recusa(
          'laudo-inexistente',
          `O laudo ${x.laudo} não está anexado a este bem: anexe o PDF do laudo e escolha-o na lista.`,
        );
    }
    const id = await tx.incluir('ajuste_valor_bem', {
      bem_patrimonial_id: x.bem,
      tipo: x.tipo,
      competencia_marco: primeiroDia(x.competenciaMarco),
      data_ajuste: x.data,
      valor_contabil_antes: decimal(x.antesCent),
      valor_contabil_depois: decimal(x.depoisCent),
      depreciacao_acumulada_marco: decimal(x.acumuladaCent),
      valor_perda: decimal(x.perdaCent),
      valor_residual: decimal(x.residualCent),
      vida_restante_meses: x.vidaRestanteMeses,
      valor_justo: x.valorJustoCent === null ? null : decimal(x.valorJustoCent),
      laudo_bem_id: x.laudo,
      motivo: x.motivo,
      origem_ajuste: x.origem,
    });
    // CPC 01: só a perda por impairment tem lançamento; a revisão de estimativa e a reavaliação não geram fato.
    if (x.tipo === 'impairment') {
      const [b] = await fatosDosBens(tx, [x.bem]);
      await publicarFatos(tx, Number(b?.est), [
        {
          tipo: 'impairment',
          entidade: 'ajuste_valor_bem',
          entidadeId: id,
          data: x.data,
          valorCentavos: x.perdaCent,
          centroCusto: b?.centro ?? null,
          documento: `impairment ajuste ${id} bem ${b?.plaqueta ?? x.bem}`,
          campos: { grupoBem: b?.grupo ?? null, bem: x.bem },
        },
      ]);
    }
    // O ajuste muda o valor contábil do bem: a versão do bem sobe (a tela aberta antes fica desatualizada).
    await tx.alterar('bem_patrimonial', x.bem, x.versao, {});
    return { id };
  },
  alvo: (_x, r) => ({ tabela: 'ajuste_valor_bem', id: r.id }),
  trilha: (x) => ({ acao: 'inclusao', dados: x.dados, motivo: x.motivo }),
});

const opEstornarAjuste = definirOperacao({
  nome: 'patrimonio.ajuste.estornar',
  tabelas: ['ajuste_valor_bem', 'bem_patrimonial', ...TABELAS_PUBLICACAO_FATO],
  entrada: z.object({
    ajuste: z.number().int().positive(),
    versao: z.number().int().min(0),
    hoje: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    motivo: z.string().trim().min(1).max(500),
    origem: z.string().min(1).max(30),
    dados: dadosZ,
  }),
  travar: (x) => ({
    tabela: 'ajuste_valor_bem',
    id: x.ajuste,
    versaoEsperada: x.versao,
    colunas: ['bem_patrimonial_id', 'estornado_em', 'excluido_em'],
  }),
  async conferir(tx, _x, ctx, relido) {
    if (!relido || relido['excluido_em'] != null) throw naoEncontrado('Ajuste');
    const b = await tx.uma('SELECT id FROM bem_patrimonial WHERE id = ? AND estabelecimento_id = ?', [
      relido['bem_patrimonial_id'],
      ctx.estabelecimento,
    ]);
    if (!b) throw naoEncontrado('Ajuste');
    if (relido['estornado_em'] != null) throw recusa('ja-estornado', 'Este ajuste já foi estornado.');
  },
  async gravar(tx, x, ctx) {
    const relido = await tx.uma<Record<string, unknown>>(
      'SELECT bem_patrimonial_id FROM ajuste_valor_bem WHERE id = ?',
      [x.ajuste],
    );
    await tx.alterar('ajuste_valor_bem', x.ajuste, x.versao, {
      estornado_em: new Date(),
      data_estorno: x.hoje,
      estorno_usuario_id: ctx.usuario,
      motivo_estorno: x.motivo,
      origem_estorno: x.origem,
    });
    await estornarFatosDaOrigem(
      tx,
      Number(ctx.estabelecimento),
      'ajuste_valor_bem',
      [x.ajuste],
      x.hoje,
      x.motivo,
    );
    const bem = inteiro(relido?.['bem_patrimonial_id']);
    const [b] = await tx.consultarParaAtualizar('SELECT versao FROM bem_patrimonial WHERE id = ?', [bem]);
    await tx.alterar('bem_patrimonial', bem, inteiro(b?.versao), {});
    return { id: x.ajuste };
  },
  alvo: (x) => ({ tabela: 'ajuste_valor_bem', id: x.ajuste }),
  trilha: (x) => ({ acao: 'alteracao', dados: x.dados, motivo: x.motivo }),
});

// ── Operações ─────────────────────────────────────────────────────────────────────────────────────────────────────

/**
 * O formato da plaqueta gerada, lido do gerador do domínio: o prefixo comum (`PC` em `PC000001` e `PC999999`) e a
 * largura do número. Serve para achar a maior plaqueta já cadastrada no formato.
 */
function formatoDaPlaqueta(gerar: (n: number) => string): { prefixo: string; largura: number } {
  const um = gerar(1);
  let outro: string;
  try {
    outro = gerar(999_999);
  } catch {
    outro = um.replace(/\d+$/u, '');
  }
  let i = 0;
  while (i < um.length && i < outro.length && um[i] === outro[i]) i++;
  return { prefixo: um.slice(0, i), largura: um.length - i };
}

/** Tentativas de pular plaqueta já usada (digitada à mão à frente da sequência) antes de recusar. */
const TENTATIVAS_PLAQUETA = 200;

const opCadastrar = (gerarPlaqueta: (n: number) => string) =>
  definirOperacao({
    nome: 'patrimonio.bem.cadastrar',
    tabelas: ['bem_patrimonial', 'grupo_bem', 'sequencia_negocio'],
    entrada: cadastrarZ,
    async gravar(tx, x, ctx) {
      await garantirSementeGrupos(tx);
      if (x.item) {
        const it = await tx.consultarParaAtualizar<{ id: unknown; nota_entrada_id: unknown }>(
          `SELECT i.id, i.nota_entrada_id FROM nota_entrada_item i JOIN nota_entrada n ON n.id = i.nota_entrada_id
          WHERE i.id = ? AND n.estabelecimento_id = ? AND i.excluido_em IS NULL AND n.excluido_em IS NULL`,
          [x.item.id, ctx.estabelecimento],
        );
        if (!it.length) throw recusa('item-nota', 'O item não existe mais na nota fiscal de entrada.');
        const ja = await tx.uma<{ n: unknown }>(
          'SELECT COUNT(*) AS n FROM bem_patrimonial WHERE nota_entrada_item_id = ? AND excluido_em IS NULL',
          [x.item.id],
        );
        if (inteiro(ja?.n) !== x.item.jaCadastrados) throw desatualizado('O item da nota');
        if (inteiro(ja?.n) + x.bens.length > x.item.unidades)
          throw recusa('item-quantidade', 'O item da nota não tem mais unidades sem bem cadastrado.');
      }
      if (x.bens.some((b) => b.plaqueta === null)) {
        // A sequência nasce depois da maior plaqueta já cadastrada no formato do domínio (cliente migrado sem colisão).
        const f = formatoDaPlaqueta(gerarPlaqueta);
        const maior = await tx.uma<{ m: unknown }>(
          `SELECT MAX(CAST(SUBSTRING(plaqueta, ?) AS UNSIGNED)) AS m FROM bem_patrimonial
          WHERE estabelecimento_id = ? AND LEFT(plaqueta, ?) = ? AND CHAR_LENGTH(plaqueta) >= ?
            AND SUBSTRING(plaqueta, ?) REGEXP '^[0-9]+$'`,
          [
            f.prefixo.length + 1,
            ctx.estabelecimento,
            f.prefixo.length,
            f.prefixo,
            f.prefixo.length + f.largura,
            f.prefixo.length + 1,
          ],
        );
        await garantirSequencia(
          tx,
          {
            tipo: 'plaqueta_bem',
            estabelecimento: ctx.estabelecimento,
            prefixo: f.prefixo.slice(0, 10),
            inicio: inteiro(maior?.m) + 1,
          },
          { usuario: ctx.usuario, agora: new Date() },
        );
      }
      /** O próximo número da sequência no formato do domínio; a plaqueta já usada (até a excluída) é pulada. */
      const proximaPlaqueta = async (): Promise<string> => {
        for (let i = 0; i < TENTATIVAS_PLAQUETA; i++) {
          const p = gerarPlaqueta((await tx.proximoNumero('plaqueta_bem')).valor);
          const usada = await tx.uma(
            'SELECT id FROM bem_patrimonial WHERE estabelecimento_id = ? AND plaqueta = ?',
            [ctx.estabelecimento, p],
          );
          if (!usada) return p;
        }
        throw recusa(
          'plaqueta-repetida',
          'As próximas plaquetas da sequência já estão em uso: informe a plaqueta.',
        );
      };
      const ids: number[] = [];
      for (const b of x.bens) {
        const plaqueta = b.plaqueta ?? (await proximaPlaqueta());
        await centroDoEstabelecimento(tx, b.centro);
        try {
          ids.push(
            await tx.incluir('bem_patrimonial', {
              estabelecimento_id: ctx.estabelecimento,
              plaqueta,
              descricao: b.descricao,
              grupo_bem_id: await idDoGrupo(tx, b.grupo, true),
              origem_bem_id: b.origem,
              centro_custo_id: b.centro,
              local_detalhe: b.localDetalhe,
              tipo_responsavel_bem_id: b.tipoResponsavel,
              marca: b.marca,
              modelo: b.modelo,
              numero_serie: b.numeroSerie,
              nota_entrada_id: b.documento === 'nota' ? b.nota : null,
              nota_entrada_item_id: b.documento === 'nota' ? b.itemNota : null,
              termo_doacao_numero: b.documento === 'termo' ? b.termoNumero : null,
              termo_doacao_data: b.documento === 'termo' ? b.termoData : null,
              termo_doacao_doador: b.documento === 'termo' ? b.termoDoador : null,
              responsavel_usuario_id: b.responsavelUsuario,
              data_aquisicao: b.dataAquisicao,
              valor_aquisicao: decimal(b.valorCent),
              valor_residual: decimal(b.residualCent),
              depreciavel: b.depreciavel,
              vida_util_meses: b.vidaUtilMeses,
              coeficiente_turno_id: b.coeficiente,
              inicio_depreciacao: primeiroDia(b.inicioDepreciacao),
              situacao: 'ativo',
            }),
          );
        } catch (e) {
          if (restricaoUnicaViolada(e) === 'uq_bem_patrimonial_estabelecimento_plaqueta')
            throw recusa('plaqueta-repetida', `A plaqueta ${plaqueta} já é de outro bem.`);
          throw e;
        }
      }
      return { ids: ids.join(',') };
    },
    alvo: (_x, r) => ({ tabela: 'bem_patrimonial', id: Number(r.ids.split(',')[0]) || null }),
    trilha: (x) => ({ acao: 'inclusao', dados: x.dados }),
  });

const opAlterar = definirOperacao({
  nome: 'patrimonio.bem.alterar',
  tabelas: ['bem_patrimonial', 'grupo_bem'],
  entrada: alterarZ,
  travar: (x) => ({
    tabela: 'bem_patrimonial',
    id: x.id,
    versaoEsperada: x.versao,
    colunas: [
      'estabelecimento_id',
      'descricao',
      'grupo_bem_id',
      'vida_util_meses',
      'valor_residual',
      'excluido_em',
    ],
  }),
  async conferir(tx, _x, ctx, relido) {
    if (
      !relido ||
      Number(relido['estabelecimento_id']) !== ctx.estabelecimento ||
      relido['excluido_em'] != null
    )
      throw naoEncontrado('Bem');
    void tx;
  },
  async gravar(tx, x) {
    const versao = await tx.alterar('bem_patrimonial', x.id, x.versao, {
      descricao: x.descricao,
      grupo_bem_id: await idDoGrupo(tx, x.grupo, false),
      local_detalhe: x.localDetalhe,
      tipo_responsavel_bem_id: x.tipoResponsavel,
      responsavel_usuario_id: x.responsavelUsuario,
      marca: x.marca,
      modelo: x.modelo,
      numero_serie: x.numeroSerie,
      vida_util_meses: x.vidaUtilMeses,
      valor_residual: decimal(x.residualCent),
      coeficiente_turno_id: x.coeficiente,
      inicio_depreciacao: primeiroDia(x.inicioDepreciacao),
      depreciavel: x.depreciavel,
    });
    return { versao };
  },
  alvo: (x) => ({ tabela: 'bem_patrimonial', id: x.id }),
  trilha: (x) => ({ acao: 'alteracao', dados: x.dados }),
});

const opMovimento = definirOperacao({
  nome: 'patrimonio.movimento.registrar',
  tabelas: ['movimento_bem', 'bem_patrimonial'],
  entrada: movimentoZ,
  async gravar(tx, x, ctx) {
    const b = await travarBem(tx, x.bem, x.versaoBem);
    const origem = await centroDoEstabelecimento(tx, x.origem);
    const destino = x.destino === null ? null : await centroDoEstabelecimento(tx, x.destino);
    // A baixa leva o motivo do cadastro (ativo); os outros movimentos não têm motivo de baixa.
    if (x.tipo === 'baixa') {
      if (x.motivoBaixa === null)
        throw recusa('motivo-baixa', 'Escolha o motivo da baixa no cadastro de motivos.');
      const m = await tx.uma('SELECT id FROM motivo_baixa_bem WHERE id = ? AND ativo = TRUE', [
        x.motivoBaixa,
      ]);
      if (!m) throw recusa('motivo-baixa', 'O motivo de baixa não existe ou está inativo.');
    } else if (x.motivoBaixa !== null) throw recusa('motivo-baixa', 'Só a baixa leva motivo de baixa.');
    if (x.tipo === 'transferencia' && destino?.setor == null)
      throw recusa(
        'destino-sem-setor',
        'O centro de custo de destino não tem setor no cadastro: indique o setor do centro antes de transferir.',
      );
    const agora = new Date();
    const id = await tx.incluir('movimento_bem', {
      estabelecimento_id: ctx.estabelecimento,
      bem_patrimonial_id: x.bem,
      operacao: 'inclusao',
      ocorrido_em: agora,
      usuario_id: ctx.usuario,
      tipo_movimento: x.tipo,
      situacao: x.situacao,
      data_movimento: x.data,
      motivo: x.motivo.slice(0, 400),
      origem_setor_funcional_id: origem.setor,
      destino_setor_funcional_id: destino?.setor ?? null,
      origem_centro_custo_id: x.origem,
      destino_centro_custo_id: x.destino,
      destino_responsavel: x.destinoResponsavel,
      terceiro: x.terceiro,
      retorno_previsto: x.retornoPrevisto,
      numero_termo: x.termoNumero,
      motivo_baixa_bem_id: x.motivoBaixa,
      valor_venda: x.valorVendaCent === null ? null : decimal(x.valorVendaCent),
      decidido_em: x.situacao === 'pendente' ? null : agora,
      decidido_por_usuario_id: x.situacao === 'pendente' ? null : ctx.usuario,
    });
    // O registro sobe a versão do bem (dois pedidos ao mesmo tempo não passam) e aplica o efeito imediato.
    const efeito = x.efeito
      ? { situacao: situacaoNoBanco(x.efeito.situacao, x.tipo), data_baixa: x.efeito.baixadoEm }
      : { situacao: b['situacao'] };
    await tx.alterar('bem_patrimonial', x.bem, x.versaoBem, efeito);
    return { id };
  },
  alvo: (_x, r) => ({ tabela: 'movimento_bem', id: r.id }),
  trilha: (x) => ({ acao: 'inclusao', dados: x.dados }),
});

const opDecidir = definirOperacao({
  nome: 'patrimonio.movimento.decidir',
  tabelas: ['movimento_bem', 'bem_patrimonial'],
  entrada: decidirZ,
  travar: (x) => ({
    tabela: 'movimento_bem',
    id: x.id,
    versaoEsperada: x.versao,
    colunas: [
      'estabelecimento_id',
      'situacao',
      'bem_patrimonial_id',
      'origem_centro_custo_id',
      'destino_centro_custo_id',
    ],
  }),
  async conferir(_tx, _x, ctx, relido) {
    if (!relido || Number(relido['estabelecimento_id']) !== ctx.estabelecimento)
      throw naoEncontrado('Pedido');
    if (relido['situacao'] !== 'pendente') throw desatualizado('O pedido');
  },
  async gravar(tx, x, ctx) {
    const m = await tx.uma<Record<string, unknown>>(
      'SELECT bem_patrimonial_id, origem_centro_custo_id, destino_centro_custo_id FROM movimento_bem WHERE id = ?',
      [x.id],
    );
    const bemId = inteiro(m?.['bem_patrimonial_id']);
    const b = await travarEConferir(tx, {
      tabela: 'bem_patrimonial',
      id: bemId,
      colunas: ['situacao', 'centro_custo_id'],
    });
    if (
      x.aceitar &&
      (b['situacao'] !== 'ativo' || inteiro(b['centro_custo_id']) !== inteiro(m?.['origem_centro_custo_id']))
    )
      throw recusa('bem-mudou', 'O bem não está mais em uso no setor de origem.');
    const versao = await tx.alterar('movimento_bem', x.id, x.versao, {
      situacao: x.aceitar ? 'aceito' : 'recusado',
      decidido_em: new Date(),
      decidido_por_usuario_id: ctx.usuario,
      motivo_decisao: x.motivo,
    });
    await tx.alterar(
      'bem_patrimonial',
      bemId,
      inteiro(b['versao']),
      x.aceitar && m?.['destino_centro_custo_id'] != null
        ? { centro_custo_id: inteiro(m['destino_centro_custo_id']) }
        : { situacao: b['situacao'] },
    );
    return { versao };
  },
  alvo: (x) => ({ tabela: 'movimento_bem', id: x.id }),
  trilha: (x) => ({ acao: 'alteracao', motivo: x.motivo, dados: x.dados }),
});

const opCancelarMov = definirOperacao({
  nome: 'patrimonio.movimento.cancelar',
  tabelas: ['movimento_bem', 'bem_patrimonial'],
  entrada: cancelarMovZ,
  travar: (x) => ({
    tabela: 'movimento_bem',
    id: x.id,
    versaoEsperada: x.versao,
    colunas: ['estabelecimento_id', 'situacao', 'bem_patrimonial_id'],
  }),
  async conferir(_tx, _x, ctx, relido) {
    if (!relido || Number(relido['estabelecimento_id']) !== ctx.estabelecimento)
      throw naoEncontrado('Pedido');
    if (relido['situacao'] !== 'pendente') throw desatualizado('O pedido');
  },
  async gravar(tx, x, ctx) {
    const versao = await tx.alterar('movimento_bem', x.id, x.versao, {
      situacao: 'cancelado',
      decidido_em: new Date(),
      decidido_por_usuario_id: ctx.usuario,
      motivo_decisao: x.motivo.slice(0, 400),
    });
    const m = await tx.uma<{ b: unknown }>('SELECT bem_patrimonial_id AS b FROM movimento_bem WHERE id = ?', [
      x.id,
    ]);
    const b = await travarEConferir(tx, {
      tabela: 'bem_patrimonial',
      id: inteiro(m?.b),
      colunas: ['situacao'],
    });
    await tx.alterar('bem_patrimonial', inteiro(m?.b), inteiro(b['versao']), { situacao: b['situacao'] });
    return { versao };
  },
  alvo: (x) => ({ tabela: 'movimento_bem', id: x.id }),
  trilha: (x) => ({ acao: 'alteracao', motivo: x.motivo, dados: x.dados }),
});

const anexarLaudoZ = z.object({
  bem: z.number().int().positive(),
  nome: z.string().trim().min(1).max(150),
  descricao: z.string().trim().max(300),
  chave: z.string().min(1).max(300),
  sha256: z.string().regex(/^[0-9a-f]{64}$/),
  tamanho: z.number().int().positive(),
  dados: dadosZ,
});

const opAnexarLaudo = definirOperacao({
  nome: 'patrimonio.laudo.anexar',
  tabelas: ['laudo_bem', 'arquivo'],
  entrada: anexarLaudoZ,
  travar: (x) => ({ tabela: 'bem_patrimonial', id: x.bem, colunas: ['estabelecimento_id'] }),
  async conferir(_tx, _x, ctx, relido) {
    if (!relido || Number(relido['estabelecimento_id']) !== ctx.estabelecimento) throw naoEncontrado('Bem');
  },
  async gravar(tx, x) {
    // O mesmo PDF no mesmo bem é o mesmo laudo (UNIQUE bem + SHA-256): devolve o já anexado, sem segunda linha.
    const ja = await tx.uma<{ id: unknown; excluido_em: unknown }>(
      'SELECT id, excluido_em FROM laudo_bem WHERE bem_patrimonial_id = ? AND sha256 = ?',
      [x.bem, x.sha256],
    );
    if (ja && ja.excluido_em !== null)
      throw recusa('laudo-excluido', 'Este PDF já foi anexado ao bem e excluído; anexe outro arquivo.');
    if (ja) return { id: inteiro(ja.id) };
    const id = await tx.incluir('laudo_bem', {
      bem_patrimonial_id: x.bem,
      nome_arquivo: x.nome,
      descricao: x.descricao,
      chave_armazenamento: x.chave,
      sha256: x.sha256,
      tamanho_bytes: x.tamanho,
    });
    // ADR 0004 (RDC 509: guarda de 5 anos): o PDF guardado no disco é registrado em `arquivo` na mesma transação
    // (hash, tamanho, tipo, imutável e guarda legal), e é esse registro que o vigia do worker confere. O mesmo PDF já
    // anexado a outro bem é o mesmo arquivo (chave do hash): o registro existente é reaproveitado.
    await registrarArquivoGuardado(tx, {
      estabelecimento: tx.contexto.estabelecimento ?? null,
      entidade: 'laudo_bem',
      entidadeId: id,
      finalidade: 'laudo',
      nomeOriginal: x.nome,
      tipoMime: 'application/pdf',
      tamanhoBytes: x.tamanho,
      hash: x.sha256,
      chave: x.chave,
      retencaoAte: retencaoAte(new Date()),
    });
    return { id };
  },
  alvo: (_x, r) => ({ tabela: 'laudo_bem', id: r.id }),
  trilha: (x) => ({ acao: 'inclusao', dados: x.dados }),
});

const opAbrirInv = definirOperacao({
  nome: 'patrimonio.inventario.abrir',
  tabelas: ['inventario_bem', 'sequencia_negocio'],
  entrada: abrirInvZ,
  async gravar(tx, x, ctx) {
    if (ctx.usuario === null) throw recusa('sem-responsavel', 'O inventário pede o usuário responsável.');
    if (x.centro !== null) await centroDoEstabelecimento(tx, x.centro);
    await garantirSequencia(
      tx,
      { tipo: 'inventario_bem', estabelecimento: ctx.estabelecimento },
      {
        usuario: ctx.usuario,
        agora: new Date(),
      },
    );
    const numero = await tx.proximoNumero('inventario_bem');
    const hoje = new Date().toISOString().slice(0, 10);
    const id = await tx.incluir('inventario_bem', {
      estabelecimento_id: ctx.estabelecimento,
      numero: numero.valor,
      descricao: x.descricao,
      centro_custo_id: x.centro,
      responsavel_usuario_id: ctx.usuario,
      data_abertura: hoje,
      data_inicio: hoje,
      situacao: 'aberto',
    });
    return { id };
  },
  alvo: (_x, r) => ({ tabela: 'inventario_bem', id: r.id }),
  trilha: (x) => ({ acao: 'inclusao', dados: x.dados }),
});

async function travarInventarioAberto(tx: TxOperacao, id: number): Promise<Record<string, unknown>> {
  const [v] = await tx.consultarParaAtualizar<Record<string, unknown>>(
    'SELECT id, versao, situacao, estabelecimento_id FROM inventario_bem WHERE id = ? AND excluido_em IS NULL',
    [id],
  );
  if (!v || Number(v['estabelecimento_id']) !== tx.contexto.estabelecimento)
    throw naoEncontrado('Inventário');
  if (v['situacao'] === 'cancelado') throw recusa('inventario-cancelado', 'O inventário foi cancelado.');
  if (v['situacao'] !== 'aberto') throw recusa('inventario-encerrado', 'O inventário já foi encerrado.');
  return v;
}

const opLeitura = definirOperacao({
  nome: 'patrimonio.inventario.ler',
  tabelas: ['inventario_bem_item'],
  entrada: leituraZ,
  async gravar(tx, x, ctx) {
    await travarInventarioAberto(tx, x.inventario);
    if (ctx.usuario === null) throw recusa('sem-leitor', 'A leitura pede o usuário que leu.');
    const s = await tx.uma<{ m: unknown }>(
      'SELECT COALESCE(MAX(sequencia), 0) AS m FROM inventario_bem_item WHERE inventario_bem_id = ?',
      [x.inventario],
    );
    const b =
      x.bem === null
        ? null
        : await tx.uma<{ situacao: unknown }>(
            'SELECT situacao FROM bem_patrimonial WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
            [x.bem, ctx.estabelecimento],
          );
    const id = await tx.incluir('inventario_bem_item', {
      inventario_bem_id: x.inventario,
      sequencia: inteiro(s?.m) + 1,
      plaqueta: x.codigo,
      bem_patrimonial_id: b ? x.bem : null,
      resultado: RESULTADO_PARA_BANCO[x.resultado],
      situacao_anterior: b ? texto(b.situacao) : null,
      justificativa: x.observacao,
      lido_em: new Date(),
      leitor_usuario_id: ctx.usuario,
    });
    return { id };
  },
  alvo: (_x, r) => ({ tabela: 'inventario_bem_item', id: r.id }),
  trilha: (x) => ({ acao: 'inclusao', dados: x.dados }),
});

const opEncerrarInv = definirOperacao({
  nome: 'patrimonio.inventario.encerrar',
  tabelas: ['inventario_bem'],
  entrada: encerrarInvZ,
  async gravar(tx, x) {
    const v = await travarInventarioAberto(tx, x.id);
    const agora = new Date();
    const versao = await tx.alterar('inventario_bem', x.id, inteiro(v['versao']), {
      situacao: 'encerrado',
      encerrado_em: agora,
      data_fim: agora.toISOString().slice(0, 10),
    });
    return { versao };
  },
  alvo: (x) => ({ tabela: 'inventario_bem', id: x.id }),
  trilha: (x) => ({ acao: 'alteracao', dados: x.dados }),
});

const opCancelarInv = definirOperacao({
  nome: 'patrimonio.inventario.cancelar',
  tabelas: ['inventario_bem'],
  entrada: cancelarInvZ,
  async gravar(tx, x, ctx) {
    const v = await travarInventarioAberto(tx, x.id);
    const versao = await tx.alterar('inventario_bem', x.id, inteiro(v['versao']), {
      situacao: 'cancelado',
      cancelado_em: new Date(),
      cancelamento_usuario_id: ctx.usuario,
      motivo_cancelamento: x.motivo.slice(0, 500),
    });
    return { versao };
  },
  alvo: (x) => ({ tabela: 'inventario_bem', id: x.id }),
  trilha: (x) => ({ acao: 'alteracao', motivo: x.motivo, dados: x.dados }),
});

const opIncluirGrupo = definirOperacao({
  nome: 'patrimonio.grupo.incluir',
  tabelas: TABELAS_GRUPO,
  entrada: grupoZ,
  async gravar(tx, x) {
    await garantirSementeGrupos(tx);
    try {
      const id = await tx.incluir('grupo_bem', {
        codigo: x.codigo,
        descricao: x.nome,
        depreciavel: true,
        vida_util_societaria_meses: x.vidaUtilMeses,
        taxa_depreciacao_societaria: Math.min(100, 1200 / x.vidaUtilMeses).toFixed(4),
        bem_conta_contabil_id: await idDaConta(tx, x.conta),
        ativo: true,
      });
      return { id };
    } catch (e) {
      if (restricaoUnicaViolada(e))
        throw recusa('codigo-em-uso', `Já existe um grupo com o código ${x.codigo}.`);
      throw e;
    }
  },
  alvo: (_x, r) => ({ tabela: 'grupo_bem', id: r.id }),
  trilha: (x) => ({ acao: 'inclusao', dados: x.dados }),
});

/** O grupo gravado pelo código, travado e na versão vista (a semente, versão 0, é gravada antes). */
async function travarGrupo(
  tx: TxOperacao,
  codigo: string,
  versaoVista: number,
): Promise<Record<string, unknown>> {
  await garantirSementeGrupos(tx);
  const g = await tx.uma<{ id: unknown }>('SELECT id FROM grupo_bem WHERE codigo = ?', [codigo]);
  if (!g)
    throw new ErroOperacao(404, 'nao-encontrado', 'Grupo não encontrado', 'Grupo do bem não encontrado.');
  const relido = await travarEConferir(tx, {
    tabela: 'grupo_bem',
    id: inteiro(g.id),
    colunas: ['descricao', 'vida_util_societaria_meses', 'bem_conta_contabil_id', 'ativo'],
  });
  // A semente gravada nesta transação vale como a versão 0 que a tela viu.
  const versao = inteiro(relido['versao']);
  if (versao !== versaoVista && !(versaoVista === 0 && versao === 1)) throw desatualizado('O grupo do bem');
  return relido;
}

const opAlterarGrupo = definirOperacao({
  nome: 'patrimonio.grupo.alterar',
  tabelas: TABELAS_GRUPO,
  entrada: grupoVersaoZ,
  async gravar(tx, x) {
    const g = await travarGrupo(tx, x.codigo, x.versaoVista);
    const versao = await tx.alterar('grupo_bem', inteiro(g['id']), inteiro(g['versao']), {
      descricao: x.nome,
      vida_util_societaria_meses: x.vidaUtilMeses,
      taxa_depreciacao_societaria: Math.min(100, 1200 / x.vidaUtilMeses).toFixed(4),
      bem_conta_contabil_id: await idDaConta(tx, x.conta),
    });
    return { id: inteiro(g['id']), versao, ...retratoGrupo(g) };
  },
  alvo: (_x, r) => ({ tabela: 'grupo_bem', id: r.id }),
  trilha: (x, r) => ({
    acao: 'alteracao',
    motivo: x.motivo,
    dados: { ...asObjeto(x.dados), operacao: 'alteracao', antes: antesDoResultado(r) },
  }),
});

const opSituacaoGrupo = definirOperacao({
  nome: 'patrimonio.grupo.situacao',
  tabelas: TABELAS_GRUPO,
  entrada: situacaoGrupoZ,
  async gravar(tx, x) {
    const g = await travarGrupo(tx, x.codigo, x.versaoVista);
    if (booleano(g['ativo']) === x.ativo)
      throw recusa(
        x.ativo ? 'ja-ativo' : 'ja-inativo',
        x.ativo ? 'O grupo do bem já está ativo.' : 'O grupo do bem já está inativo.',
      );
    if (!x.ativo) {
      const n = await tx.uma<{ n: unknown }>('SELECT COUNT(*) AS n FROM grupo_bem WHERE ativo = TRUE');
      if (inteiro(n?.n) <= 1)
        throw recusa(
          'ultimo-grupo',
          'É o último grupo ativo: inclua ou reative outro grupo antes de inativar este.',
        );
    }
    const versao = await tx.alterar('grupo_bem', inteiro(g['id']), inteiro(g['versao']), { ativo: x.ativo });
    return { id: inteiro(g['id']), versao, ...retratoGrupo(g) };
  },
  alvo: (_x, r) => ({ tabela: 'grupo_bem', id: r.id }),
  trilha: (x, r) => ({
    acao: 'alteracao',
    motivo: x.motivo,
    dados: {
      ...asObjeto(x.dados),
      operacao: x.ativo ? 'reativacao' : 'inativacao',
      antes: antesDoResultado(r),
    },
  }),
});

const opExcluirGrupo = definirOperacao({
  nome: 'patrimonio.grupo.excluir',
  tabelas: TABELAS_GRUPO,
  entrada: excluirGrupoZ,
  async gravar(tx, x) {
    const g = await travarGrupo(tx, x.codigo, x.versaoVista);
    const id = inteiro(g['id']);
    const bens = await tx.consultar<{ plaqueta: unknown }>(
      'SELECT plaqueta FROM bem_patrimonial WHERE grupo_bem_id = ? AND excluido_em IS NULL ORDER BY plaqueta LIMIT 5',
      [id],
    );
    const nb = await tx.uma<{ n: unknown }>(
      'SELECT COUNT(*) AS n FROM bem_patrimonial WHERE grupo_bem_id = ? AND excluido_em IS NULL',
      [id],
    );
    if (inteiro(nb?.n) > 0) {
      const total = inteiro(nb?.n);
      throw recusa(
        'com-dependentes',
        `O grupo do bem tem ${total} ${total === 1 ? 'registro dependente' : 'registros dependentes'}: ${total} em Bens patrimoniais. Inative o grupo em vez de excluir.`,
        {
          dependentes: [
            {
              rotulo: 'Bens patrimoniais',
              quantidade: total,
              amostra: bens.map((b) => String(b.plaqueta)),
              origem: 'logica',
            },
          ],
          podeInativar: true,
        },
      );
    }
    const n = await tx.uma<{ n: unknown }>('SELECT COUNT(*) AS n FROM grupo_bem');
    if (inteiro(n?.n) <= 1)
      throw recusa('ultimo-grupo', 'É o último grupo: inclua outro antes de excluir este.');
    await tx.excluir('grupo_bem', id, inteiro(g['versao']));
    return { id, ...retratoGrupo(g) };
  },
  alvo: (_x, r) => ({ tabela: 'grupo_bem', id: r.id }),
  trilha: (x, r) => ({
    acao: 'exclusao',
    motivo: x.motivo,
    dados: { ...asObjeto(x.dados), antes: antesDoResultado(r) },
  }),
});

const asObjeto = (v: unknown): Record<string, unknown> =>
  v !== null && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {};

/** O retrato do grupo antes da gravação (vai no resultado e na trilha: as versões anteriores saem dela). */
function retratoGrupo(g: Record<string, unknown>): {
  antesVersao: number;
  antesNome: string;
  antesVidaUtilMeses: number;
  antesConta: number | null;
  antesAtivo: boolean;
} {
  return {
    antesVersao: inteiro(g['versao']),
    antesNome: texto(g['descricao']) ?? '',
    antesVidaUtilMeses: inteiro(g['vida_util_societaria_meses']),
    antesConta: inteiroOuNulo(g['bem_conta_contabil_id']),
    antesAtivo: booleano(g['ativo']),
  };
}

const antesDoResultado = (r: ResultadoOperacao): Record<string, unknown> => ({
  versao: r['antesVersao'],
  nome: r['antesNome'],
  vidaUtilMeses: r['antesVidaUtilMeses'],
  conta: r['antesConta'],
  ativo: r['antesAtivo'],
});

// ── A porta ───────────────────────────────────────────────────────────────────────────────────────────────────────

export class PortaPatrimonioPropria implements PortaPatrimonio {
  readonly destino = 'banco' as const;
  private readonly executor: Executor;

  constructor(
    private readonly nucleo: NucleoPatrimonio,
    private readonly cliente: string,
    executor?: Executor,
  ) {
    this.executor = executor ?? nucleo.criarExecutor();
  }

  private ler<T>(c: ContextoPatrimonio, fn: (l: Leitor, est: number) => Promise<T>): Promise<T> {
    return this.nucleo.lerSomente(
      { cliente: this.cliente, correlacao: c.correlacao || 'patrimonio' },
      async (l) => fn(l, await this.estabelecimento(c, l)),
    );
  }

  /** O estabelecimento da sessão (pelo id, ou pelo código quando o mapa ainda não o tinha); sem ele, recusa. */
  private async estabelecimento(c: ContextoPatrimonio, l: Leitor): Promise<number> {
    if (c.estabelecimento !== null) return c.estabelecimento;
    const x = await l.uma<{ id: unknown }>(
      'SELECT id FROM estabelecimento WHERE codigo = ? AND excluido_em IS NULL',
      [c.hospital],
    );
    if (!x)
      throw new ErroProblema(
        'nao-encontrado',
        404,
        'Estabelecimento desconhecido',
        'O estabelecimento da sessão não existe.',
      );
    return Number(x.id);
  }

  private async gravar<E, S extends ResultadoOperacao>(
    c: ContextoPatrimonio,
    op: Operacao<E, S>,
    entrada: E,
    trilha: RegistroTrilhaTela,
  ): Promise<S> {
    const est = await this.ler(c, async (_l, e) => e);
    const contexto: ContextoOperacao = {
      cliente: this.cliente,
      estabelecimento: est,
      usuario: c.usuario,
      correlacao: trilha.correlacao ?? c.correlacao,
      chaveIdempotencia:
        c.chaveIdempotencia ??
        `patrimonio-${op.nome}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
    };
    return (await this.executor.executar(op, this.cliente, entrada, contexto)).resultado;
  }

  // ── Leituras ──────────────────────────────────────────────────────────────────────────────────────────────────

  dominios(c: ContextoPatrimonio): Promise<DominiosPatrimonio> {
    return this.ler(c, async (l, est) => {
      const t = { teto: TETO_DOMINIO };
      // Origem, tipo de responsável e coeficiente são cadastros do cliente (rede inteira).
      const origens = await l.consultar(
        'SELECT id, descricao, deprecia, tipo_aquisicao FROM origem_bem WHERE ativo = TRUE ORDER BY descricao',
        [],
        t,
      );
      const tipos = await l.consultar(
        'SELECT id, descricao FROM tipo_responsavel_bem WHERE ativo = TRUE ORDER BY descricao',
        [],
        t,
      );
      const coef = await l.consultar(
        'SELECT id, descricao, coeficiente FROM coeficiente_turno WHERE ativo = TRUE ORDER BY turnos',
        [],
        t,
      );
      // O motivo de baixa também é cadastro do cliente (rede inteira; a tabela não tem estabelecimento).
      const motivos = await l.consultar(
        'SELECT id, descricao, tipo_baixa, exige_laudo FROM motivo_baixa_bem WHERE ativo = TRUE ORDER BY descricao',
        [],
        t,
      );
      const centros = await l.consultar(
        'SELECT id, codigo, nome, ativo FROM centro_custo WHERE estabelecimento_id = ? AND excluido_em IS NULL ORDER BY codigo',
        [est],
        t,
      );
      const e = await l.uma<{ nome_fantasia: unknown }>(
        'SELECT nome_fantasia FROM estabelecimento WHERE id = ?',
        [est],
      );
      return {
        origens: origens.map((x) => ({
          id: inteiro(x['id']),
          nome: texto(x['descricao']) ?? '',
          depreciar: booleano(x['deprecia']),
          doacao: x['tipo_aquisicao'] === 'doacao',
        })),
        tiposResponsavel: tipos.map((x) => ({ id: inteiro(x['id']), nome: texto(x['descricao']) ?? '' })),
        coeficientes: coef.map((x) => ({
          id: inteiro(x['id']),
          descricao: texto(x['descricao']) ?? '',
          percentual: Number(x['coeficiente'] ?? 1),
        })),
        motivosBaixa: motivos.map((x) => ({
          id: inteiro(x['id']),
          descricao: texto(x['descricao']) ?? '',
          tipo: texto(x['tipo_baixa']) ?? 'outro',
          exigeLaudo: booleano(x['exige_laudo']),
        })),
        centros: centros.map((x) => ({
          id: inteiro(x['id']),
          codigo: codigoNumerico(x['codigo']),
          nome: texto(x['nome']) ?? '',
          ativo: booleano(x['ativo']),
        })),
        empresas: [{ id: EMPRESA_UNICA, nome: texto(e?.nome_fantasia) ?? '' }],
        // Os parâmetros da depreciação ainda não têm lugar no modelo (pedido): os padrões da regra.
        parametros: [
          { empresa: EMPRESA_UNICA, depreciar: true, aplicarCoeficiente: true, considerarResidual: true },
        ],
      };
    });
  }

  bens(c: ContextoPatrimonio, f: FiltroBens): Promise<{ bens: BemRegistrado[]; total: number }> {
    return this.ler(c, async (l, est) => {
      const w = ['b.estabelecimento_id = ?', 'b.excluido_em IS NULL'];
      const p: unknown[] = [est];
      if (f.centro !== undefined) {
        w.push('b.centro_custo_id = ?');
        p.push(f.centro);
      }
      if (f.situacao !== undefined) {
        w.push(f.situacao === 'emprestado' ? "b.situacao IN ('emprestado', 'comodato')" : 'b.situacao = ?');
        if (f.situacao !== 'emprestado') p.push(f.situacao);
      }
      if (f.grupo !== undefined) {
        w.push('g.codigo = ?');
        p.push(f.grupo);
      }
      const busca = f.busca?.trim();
      if (busca) {
        w.push(
          "(b.plaqueta LIKE CONCAT(?, '%') OR b.descricao LIKE CONCAT('%', ?, '%') OR b.numero_serie = ?)",
        );
        p.push(busca.toUpperCase(), busca, busca);
      }
      const tamanho = Math.max(1, Math.min(500, Math.trunc(f.tamanho)));
      const pular = Math.max(0, (Math.trunc(f.pagina) - 1) * tamanho);
      const ls = await l.consultar(
        `SELECT ${COLUNAS_BEM} FROM ${DE_BEM} WHERE ${w.join(' AND ')} ORDER BY b.plaqueta LIMIT ${tamanho} OFFSET ${pular}`,
        p,
        { teto: tamanho },
      );
      const t = await l.uma<{ n: unknown }>(
        `SELECT COUNT(*) AS n FROM bem_patrimonial b JOIN grupo_bem g ON g.id = b.grupo_bem_id WHERE ${w.join(' AND ')}`,
        p,
      );
      return { bens: ls.map(bemDaLinha), total: inteiro(t?.n) };
    });
  }

  bem(c: ContextoPatrimonio, id: number): Promise<BemRegistrado | null> {
    return this.ler(c, async (l, est) => {
      const x = await l.uma(
        `SELECT ${COLUNAS_BEM} FROM ${DE_BEM} WHERE b.id = ? AND b.estabelecimento_id = ? AND b.excluido_em IS NULL`,
        [id, est],
      );
      return x ? bemDaLinha(x) : null;
    });
  }

  bemPorPlaqueta(c: ContextoPatrimonio, plaqueta: string): Promise<BemRegistrado | null> {
    return this.ler(c, async (l, est) => {
      const x = await l.uma(
        `SELECT ${COLUNAS_BEM} FROM ${DE_BEM} WHERE b.plaqueta = ? AND b.estabelecimento_id = ? AND b.excluido_em IS NULL`,
        [plaqueta, est],
      );
      return x ? bemDaLinha(x) : null;
    });
  }

  notas(
    c: ContextoPatrimonio,
    ano: number,
    mes: number,
    busca?: string,
  ): Promise<{ notas: NotaDeEntrada[]; truncado: boolean }> {
    return this.ler(c, async (l, est) => {
      const inicio = `${ano}-${String(mes).padStart(2, '0')}-01`;
      const b = busca?.trim() ?? '';
      const ls = await l.consultar(
        `SELECT ${COLUNAS_NOTA} FROM nota_entrada n JOIN empresa_fornecedora f ON f.id = n.empresa_fornecedora_id
          WHERE n.estabelecimento_id = ? AND n.excluido_em IS NULL AND n.cancelada_em IS NULL
            AND n.data_entrada >= ? AND n.data_entrada < DATE_ADD(?, INTERVAL 1 MONTH)
            AND (? = '' OR n.numero_documento = ? OR f.razao_social LIKE CONCAT('%', ?, '%'))
          ORDER BY n.data_entrada, n.id LIMIT ${TETO_NOTAS_MES + 1}`,
        [est, inicio, inicio, b, b, b],
        { teto: TETO_NOTAS_MES + 1 },
      );
      return { notas: ls.slice(0, TETO_NOTAS_MES).map(notaDaLinha), truncado: ls.length > TETO_NOTAS_MES };
    });
  }

  nota(c: ContextoPatrimonio, id: number): Promise<NotaDeEntrada | null> {
    return this.ler(c, async (l, est) => {
      const x = await l.uma(
        `SELECT ${COLUNAS_NOTA} FROM nota_entrada n JOIN empresa_fornecedora f ON f.id = n.empresa_fornecedora_id
          WHERE n.id = ? AND n.estabelecimento_id = ? AND n.excluido_em IS NULL`,
        [id, est],
      );
      return x ? notaDaLinha(x) : null;
    });
  }

  itensDaNota(c: ContextoPatrimonio, nota: NotaDeEntrada): Promise<ItemDaNota[]> {
    return this.ler(c, async (l, est) => {
      const ls = await l.consultar(
        `SELECT ${COLUNAS_ITEM} FROM nota_entrada_item i JOIN nota_entrada n ON n.id = i.nota_entrada_id
           JOIN insumo s ON s.id = i.insumo_id
          WHERE i.nota_entrada_id = ? AND n.estabelecimento_id = ? AND i.excluido_em IS NULL ORDER BY i.sequencia`,
        [nota.id, est],
        { teto: TETO_ITENS_NOTA },
      );
      return ls.map(itemDaLinha);
    });
  }

  itemNota(c: ContextoPatrimonio, id: number): Promise<ItemDaNota | null> {
    return this.ler(c, async (l, est) => {
      const x = await l.uma(
        `SELECT ${COLUNAS_ITEM} FROM nota_entrada_item i JOIN nota_entrada n ON n.id = i.nota_entrada_id
           JOIN insumo s ON s.id = i.insumo_id
          WHERE i.id = ? AND n.estabelecimento_id = ? AND i.excluido_em IS NULL`,
        [id, est],
      );
      return x ? itemDaLinha(x) : null;
    });
  }

  bensParaDepreciar(
    c: ContextoPatrimonio,
    _empresa: number,
    competencia: string,
  ): Promise<{ bens: BemDaCompetencia[]; truncado: boolean }> {
    return this.ler(c, async (l, est) => {
      const dia = primeiroDia(competencia);
      const ls = await l.consultar(
        `SELECT b.id, b.plaqueta, b.descricao, g.codigo AS grupo, b.centro_custo_id, b.valor_residual,
                -- F8 (07-FIN L149, CPC 27): a agregação que soma ao custo entra na base da competência seguinte à dela
                -- e sai na retirada do componente (prospectivo: as cotas passadas ficam).
                b.valor_aquisicao + (SELECT COALESCE(SUM(a.valor), 0) FROM agregacao_bem a WHERE a.bem_patrimonial_id = b.id
                   AND a.agrega_valor = TRUE AND a.excluido_em IS NULL AND a.data_agregacao < ?
                   AND (a.data_desagregacao IS NULL OR a.data_desagregacao >= ?)) AS valor_aquisicao,
                b.vida_util_meses, k.coeficiente, b.inicio_depreciacao, b.depreciavel, b.situacao, b.data_baixa,
                (SELECT COALESCE(SUM(d.valor_cota), 0) FROM cota_depreciacao d WHERE d.bem_patrimonial_id = b.id
                   AND d.base = '${BASE_COTA}' AND d.excluido_em IS NULL AND d.competencia < ?) AS ac,
                EXISTS (SELECT 1 FROM cota_depreciacao d WHERE d.bem_patrimonial_id = b.id AND d.base = '${BASE_COTA}'
                   AND d.excluido_em IS NULL AND d.competencia = ?) AS tem
           FROM bem_patrimonial b JOIN grupo_bem g ON g.id = b.grupo_bem_id
           LEFT JOIN coeficiente_turno k ON k.id = b.coeficiente_turno_id
          WHERE b.estabelecimento_id = ? AND b.excluido_em IS NULL AND (b.situacao <> 'baixado' OR b.data_baixa >= ?)
          ORDER BY b.plaqueta LIMIT ${TETO_BENS_LEITURA + 1}`,
        [dia, dia, dia, dia, est, dia],
        { teto: TETO_BENS_LEITURA + 1 },
      );
      const marcos = await marcosDaCompetencia(l, est, dia);
      return {
        bens: ls.slice(0, TETO_BENS_LEITURA).map((x) => ({
          id: inteiro(x['id']),
          plaqueta: texto(x['plaqueta']) ?? '',
          descricao: texto(x['descricao']) ?? '',
          grupo: texto(x['grupo']) ?? '',
          centro: inteiro(x['centro_custo_id']),
          valorCent: centavos(x['valor_aquisicao']),
          residualCent: centavos(x['valor_residual']),
          vidaUtilMeses: inteiro(x['vida_util_meses']) || 1,
          coeficiente: x['coeficiente'] == null ? null : Number(x['coeficiente']),
          inicioDepreciacao: (dataIso(x['inicio_depreciacao']) ?? '').slice(0, 7),
          depreciavel: booleano(x['depreciavel']),
          situacao: SITUACOES_BEM[String(x['situacao'])] ?? 'ativo',
          baixadoEm: dataIso(x['data_baixa']),
          acumuladaCent: centavos(x['ac']),
          temCotaNaCompetencia: booleano(x['tem']),
          marco: marcos.get(inteiro(x['id'])) ?? null,
        })),
        truncado: ls.length > TETO_BENS_LEITURA,
      };
    });
  }

  /** O cálculo vigente da competência e o vigente mais recente do estabelecimento. */
  calculos(
    c: ContextoPatrimonio,
    _empresa: number,
    competencia: string,
  ): Promise<{ daCompetencia: CalculoRegistrado | null; ultimo: CalculoRegistrado | null }> {
    return this.ler(c, async (l, est) => {
      const da = await l.uma(`${SQL_CALCULO} AND k.situacao = 'vigente' AND k.competencia = ?`, [
        est,
        primeiroDia(competencia),
      ]);
      const ult = await l.uma(
        `${SQL_CALCULO} AND k.situacao = 'vigente' ORDER BY k.competencia DESC LIMIT 1`,
        [est],
      );
      return { daCompetencia: da ? calculoDaLinha(da) : null, ultimo: ult ? calculoDaLinha(ult) : null };
    });
  }

  cotas(c: ContextoPatrimonio, calculo: number): Promise<CotaRegistrada[]> {
    return this.ler(c, async (l, est) =>
      (
        await l.consultar(
          `SELECT d.bem_patrimonial_id, b.plaqueta, b.descricao, g.codigo AS grupo, b.centro_custo_id, d.valor_depreciavel,
                  b.valor_residual, d.taxa_anual_percentual, kt.coeficiente, d.valor_acumulado_anterior, d.valor_cota,
                  b.inicio_depreciacao
             FROM cota_depreciacao d JOIN calculo_depreciacao k ON k.id = d.calculo_depreciacao_id
             JOIN bem_patrimonial b ON b.id = d.bem_patrimonial_id JOIN grupo_bem g ON g.id = b.grupo_bem_id
             LEFT JOIN coeficiente_turno kt ON kt.id = b.coeficiente_turno_id
            WHERE d.calculo_depreciacao_id = ? AND k.estabelecimento_id = ?
            ORDER BY b.plaqueta`,
          [calculo, est],
          { teto: TETO_BENS_LEITURA },
        )
      ).map((x) => {
        const taxa = Number(x['taxa_anual_percentual']);
        return {
          bem: inteiro(x['bem_patrimonial_id']),
          plaqueta: texto(x['plaqueta']) ?? '',
          descricao: texto(x['descricao']) ?? '',
          grupo: texto(x['grupo']) ?? '',
          centro: inteiro(x['centro_custo_id']),
          baseCent: centavos(x['valor_depreciavel']),
          residualCent: centavos(x['valor_residual']),
          vidaUtilMeses: taxa > 0 ? Math.round(1200 / taxa) : 0,
          coeficiente: x['coeficiente'] == null ? 1 : Number(x['coeficiente']),
          acumuladaAntesCent: centavos(x['valor_acumulado_anterior']),
          valorCent: centavos(x['valor_cota']),
          inicioDepreciacao: (dataIso(x['inicio_depreciacao']) ?? '').slice(0, 7),
        };
      }),
    );
  }

  estornos(c: ContextoPatrimonio, _empresa: number, competencia: string): Promise<EstornoDeCalculo[]> {
    return this.ler(c, async (l, est) =>
      (
        await l.consultar(
          `${SQL_CALCULO} AND k.situacao = 'estornado' AND k.competencia = ? ORDER BY k.id DESC`,
          [est, primeiroDia(competencia)],
        )
      ).map((x) => ({
        id: inteiro(x['id']),
        calculo: inteiro(x['id']),
        empresa: EMPRESA_UNICA,
        competencia: (dataIso(x['competencia']) ?? '').slice(0, 7),
        bens: inteiro(x['bens_calculados']),
        totalCent: centavos(x['valor_total']),
        motivo: texto(x['motivo_estorno']) ?? '',
        origem: texto(x['origem_estorno']) ?? '',
        estornadoPor: texto(x['estornado_login']) ?? '',
        estornadoEm: instante(x['estornado_em']) ?? '',
      })),
    );
  }

  ajustes(c: ContextoPatrimonio, bem: number): Promise<AjusteDoBem[]> {
    return this.ler(c, async (l, est) =>
      (await l.consultar(`${SQL_AJUSTE} AND a.bem_patrimonial_id = ? ORDER BY a.id DESC`, [est, bem])).map(
        ajusteDaLinha,
      ),
    );
  }

  /** O marco vigente do bem: o último ajuste não estornado (fora a reavaliação), antes da competência se dada. */
  private marco(l: Leitor, est: number, bem: number, antesDe: string | null): Promise<MarcoDoAjuste | null> {
    return marcoDoBem(l, est, bem, antesDe);
  }

  /** Os lotes contábeis liberados do patrimônio na competência ou no exercício da data (travam estorno e ajuste). */
  private lotes(l: Leitor, est: number, data: string): Promise<{ periodo: string; exportadoEm: string }[]> {
    return lotesLiberados(l, est, data);
  }

  /**
   * O usuário responsável pelo bem, pelo login ou pelo nome exato (vazio: sem responsável). Só vale quem tem
   * vínculo vigente com o estabelecimento da sessão: numa rede, o homônimo de outra unidade não conta nem empata.
   */
  private responsavelPeloNome(c: ContextoPatrimonio, nome: string | null): Promise<number | null> {
    const n = nome?.trim() ?? '';
    if (!n) return Promise.resolve(null);
    return this.ler(c, async (l, est) => {
      const us = await l.consultar(
        `SELECT DISTINCT u.id FROM usuario u
           JOIN usuario_estabelecimento ue
             ON ue.usuario_id = u.id AND ue.estabelecimento_id = ? AND ue.excluido_em IS NULL
            AND ue.vigencia_inicio <= UTC_DATE() AND (ue.vigencia_fim IS NULL OR ue.vigencia_fim >= UTC_DATE())
          WHERE (u.login = ? OR u.nome = ?) AND u.excluido_em IS NULL
          ORDER BY u.id LIMIT 2`,
        [est, n, n],
      );
      if (us.length === 0)
        throw recusa(
          'responsavel-inexistente',
          `Não há usuário com o login ou o nome "${n}", com vínculo vigente neste estabelecimento, para responder pelo bem.`,
        );
      if (us.length > 1)
        throw recusa(
          'responsavel-ambiguo',
          `Há mais de um usuário com o nome "${n}": informe o login do responsável.`,
        );
      return inteiro(us[0]?.['id']);
    });
  }

  laudos(c: ContextoPatrimonio, bem: number): Promise<LaudoDoBem[]> {
    return this.ler(c, async (l, est) =>
      (await l.consultar(`${SQL_LAUDO} AND b.id = ? ORDER BY d.id DESC`, [est, bem])).map(laudoDe),
    );
  }

  laudo(c: ContextoPatrimonio, id: number): Promise<LaudoDoBem | null> {
    return this.ler(c, async (l, est) => {
      const x = await l.uma(`${SQL_LAUDO} AND d.id = ?`, [est, id]);
      return x ? laudoDe(x) : null;
    });
  }

  movimentos(
    c: ContextoPatrimonio,
    f: { situacao?: string | undefined; bem?: number | undefined },
  ): Promise<MovimentoRegistrado[]> {
    return this.ler(c, async (l, est) => {
      const ls = await l.consultar(
        `SELECT ${COLUNAS_MOV} FROM ${DE_MOV}
          WHERE m.estabelecimento_id = ? AND (? IS NULL OR m.situacao = ?) AND (? IS NULL OR m.bem_patrimonial_id = ?)
          ORDER BY m.id DESC LIMIT ${TETO_MOVIMENTOS}`,
        [est, f.situacao ?? null, f.situacao ?? null, f.bem ?? null, f.bem ?? null],
        { teto: TETO_MOVIMENTOS },
      );
      return ls.map(movDaLinha);
    });
  }

  movimento(c: ContextoPatrimonio, id: number): Promise<MovimentoRegistrado | null> {
    return this.ler(c, async (l, est) => {
      const x = await l.uma(
        `SELECT ${COLUNAS_MOV} FROM ${DE_MOV} WHERE m.id = ? AND m.estabelecimento_id = ?`,
        [id, est],
      );
      return x ? movDaLinha(x) : null;
    });
  }

  ultimaSaida(c: ContextoPatrimonio, bem: number): Promise<number | null> {
    return this.ler(c, async (l, est) => {
      const x = await l.uma<{ id: unknown }>(
        `SELECT id FROM movimento_bem WHERE estabelecimento_id = ? AND bem_patrimonial_id = ?
            AND tipo_movimento IN ('emprestimo', 'comodato') ORDER BY id DESC LIMIT 1`,
        [est, bem],
      );
      return x ? inteiro(x.id) : null;
    });
  }

  inventarios(c: ContextoPatrimonio): Promise<InventarioRegistrado[]> {
    return this.ler(c, async (l, est) => {
      const ls = await l.consultar(
        `SELECT ${COLUNAS_INV} FROM ${DE_INV} WHERE v.estabelecimento_id = ? AND v.excluido_em IS NULL
          ORDER BY v.id DESC LIMIT ${TETO_INVENTARIOS}`,
        [est],
        { teto: TETO_INVENTARIOS },
      );
      return ls.map(invDaLinha);
    });
  }

  inventario(c: ContextoPatrimonio, id: number): Promise<InventarioRegistrado | null> {
    return this.ler(c, async (l, est) => {
      const x = await l.uma(
        `SELECT ${COLUNAS_INV} FROM ${DE_INV} WHERE v.id = ? AND v.estabelecimento_id = ? AND v.excluido_em IS NULL`,
        [id, est],
      );
      return x ? invDaLinha(x) : null;
    });
  }

  leituras(
    c: ContextoPatrimonio,
    inventario: number,
  ): Promise<{ leituras: LeituraRegistrada[]; truncado: boolean }> {
    return this.ler(c, async (l, est) => {
      const ls = await l.consultar(
        `SELECT i.id, i.plaqueta AS codigo, i.bem_patrimonial_id, b.plaqueta, b.descricao, b.centro_custo_id,
                i.resultado, i.justificativa, u.login, i.lido_em
           FROM inventario_bem_item i JOIN inventario_bem v ON v.id = i.inventario_bem_id
           LEFT JOIN bem_patrimonial b ON b.id = i.bem_patrimonial_id
           LEFT JOIN usuario u ON u.id = i.leitor_usuario_id
          WHERE i.inventario_bem_id = ? AND v.estabelecimento_id = ? AND i.excluido_em IS NULL
          ORDER BY i.sequencia LIMIT ${TETO_BENS_LEITURA + 1}`,
        [inventario, est],
        { teto: TETO_BENS_LEITURA + 1 },
      );
      return {
        leituras: ls.slice(0, TETO_BENS_LEITURA).map((x) => {
          const bem = inteiroOuNulo(x['bem_patrimonial_id']);
          return {
            id: inteiro(x['id']),
            codigo: texto(x['codigo']) ?? '',
            bem:
              bem === null
                ? null
                : {
                    id: bem,
                    plaqueta: texto(x['plaqueta']) ?? '',
                    descricao: texto(x['descricao']) ?? '',
                    centro: inteiro(x['centro_custo_id']),
                  },
            // O centro onde a leitura foi feita ainda não tem coluna (pedido): vale o centro do bem lido.
            centroLido: inteiro(x['centro_custo_id']),
            resultado: RESULTADO_DO_BANCO[String(x['resultado'])] ?? String(x['resultado']),
            observacao: texto(x['justificativa']),
            lidoPor: texto(x['login']) ?? '',
            lidoEm: instante(x['lido_em']) ?? '',
          };
        }),
        truncado: ls.length > TETO_BENS_LEITURA,
      };
    });
  }

  esperados(
    c: ContextoPatrimonio,
    centro: number | null,
  ): Promise<{ bens: BemEsperado[]; truncado: boolean }> {
    return this.ler(c, async (l, est) => {
      const ls = await l.consultar(
        `SELECT id, plaqueta, descricao, centro_custo_id FROM bem_patrimonial
          WHERE estabelecimento_id = ? AND excluido_em IS NULL AND situacao = 'ativo' AND (? IS NULL OR centro_custo_id = ?)
          ORDER BY plaqueta LIMIT ${TETO_BENS_LEITURA + 1}`,
        [est, centro, centro],
        { teto: TETO_BENS_LEITURA + 1 },
      );
      return {
        bens: ls.slice(0, TETO_BENS_LEITURA).map((x) => ({
          id: inteiro(x['id']),
          plaqueta: texto(x['plaqueta']) ?? '',
          descricao: texto(x['descricao']) ?? '',
          centro: inteiro(x['centro_custo_id']),
          situacao: 'ativo' as const,
        })),
        truncado: ls.length > TETO_BENS_LEITURA,
      };
    });
  }

  grupos(c: ContextoPatrimonio): Promise<GrupoDoBem[]> {
    return this.ler(c, async (l, est) => {
      // O grupo do bem é cadastro do cliente (rede inteira); a contagem de bens é a do estabelecimento.
      const ls = await l.consultar(
        `SELECT g.id, g.codigo, g.descricao, g.vida_util_societaria_meses, cc.classificacao AS conta, g.ativo, g.versao,
                g.alterado_em,
                (SELECT COUNT(*) FROM bem_patrimonial b WHERE b.grupo_bem_id = g.id AND b.estabelecimento_id = ?
                   AND b.excluido_em IS NULL) AS bens,
                (SELECT t.motivo FROM trilha_auditoria t WHERE t.entidade = 'grupo_bem' AND t.entidade_id = g.id
                   ORDER BY t.id DESC LIMIT 1) AS motivo
           FROM grupo_bem g LEFT JOIN conta_contabil cc ON cc.id = g.bem_conta_contabil_id`,
        [est],
        { teto: TETO_DOMINIO },
      );
      if (ls.length === 0)
        // Nada gravado: vale a semente (IN RFB), na versão 0.
        return Object.entries(GRUPOS_BEM)
          .map(([codigo, g]) => ({
            id: null,
            codigo: codigo as GrupoDoBem['codigo'],
            nome: g.rotulo,
            vidaUtilMeses: g.vidaUtilMeses,
            conta: null,
            ativo: true,
            semente: true,
            inativadoEm: null,
            motivoInativacao: null,
            versao: 0,
            bens: 0,
          }))
          .sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR') || a.codigo.localeCompare(b.codigo));
      return ls
        .map((x): GrupoDoBem => {
          const ativo = booleano(x['ativo']);
          const codigo = texto(x['codigo']) ?? '';
          return {
            id: inteiro(x['id']),
            codigo: codigo as GrupoDoBem['codigo'],
            nome: texto(x['descricao']) ?? '',
            vidaUtilMeses: inteiro(x['vida_util_societaria_meses']) || 1,
            conta: texto(x['conta']),
            ativo,
            semente: Object.hasOwn(GRUPOS_BEM, codigo),
            inativadoEm: ativo ? null : instante(x['alterado_em']),
            motivoInativacao: ativo ? null : texto(x['motivo']),
            versao: inteiro(x['versao']),
            bens: inteiro(x['bens']),
          };
        })
        .sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR') || a.codigo.localeCompare(b.codigo));
    });
  }

  contasDoGrupo(c: ContextoPatrimonio): Promise<{ codigo: string; nome: string }[]> {
    return this.ler(c, async (l) => {
      const ls = await l.consultar(
        `SELECT classificacao, descricao FROM conta_contabil
          WHERE tipo = 'analitica' AND ativo = TRUE AND excluido_em IS NULL ORDER BY classificacao`,
        [],
        { teto: TETO_DOMINIO },
      );
      return ls.map((x) => ({ codigo: texto(x['classificacao']) ?? '', nome: texto(x['descricao']) ?? '' }));
    });
  }

  versoesGrupo(c: ContextoPatrimonio, id: number | null): Promise<VersaoGrupoBem[]> {
    if (id === null) return Promise.resolve([]);
    return this.ler(c, async (l) => {
      // As versões anteriores saem da trilha: o retrato de antes de cada alteração, com o motivo e quem gravou.
      const ls = await l.consultar(
        `SELECT t.dados_depois, t.motivo, u.login, t.ocorrido_em FROM trilha_auditoria t
           LEFT JOIN usuario u ON u.id = t.usuario_id
          WHERE t.entidade = 'grupo_bem' AND t.entidade_id = ? AND t.acao = 'alteracao' ORDER BY t.id DESC`,
        [id],
        { teto: TETO_DOMINIO },
      );
      const contas = new Map<number, string>();
      const versoes: VersaoGrupoBem[] = [];
      for (const x of ls) {
        const d = asObjeto(
          typeof x['dados_depois'] === 'string' ? JSON.parse(x['dados_depois']) : x['dados_depois'],
        );
        const dados = asObjeto(d['dados']);
        const antes = asObjeto(dados['antes']);
        const op = dados['operacao'];
        if (op !== 'alteracao' && op !== 'inativacao' && op !== 'reativacao') continue;
        const conta = inteiroOuNulo(antes['conta']);
        if (conta !== null && !contas.has(conta)) {
          const cc = await l.uma<{ classificacao: unknown }>(
            'SELECT classificacao FROM conta_contabil WHERE id = ?',
            [conta],
          );
          contas.set(conta, texto(cc?.classificacao) ?? '');
        }
        versoes.push({
          versao: inteiro(antes['versao']),
          operacao: op,
          nome: texto(antes['nome']) ?? '',
          vidaUtilMeses: inteiro(antes['vidaUtilMeses']),
          conta: conta === null ? null : (contas.get(conta) ?? null),
          ativo: antes['ativo'] === true,
          motivo: texto(x['motivo']) ?? '',
          por: texto(x['login']) ?? '',
          em: instante(x['ocorrido_em']) ?? '',
        });
      }
      return versoes;
    });
  }

  // ── Gravações ─────────────────────────────────────────────────────────────────────────────────────────────────

  async cadastrar(
    c: ContextoPatrimonio,
    x: CadastroDeBens,
    _por: string,
    gerarPlaqueta: (n: number) => string,
    trilha: RegistroTrilhaTela,
  ): Promise<BemRegistrado[]> {
    const responsaveis: (number | null)[] = [];
    for (const b of x.bens) responsaveis.push(await this.responsavelPeloNome(c, b.responsavel));
    const r = await this.gravar(
      c,
      opCadastrar(gerarPlaqueta),
      {
        bens: x.bens.map((b, i) => ({
          plaqueta: b.plaqueta,
          descricao: b.descricao,
          grupo: b.grupo,
          origem: b.origem,
          documento: b.documento,
          nota: b.nota,
          itemNota: b.itemNota,
          termoNumero: b.termo?.numero ?? null,
          termoData: b.documento === 'termo' ? b.termo?.data || null : null,
          termoDoador: b.documento === 'termo' ? b.termo?.doador.trim() || null : null,
          responsavelUsuario: responsaveis[i] ?? null,
          dataAquisicao: b.dataAquisicao,
          valorCent: b.valorCent,
          residualCent: b.residualCent,
          vidaUtilMeses: b.vidaUtilMeses,
          coeficiente: b.coeficiente,
          inicioDepreciacao: b.inicioDepreciacao,
          depreciavel: b.depreciavel,
          centro: b.centro,
          localDetalhe: b.localDetalhe,
          tipoResponsavel: b.tipoResponsavel,
          marca: b.marca,
          modelo: b.modelo,
          numeroSerie: b.numeroSerie,
        })),
        item: x.item,
        dados: trilha.dadosDepois,
      },
      trilha,
    );
    const bens: BemRegistrado[] = [];
    for (const id of r.ids.split(',').map(Number)) {
      const b = await this.bem(c, id);
      if (b) bens.push(b);
    }
    return bens;
  }

  async alterar(
    c: ContextoPatrimonio,
    x: AlteracaoDoBem,
    _por: string,
    conferir: (antes: BemRegistrado) => string | null,
    trilha: RegistroTrilhaTela,
  ): Promise<{ antes: BemRegistrado; depois: BemRegistrado; mudou: boolean } | null> {
    const antes = await this.bem(c, x.id);
    if (!antes) return null;
    if (antes.versao !== x.versao) throw desatualizado();
    const problema = conferir(antes);
    if (problema) throw recusa('bem-alteracao', problema);
    const responsavelMudou = (x.responsavel?.trim() || null) !== antes.responsavel;
    const responsavelUsuario = responsavelMudou
      ? await this.responsavelPeloNome(c, x.responsavel)
      : await this.ler(c, async (l, est) =>
          inteiroOuNulo(
            (
              await l.uma<{ r: unknown }>(
                'SELECT responsavel_usuario_id AS r FROM bem_patrimonial WHERE id = ? AND estabelecimento_id = ?',
                [x.id, est],
              )
            )?.r,
          ),
        );
    const mudou =
      responsavelMudou ||
      antes.descricao !== x.descricao ||
      antes.grupo !== x.grupo ||
      antes.localDetalhe !== x.localDetalhe ||
      (antes.tipoResponsavel?.id ?? null) !== x.tipoResponsavel ||
      antes.marca !== x.marca ||
      antes.modelo !== x.modelo ||
      antes.numeroSerie !== x.numeroSerie ||
      antes.vidaUtilMeses !== x.vidaUtilMeses ||
      antes.residualCent !== x.residualCent ||
      (antes.coeficiente?.id ?? null) !== x.coeficiente ||
      antes.inicioDepreciacao !== x.inicioDepreciacao ||
      antes.depreciavel !== x.depreciavel;
    if (!mudou) return { antes, depois: antes, mudou: false };
    await this.gravar(
      c,
      opAlterar,
      {
        id: x.id,
        versao: x.versao,
        descricao: x.descricao,
        grupo: x.grupo,
        localDetalhe: x.localDetalhe,
        tipoResponsavel: x.tipoResponsavel,
        responsavelUsuario,
        marca: x.marca,
        modelo: x.modelo,
        numeroSerie: x.numeroSerie,
        vidaUtilMeses: x.vidaUtilMeses,
        residualCent: x.residualCent,
        coeficiente: x.coeficiente,
        inicioDepreciacao: x.inicioDepreciacao,
        depreciavel: x.depreciavel,
        dados: trilha.dadosDepois,
      },
      trilha,
    );
    const depois = await this.bem(c, x.id);
    return { antes, depois: depois ?? antes, mudou: true };
  }

  async registrarMovimento(
    c: ContextoPatrimonio,
    x: MovimentoNovo,
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<{ movimento: MovimentoRegistrado; bem: BemRegistrado }> {
    const r = await this.gravar(
      c,
      opMovimento,
      {
        bem: x.bem,
        versaoBem: x.versaoBem,
        tipo: x.tipo,
        situacao: x.situacao,
        data: x.data,
        origem: x.origem,
        destino: x.destino,
        destinoResponsavel: x.destinoResponsavel,
        terceiro: x.terceiro,
        retornoPrevisto: x.retornoPrevisto,
        termoNumero: x.termoNumero,
        motivo: x.motivo,
        motivoBaixa: x.motivoBaixa,
        valorVendaCent: x.valorVendaCent,
        efeito: x.efeito,
        dados: {
          ...asObjeto(trilha.dadosDepois),
          ...(x.referencia !== null ? { referencia: x.referencia } : {}),
        },
      },
      trilha,
    );
    const movimento = await this.movimento(c, r.id);
    const bem = await this.bem(c, x.bem);
    if (!movimento || !bem) throw desatualizado();
    return { movimento, bem };
  }

  async decidir(
    c: ContextoPatrimonio,
    x: { id: number; versao: number; aceitar: boolean; motivo: string | null },
    _por: string,
    conferir: (m: MovimentoRegistrado, bem: BemRegistrado) => string | null,
    trilha: RegistroTrilhaTela,
  ): Promise<{ antes: MovimentoRegistrado; movimento: MovimentoRegistrado; bem: BemRegistrado } | null> {
    const antes = await this.movimento(c, x.id);
    if (!antes) return null;
    const b = await this.bem(c, antes.bem.id);
    if (!b) return null;
    const problema = conferir(antes, b);
    if (problema) throw recusa('movimento-decisao', problema);
    await this.gravar(c, opDecidir, { ...x, dados: trilha.dadosDepois }, trilha);
    const movimento = await this.movimento(c, x.id);
    const bem = await this.bem(c, antes.bem.id);
    if (!movimento || !bem) throw desatualizado('O pedido');
    return { antes, movimento, bem };
  }

  async cancelar(
    c: ContextoPatrimonio,
    x: { id: number; versao: number; motivo: string },
    _por: string,
    conferir: (m: MovimentoRegistrado) => string | null,
    trilha: RegistroTrilhaTela,
  ): Promise<{ antes: MovimentoRegistrado; movimento: MovimentoRegistrado } | null> {
    const antes = await this.movimento(c, x.id);
    if (!antes) return null;
    const problema = conferir(antes);
    if (problema) throw recusa('movimento-cancelamento', problema);
    await this.gravar(c, opCancelarMov, { ...x, dados: trilha.dadosDepois }, trilha);
    const movimento = await this.movimento(c, x.id);
    if (!movimento) throw desatualizado('O pedido');
    return { antes, movimento };
  }

  async calcular(
    c: ContextoPatrimonio,
    x: { empresa: number; competencia: string },
    _por: string,
    montar: (d: { bens: BemDaCompetencia[]; ultimo: CalculoRegistrado | null }) => PlanoDepreciacao,
    trilha: RegistroTrilhaTela,
  ): Promise<{ calculo: CalculoRegistrado; plano: PlanoDepreciacao }> {
    const { bens, truncado } = await this.bensParaDepreciar(c, x.empresa, x.competencia);
    if (truncado)
      throw recusa(
        'calculo-impedido',
        `O estabelecimento tem mais de ${TETO_BENS_LEITURA} bens: o cálculo precisa ser feito em lote.`,
      );
    const { ultimo, daCompetencia } = await this.calculos(c, x.empresa, x.competencia);
    const plano = montar({ bens, ultimo });
    if (plano.impedimentos.length > 0) throw recusa('calculo-impedido', plano.impedimentos.join(' '));
    if (daCompetencia) throw recusa('ja-calculado', 'A depreciação desta competência já foi calculada.');
    if (plano.cotas.reduce((s, k) => s + k.valorCent, 0) !== plano.totalCent)
      throw new Error('O total do cálculo não é a soma das cotas.');
    const { id } = await this.gravar(
      c,
      opCalcular,
      {
        competencia: x.competencia.slice(0, 7),
        ignorados: plano.ignorados,
        totalCent: plano.totalCent,
        cotas: plano.cotas.map((k) => ({
          bem: k.bem,
          baseCent: k.baseCent,
          vidaUtilMeses: k.vidaUtilMeses,
          acumuladaAntesCent: k.acumuladaAntesCent,
          valorCent: k.valorCent,
        })),
        dados: trilha.dadosDepois,
      },
      trilha,
    );
    const calculo = await this.ler(c, async (l, est) => l.uma(`${SQL_CALCULO} AND k.id = ?`, [est, id]));
    if (!calculo) throw naoEncontrado('Cálculo');
    return { calculo: calculoDaLinha(calculo), plano };
  }

  async estornar(
    c: ContextoPatrimonio,
    x: { empresa: number; competencia: string; motivo: string; origem: string },
    _por: string,
    conferir: (s: SituacaoParaEstorno) => { readonly codigo: string; readonly detalhe: string } | null,
    trilha: RegistroTrilhaTela,
  ): Promise<{ estorno: EstornoDeCalculo; calculo: CalculoRegistrado }> {
    const { daCompetencia, ultimo } = await this.calculos(c, x.empresa, x.competencia);
    const situacao = await this.ler(c, async (l, est) => ({
      lotes: await this.lotes(l, est, `${x.competencia.slice(0, 7)}-01`),
      baixados: daCompetencia
        ? (
            await l.consultar(
              `SELECT b.plaqueta FROM cota_depreciacao d JOIN bem_patrimonial b ON b.id = d.bem_patrimonial_id
                WHERE d.calculo_depreciacao_id = ? AND d.excluido_em IS NULL AND b.situacao = 'baixado' ORDER BY b.plaqueta`,
              [daCompetencia.id],
            )
          ).map((b) => texto(b['plaqueta']) ?? '')
        : [],
    }));
    const impedimento = conferir({
      daCompetencia,
      ultimo,
      lotesExportados: situacao.lotes,
      bensBaixados: situacao.baixados,
    });
    if (impedimento) throw recusa(impedimento.codigo, impedimento.detalhe);
    if (!daCompetencia) throw recusa('sem-calculo', 'Sem cálculo vigente.');
    await this.gravar(
      c,
      opEstornarCalculo,
      {
        calculo: daCompetencia.id,
        motivo: x.motivo.trim().slice(0, 500),
        origem: x.origem.slice(0, 30),
        dados: trilha.dadosDepois,
      },
      trilha,
    );
    const [estorno] = (await this.estornos(c, x.empresa, x.competencia)).filter(
      (e) => e.calculo === daCompetencia.id,
    );
    if (!estorno) throw naoEncontrado('Estorno');
    return { estorno, calculo: daCompetencia };
  }

  async registrarAjuste(
    c: ContextoPatrimonio,
    x: { bem: number; versao: number; motivo: string; hoje: string },
    _por: string,
    planejar: (
      s: SituacaoParaAjuste,
    ) => { ajuste: AjusteNovo } | { impedimento: { readonly codigo: string; readonly detalhe: string } },
    trilha: RegistroTrilhaTela,
  ): Promise<AjusteDoBem> {
    const bem = await this.bem(c, x.bem);
    if (!bem) throw naoEncontrado('Bem');
    if (bem.versao !== x.versao) throw desatualizado();
    const { ultimo } = await this.calculos(c, bem.empresa, x.hoje.slice(0, 7));
    const situacao = await this.ler(c, async (l, est) => ({
      marco: await this.marco(l, est, x.bem, null),
      lotes: await this.lotes(l, est, x.hoje),
      contas: !!(await l.uma(
        `SELECT g.id FROM bem_patrimonial b JOIN grupo_bem g ON g.id = b.grupo_bem_id
          WHERE b.id = ? AND g.reducao_recuperavel_conta_contabil_id IS NOT NULL`,
        [x.bem],
      )),
    }));
    const r = planejar({
      bem,
      marco: situacao.marco,
      ultimaCalculada: ultimo?.competencia ?? null,
      contasConfiguradas: situacao.contas,
      lotesExportados: situacao.lotes.map((l) => ({ periodo: l.periodo })),
    });
    if ('impedimento' in r) throw recusa(r.impedimento.codigo, r.impedimento.detalhe);
    const a = r.ajuste;
    const { id } = await this.gravar(
      c,
      opRegistrarAjuste,
      {
        bem: x.bem,
        versao: x.versao,
        tipo: TIPO_AJUSTE_PARA_BANCO[a.tipo],
        competenciaMarco: a.competenciaMarco.slice(0, 7),
        data: a.data,
        antesCent: a.valorContabilAntesCent,
        depoisCent: a.valorContabilDepoisCent,
        acumuladaCent: a.acumuladaMarcoCent,
        perdaCent: a.perdaCent,
        residualCent: a.residualCent,
        vidaRestanteMeses: a.vidaRestanteMeses,
        valorJustoCent: a.valorJustoCent,
        laudo: a.laudo,
        motivo: x.motivo.trim().slice(0, 500),
        origem: a.origem.slice(0, 30),
        dados: trilha.dadosDepois,
      },
      trilha,
    );
    const [ajuste] = (await this.ajustes(c, x.bem)).filter((y) => y.id === id);
    if (!ajuste) throw naoEncontrado('Ajuste');
    return ajuste;
  }

  async anexarLaudo(
    c: ContextoPatrimonio,
    x: { bem: number; nome: string; descricao: string; chave: string; sha256: string; tamanho: number },
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<LaudoDoBem> {
    const { id } = await this.gravar(c, opAnexarLaudo, { ...x, dados: trilha.dadosDepois }, trilha);
    const laudo = await this.laudo(c, id);
    if (!laudo) throw naoEncontrado('Laudo');
    return laudo;
  }

  async estornarAjuste(
    c: ContextoPatrimonio,
    x: { ajuste: number; motivo: string; origem: string; hoje: string },
    _por: string,
    conferir: (s: SituacaoParaEstornoAjuste) => { readonly codigo: string; readonly detalhe: string } | null,
    trilha: RegistroTrilhaTela,
  ): Promise<AjusteDoBem> {
    const situacao = await this.ler(c, async (l, est) => {
      const linha = await l.uma(`${SQL_AJUSTE} AND a.id = ?`, [est, x.ajuste]);
      if (!linha) return null;
      const ajuste = ajusteDaLinha(linha);
      const marco = await this.marco(l, est, ajuste.bem, null);
      const posteriores = await l.consultar(
        `SELECT DISTINCT d.competencia FROM cota_depreciacao d
          WHERE d.bem_patrimonial_id = ? AND d.base = '${BASE_COTA}' AND d.excluido_em IS NULL AND d.competencia > ?
          ORDER BY d.competencia`,
        [ajuste.bem, primeiroDia(ajuste.competenciaMarco)],
      );
      return {
        ajuste,
        versao: inteiro(linha['versao']),
        ultimoComMarco: marco ? { id: marco.ajuste } : null,
        cotasPosteriores: posteriores.map((p) => (dataIso(p['competencia']) ?? '').slice(0, 7)),
        lotes: (await this.lotes(l, est, ajuste.data)).map((p) => ({ periodo: p.periodo })),
      };
    });
    if (!situacao) throw naoEncontrado('Ajuste');
    const impedimento = conferir({
      ajuste: situacao.ajuste,
      ultimoComMarco: situacao.ultimoComMarco,
      cotasPosteriores: situacao.cotasPosteriores,
      lotesExportados: situacao.lotes,
    });
    if (impedimento) throw recusa(impedimento.codigo, impedimento.detalhe);
    await this.gravar(
      c,
      opEstornarAjuste,
      {
        ajuste: x.ajuste,
        versao: situacao.versao,
        hoje: x.hoje,
        motivo: x.motivo.trim().slice(0, 500),
        origem: x.origem.slice(0, 30),
        dados: trilha.dadosDepois,
      },
      trilha,
    );
    const [depois] = (await this.ajustes(c, situacao.ajuste.bem)).filter((y) => y.id === x.ajuste);
    if (!depois) throw naoEncontrado('Ajuste');
    return depois;
  }

  async abrirInventario(
    c: ContextoPatrimonio,
    x: { descricao: string; centro: number | null },
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<number> {
    return (await this.gravar(c, opAbrirInv, { ...x, dados: trilha.dadosDepois }, trilha)).id;
  }

  async registrarLeitura(
    c: ContextoPatrimonio,
    x: LeituraNova,
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<number> {
    const r = await this.gravar(
      c,
      opLeitura,
      {
        inventario: x.inventario,
        codigo: x.codigo,
        bem: x.bem,
        resultado: x.resultado as z.infer<typeof leituraZ>['resultado'],
        observacao: x.observacao,
        dados: { ...asObjeto(trilha.dadosDepois), centroLido: x.centroLido },
      },
      trilha,
    );
    return r.id;
  }

  async encerrarInventario(
    c: ContextoPatrimonio,
    x: { id: number; esperados: number; resumo: string },
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<boolean> {
    if (!(await this.inventario(c, x.id))) return false;
    await this.gravar(
      c,
      opEncerrarInv,
      { id: x.id, dados: { ...asObjeto(trilha.dadosDepois), esperados: x.esperados } },
      trilha,
    );
    return true;
  }

  async cancelarInventario(
    c: ContextoPatrimonio,
    x: { id: number; motivo: string },
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<boolean> {
    if (!(await this.inventario(c, x.id))) return false;
    await this.gravar(c, opCancelarInv, { ...x, dados: trilha.dadosDepois }, trilha);
    return true;
  }

  private async grupoPeloCodigo(c: ContextoPatrimonio, codigo: string): Promise<GrupoDoBem> {
    const g = (await this.grupos(c)).find((x) => x.codigo === codigo);
    if (!g)
      throw new ErroProblema('nao-encontrado', 404, 'Grupo não encontrado', 'Grupo do bem não encontrado.');
    return g;
  }

  async incluirGrupo(
    c: ContextoPatrimonio,
    x: GrupoBemNovo,
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<GrupoDoBem> {
    await this.gravar(c, opIncluirGrupo, { ...x, dados: trilha.dadosDepois }, trilha);
    return this.grupoPeloCodigo(c, x.codigo);
  }

  async alterarGrupo(
    c: ContextoPatrimonio,
    x: GrupoBemNovo & { versaoVista: number; motivo: string },
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<{ antes: GrupoDoBem; depois: GrupoDoBem }> {
    const antes = await this.grupoPeloCodigo(c, x.codigo);
    await this.gravar(c, opAlterarGrupo, { ...x, dados: trilha.dadosDepois }, trilha);
    return { antes, depois: await this.grupoPeloCodigo(c, x.codigo) };
  }

  async situacaoGrupo(
    c: ContextoPatrimonio,
    x: { codigo: string; versaoVista: number; motivo: string; ativo: boolean },
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<{ antes: GrupoDoBem; depois: GrupoDoBem }> {
    const antes = await this.grupoPeloCodigo(c, x.codigo);
    await this.gravar(c, opSituacaoGrupo, { ...x, dados: trilha.dadosDepois }, trilha);
    return { antes, depois: await this.grupoPeloCodigo(c, x.codigo) };
  }

  async excluirGrupo(
    c: ContextoPatrimonio,
    x: { codigo: string; versaoVista: number; motivo: string },
    _por: string,
    trilha: RegistroTrilhaTela,
  ): Promise<GrupoDoBem> {
    const antes = await this.grupoPeloCodigo(c, x.codigo);
    await this.gravar(c, opExcluirGrupo, { ...x, dados: trilha.dadosDepois }, trilha);
    return antes;
  }
}
