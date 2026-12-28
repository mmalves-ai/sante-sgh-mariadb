// Cadastros comerciais: entradas (o que a tela envia) e respostas (o que a API devolve) do contrato com o convênio, da
// cobertura do plano, da tabela de preço com edições, do item faturável próprio e do preço do item na tabela. As regras
// entre campos (datas, períodos, soma) são do domínio de preço.
import { z } from 'zod';

const id = z.number().int().positive();
const data = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);
const texto = (max: number) => z.string().trim().min(1).max(max);
const textoOpc = (max: number) =>
  z
    .string()
    .trim()
    .max(max)
    .nullable()
    .default(null)
    .transform((v) => v || null);
const dias = z.number().int().min(0).max(3650).nullable().default(null);
const pct = z.number().min(0).max(100).nullable().default(null);
const versao = z.number().int().min(1);

// ── Contrato com o convênio ─────────────────────────────────────────────────────────────────────────
export const SITUACOES_CONTRATO_FONTE = ['rascunho', 'vigente', 'suspenso', 'encerrado'] as const;
const camposContrato = {
  numero: texto(30),
  descricao: texto(150),
  planoId: id.nullable(),
  codigoPrestador: textoOpc(20),
  inicio: data,
  fim: data.nullable(),
  // Encerrar é uma ação própria, com o motivo.
  situacao: z.enum(['rascunho', 'vigente', 'suspenso']),
  prazoRetornoDias: dias,
  prazoApresentacaoDias: dias,
  prazoPagamentoDias: dias,
  diaCorteFaturamento: z.number().int().min(1).max(31).nullable().default(null),
  exigeGuia: z.boolean(),
  exigeValidadeCarteira: z.boolean(),
  cobraInsumos: z.boolean(),
  faturaPelaDataAlta: z.boolean(),
  abateDevolucao: z.boolean(),
  exigeAuditoriaInterna: z.boolean(),
  issRetidoPelaFonte: z.boolean(),
  percentualIss: pct,
  percentualIr: pct,
  percentualCustoFinanceiro: pct,
  observacao: textoOpc(5000),
};
export const esquemaIncluirContratoFonte = z.object(camposContrato).strict();
export const esquemaAlterarContratoFonte = z.object({ ...camposContrato, versao }).strict();
export const esquemaEncerrarContratoFonte = z.object({ versao, fim: data, motivo: texto(500) }).strict();

export const TIPOS_TABELA_DO_CONTRATO = [
  'honorario_ambulatorial',
  'honorario_internacao',
  'procedimento',
  'diaria_taxa',
  'matmed',
  'pacote',
  'gases',
] as const;
export const esquemaIncluirTabelaDoContrato = z
  .object({ tipoItem: z.enum(TIPOS_TABELA_DO_CONTRATO), tabelaId: id, inicio: data, fim: data.nullable() })
  .strict();
export const esquemaEncerrarVigenciaComercial = z.object({ versao, fim: data }).strict();

export const esquemaCoberturaDoPlano = z
  .object({
    versao,
    codigo: texto(30),
    descricao: texto(150),
    registroAns: textoOpc(20),
    tabelaId: id.nullable(),
    acomodacaoId: id.nullable(),
    coparticipacao: z.boolean(),
    permiteAmbulatorio: z.boolean(),
    permiteUrgencia: z.boolean(),
    permiteInternacao: z.boolean(),
    permiteExterno: z.boolean(),
    permiteDomiciliar: z.boolean(),
    pagaAcompanhante: z.boolean(),
    exigeSenha: z.boolean(),
    validaNumeroGuia: z.boolean(),
    validadeIndeterminada: z.boolean(),
    situacao: z.enum(['ativo', 'suspenso', 'cancelado']),
    observacao: textoOpc(5000),
  })
  .strict();

