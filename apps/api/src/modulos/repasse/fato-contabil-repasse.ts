// Fato contábil do repasse médico (C2-093; ADR 0003): o lançamento do repasse publica, na mesma transação, o fato
// `repasse` (custo do honorário a pagar ao profissional) e o estorno do lançamento estorna o fato. O estorno do repasse
// pode ser parcial; o fato estorna sempre o efeito inteiro, então o estorno parcial estorna o fato vivo e publica o saldo
// ainda não estornado do original como fato novo, na data do estorno (o original fica, o estorno aponta para ele). O
// lançamento de desconto publica o fato `descontoRepasse` pelo valor absoluto: o banco grava o lançamento que não é
// estorno sempre positivo (ck_lancamento_repasse_estorno), e o desconto é o do evento de natureza `desconto` (a parte
// negativa da faixa, por exemplo); o valor negativo que não é estorno também conta como desconto.
// A gravação mora no @sgh/persistencia-contabil (comum à API e ao worker, que publica o crédito da glosa revertida);
// aqui só a injeção das regras do domínio.
import { regrasDaPublicacao } from '../contabil/publicacao-fato.js';
import { gravarFatosDoRepasse } from '@sgh/persistencia-contabil';
import type { TxOperacao } from '@sgh/nucleo';

/** Publica o fato de cada lançamento gravado agora (os ids da mesma transação); o estorno, o estorno do fato e o saldo. */
export function publicarFatosDoRepasse(
  tx: TxOperacao,
  estabelecimento: number,
  lancamentos: readonly number[],
): Promise<void> {
  return gravarFatosDoRepasse(regrasDaPublicacao, tx, estabelecimento, lancamentos);
}
