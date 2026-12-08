"""CPE-D4 (08/12/2026): o devedor do título a receber de convênio (DEV E ou I) é o convênio do próprio título (CONV);
a conta (tipo + número em FCCTAEXT, concorrente seguinte) só quando CONV não acha o convênio. Antes, a conta repetida
com dois convênios (8 títulos) ou ausente (2) deixava o devedor nulo e o ck_titulo_receber_devedor recusava (4025) o
título e, em cascata, 19 rateios. Pelo motor (_valores), sobre linha falsa."""
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor


class _Linha(dict):
    def __missing__(self, k):
        return None


class DevedorDoTitulo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = dict({x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"MFCTAREC"})}["MFCTAREC"])
        p["colunas"] = {"titulo_receber": [c for c in p["colunas"]["titulo_receber"]
                                           if c["destino"] == "fonte_pagadora_id"]}
        p["destinos"] = ["titulo_receber"]
        cls.p = p

    def _devedor(self, conv, contas):
        cm = motor({"TBCONVEN": (["COD"], [(5,), (6,)]),
                    "FCCTAEXT": (["ID", "TIPO_CTA", "COD", "CON"], contas)},
                   existente={"TBCONVEN": {"5": (50, None, None, None, None), "6": (60, None, None, None, None)},
                              "FCCTAEXT": {str(c[0]): (c[0], None, None, None, None) for c in contas}})
        cm._estab = 1
        cm.info = {"titulo_receber": {"id": (False, "bigint", None, False, None),
                                      "fonte_pagadora_id": (True, "bigint", None, False, None)}}
        r = cm._valores(self.p, _Linha(ID=1, DEV="I", DOC=77, CONV=conv), "1")
        return {k: v for _, d in r[0]["titulo_receber"] for k, v in d.items()}.get("fonte_pagadora_id"), r[2]

    def test_conta_repetida_com_dois_convenios_usa_o_do_titulo(self):
        v, pend = self._devedor(6, [(1, "I", 77, 5), (2, "I", 77, 6)])
        self.assertEqual(v, 60)
        self.assertNotIn("pai_ambiguo", [x[0] for x in pend])

    def test_conta_ausente_usa_o_do_titulo(self):
        v, _ = self._devedor(5, [])
        self.assertEqual(v, 50)

    def test_sem_convenio_no_titulo_segue_a_conta(self):
        v, _ = self._devedor(None, [(1, "I", 77, 6)])
        self.assertEqual(v, 60)


if __name__ == "__main__":
    unittest.main()