const respTabelaContrato = z.object({
  id: z.number(),
  versao: z.number(),
  tipoItem: z.string(),
  tabelaId: z.number(),
  tabela: z.string(),
  inicio: z.string(),
  fim: z.string().nullable(),
});
const semDefault = {
  id: z.number(),
  versao: z.number(),
  numero: z.string(),
  descricao: z.string(),
  planoId: z.number().nullable(),
  codigoPrestador: z.string().nullable(),
  inicio: z.string(),
  fim: z.string().nullable(),
  situacao: z.enum(SITUACOES_CONTRATO_FONTE),
  prazoRetornoDias: z.number().nullable(),
  prazoApresentacaoDias: z.number().nullable(),
  prazoPagamentoDias: z.number().nullable(),
  diaCorteFaturamento: z.number().nullable(),
  exigeGuia: z.boolean(),
  exigeValidadeCarteira: z.boolean(),
  cobraInsumos: z.boolean(),
  faturaPelaDataAlta: z.boolean(),
  abateDevolucao: z.boolean(),
  exigeAuditoriaInterna: z.boolean(),
  issRetidoPelaFonte: z.boolean(),
  percentualIss: z.number().nullable(),
  percentualIr: z.number().nullable(),
  percentualCustoFinanceiro: z.number().nullable(),
  observacao: z.string().nullable(),
  tabelas: z.array(respTabelaContrato),
};
export const esquemaAcordosDoConvenio = z.object({
  contratos: z.array(z.object(semDefault)),
  planos: z.array(
    z.object({
      id: z.number(),
      versao: z.number(),
      codigo: z.string(),
      descricao: z.string(),
      registroAns: z.string().nullable(),
      tabelaId: z.number().nullable(),
      acomodacaoId: z.number().nullable(),
      coparticipacao: z.boolean(),
      permiteAmbulatorio: z.boolean(),
      permiteUrgencia: z.boolean(),
      permiteInternacao: z.boolean(),
      permiteExterno: z.boolean(),
      permiteDomiciliar: z.boolean(),
      pagaAcompanhante: z.boolean(),
      exigeSenha: z.boolean(),
      validaNumeroGuia: z.boolean(),
      validadeIndeterminada: z.boolean(),
      situacao: z.enum(['ativo', 'suspenso', 'cancelado']),
      observacao: z.string().nullable(),
    }),
  ),
  tabelas: z.array(z.object({ id: z.number(), nome: z.string(), doConvenio: z.boolean() })),
  acomodacoes: z.array(z.object({ id: z.number(), nome: z.string() })),
});
export type AcordosDoConvenio = z.infer<typeof esquemaAcordosDoConvenio>;
export type ContratoFonte = AcordosDoConvenio['contratos'][number];
export type CoberturaDoPlano = AcordosDoConvenio['planos'][number];

// ── Tabela de preço e edições ───────────────────────────────────────────────────────────────────────
export const TIPOS_TABELA_COMERCIAL = [
  'misto',
  'honorario',
  'servico_hospitalar',
  'diaria_taxa',
  'material',
  'medicamento',
  'opme',
  'gas',
  'pacote',
] as const;
export const REFERENCIAS_TABELA_PRECO = [
  'propria',
  'operadora',
  'tuss',
  'cbhpm',
  'amb',
  'sigtap',
  'cmed',
  'brasindice',
  'simpro',
] as const;
const camposTabela = {
  descricao: texto(150),
  tipoItem: z.enum(TIPOS_TABELA_COMERCIAL),
  referencia: z.enum(REFERENCIAS_TABELA_PRECO),
  codigoTabelaTiss: z
    .string()
    .regex(/^\d{2}$/)
    .nullable()
    .default(null),
  convenioId: id.nullable(),
  situacao: z.enum(['em_elaboracao', 'ativa', 'inativa']),
  observacao: textoOpc(5000),
};
const edicao = z.object({ edicao: texto(30), inicio: data, fim: data.nullable() }).strict();
export const esquemaIncluirTabelaPreco = z
  .object({ codigo: texto(30), ...camposTabela, primeiraEdicao: edicao })
  .strict();
export const esquemaAlterarTabelaPreco = z.object({ ...camposTabela, versao }).strict();
export const esquemaIncluirEdicaoTabela = edicao;

