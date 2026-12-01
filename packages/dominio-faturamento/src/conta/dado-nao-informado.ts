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
    `A conta veio da migração sem ${faltam.map(textoDadoNaoInformado).join(' e ')}: informe antes de fechar.`,
    faltam.map((d) => (d === 'inicio' ? 'inicioEm' : d)),
  );
}
