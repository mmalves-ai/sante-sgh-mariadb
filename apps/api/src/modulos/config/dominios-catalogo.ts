// CRUD genérico (M08) sobre o modelo próprio: a declaração de cada domínio é derivada dos metadados do banco do
// cliente (colunas, comentários e chaves estrangeiras do information_schema) para as tabelas de domínio do modelo
// (TABELAS_DOMINIO). Puro: sem banco nem I/O; a fonte lê os metadados e chama estas funções.
// Melhoria: nada de declaração à mão por tabela nem de opções de menu do sistema de origem; o rótulo é o comentário
// da tabela e da coluna, a obrigatoriedade é o NOT NULL sem padrão, o tamanho é o da coluna e a referência é a FK.
// Melhoria: booleano é booleano (Sim/Não na tela, verdadeiro/falso no banco), sem letra S/N.
import {
  ARVORE_MENU,
  CATALOGO_DECLARADO,
  dominioPublico,
  permissaoDoDominio,
  SUBITENS_DOMINIOS,
} from '@sgh/contratos';
import type { AcaoDominio, CampoDescrito, NaturezaDominio, SubitemDominio, ValorCampo } from '@sgh/contratos';
import { CADASTROS_ESTRUTURA, type CadastroEstrutura } from './dominios-estrutura.js';
import { TABELAS_DOMINIO } from './dominios-tabelas.js';
import { rotuloDoValor, valoresAceitos } from './dominios-valores.js';

/** Coluna como o information_schema a descreve (só o que a declaração usa). */
export interface ColunaMeta {
  readonly coluna: string;
  /** DATA_TYPE (varchar, int, tinyint, decimal, date, time, datetime, text, json...). */
  readonly tipo: string;
  /** COLUMN_TYPE (tinyint(1), int(10) unsigned...). */
  readonly tipoColuna: string;
  readonly nulo: boolean;
  readonly temPadrao: boolean;
  readonly tamanho: number | null;
  readonly escala: number | null;
  readonly comentario: string;
  readonly gerada: boolean;
  /** Tabela referenciada pela FK da coluna, quando há. */
  readonly referencia: string | null;
  /** Valores que a regra do banco aceita na coluna (CHECK com lista), na ordem da regra. */
  readonly valores?: readonly string[];
}

export interface CampoDominio extends CampoDescrito {
  readonly coluna: string;
  readonly booleano?: boolean;
  /** Tabela referenciada (só no servidor; nunca vai à resposta). */
  readonly tabelaReferencia?: string;
  /** Coluna sem nulo e com padrão no banco: vazio na inclusão fica com o padrão; na alteração, é recusado. */
  readonly vazioUsaPadrao?: boolean;
}

export interface DominioDeclarado {
  readonly modulo: string;
  readonly recurso: string;
  readonly tabela: string;
  readonly rotulo: { readonly singular: string; readonly plural: string };
  readonly subitem: SubitemDominio;
  readonly natureza: NaturezaDominio;
  readonly motivoSomenteLeitura?: string;
  readonly acoes: readonly AcaoDominio[];
  readonly campos: readonly CampoDominio[];
  /** A tabela tem estabelecimento_id: a lista é do estabelecimento da sessão (mais as linhas da rede inteira). */
  readonly porEstabelecimento: boolean;
  /** estabelecimento_id NOT NULL: a inclusão grava o estabelecimento da sessão; nulo: a linha vale para a rede. */
  readonly estabelecimentoObrigatorio: boolean;
  readonly exclusaoLogica: boolean;
  /** Cadastro de estrutura (dominios-estrutura.ts): a coluna do nome e as regras próprias. */
  readonly colunaNome?: string;
  readonly estrutura?: CadastroEstrutura;
}

