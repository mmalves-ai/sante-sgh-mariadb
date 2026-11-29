"""Verificador do mapa: toda coluna citada numa corrente de referência existe na origem (carga única, ensaio 1,
29/11/2026: ref:FCCTAEXT.COD>CONV>TBCONVEN citava CONV, inexistente; a leitura do pai falhou no meio da carga). Só
nomes falsos."""
import unittest

from sante_conector import mapa

COLS = {"PAI": {"ID", "COD", "CON", "NOME"}, "AVO": {"ID", "SIGLA"}, "FILHA": {"ID", "COD", "NOME", "CRM"}}


def faltam(spec, tabela="FILHA"):
    return mapa.colunas_inexistentes_dos_passos(tabela, mapa.passos_ref(spec), COLS)


class ColunasDaCorrente(unittest.TestCase):
    def test_coluna_seguida_inexistente(self):
        self.assertEqual(faltam("PAI.COD>CONV>AVO"), ["PAI.CONV"])
        self.assertEqual(faltam("PAI.COD>CON>AVO"), [])

    def test_chave_alternativa_inexistente(self):
        self.assertEqual(faltam("AVO.CODIGO"), ["AVO.CODIGO"])
        self.assertEqual(faltam("AVO.SIGLA"), [])

    def test_composta_nos_dois_lados(self):
        self.assertEqual(faltam("PAI.(NOME,COD)=(NOME,EXAME)"), ["FILHA.EXAME"])
        self.assertEqual(faltam("PAI.(NOME,X)=(NOME,=1)"), ["PAI.X"])  # literal da linha não conta
        self.assertEqual(faltam("PAI.(NOME,COD)=(NOME,COD)>max:ID"), [])

    def test_tabela_fora_do_dicionario_nao_acusa(self):
        self.assertEqual(faltam("OUTRA.QUALQUER>COLUNA>AVO"), [])


if __name__ == "__main__":
    unittest.main()
