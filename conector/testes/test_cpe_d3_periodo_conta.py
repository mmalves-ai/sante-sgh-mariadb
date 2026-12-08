"""CPE-D3 (08/12/2026): a conta cuja baixa (início) é depois da alta (fim) não é recusada pelo CHECK do período (que
derrubava a conta e, por pai_pendente, os 592 lançamentos dela na ProntoCardio): o `se:BAIXA<=ALTA` deixa o início
NULL com a pendência média `inicio_conta_depois_da_alta` (`pendencia_fora_se:`), a alta fica. Data sentinela ou nula
não conta como inversão. Pelo motor (_valores), sobre linha falsa da conta externa."""
import datetime as D
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor


class _Linha(dict):
    def __missing__(self, k):
        return None


class PeriodoDaConta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = dict({x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"FCCTAEXT"})}["FCCTAEXT"])
        p["colunas"] = {"conta_hospitalar": [c for c in p["colunas"]["conta_hospitalar"]
                                             if c["destino"] in ("inicio_em", "fim_em")]}
        p["destinos"] = ["conta_hospitalar"]
        cls.p = p

    def _conta(self, baixa, alta, hor_bai="0800", hor_alt="1000"):
        cm = motor({})
        cm._estab = 1
        cm.info = {"conta_hospitalar": {"id": (False, "bigint", None, False, None),
                                        "inicio_em": (True, "datetime", None, False, None),
                                        "fim_em": (True, "datetime", None, False, None)}}
        linha = _Linha(ID=7, TIPO_CTA="I", BAIXA=baixa, HOR_BAI=hor_bai, ALTA=alta, HOR_ALT=hor_alt)
        r = cm._valores(self.p, linha, "7")
        vals = {k: v for _, d in r[0]["conta_hospitalar"] for k, v in d.items()}
        return vals, {x[0] for x in r[2]}, r[3]

    def test_baixa_depois_da_alta_grava_sem_inicio_e_avisa(self):
        # CPE-D4 (revisão do D3): na origem BAIXA é DATE e ALTA é TIMESTAMP (date <= datetime é TypeError em Python)
        v, pend, rec = self._conta(D.date(2022, 3, 20), D.datetime(2022, 3, 5, 0, 0))
        self.assertIsNone(rec)
        self.assertIsNone(v["inicio_em"])
        self.assertEqual(v["fim_em"], D.datetime(2022, 3, 5, 10, 0))
        self.assertIn("inicio_conta_depois_da_alta", pend)
        self.assertNotIn("inicio_conta_nao_informado", pend)

    def test_periodo_certo_fica_igual(self):
        for alta in (D.date(2022, 3, 5), D.datetime(2022, 3, 5, 0, 0)):  # DATE ou TIMESTAMP na alta
            v, pend, _ = self._conta(D.date(2022, 3, 1), alta)
            self.assertEqual(v["inicio_em"], D.datetime(2022, 3, 1, 8, 0))
            self.assertNotIn("inicio_conta_depois_da_alta", pend)

    def test_mesmo_dia_compara_a_hora(self):
        v, pend, _ = self._conta(D.date(2022, 3, 5), D.datetime(2022, 3, 5, 0, 0))  # baixa 08h, alta 10h
        self.assertEqual(v["inicio_em"], D.datetime(2022, 3, 5, 8, 0))
        self.assertNotIn("inicio_conta_depois_da_alta", pend)
        v, pend, rec = self._conta(D.date(2022, 3, 5), D.datetime(2022, 3, 5, 0, 0), hor_bai="1400")  # alta 10h
        self.assertIsNone(rec)
        self.assertIsNone(v["inicio_em"])
        self.assertEqual(v["fim_em"], D.datetime(2022, 3, 5, 10, 0))
        self.assertIn("inicio_conta_depois_da_alta", pend)

    def test_tipos_que_nao_se_comparam_ficam_dentro(self):
        cm = motor({})
        c = mapa.condicao("BAIXA<=ALTA")
        self.assertTrue(cm._cond(_Linha(BAIXA=D.date(2022, 3, 5), ALTA="texto"), c))
        self.assertTrue(cm._cond(_Linha(BAIXA=D.date(2022, 3, 1), ALTA=D.datetime(2022, 3, 5, 0, 0)), c))
        self.assertFalse(cm._cond(_Linha(BAIXA=D.date(2022, 3, 6), ALTA=D.datetime(2022, 3, 5, 23, 0)), c))

    def test_alta_sentinela_ou_nula_nao_e_inversao(self):
        for alta in (D.date(1899, 12, 30), None):
            v, pend, _ = self._conta(D.date(2022, 3, 1), alta)
            self.assertEqual(v["inicio_em"], D.datetime(2022, 3, 1, 8, 0))
            self.assertIsNone(v["fim_em"])
            self.assertNotIn("inicio_conta_depois_da_alta", pend)

    def test_sem_baixa_segue_nao_informado(self):
        v, pend, _ = self._conta(None, D.date(2022, 3, 5))
        self.assertIsNone(v["inicio_em"])
        self.assertIn("inicio_conta_nao_informado", pend)
        self.assertNotIn("inicio_conta_depois_da_alta", pend)

    def test_condicao_de_ordem(self):
        c = mapa.condicao("BAIXA<=ALTA")
        self.assertEqual(c["ordem"], ("<=", "ALTA", None, None))
        self.assertEqual(mapa.condicao("BAIXA+HOR_BAI<=ALTA+HOR_ALT")["ordem"], ("<=", "ALTA", "HOR_BAI", "HOR_ALT"))
        self.assertIsNone(mapa.condicao("BAIXA<=ALTA>T>X"))
        self.assertNotIn("ordem", mapa.condicao("CONV>0"))  # o comparador numérico segue o dele


if __name__ == "__main__":
    unittest.main()
