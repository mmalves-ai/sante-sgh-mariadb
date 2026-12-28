// Cadastros comerciais do hospital: contrato com a fonte pagadora, tabela de preço com edição e vigência, item
// faturável próprio e preço do item. Regras puras, as mesmas na tela (validação na hora) e na API. Cada validação
// devolve { campo: mensagem } (vazio: tudo certo). Datas em AAAA-MM-DD.
export interface PeriodoComercial {
  readonly inicio: string;
  readonly fim: string | null;
}
export type ErrosComerciais = Record<string, string>;

const FORMATO = /^\d{4}-\d{2}-\d{2}$/;
/** Data que existe no calendário (31/02 não existe). */
export function dataComercialValida(d: string): boolean {
  if (!FORMATO.test(d)) return false;
  const x = new Date(`${d}T00:00:00Z`);
  return !Number.isNaN(x.getTime()) && x.toISOString().slice(0, 10) === d;
}

/** Os dois períodos têm ao menos um dia em comum (fim nulo: sem data para acabar). */
export function periodosSeCruzam(a: PeriodoComercial, b: PeriodoComercial): boolean {
  return (a.fim === null || b.inicio <= a.fim) && (b.fim === null || a.inicio <= b.fim);
}

export function validarPeriodo(p: PeriodoComercial): ErrosComerciais {
  const e: ErrosComerciais = {};
  if (!dataComercialValida(p.inicio)) e['inicio'] = 'Informe uma data de início que exista.';
  if (p.fim !== null && !dataComercialValida(p.fim)) e['fim'] = 'Informe uma data de fim que exista.';
  if (!e['inicio'] && !e['fim'] && p.fim !== null && p.fim < p.inicio)
    e['fim'] = 'O fim da vigência não pode ser antes do início.';
  return e;
}

export interface ContratoParaConferir extends PeriodoComercial {
  readonly planoId: number | null;
  readonly situacao: string;
}
/**
 * Dois contratos em vigor para o mesmo convênio e o mesmo plano, no mesmo dia, deixariam a conta sem saber qual seguir.
 * O contrato geral (sem plano) convive com o de um plano, que é mais específico.
 */
export function validarContratoFonte(
  c: ContratoParaConferir,
  outros: readonly ContratoParaConferir[],
): ErrosComerciais {
  const e = validarPeriodo(c);
  if (Object.keys(e).length || c.situacao !== 'vigente') return e;
  if (outros.some((o) => o.situacao === 'vigente' && o.planoId === c.planoId && periodosSeCruzam(c, o)))
    e['inicio'] =
      'Já existe contrato em vigor neste período para o mesmo plano. Encerre o anterior antes de pôr este em vigor.';
  return e;
}

/** Edição da tabela: nome único e períodos que não se cruzam (uma edição por dia). */
export function validarEdicaoTabela(
  n: PeriodoComercial & { readonly edicao: string },
  outras: readonly (PeriodoComercial & { readonly edicao: string })[],
): ErrosComerciais {
  const e = validarPeriodo(n);
  const nome = (s: string) => s.trim().toLocaleLowerCase('pt-BR');
  if (outras.some((o) => nome(o.edicao) === nome(n.edicao)))
    e['edicao'] = 'A tabela já tem uma edição com este nome.';
  if (!Object.keys(e).length && outras.some((o) => periodosSeCruzam(n, o)))
    e['inicio'] = 'O período se cruza com o de outra edição. Encerre a edição anterior antes.';
  return e;
}

/** Tipos que o hospital cadastra à mão (material, medicamento e OPME nascem do estoque; pacote, da tela de pacotes). */
export const TIPOS_ITEM_PROPRIO = ['procedimento', 'honorario', 'taxa', 'diaria', 'gas', 'servico'] as const;
export type TipoItemProprio = (typeof TIPOS_ITEM_PROPRIO)[number];

export function validarItemFaturavel(i: {
  readonly idadeMinima: number | null;
  readonly idadeMaxima: number | null;
  readonly situacao: string;
  readonly motivoInativacao: string | null;
}): ErrosComerciais {
  const e: ErrosComerciais = {};
  if (i.idadeMinima !== null && i.idadeMaxima !== null && i.idadeMaxima < i.idadeMinima)
    e['idadeMaxima'] = 'A idade máxima não pode ser menor que a mínima.';
  if (i.situacao !== 'ativo' && !i.motivoInativacao?.trim())
    e['motivoInativacao'] = 'Diga por que o item deixa de ser usado.';
  return e;
}

export interface ValoresPrecoItem {
  readonly honorario: number;
  readonly custoOperacional: number;
  readonly filme: number;
  readonly anestesia: number;
  readonly outros: number;
}
export const PARTES_DO_PRECO = ['honorario', 'custoOperacional', 'filme', 'anestesia', 'outros'] as const;
const VALOR_MAXIMO = 99_999_999.99;

/** Soma das partes, em centavos (sem sobra de ponto flutuante). */
export const totalDoPrecoItem = (v: ValoresPrecoItem): number =>
  PARTES_DO_PRECO.reduce((s, k) => s + Math.round(v[k] * 100), 0) / 100;

export function validarPrecoItem(p: {
  readonly inicio: string;
  readonly valores: ValoresPrecoItem;
}): ErrosComerciais {
  const e: ErrosComerciais = {};
  if (!dataComercialValida(p.inicio)) e['inicio'] = 'Informe uma data de início que exista.';
  for (const k of PARTES_DO_PRECO) {
    const v = p.valores[k];
    if (!Number.isFinite(v) || v < 0 || v > VALOR_MAXIMO)
      e[k] = 'Informe um valor em reais, de zero para cima.';
    else if (Math.abs(v * 100 - Math.round(v * 100)) > 1e-4) e[k] = 'Use no máximo duas casas nos centavos.';
  }
  if (!Object.keys(e).length && totalDoPrecoItem(p.valores) <= 0)
    e['honorario'] = 'Informe ao menos um valor maior que zero.';
  return e;
}
