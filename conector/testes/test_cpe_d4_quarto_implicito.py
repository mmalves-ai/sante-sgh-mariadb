"""CPE-D4 (08/12/2026): o quarto de TBACOMODLEITO sem par em RIACOMOD cujo código derivado (bloco + quarto) já é de um
quarto do destino (o quarto implícito criado pelos leitos de RILEITOS) é COMPLEMENTADO pela declaração concorrente
`cod:acomodacao.codigo`, nunca criado de novo (antes: 1062 na chave única estabelecimento + unidade + código; 1 quarto
com 14 leitos no ensaio_pc14). Código repetido: pai_ambiguo, nunca cria. Pelo motor (_valores), sobre linha falsa."""
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor


class QuartoImplicitoComplementado(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"TBACOMODLEITO"})}[
            "TBACOMODLEITO"]

    def _valores(self, ids_destino):
        consultas = []

        def todas(sql, args=()):
            consultas.append(sql)
            return [(i,) for i in ids_destino] if "acomodacao" in sql and "codigo" in sql else []
        cm = motor({"RIACOMOD": (["BLOCO", "ACOMOD"], [("B1", "101")]),
                    "RIBLOCOS": (["BLOCO"], [("B1",)])},
                   chaves={"RIACOMOD": ["BLOCO", "ACOMOD"], "RIBLOCOS": ["BLOCO"]},
                   existente={"RIACOMOD": {"B1|101": (7, None, None, None, None)},
                              "RIBLOCOS": {"B1": (3, None, None, None, None)}}, todas=todas)
        cm._cod, cm._estab = {}, 1
        nn = {"id", "estabelecimento_id", "unidade_internacao_id", "codigo", "nome", "quantidade_leitos"}
        cm.info = {dt: {c["destino"]: (c["destino"] not in nn, "bigint" if c["destino"].endswith("id") else "varchar",
                                       None, False, None) for c in cs if c.get("destino")}
                   for dt, cs in self.p["colunas"].items()}
        linha = {"ID": 2, "ID_RIBLOCOS": "B1", "COD_ACOMODACAO": "102", "TP_ATENDIMENTO": "I", "NOME": b"quarto",
                 "NUM_ANDAR": 1, "QTD_LEITO": 2, "TP_CONVENIO": 1, "ID_TBSEXO": None, "ID_TBTIPOACOMOD": None,
                 "ID_TBCENCUS": None, "ID_TBCLINICA": None, "ID_TBLOCCON": None, "ID_TBTPACOMTISS": None, "COR": None}
        try:
            r = cm._valores(self.p, linha, "2")
        except Exception as e:  # noqa: BLE001 - o motor falso não grava: só id, pendências e recusa interessam
            self.fail("motor: %r" % e)
        return r, consultas

    def test_codigo_do_quarto_implicito_complementa(self):
        (vals, _, pend, recusa, _), consultas = self._valores([10])
        self.assertIsNone(recusa)
        self.assertTrue(any("acomodacao" in s for s in consultas))
        regras = [x[0] for x in pend]
        self.assertNotIn("pai_inexistente", regras)
        self.assertNotIn("pai_inexistente_criado", regras)
        self.assertEqual(vals["acomodacao"][0][1].get("id"), 10)
        self.assertNotIn("codigo", vals["acomodacao"][0][1])  # só da criação: o complemento não o toca

    def test_codigo_repetido_e_pai_ambiguo(self):
        (_, _, _, recusa, _), _ = self._valores([10, 11])
        self.assertEqual(recusa[0], "pai_ambiguo")

    def test_sem_quarto_no_destino_cria_sem_ruido(self):
        (vals, _, pend, recusa, _), _ = self._valores([])
        regras = [x[0] for x in pend]
        self.assertNotEqual((recusa or ("",))[0], "pai_ambiguo")
        self.assertIn("pai_inexistente_criado", regras)
        self.assertNotIn("codigo_inexistente_destino", regras)
        # a única referência sem par aceitável é a de outra coluna (o motor falso não tem a unidade do bloco)
        self.assertEqual([getattr(x, "col", None) for x in pend if x[0] == "pai_inexistente"],
                         [("acomodacao", "unidade_internacao_id")])
        self.assertEqual(vals["acomodacao"][0][1].get("codigo"), "B1_102")


if __name__ == "__main__":
    unittest.main()
