"""CPE-D7 (08/12/2026): a acomodação (TBACOMODLEITO) acha o quarto implícito pelo `cod:acomodacao.codigo`
(complementa_ou_cria;concorrente, L6-15), o quarto que o LEITO (RILEITOS) já criou. Sem a aresta
TBACOMODLEITO -> RILEITOS, a ordem 796/797 era por acaso da prioridade (e o teste das ondas passava porque RIACOMOD, outro
pai do mesmo destino, vem antes). A aresta declarada (declarado/dependencias.tsv) garante: o leito antes no plano e
numa onda anterior dos gravadores. Pela ordenação do motor (mapa.ordenar) e pelo plano e ondas do mapa real."""
import unittest

from sante_conector import carga_mapa, mapa, paralelo

ARESTA = ("TBACOMODLEITO", "RILEITOS")


class OrdemPeloMotor(unittest.TestCase):
    def test_aresta_vence_a_prioridade(self):
        nos = {"TBACOMODLEITO", "RILEITOS"}
        chave = {"TBACOMODLEITO": 1, "RILEITOS": 2}.get  # a prioridade sozinha poria a acomodação antes
        self.assertEqual(mapa.ordenar(nos, set(), set(), chave)[0], ["TBACOMODLEITO", "RILEITOS"])
        self.assertEqual(mapa.ordenar(nos, {ARESTA}, set(), chave)[0], ["RILEITOS", "TBACOMODLEITO"])


class MapaReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = mapa.carregar_execucao()
        cls.plano = carga_mapa.planejar(cls.m, {r["tabela"] for r in cls.m["tabelas"]})

    def test_aresta_no_mapa_gerado(self):
        self.assertIn(ARESTA, {(r["tabela"], r["depende_de"]) for r in self.m["deps"]})

    def test_leito_antes_no_plano_e_em_onda_anterior(self):
        pos = {p["tabela"]: i for i, p in enumerate(self.plano)}
        self.assertLess(pos["RILEITOS"], pos["TBACOMODLEITO"])
        ond = paralelo.ondas(self.plano, self.m)
        w = {self.plano[i]["tabela"]: k for k, o in enumerate(ond) for i in o}
        self.assertLess(w["RILEITOS"], w["TBACOMODLEITO"])


if __name__ == "__main__":
    unittest.main()