/** Área do modelo → módulo dono (prefixo das permissões `<modulo>.<recurso>.<acao>`). */
export const MODULO_DA_AREA: Readonly<Record<string, string>> = {
  SIS: 'sistema',
  ADM: 'administracao',
  CAD: 'cadastro',
  REC: 'recepcao',
  AGE: 'agenda',
  PEP: 'pep',
  INT: 'internacao',
  CC: 'cirurgia',
  HOT: 'hotelaria',
  SADT: 'sadt',
  SUP: 'suprimentos',
  FAT: 'faturamento',
  SUS: 'sus',
  FIN: 'financeiro',
  RH: 'pessoas',
  SGO: 'ocupacional',
  INTG: 'integracao',
  QUA: 'qualidade',
  REL: 'relatorio',
};

/**
 * O subitem da árvore do domínio: o declarado no contrato (`DOMINIOS_DECLARADOS`, por módulo e recurso) vence; sem
 * declaração, o derivado da área. Antes, só a área contava, e o grupo do item de menu próprio (ex.: Locais de
 * assistência, subitem `prescricaoLocais`) ficava vazio porque o domínio caía em `clinicos`.
 */
export function subitemDoDominio(
  modulo: string,
  recurso: string,
  area: string,
  tabela?: string,
): SubitemDominio {
  const dono = tabela === undefined ? undefined : CONTRATO_DA_TABELA[tabela];
  if (dono !== undefined) {
    const [m, r] = dono.split('.') as [string, string];
    const declarado = dominioPublico(m, r)?.subitem;
    if (declarado !== undefined) return declarado;
  }
  const proprio = tabela === undefined ? undefined : SUBITEM_DA_TABELA[tabela];
  if (proprio !== undefined) return proprio;
  return dominioPublico(modulo, recurso)?.subitem ?? subitemDaArea(area);
}

/**
 * Tabela de domínio cuja área do modelo é de um módulo e cujo vocabulário o contrato declara em OUTRO módulo, com o
 * mesmo recurso (ex.: os domínios da operadora com a tabela na área SGO, a origem do bem patrimonial na área FIN): o
 * `modulo.recurso` do contrato dono dá o subitem (o grupo da tela). A permissão não muda: continua
 * `<módulo da área>.<recurso>.<ação>`. Decisão do módulo dono por tabela (vocabulário, quem cadastra e mantém) na
 * obra (docs/obra/decisoes-tomadas.md). Fora do mapa, de propósito: `origem_lancamento` (a origem do lançamento da
 * conta, não a do lançamento contábil) e a segunda declaração de `tipo_lancamento` (a operadora usa o próprio tipo de
 * lançamento da fatura) e `tipo_endereco` (a finalidade do endereço da pessoa é do cadastro, a operadora só usa).
 * O spec dominios-grupo-contrato.spec.ts aponta toda tabela nova nessa situação.
 */
export const CONTRATO_DA_TABELA: Readonly<Record<string, string>> = {
  regional_saude: 'catalogo.regionalSaude',
  criticidade_area: 'internacao.criticidadeArea',
  modo_ventilatorio: 'pep.modoVentilatorio',
  bandeira_cartao: 'recepcao.bandeiraCartao',
  caracteristica_dieta: 'pep.caracteristicaDieta',
  tipo_lancamento: 'financeiro.tipoLancamento',
  tipo_prestador_repasse: 'repasse.tipoPrestadorRepasse',
  oid_icp: 'documento.oidIcp',
  tipo_certificado: 'documento.tipoCertificado',
  tipo_acomodacao_plano: 'operadora.tipoAcomodacaoPlano',
  incidencia_comissao: 'operadora.incidenciaComissao',
  classificacao_plano: 'operadora.classificacaoPlano',
  tipo_franquia: 'operadora.tipoFranquia',
  tipo_movimentacao_valor: 'operadora.tipoMovimentacaoValor',
  papel_venda: 'operadora.papelVenda',
  funcao_portal_prestador: 'operadora.funcaoPortalPrestador',
  critica_autorizacao: 'operadora.criticaAutorizacao',
  situacao_fornecimento: 'operadora.situacaoFornecimento',
  origem_cobranca_plano: 'operadora.origemCobrancaPlano',
  origem_guia_plano: 'operadora.origemGuiaPlano',
  tipo_guia_plano: 'operadora.tipoGuiaPlano',
  origem_bem: 'patrimonio.origemBem',
  tipo_responsavel_bem: 'patrimonio.tipoResponsavelBem',
};

