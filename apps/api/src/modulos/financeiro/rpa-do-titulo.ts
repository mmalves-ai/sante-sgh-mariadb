// P10 P02 (F3.7, 06-FAT linha 45): o RPA do repasse acompanha o título a pagar do líquido dele (rpa.titulo_pagar_id,
// gravado por repasse.emitirRpa na mesma transação da emissão).
// A baixa que quita o título (todas as parcelas pagas) passa o RPA a `pago` com a data da quitação (pago_em), na mesma
// transação; o S-1210 do autônomo sai com ela. A regra é a do domínio (rpaAposBaixaDoTitulo); quem baixa o título chama
// acompanharRpasDosTitulos e declara TABELAS_RPA_DO_TITULO.
import { ehSituacaoRpa, rpaAposBaixaDoTitulo } from '@sgh/dominio-repasse';
import type { TxOperacao } from '@sgh/nucleo';
import { dataIso, numero, texto } from './vocabulario.js';

/** As tabelas que o acompanhamento grava (entram na declaração da operação que chama). */
export const TABELAS_RPA_DO_TITULO: readonly string[] = ['rpa'];

/** Passa a `pago` o RPA de cada título informado que ficou quitado; devolve quantos RPAs mudaram. */
export async function acompanharRpasDosTitulos(tx: TxOperacao, titulos: Iterable<number>): Promise<number> {
  const ids = [...new Set(titulos)].filter((t) => t > 0);
  if (ids.length === 0) return 0;
  const linhas = await tx.consultarParaAtualizar(
    `SELECT r.id, r.versao, r.situacao, t.situacao AS situacao_titulo,
            (SELECT MAX(p.quitada_em) FROM parcela_pagar p WHERE p.titulo_pagar_id = t.id AND p.excluido_em IS NULL) AS quitada
       FROM rpa r JOIN titulo_pagar t ON t.id = r.titulo_pagar_id AND t.excluido_em IS NULL
      WHERE r.titulo_pagar_id IN (${ids.map(() => '?').join(', ')}) AND r.excluido_em IS NULL
      ORDER BY r.id`,
    ids,
    { teto: 500 },
  );
  let mudou = 0;
  for (const r of linhas) {
    const situacao = texto(r['situacao']);
    if (!ehSituacaoRpa(situacao)) continue;
    const quitada = dataIso(r['quitada']) ?? '';
    const m = rpaAposBaixaDoTitulo(situacao, texto(r['situacao_titulo']) === 'pago', quitada);
    if (!m) continue;
    await tx.alterar('rpa', numero(r['id']), numero(r['versao']), {
      situacao: m.situacao,
      pago_em: m.pagoEm,
    });
    mudou++;
  }
  return mudou;
}
