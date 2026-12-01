// Publicação do fato contábil na transação do documento (ADR 0003): o módulo que grava o documento com efeito contábil
// chama `publicarFatos` dentro da própria operação do Executor (declarando TABELAS_PUBLICACAO_FATO); o estorno do
// documento chama `estornarFatosDaOrigem`. A regra (catálogo, competência, valor, forma canônica, quem estornar) é do
// @sgh/dominio-contabil; aqui só a leitura e a gravação. O fato nasce `pendente` e a contabilização (worker ou tela de
// reprocessamento) aplica a regra publicada do tipo. Idempotente: o mesmo efeito (mesma impressão) não duplica.
// Desde o C2-093 a gravação mora no @sgh/persistencia-contabil (comum à API e ao worker); aqui só a injeção das regras
// do domínio, com a mesma assinatura de antes para os módulos que publicam.
import { estornosDosFatos, fatoParaPublicar, type FatoParaPublicar } from '@sgh/dominio-contabil';
import {
  gravarEstornosDaOrigem,
  gravarFatosPublicados,
  type RegrasPublicacaoFato,
  type ResultadoPublicacaoFato,
} from '@sgh/persistencia-contabil';
import type { TxOperacao } from '@sgh/nucleo';

/** Tabelas que a operação do documento declara para publicar o fato (o evento nativo nasce na primeira vez). */
export const TABELAS_PUBLICACAO_FATO = ['fato_contabil', 'evento_contabil'] as const;

/** As regras do domínio injetadas na gravação comum. */
export const regrasDaPublicacao: RegrasPublicacaoFato = { fatoParaPublicar, estornosDosFatos };

export type ResultadoPublicacao = ResultadoPublicacaoFato;

/** Publica os fatos do documento na transação da operação. */
export function publicarFatos(
  tx: TxOperacao,
  estabelecimento: number,
  fatos: readonly FatoParaPublicar[],
): Promise<ResultadoPublicacao> {
  return gravarFatosPublicados(regrasDaPublicacao, tx, estabelecimento, fatos);
}

/**
 * Estorna os fatos publicados pelas linhas do documento estornado: um fato de estorno por fato original ainda sem
 * estorno, na data do estorno, apontando para o original (que fica). Devolve os ids dos estornos gravados.
 */
export function estornarFatosDaOrigem(
  tx: TxOperacao,
  estabelecimento: number,
  entidade: string,
  ids: readonly number[],
  dataEstorno: string,
  motivo: string,
): Promise<number[]> {
  return gravarEstornosDaOrigem(regrasDaPublicacao, tx, estabelecimento, entidade, ids, dataEstorno, motivo);
}