/**
 * Tabela que tem item de menu próprio em Cadastros e nenhum contrato com o mesmo nome: o grupo da tela, por decisão
 * explícita. Sem isto o item de menu abria vazio e a tabela ficava perdida no grupo da área.
 */
export const SUBITEM_DA_TABELA: Readonly<Record<string, SubitemDominio>> = {
  alergeno: 'alergiasPrincipios',
  // A tela de autorização e atendimento da operadora oferece os motivos de contato; a exclusão de registro é da recepção.
  motivo_contato_beneficiario: 'operadoraAtendimento',
  motivo_exclusao_registro: 'agenda',
  categoria_alergeno: 'alergiasPrincipios',
  manifestacao_alergica: 'alergiasPrincipios',
  gravidade_reacao_adversa: 'alergiasPrincipios',
  hemocomponente: 'prescricaoHemocomponentes',
  metodo_analitico: 'apoioExames',
  recipiente_coleta: 'apoioExames',
  dispositivo_coleta: 'apoioExames',
  sitio_anatomico_coleta: 'apoioExames',
  orientacao_preparo: 'apoioExames',
  resultado_padrao_ensaio: 'resultadosSadt',
  texto_padrao_resultado: 'resultadosSadt',
  unidade_resultado: 'resultadosSadt',
  bancada_analitica: 'setoresSadt',
  especialidade_diagnostica: 'setoresSadt',
  categoria_fornecimento: 'fornecedoresCategorias',
  faixa_avaliacao_fornecedor: 'fornecedoresCategorias',
  intencao_tratamento_oncologico: 'oncologia',
  tipo_protocolo_oncologico: 'oncologia',
  tipo_evento_oncologico: 'oncologia',
  motivo_registro_fluxo_oncologico: 'oncologia',
  perfil_unidade: 'estruturaUnidades',
  agrupamento_setor: 'estruturaUnidades',
  classificacao_centro_custo: 'estruturaCentrosCusto',
  clinica_assistencial: 'estruturaCentrosCusto',
  caracteristica_leito: 'estruturaLeitos',
  categoria_acomodacao: 'estruturaLeitos',
  motivo_bloqueio_leito: 'estruturaLeitos',
  tipo_local_fisico: 'estruturaLocais',
  grupo_prioridade_legal: 'estruturaLocais',
  dimensao_priorizacao_gut: 'qualidadeGut',
  grau_priorizacao_gut: 'qualidadeGut',
};

/** Tabela cujo recurso no contrato (permissão, menu e tela) tem nome mais curto que o da tabela. */
const RECURSO_DA_TABELA: Readonly<Record<string, string>> = { especialidade_medica: 'especialidade' };

/** O recurso do domínio: o nome do contrato, quando há; senão o da tabela em camelCase. */
export function recursoDaTabela(tabela: string): string {
  return RECURSO_DA_TABELA[tabela] ?? camelo(tabela);
}

const CODIGOS_DO_CATALOGO: ReadonlySet<string> = new Set(CATALOGO_DECLARADO.map((p) => p.codigo));

/** A permissão de quem só abre o índice: não identifica um item de menu próprio, logo não abre tabela nenhuma. */
const PERMISSAO_DO_INDICE = 'config.dominio.ler';

const PERMISSAO_DO_ITEM: ReadonlyMap<string, string | null> = new Map(
  ARVORE_MENU.map((i) => [i.id, i.permissao]),
);

/** A permissão do item de menu próprio do grupo (ex.: Classificações oncológicas); null nos grupos gerais. */
export function permissaoDoItemDeMenu(subitem: SubitemDominio): string | null {
  const p = PERMISSAO_DO_ITEM.get(SUBITENS_DOMINIOS[subitem]) ?? null;
  return p === PERMISSAO_DO_INDICE ? null : p;
}

