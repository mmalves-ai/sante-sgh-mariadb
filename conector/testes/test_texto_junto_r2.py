"""recusas-e2 R2: `#texto_junto:A,B,..` (texto composto pelas colunas da linha, a parte do pai por `COL>T>X`), usado no
telefone do profissional da higienização (DDD + número, L6-17). Só dados sintéticos."""
import os
import unittest

from sante_conector import carga_mapa, mapa

_PAI = {("TDDD", "COD"): {"1": "11", "2": "21"}}


class _F:
    _chave = staticmethod(carga_mapa.CargaMapa._chave)
    _texto_junto = carga_mapa.CargaMapa._texto_junto

    def _coluna_pai(self, tab, col):
        return _PAI[(tab, col)]


def _j(nome, linha, regra=""):
    pend = []
    return _F()._texto_junto(linha, {"coluna": nome, "regra": regra}, pend), [p[0] for p in pend]


class TextoJunto(unittest.TestCase):
    N = "#texto_junto:ID_DDD>TDDD>COD,NUM"

    def test_parte_do_pai_e_da_linha(self):
        self.assertEqual(_j(self.N, {"ID_DDD": 1, "NUM": " 987654321 "}), ("11987654321", []))
        self.assertEqual(_j(self.N, {"ID_DDD": 2.0, "NUM": b"33334444"}), ("2133334444", []))

    def test_parte_vazia_fica_de_fora(self):
        self.assertEqual(_j(self.N, {"ID_DDD": None, "NUM": "33334444"}), ("33334444", []))
        self.assertEqual(_j(self.N, {"ID_DDD": 1, "NUM": "  "}), ("11", []))
        self.assertEqual(_j(self.N, {"ID_DDD": None, "NUM": None}), (None, []))

    def test_pai_ausente_visivel(self):
        self.assertEqual(_j(self.N, {"ID_DDD": 9, "NUM": "33334444"}), ("33334444", ["pai_inexistente"]))

    def test_so_colunas_da_linha(self):
        self.assertEqual(_j("#texto_junto:A,B,C", {"A": "x", "B": 7, "C": None}), ("x7", []))

    def test_fontes_e_tipo(self):
        self.assertEqual(carga_mapa.fontes_especial(self.N), ["ID_DDD", "NUM"])
        self.assertEqual(carga_mapa._tipo_declaracao({"coluna": self.N}), carga_mapa._K_ARIT)
        self.assertEqual(carga_mapa._tipo_declaracao({"coluna": "#soma:A,B"}), carga_mapa._K_ARIT)

    def test_mapa_declarado_l6_17(self):
        base = os.path.join(os.path.dirname(__file__), "..", "mapa", "declarado", "colunas.d", "L6-17.tsv")
        with open(base, encoding="utf-8") as f:
            linhas = [x.split("\t") for x in f.read().split("\n") if x.startswith("CHPROFLIMPTEL\t")]
        num = [x for x in linhas if x[2] == "profissional_higienizacao_telefone.numero"]
        self.assertEqual([x[1] for x in num], ["#texto_junto:ID_TBDDD>TBDDD>COD_DDD,NUM_TELEFONE"])


if __name__ == "__main__":
    unittest.main()
