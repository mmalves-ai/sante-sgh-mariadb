// P10 P02 (F3.7, 06-FAT linha 45): o RPA do repasse acompanha o título a pagar do líquido dele (rpa.titulo_pagar_id,
// gravado por repasse.emitirRpa na mesma transação da emissão).
// A baixa que quita o título (todas as parcelas pagas) passa o RPA a `pago` com a data da quitação (pago_em), na mesma
// transação; o S-1210 do autônomo sai com ela. A regra é a do domínio (rpaAposBaixaDoTitulo); quem baixa o título chama
// acompanharRpasDosTitulos e declara TABELAS_RPA_DO_TITULO.
// P10-corr: quem reabre o título (estorno da baixa, estorno do encontro de contas) chama reabrirRpasDosTitulos: o RPA
// pago volta (rpaAoReabrirTitulo) e, se o S-1210 dele já existe, fica com a pendência no eSocial (nunca em silêncio).
import {
  ehSituacaoRpa,
  rpaAoReabrirTitulo,
  rpaAposBaixaDoTitulo,
  type S1210DoRpa,
} from '@sgh/dominio-repasse';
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

const S1210_TRANSMITIDO = "('em_lote', 'enviado', 'processado')";
const S1210_GERADO = "('pendente', 'validado', 'erro_validacao')";

/**
 * P10-corr: desfaz o pago do RPA de cada título reaberto (o título deixou de estar quitado), no estabelecimento da
 * operação; com o S-1210 do RPA já gerado ou transmitido, grava a pendência no eSocial. Devolve quantos RPAs mudaram.
 */
export async function reabrirRpasDosTitulos(
  tx: TxOperacao,
  estabelecimento: number,
  titulos: Iterable<number>,
): Promise<number> {
  const ids = [...new Set(titulos)].filter((t) => t > 0);
  if (ids.length === 0) return 0;
  const linhas = await tx.consultarParaAtualizar(
    `SELECT r.id, r.versao, r.situacao, r.enviado_esocial_em IS NOT NULL AS informado, r.pendencia_esocial,
            t.situacao AS situacao_titulo,
            (SELECT CASE WHEN SUM(e.situacao IN ${S1210_TRANSMITIDO}) > 0 THEN 'transmitido'
                         WHEN SUM(e.situacao IN ${S1210_GERADO}) > 0 THEN 'gerado' ELSE 'nenhum' END
               FROM evento_esocial e JOIN tipo_evento_esocial te ON te.id = e.tipo_evento_esocial_id
              WHERE e.entidade = 'rpa' AND e.entidade_id = r.id AND e.estabelecimento_id = r.estabelecimento_id
                AND te.codigo_esocial = 'S-1210' AND e.excluido_em IS NULL) AS s1210
       FROM rpa r JOIN titulo_pagar t ON t.id = r.titulo_pagar_id AND t.estabelecimento_id = r.estabelecimento_id
                                     AND t.excluido_em IS NULL
      WHERE r.titulo_pagar_id IN (${ids.map(() => '?').join(', ')}) AND r.estabelecimento_id = ?
        AND r.excluido_em IS NULL
      ORDER BY r.id`,
    [...ids, estabelecimento],
    { teto: 500 },
  );
  let mudou = 0;
  for (const r of linhas) {
    const situacao = texto(r['situacao']);
    if (!ehSituacaoRpa(situacao)) continue;
    const s1210 = texto(r['s1210']);
    const m = rpaAoReabrirTitulo(
      situacao,
      texto(r['situacao_titulo']) === 'pago',
      numero(r['informado']) === 1,
      (s1210 === 'transmitido' || s1210 === 'gerado' ? s1210 : 'nenhum') as S1210DoRpa,
    );
    if (!m) continue;
    const anterior = texto(r['pendencia_esocial']);
    await tx.alterar('rpa', numero(r['id']), numero(r['versao']), {
      situacao: m.situacao,
      pago_em: m.pagoEm,
      pendencia_esocial: m.pendenciaEsocial ?? (anterior || null),
    });
    mudou++;
  }
  return mudou;
}