/**
 * As permissões que valem para a ação: só a do próprio domínio, quando o catálogo a declara; senão também a das auxiliares
 * (`config.dominioAuxiliar.<acao>`) e, só para ler, a do item de menu próprio do grupo: quem vê o item no menu lê as
 * tabelas dele (gravar continua com as auxiliares). Antes a tabela sem permissão no catálogo era recusada a todos, até ao
 * administrador da plataforma.
 */
export function permissoesQueValem(
  d: Pick<DominioDeclarado, 'modulo' | 'recurso' | 'subitem' | 'estrutura'>,
  acao: AcaoDominio,
): readonly string[] {
  const propria = d.estrutura?.permissoes?.[acao] ?? permissaoDoDominio(d, acao);
  if (CODIGOS_DO_CATALOGO.has(propria)) return [propria];
  const doMenu = acao === 'ler' ? permissaoDoItemDeMenu(d.subitem) : null;
  return [propria, `config.dominioAuxiliar.${acao}`, ...(doMenu ? [doMenu] : [])];
}

/** O subitem derivado só da área (o padrão quando o contrato não declara o domínio). */
export function subitemDaArea(area: string): SubitemDominio {
  return SUBITEM_DA_AREA[area] ?? 'hotelaria';
}

const SUBITEM_DA_AREA: Readonly<Record<string, SubitemDominio>> = {
  CAD: 'demograficos',
  REC: 'agenda',
  AGE: 'agenda',
  INT: 'internacao',
  CC: 'internacao',
  PEP: 'clinicos',
  SADT: 'clinicos',
};

/** Catálogos do próprio sistema (carregados pelo criar cliente): só consulta no CRUD genérico. */
const DO_SISTEMA: Readonly<Record<string, string>> = {
  acao_sistema: 'Catálogo de ações do sistema, carregado com o produto.',
  modulo_sistema: 'Módulos do sistema, carregados com o produto.',
  funcionalidade_sistema:
    'Funcionalidades do produto: ligue ou desligue em Funcionalidades por estabelecimento.',
};

/** Colunas do núcleo (id, auditoria, exclusão lógica, gerada) e a situação: nunca campos editáveis. */
const RESERVADAS = new Set([
  'id',
  'criado_em',
  'criado_por',
  'alterado_em',
  'alterado_por',
  'versao',
  'excluido_em',
  'excluido_por',
  'ativo',
  'estabelecimento_id',
  'origem',
]);

const ROTULOS: Readonly<Record<string, string>> = {
  codigo: 'Código',
  descricao: 'Descrição',
  sigla: 'Sigla',
  nome: 'Nome',
  ordem: 'Ordem',
  cor: 'Cor',
  observacao: 'Observação',
  detalhamento: 'Detalhamento',
  sequencia: 'Sequência',
};

/** snake_case → camelCase (nome do campo e do recurso). */
export function camelo(nome: string): string {
  return nome.replace(/_([a-z0-9])/g, (_m, c: string) => c.toUpperCase());
}

function humanizar(nome: string): string {
  return rotuloDoValor(nome.replace(/_id$/, ''));
}

