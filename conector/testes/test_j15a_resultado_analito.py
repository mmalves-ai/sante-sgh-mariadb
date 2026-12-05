"""J-15a (SIRES01, resultados de exame): a recusa 1366/1292 sai com o NOME da coluna do destino, nunca com o valor.

Na execução 51 do ensaio_pc14, as 210.713 recusas `restricao_destino_1366` de SIRES01 saíram com detalhe nulo: o
MariaDB escreve a coluna entre crases e qualificada ("for column `banco`.`tabela`.`coluna` at row 1") e a extração só
conhecia a forma "Column 'x'". Pelo motor (`carga.detalhe_erro`, o mesmo que `_recusar` grava na pendência), com
mensagens sintéticas no formato do servidor; o valor (entre aspas, antes da coluna) nunca é devolvido, nem quando ele
imita o formato de um nome de coluna."""
import unittest

from sante_conector import carga


class _Erro(Exception):
    pass


def _det(cod, msg):
    return carga.detalhe_erro(_Erro(cod, msg))


class DetalheDaColuna(unittest.TestCase):
    def test_1366_decimal_da_coluna_qualificada(self):
        self.assertEqual(_det(1366, "Incorrect decimal value: 'abc' for column `cliente_x`.`resultado_analito`."
                                    "`valor_numerico` at row 1"), "valor_numerico")

    def test_1366_inteiro_e_1292_data(self):
        self.assertEqual(_det(1366, "Incorrect integer value: 'mg/dL' for column `c`.`resultado_analito`."
                                    "`unidade_resultado_id` at row 1"), "unidade_resultado_id")
        self.assertEqual(_det(1292, "Incorrect datetime value: '0000-00-00' for column `c`.`resultado_exame`."
                                    "`resultado_em` at row 7"), "resultado_em")

    def test_valor_que_imita_coluna_nunca_sai(self):
        m = "Incorrect integer value: 'for column `a`.`b`.`segredo` at row 1' for column `c`.`t`.`analito_id` at row 1"
        self.assertEqual(_det(1366, m), "analito_id")
        m = "Incorrect integer value: 'Column 'segredo'' for column `c`.`t`.`sequencia` at row 1"
        self.assertEqual(_det(1366, m), "sequencia")

    def test_formas_antigas_inalteradas(self):
        self.assertEqual(_det(1048, "Column 'analito_id' cannot be null"), "analito_id")
        self.assertEqual(_det(4025, "CONSTRAINT `ck_resultado_analito_valor` failed for `c`.`resultado_analito`"),
                         "ck_resultado_analito_valor")
        self.assertEqual(_det(1406, "Data too long for column 'valor_texto' at row 1"), "valor_texto")


if __name__ == "__main__":
    unittest.main()
