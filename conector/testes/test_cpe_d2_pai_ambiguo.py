"""CPE-D2 (08/12/2026): o complemento (`complementa`) cuja chave alternativa acha VÁRIOS pais recusa como pai_ambiguo,
nunca como pai_inexistente (caso real: GEDESPDS, a descrição do serviço do item de compra; a chave tipo, ano, documento
e sequência se repete entre as propostas de fornecedores do mesmo documento). Pelo motor (_valores), sobre linha falsa."""
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

COLS = ["ID", "OQUE", "ANO", "DOC", "SEQ"]


class ComplementoPaiAmbiguo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"GEDESPDS"})}["GEDESPDS"]

    def _recusa(self, pais, existente=None):
        cm = motor({"GELANPED": (COLS, pais)}, existente=existente)
        cm.info = {"pedido_compra_item": {"id": (False, "bigint", None, False, None),
                                          "descricao_servico": (True, "text", None, False, None)}}
        linha = {"ANO": 2020, "OQUE": "P", "DOC": 5, "SEQ": 1, "DESCRICAO": b"servico"}
        try:
            return cm._valores(self.p, linha, "2020|P|5|1")[3]
        except Exception as e:  # noqa: BLE001 - o motor falso não grava: só a recusa interessa
            self.fail("motor: %r" % e)

    def test_chave_repetida_e_pai_ambiguo(self):
        r = self._recusa([(1, "P", 2020, 5, 1), (2, "P", 2020, 5, 1)],
                         {"GELANPED": {"1": (10, None, None, None, None), "2": (11, None, None, None, None)}})
        self.assertEqual(r[0], "pai_ambiguo")

    def test_sem_pai_segue_pai_inexistente(self):
        r = self._recusa([(1, "P", 2020, 5, 2)])
        self.assertEqual(r[0], "pai_inexistente")

    def test_regra_sem_id(self):
        self.assertEqual(carga_mapa._regra_sem_id([("pai_ambiguo", "media")], [0]), "pai_ambiguo")
        self.assertEqual(carga_mapa._regra_sem_id([("pai_inexistente", "media")], [0]), "pai_inexistente")


if __name__ == "__main__":
    unittest.main()
