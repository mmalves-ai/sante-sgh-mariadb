// Recusas da cauda (rodada L'3, G3, precedentes das decisões 72 e 80): a conta migrada sem a competência ou sem o
// início na origem (conta externa sem ano/mês de produção válidos ou sem data de baixa) entra com a coluna nula só no
// registro migrado (12_FAT/99zv_l3, CHECK que relaxa só para origem = 'migracao'). Nada é presumido (decisão 47): a
// conta aparece como "não informado" e não fecha (nem segue para lote, título ou envio) até o faturista informar o dado.
import { type RecusaFaturamento, recusaFat } from '@sgh/contratos/regras-faturamento';

export const DADOS_CONTA_NAO_INFORMADOS = ['competencia', 'inicio'] as const;
export type DadoContaNaoInformado = (typeof DADOS_CONTA_NAO_INFORMADOS)[number];

export interface DadosObrigatoriosConta {
  /** Primeiro dia do mês de competência; nulo só na conta migrada sem competência válida na origem. */
  readonly competencia: unknown;
  /** Abertura da conta; nula só na conta migrada sem data na origem. */
  readonly inicioEm: unknown;
}

const vazio = (v: unknown) => v === null || v === undefined || (typeof v === 'string' && v.trim() === '');

/** O que a conta (migrada) não tem: lista vazia na conta completa. */
export function dadosNaoInformadosDaConta(c: DadosObrigatoriosConta): DadoContaNaoInformado[] {
  const faltam: DadoContaNaoInformado[] = [];
  if (vazio(c.competencia)) faltam.push('competencia');
  if (vazio(c.inicioEm)) faltam.push('inicio');
  return faltam;
}

const TEXTO_DADO: Record<DadoContaNaoInformado, string> = {
  competencia: 'a competência',
  inicio: 'o início da conta',
};

/** Rótulo do dado que falta, para a tela da conta. */
export function textoDadoNaoInformado(d: DadoContaNaoInformado): string {
  return TEXTO_DADO[d];
}

/** Trava do fechamento (e de tudo que vem depois dele): a conta sem competência ou sem início não fecha. */
export function recusaContaSemDadoInformado(c: DadosObrigatoriosConta): RecusaFaturamento | null {
  const faltam = dadosNaoInformadosDaConta(c);
  if (faltam.length === 0) return null;
  return recusaFat(
    'conta-sem-dado-informado',
    `A conta veio da migração sem ${faltam.map(textoDadoNaoInformado).join(' e ')}: informe em "Dados não informados" da conta antes de fechar.`,
    faltam.map((d) => (d === 'inicio' ? 'inicioEm' : d)),
  );
}

// R1-3 da revisão L': a ação que a trava pede. O faturista informa só o que falta (nunca sobrescreve a competência ou o
// início que a conta já tem): a competência no formato AAAA-MM (gravada no primeiro dia do mês) e o início em data e
// hora, não posterior ao fim da conta.
export interface DadoInformadoConta {
  /** AAAA-MM. */
  readonly competencia?: string | null;
  /** AAAA-MM-DDTHH:MM[:SS]. */
  readonly inicio?: string | null;
}

export interface ResultadoDadoInformado {
  readonly recusa: RecusaFaturamento | null;
  /** As colunas a gravar: `competencia` (AAAA-MM-01) e `inicio_em` (AAAA-MM-DD HH:MM:SS). */
  readonly valores: { competencia?: string; inicio_em?: string };
}

const COMPETENCIA = /^(\d{4})-(0[1-9]|1[0-2])$/;
const INICIO = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(:\d{2})?$/;

export function validarDadoInformadoConta(
  atual: DadosObrigatoriosConta & { readonly fimEm?: string | null },
  e: DadoInformadoConta,
): ResultadoDadoInformado {
  const faltam = dadosNaoInformadosDaConta(atual);
  const comp = e.competencia?.trim() || null;
  const ini = e.inicio?.trim() || null;
  const r = (codigo: string, msg: string, campos: string[]) => ({
    recusa: recusaFat(codigo, msg, campos),
    valores: {},
  });
  if (comp === null && ini === null)
    return r('entrada-invalida', 'Informe a competência ou o início da conta.', ['competencia', 'inicio']);
  if (comp !== null && !faltam.includes('competencia'))
    return r('dado-ja-informado', 'A conta já tem a competência.', ['competencia']);
  if (ini !== null && !faltam.includes('inicio'))
    return r('dado-ja-informado', 'A conta já tem o início.', ['inicio']);
  const valores: { competencia?: string; inicio_em?: string } = {};
  if (comp !== null) {
    if (!COMPETENCIA.test(comp)) return r('entrada-invalida', 'A competência é AAAA-MM.', ['competencia']);
    valores.competencia = `${comp}-01`;
  }
  if (ini !== null) {
    const m = INICIO.exec(ini);
    if (!m || Number.isNaN(Date.parse(`${m[1]}T${m[2]}:00Z`)))
      return r('entrada-invalida', 'O início é data e hora (AAAA-MM-DDTHH:MM).', ['inicio']);
    const inicio = `${m[1]} ${m[2]}${m[3] ?? ':00'}`;
    const fim = atual.fimEm ? atual.fimEm.replace('T', ' ').slice(0, 19) : null;
    if (fim !== null && inicio > fim)
      return r('entrada-invalida', 'O início não pode ser depois do fim da conta.', ['inicio']);
    valores.inicio_em = inicio;
  }
  return { recusa: null, valores };
}