function rotuloDaColuna(c: ColunaMeta): string {
  if (ROTULOS[c.coluna]) return ROTULOS[c.coluna]!;
  const doComentario = c.comentario.trim();
  // Comentário que começa em minúscula é a lista dos valores gravados ("entrada, saida ou ambos"), não o rótulo.
  if (doComentario && doComentario.length <= 60 && !/^[a-z]|[.;:(]/.test(doComentario)) return doComentario;
  return humanizar(c.coluna);
}

function rotuloDaTabela(
  tabela: string,
  comentario: string,
  modulo: string,
): { singular: string; plural: string } {
  // A tabela cujo vocabulário é de outro módulo usa o nome do contrato dono ("OID ICP-Brasil", não "Oid icp").
  const [m, r] = (CONTRATO_DA_TABELA[tabela] ?? `${modulo}.${recursoDaTabela(tabela)}`).split('.');
  const doContrato = dominioPublico(m!, r!)?.rotulo;
  // O nome do contrato, quando a tabela tem um ("Local de assistência"); senão, o da tabela com os acentos.
  const singular = doContrato?.singular ?? humanizar(tabela);
  const c = comentario.trim();
  const plural = c && c.length <= 80 ? c.replace(/[.]$/, '') : (doContrato?.plural ?? singular);
  return { singular, plural };
}

export const ehBooleano = (c: ColunaMeta): boolean =>
  c.tipo === 'tinyint' && /^tinyint\(1\)/.test(c.tipoColuna);

const LIMITES_INTEIRO: Readonly<Record<string, readonly [number, number]>> = {
  tinyint: [-128, 255],
  smallint: [-32768, 65535],
  mediumint: [-8388608, 16777215],
  int: [-2147483648, 4294967295],
  bigint: [Number.MIN_SAFE_INTEGER, Number.MAX_SAFE_INTEGER],
};

/** O campo da tela para a coluna, ou null quando a coluna não vai à tela (reservada, gerada, binária, JSON). */
export function campoDaColuna(c: ColunaMeta, recursoDe: (tabela: string) => string): CampoDominio | null {
  if (RESERVADAS.has(c.coluna) || c.gerada) return null;
  const obrigatorio = !c.nulo && !c.temPadrao;
  const base = {
    coluna: c.coluna,
    campo: camelo(c.coluna),
    rotulo: rotuloDaColuna(c),
    obrigatorio,
    editavel: c.coluna !== 'codigo',
    naInclusao: true,
    naLista: c.coluna === 'codigo' || c.coluna === 'descricao',
    ...(c.coluna === 'codigo' ? { codigo: 'manual' as const } : {}),
    ...(!c.nulo && c.temPadrao ? { vazioUsaPadrao: true } : {}),
  };
  if (c.referencia)
    return {
      ...base,
      tipo: 'referencia',
      referencia: recursoDe(c.referencia),
      tabelaReferencia: c.referencia,
    };
  if (ehBooleano(c))
    return {
      ...base,
      tipo: 'letra',
      booleano: true,
      valores: [
        { valor: 'sim', rotulo: 'Sim' },
        { valor: 'nao', rotulo: 'Não' },
      ],
    };
  const sinal = /unsigned/.test(c.tipoColuna);
  if (LIMITES_INTEIRO[c.tipo]) {
    const [min, max] = LIMITES_INTEIRO[c.tipo]!;
    return { ...base, tipo: 'inteiro', minimo: sinal ? 0 : min, maximo: max };
  }
  if (c.tipo === 'decimal')
    return { ...base, tipo: 'decimal', casas: c.escala ?? 0, ...(sinal ? { minimo: 0 } : {}) };
  if (c.tipo === 'date') return { ...base, tipo: 'data' };
  if (c.tipo === 'time') return { ...base, tipo: 'hora' };
  if (c.tipo === 'datetime' || c.tipo === 'timestamp')
    return { ...base, tipo: 'texto', editavel: false, naInclusao: false };
  if (c.valores?.length && c.coluna !== 'codigo')
    return { ...base, tipo: 'letra', valores: valoresAceitos(c.valores) };
  if (['varchar', 'char', 'text', 'mediumtext', 'tinytext'].includes(c.tipo))
    return { ...base, tipo: 'texto', ...(c.tamanho ? { maxBytes: c.tamanho } : {}) };
  return null;
}

/** As tabelas de domínio do modelo, com a área (TABELAS_DOMINIO). */
export function tabelasDeDominio(): ReadonlyMap<string, string> {
  const m = new Map<string, string>();
  for (const [area, tabelas] of Object.entries(TABELAS_DOMINIO)) for (const t of tabelas) m.set(t, area);
  for (const t of Object.keys(CADASTROS_ESTRUTURA)) m.set(t, '');
  return m;
}

/** Se o banco do cliente tem uma tabela para o domínio `modulo.recurso` do contrato (a tela não oferece o que não abre). */
export function temTabelaDeDominio(dominio: string): boolean {
  for (const [tabela, area] of tabelasDeDominio())
    if (
      CONTRATO_DA_TABELA[tabela] === dominio ||
      `${MODULO_DA_AREA[area] ?? ''}.${recursoDaTabela(tabela)}` === dominio
    )
      return true;
  return false;
}

/**
 * A declaração do domínio a partir dos metadados; null quando a tabela não tem a forma de domínio (codigo, descricao,
 * ativo e versao) ou a área não tem módulo.
 */
export function declararDominio(
  tabela: string,
  area: string,
  comentario: string,
  colunas: readonly ColunaMeta[],
  recursoDe: (tabela: string) => string = recursoDaTabela,
): DominioDeclarado | null {
  const estrutura = CADASTROS_ESTRUTURA[tabela];
  if (estrutura) return declararEstrutura(tabela, estrutura, colunas, recursoDe);
  const nomes = new Set(colunas.map((c) => c.coluna));
  const modulo = MODULO_DA_AREA[area];
  if (!modulo || !['codigo', 'descricao', 'ativo', 'versao'].every((c) => nomes.has(c))) return null;
  const campos = colunas.map((c) => campoDaColuna(c, recursoDe)).filter((c): c is CampoDominio => c !== null);
  const est = colunas.find((c) => c.coluna === 'estabelecimento_id');
  const sistema = DO_SISTEMA[tabela];
  return {
    modulo,
    recurso: recursoDaTabela(tabela),
    tabela,
    rotulo: rotuloDaTabela(tabela, comentario, modulo),
    subitem: subitemDoDominio(modulo, recursoDaTabela(tabela), area, tabela),
    natureza: sistema ? 'sistema' : 'editavel',
    ...(sistema ? { motivoSomenteLeitura: sistema } : {}),
    acoes: sistema ? ['ler', 'exportar'] : ['ler', 'criar', 'editar', 'inativar', 'exportar'],
    campos,
    porEstabelecimento: est !== undefined,
    estabelecimentoObrigatorio: est !== undefined && !est.nulo,
    exclusaoLogica: nomes.has('excluido_em'),
  };
}

/** Cadastro de estrutura: só as colunas declaradas, com os rótulos, os valores e os limites próprios. */
function declararEstrutura(
  tabela: string,
  c: CadastroEstrutura,
  colunas: readonly ColunaMeta[],
  recursoDe: (tabela: string) => string,
): DominioDeclarado | null {
  const porNome = new Map(colunas.map((x) => [x.coluna, x]));
  const situacao = c.situacaoPorExclusao ? 'excluido_em' : 'ativo';
  if (![...(c.semCodigo ? [] : ['codigo']), situacao, 'versao'].every((x) => porNome.has(x))) return null;
  const est = porNome.get('estabelecimento_id');
  const campos = Object.entries(c.campos).flatMap(([coluna, x]): CampoDominio[] => {
    const meta = porNome.get(coluna);
    const base = meta ? campoDaColuna(meta, recursoDe) : null;
    if (!base) return [];
    return [
      {
        ...base,
        rotulo: x.rotulo,
        naLista: coluna === 'codigo' || x.naLista === true,
        ...(x.obrigatorio ? { obrigatorio: true } : {}),
        ...(x.valores ? { tipo: 'letra' as const, valores: [...x.valores] } : {}),
        ...(x.minimo !== undefined ? { minimo: x.minimo } : {}),
        ...(x.maximo !== undefined ? { maximo: x.maximo } : {}),
      },
    ];
  });
  return {
    modulo: c.modulo,
    recurso: c.recurso,
    tabela,
    rotulo: { ...c.rotulo },
    subitem: c.subitem,
    natureza: 'editavel',
    acoes: ['ler', 'criar', 'editar', 'inativar', 'exportar'],
    campos,
    porEstabelecimento: est !== undefined,
    estabelecimentoObrigatorio: est !== undefined && !est.nulo,
    exclusaoLogica: !c.situacaoPorExclusao && porNome.has('excluido_em'),
    colunaNome: camelo(c.colunaNome ?? (porNome.has('nome') ? 'nome' : 'descricao')),
    estrutura: c,
  };
}

export class ErroValorCampo extends Error {
  override readonly name = 'ErroValorCampo';
  constructor(readonly campos: readonly string[]) {
    super('Valores inválidos.');
  }
}

const DATA = /^\d{4}-\d{2}-\d{2}$/;
/** A data existe no calendário (o Date aceitaria 30/02 como 02/03). */
const dataExiste = (v: string): boolean => {
  if (!DATA.test(v)) return false;
  const d = new Date(`${v}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v;
};
const HORA = /^([01]\d|2[0-3]):[0-5]\d$/;

/** Valor do banco → valor da tela. */
export function valorParaTela(c: CampoDominio, v: unknown): ValorCampo {
  if (v === null || v === undefined) return null;
  if (c.booleano) return v === true || Number(v) === 1 ? 'sim' : 'nao';
  if (c.tipo === 'inteiro' || c.tipo === 'referencia') return Number(v);
  if (c.tipo === 'decimal') return Number(v);
  if (c.tipo === 'data')
    return v instanceof Date
      ? `${v.getFullYear()}-${String(v.getMonth() + 1).padStart(2, '0')}-${String(v.getDate()).padStart(2, '0')}`
      : String(v).slice(0, 10);
  if (c.tipo === 'hora') return String(v).slice(0, 5);
  if (v instanceof Date) return v.toISOString();
  return String(v);
}

/**
 * Valores da tela → colunas do banco, conferidos pelo campo (tipo, tamanho, faixa, obrigatoriedade). Na inclusão, os
 * obrigatórios têm de vir; na alteração, só os editáveis enviados mudam. Campo desconhecido é recusado.
 */
export function valoresParaBanco(
  d: DominioDeclarado,
  valores: Readonly<Record<string, ValorCampo>>,
  modo: 'incluir' | 'alterar',
): Record<string, unknown> {
  const erros: string[] = [];
  const saida: Record<string, unknown> = {};
  for (const k of Object.keys(valores)) if (!d.campos.some((c) => c.campo === k)) erros.push(k);
  for (const c of d.campos) {
    const pode = modo === 'incluir' ? c.naInclusao : c.editavel;
    const bruto = valores[c.campo];
    if (bruto === undefined) {
      if (modo === 'incluir' && c.obrigatorio) erros.push(c.campo);
      continue;
    }
    if (!pode) {
      erros.push(c.campo);
      continue;
    }
    const vazio = bruto === null || (typeof bruto === 'string' && bruto.trim() === '');
    if (vazio) {
      if (c.obrigatorio || (c.vazioUsaPadrao && modo === 'alterar')) erros.push(c.campo);
      else if (!c.vazioUsaPadrao) saida[c.coluna] = null;
      continue;
    }
    const v = typeof bruto === 'string' ? bruto.trim() : bruto;
    let ok: boolean;
    let valor: unknown = v;
    if (c.booleano) {
      ok = v === 'sim' || v === 'nao';
      valor = v === 'sim';
    } else if (c.valores) ok = c.valores.some((x) => x.valor === v);
    else if (c.tipo === 'inteiro' || c.tipo === 'referencia') {
      const n = typeof v === 'number' ? v : Number(v);
      ok =
        Number.isSafeInteger(n) &&
        (c.minimo === undefined || n >= c.minimo) &&
        (c.maximo === undefined || n <= c.maximo) &&
        (c.tipo !== 'referencia' || n > 0);
      valor = n;
    } else if (c.tipo === 'decimal') {
      const n = typeof v === 'number' ? v : Number(String(v).replace(',', '.'));
      const casas = (String(v).split(/[.,]/)[1] ?? '').length;
      ok = Number.isFinite(n) && casas <= (c.casas ?? 0) && (c.minimo === undefined || n >= c.minimo);
      valor = n;
    } else if (c.tipo === 'data') ok = typeof v === 'string' && dataExiste(v);
    else if (c.tipo === 'hora') ok = typeof v === 'string' && HORA.test(v);
    else {
      valor = String(v);
      ok = c.maxBytes === undefined || [...String(v)].length <= c.maxBytes;
    }
    if (ok) saida[c.coluna] = valor;
    else erros.push(c.campo);
  }
  if (erros.length > 0) throw new ErroValorCampo([...new Set(erros)]);
  return saida;
}
