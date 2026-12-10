"""S9-E (cauda de recusas 2): parâmetro de relatório que nunca existiu na origem.

- TBPARAMOPREL: o campo da tela ligado a um parâmetro de relatório pelo nome; o nome que não existe no cadastro de
  parâmetros (nem com caixa e espaços normalizados; 3 de 9 na ProntoCardio) não liga o campo a nada: descartada_lixo
  (pai_inexistente_lixo), não recusa. O pai que existe segue a referência normal.
"""
import unittest

from sante_conector import carga, carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor


class RecusasS9E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"TBPARAMOPREL"})}

    def _col(self):
        (c,) = [c for c in self.plano["TBPARAMOPREL"]["colunas"]["relatorio_tela_parametro"]
                if c["destino"] == "relatorio_parametro_id"]
        return c

    def _conv(self, cm, linha):
        pend = []
        c = self._col()
        return cm._converter("TBPARAMOPREL", "1", self.plano["TBPARAMOPREL"], linha, c, linha.get(c["coluna"]), pend)

    def test_parametro_que_nunca_existiu_e_lixo(self):
        self.assertTrue(self._col().get("pai_inexistente_lixo"))
        cm = motor({"TBEDITPARAM": (["ID", "PARAMETRO"], [])}, chaves={"TBEDITPARAM": ["ID"]})
        v, rec, _ = self._conv(cm, {"ID": 1, "ID_TBBTNOPREL": 2, "PARAMETRO": "XYZ", "NOME_COMPONENTE": "c"})
        self.assertIsNone(v)
        self.assertEqual(rec, (carga.DESCARTADA_LIXO, "baixa"))

    def test_parametro_existente_nao_e_lixo(self):
        cm = motor({"TBEDITPARAM": (["ID", "PARAMETRO"], [(7, "XYZ")])}, chaves={"TBEDITPARAM": ["ID"]},
                   existente={"TBEDITPARAM": {"7": (99, None)}})
        v, rec, _ = self._conv(cm, {"ID": 1, "ID_TBBTNOPREL": 2, "PARAMETRO": "XYZ", "NOME_COMPONENTE": "c"})
        self.assertEqual((v, rec), (99, None))


if __name__ == "__main__":
    unittest.main()
