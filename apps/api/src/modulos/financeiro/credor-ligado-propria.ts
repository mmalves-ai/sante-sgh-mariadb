// R2-7 da revisão L' (G3): a trava 'credor-nao-informado' em todo caminho de quitação do título a pagar, não só na
// baixa manual. A remessa ao banco (CNAB e Pix) também quita: a parcela do título migrado sem credor ligado (G2,
// credor_informado) não entra na remessa até o hospital ligar o credor.
import { conferirCredorParaPagar, type RecusaFinanceiro } from '@sgh/dominio-financeiro';
import { recusa, type TxOperacao } from '@sgh/nucleo';

const id = (v: unknown) => (v === null || v === undefined ? null : Number(v));

export async function exigirCredorLigadoDasParcelas(
  tx: Pick<TxOperacao, 'consultar'>,
  parcelas: readonly number[],
): Promise<void> {
  if (parcelas.length === 0) return;
  const unicas = [...new Set(parcelas)];
  const linhas = await tx.consultar(
    `SELECT p.id, t.empresa_fornecedora_id, t.profissional_id, t.colaborador_id, t.credor_informado
       FROM parcela_pagar p JOIN titulo_pagar t ON t.id = p.titulo_pagar_id
      WHERE p.id IN (${unicas.map(() => '?').join(', ')})`,
    unicas,
    { teto: unicas.length },
  );
  for (const l of linhas) {
    const r = conferirCredorParaPagar({
      fornecedor: id(l['empresa_fornecedora_id']),
      profissional: id(l['profissional_id']),
      colaborador: id(l['colaborador_id']),
      informado: (l['credor_informado'] as string | null) ?? null,
    });
    if (r) throw recusa(r.codigo, r.mensagem, { campos: ['parcelas'] });
  }
}

/** A compensação do adiantamento quita o título: recusa se o adiantamento ou o título não têm credor ligado (R2-7). */
export function credorRecusadoNaCompensacao(
  adiantamento: Record<string, unknown>,
  parcela: Record<string, unknown>,
): RecusaFinanceiro | null {
  return (
    conferirCredorParaPagar({
      fornecedor: id(adiantamento['empresa_fornecedora_id']),
      profissional: id(adiantamento['profissional_id']),
      informado: (adiantamento['credor_informado'] as string | null) ?? null,
    }) ??
    conferirCredorParaPagar({
      fornecedor: id(parcela['empresa_fornecedora_id']),
      profissional: id(parcela['profissional_id']),
      colaborador: id(parcela['colaborador_id']),
      informado: (parcela['credor_informado'] as string | null) ?? null,
    })
  );
}
