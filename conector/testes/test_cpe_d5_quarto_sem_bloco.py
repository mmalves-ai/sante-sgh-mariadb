"""CPE-D5 (08/12/2026): quarto de TBACOMODLEITO sem bloco (ID_RIBLOCOS nulo; no ensaio_pc14 2 quartos de tipo E, 12
leitos, 782 atendimentos todos da mesma unidade assistencial, que não tem unidade de internação) recusava pela
unidade_internacao_id NOT NULL (1048) e derrubava os leitos (pai_pendente) e a higienização. Agora o quarto entra como
quarto de OBSERVAÇÃO numa unidade de internação de observação derivada: a unidade assistencial é a mais frequente nos
atendimentos dos leitos do quarto (`#filhos_moda` com netos `@ID_TBLEITO>TBLEITO(ID).ID_TBACOMODLEITO`). Pelo motor
(_valores), sobre linhas falsas."""
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

LEITOS = (["ID", "ID_TBACOMODLEITO"], [(21, 2), (22, 2), (23, 9)])


class QuartoSemBloco(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = mapa.carregar_execucao()
        cls.p = {x["tabela"]: x for x in carga_mapa.planejar(cls.m, {"TBACOMODLEITO"})}[
            "TBACOMODLEITO"]

    def _valores(self, bloco, atend):
        def todas(sql, args=()):
            if "unidade_assistencial" in sql:
                return [(40 + int(args[-1]),)]
            return []
        cm = motor({"TBLEITO": LEITOS, "ATCABECATEND": (["ID", "ID_TBLEITO", "ID_TBUNIDAD"], atend),
                    "RIACOMOD": (["BLOCO", "ACOMOD"], []), "RIBLOCOS": (["BLOCO"], [("B1",)])},
                   chaves={"RIACOMOD": ["BLOCO", "ACOMOD"], "RIBLOCOS": ["BLOCO"], "TBLEITO": ["ID"]},
                   existente={"RIBLOCOS": {"B1": (3, None, None, None, None)}}, todas=todas)
        cm._cod, cm._estab, cm._filhos, cm.mapa_exec = {}, 1, {}, self.m
        nn = {"id", "estabelecimento_id", "unidade_internacao_id", "codigo", "nome", "quantidade_leitos",
              "unidade_assistencial_id", "descricao", "tipo"}
        cm.info = {dt: {c["destino"]: (c["destino"] not in nn, "bigint" if c["destino"].endswith("id") else "varchar",
                                       None, False, None) for c in cs if c.get("destino")}
                   for dt, cs in self.p["colunas"].items()}
        linha = {"ID": 2, "ID_RIBLOCOS": bloco, "COD_ACOMODACAO": "OBS", "TP_ATENDIMENTO": "E", "NOME": b"quarto",
                 "NUM_ANDAR": 1, "QTD_LEITO": 8, "TP_CONVENIO": 1, "ID_TBSEXO": None, "ID_TBTIPOACOMOD": None,
                 "ID_TBCENCUS": 300400, "ID_TBCLINICA": None, "ID_TBLOCCON": None, "ID_TBTPACOMTISS": None, "COR": None}
        try:
            return cm._valores(self.p, linha, "2")
        except Exception as e:  # noqa: BLE001 - o motor falso não grava
            self.fail("motor: %r" % e)

    @staticmethod
    def _sec(vals):
        return dict(vals["unidade_internacao"][0][1]) if vals.get("unidade_internacao") else {}

    def test_sem_bloco_cria_unidade_de_observacao_da_unidade_dos_atendimentos(self):
        atend = [(1, 21, 3), (2, 22, 3), (3, 21, 3), (4, 23, 1), (5, None, 1)]
        vals, _, pend, recusa, _ = self._valores(None, atend)
        self.assertIsNone(recusa)
        u = self._sec(vals)
        self.assertEqual(u.get("unidade_assistencial_id"), 43)  # unidade '3' (o leito 23 é de outro quarto)
        self.assertEqual(u.get("tipo"), "observacao")
        self.assertEqual(u.get("codigo"), "sem_bloco_E_300400")
        regras = [x[0] for x in pend]
        self.assertNotIn("escolha_pela_moda", regras)
        self.assertNotIn("sem_filho_com_valor", regras)
        self.assertNotIn("pai_inexistente", [x[0] for x in pend if getattr(x, "col", None) == (
            "acomodacao", "unidade_internacao_id")])
        self.assertEqual(dict(vals["acomodacao"][0][1]).get("tipo_atendimento"), "observacao")

    def test_unidades_divergentes_escolhe_a_mais_frequente_com_aviso(self):
        vals, _, pend, recusa, _ = self._valores(None, [(1, 21, 3), (2, 22, 5), (3, 21, 5)])
        self.assertEqual(self._sec(vals).get("unidade_assistencial_id"), 45)
        self.assertIn(("escolha_pela_moda", "baixa"), [tuple(x[:2]) for x in pend])

    def test_sem_atendimento_recusa_visivel(self):
        vals, _, pend, recusa, _ = self._valores(None, [])
        self.assertIsNone(self._sec(vals).get("unidade_assistencial_id"))
        self.assertIn("sem_filho_com_valor", [x[0] for x in pend])

    def test_quarto_com_bloco_nao_cria_unidade(self):
        vals, _, pend, recusa, _ = self._valores("B1", [(1, 21, 3)])
        self.assertEqual(self._sec(vals), {})


if __name__ == "__main__":
    unittest.main()