export const esquemaTabelasCadastro = z.object({
  tabelas: z.array(
    z.object({
      id: z.number(),
      versao: z.number(),
      codigo: z.string(),
      descricao: z.string(),
      tipoItem: z.enum(TIPOS_TABELA_COMERCIAL),
      referencia: z.enum(REFERENCIAS_TABELA_PRECO),
      codigoTabelaTiss: z.string().nullable(),
      convenioId: z.number().nullable(),
      convenio: z.string().nullable(),
      situacao: z.enum(['em_elaboracao', 'ativa', 'inativa']),
      observacao: z.string().nullable(),
      daRede: z.boolean(),
      itens: z.number(),
      edicoes: z.array(
        z.object({
          id: z.number(),
          versao: z.number(),
          edicao: z.string(),
          inicio: z.string(),
          fim: z.string().nullable(),
        }),
      ),
    }),
  ),
  convenios: z.array(z.object({ id: z.number(), nome: z.string() })),
  grupos: z.array(z.object({ id: z.number(), nome: z.string(), tipo: z.string() })),
});
export type TabelasCadastro = z.infer<typeof esquemaTabelasCadastro>;
export type TabelaCadastro = TabelasCadastro['tabelas'][number];

// ── Item faturável próprio ──────────────────────────────────────────────────────────────────────────
const camposItem = {
  descricao: texto(250),
  descricaoResumida: textoOpc(60),
  grupoId: id,
  sexo: z.enum(['ambos', 'masculino', 'feminino']),
  idadeMinima: z.number().int().min(0).max(150).nullable().default(null),
  idadeMaxima: z.number().int().min(0).max(150).nullable().default(null),
  quantidadeMaxima: z.number().positive().max(99_999).nullable().default(null),
  numeroAuxiliares: z.number().int().min(0).max(9),
  porteAnestesico: z.number().int().min(0).max(8).nullable().default(null),
  exigeAutorizacao: z.boolean(),
  situacao: z.enum(['ativo', 'inativo', 'bloqueado']),
  motivoInativacao: textoOpc(150),
};
export const esquemaIncluirItemFaturavel = z
  .object({
    // Só algarismos, sem zero à esquerda: é por este número que a conta lança o item.
    codigo: z.string().regex(/^[1-9]\d{0,14}$/),
    tipoItem: z.enum(['procedimento', 'honorario', 'taxa', 'diaria', 'gas', 'servico']),
    ...camposItem,
  })
  .strict();
export const esquemaAlterarItemFaturavel = z.object({ ...camposItem, versao }).strict();
export const esquemaPaginaItensFaturaveis = z.object({
  total: z.number(),
  itens: z.array(
    z.object({
      id: z.number(),
      versao: z.number(),
      codigo: z.string(),
      tipoItem: z.string(),
      descricao: z.string(),
      descricaoResumida: z.string().nullable(),
      grupoId: z.number(),
      grupo: z.string(),
      sexo: z.enum(['ambos', 'masculino', 'feminino']),
      idadeMinima: z.number().nullable(),
      idadeMaxima: z.number().nullable(),
      quantidadeMaxima: z.number().nullable(),
      numeroAuxiliares: z.number(),
      porteAnestesico: z.number().nullable(),
      exigeAutorizacao: z.boolean(),
      situacao: z.enum(['ativo', 'inativo', 'bloqueado']),
      motivoInativacao: z.string().nullable(),
    }),
  ),
});
export type PaginaItensFaturaveis = z.infer<typeof esquemaPaginaItensFaturaveis>;
export type ItemFaturavelCadastro = PaginaItensFaturaveis['itens'][number];

// ── Preço do item na tabela ─────────────────────────────────────────────────────────────────────────
const valores = z
  .object({
    honorario: z.number(),
    custoOperacional: z.number(),
    filme: z.number(),
    anestesia: z.number(),
    outros: z.number(),
  })
  .strict();
export const esquemaIncluirPrecoItem = z.object({ codigoItem: texto(20), inicio: data, valores }).strict();
export const esquemaVigenciaPrecoItem = z.object({ inicio: data, valores }).strict();
export const esquemaRetirarVigenciaPreco = z.object({ inicio: data, motivo: texto(500) }).strict();
export const esquemaSituacaoPrecoItem = z.object({ versao, ativo: z.boolean() }).strict();
export const esquemaPaginaPrecosTabela = z.object({
  total: z.number(),
  itens: z.array(
    z.object({
      id: z.number(),
      versao: z.number(),
      itemId: z.number(),
      codigo: z.string(),
      descricao: z.string(),
      tipoItem: z.string(),
      porIndice: z.boolean(),
      ativo: z.boolean(),
      vigencias: z.array(z.object({ inicio: z.string(), valores, total: z.number() })),
    }),
  ),
});
export type PaginaPrecosTabela = z.infer<typeof esquemaPaginaPrecosTabela>;
