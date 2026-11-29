"""recusas-e2 T1 (decisão 76): código de cobrança do exame por fonte pagadora (SIREFCON) sem procedimento na origem,
com o exame de procedimento 0 e fora da TUSS do espelho, fecha como descartada_lixo (baixa, visível). As três provas
valem juntas na linha; faltando qualquer uma, o pai inexistente segue visível (recusa como antes). Sem banco: a linha do
mapa, o plano e o fechamento com as condições simuladas. A carga sintética da L8-02 (conferir-fatia l8_02) prova a
linha 6 (descartada_lixo=1) com as demais pendências iguais."""
import os
import unittest

from sante_conector import carga, carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa")
LIXO_EXAME = "lixo_se:EXAME>SITABPRO(ATO,EXAME)>CODAMB=,0"
LIXO_TUSS = "lixo_se:~CODAMB@cod:termo_terminologia.codigo_termo"


class SirefconLixoProvado(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = [c for c in mapa.ler_colunas_declaradas(DECL) if c["tabela"] == "SIREFCON"
                    and c["destino"] == "equivalencia_item_fonte_pagadora.item_faturavel_id"]

    def test_linha_do_mapa(self):
        # só a última via (código de cobrança pelo procedimento, menor chave) fecha como lixo
        com = [c for c in self.cols if "pai_inexistente_lixo" in (c["via"] or "").split(";")]
        self.assertEqual(len(com), 1)
        via = com[0]["via"].split(";")
        self.assertEqual(com[0]["coluna"], "CODAMB")
        self.assertEqual(via[0], "ref:TBPROCTO.COD_PROCEDIMENTO>min:ID")
        self.assertIn("concorrente", via)
        self.assertIn(LIXO_EXAME, via)
        self.assertIn(LIXO_TUSS, via)
        self.assertIn("decisão 76", com[0]["motivo"])
        ex = mapa.condicao(LIXO_EXAME[8:])
        self.assertEqual((ex["coluna"], ex["valores"], ex["passos"][0]["tabela"]), ("EXAME", ["", "0"], "SITABPRO"))
        tu = mapa.condicao(LIXO_TUSS[8:])
        self.assertEqual((tu["coluna"], tu["cod"], tu.get("negar")),
                         ("CODAMB", ("termo_terminologia", "codigo_termo"), True))

    def test_fecho_so_com_as_duas_provas(self):
        c = {"pai_inexistente_lixo": True, "lixo_se": [mapa.condicao(LIXO_EXAME[8:]), mapa.condicao(LIXO_TUSS[8:])]}
        cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        for exame0, fora_tuss, esperado in [(True, True, carga.DESCARTADA_LIXO), (False, True, None),
                                            (True, False, None), (False, False, None)]:
            verdade = {"EXAME": exame0, "CODAMB": fora_tuss}
            cm._cond = lambda linha, cd, v=verdade: v[cd["coluna"]]
            self.assertEqual(cm._fecho_l("SIREFCON", "1|URI|1|A", {}, c), esperado, (exame0, fora_tuss))
        # condição mal formada nunca fecha
        cm._cond = lambda linha, cd: True
        self.assertIsNone(cm._fecho_l("SIREFCON", "1", {}, {"pai_inexistente_lixo": True,
                                                            "lixo_se": [{"invalida": True}]}))


if __name__ == "__main__":
    unittest.main()
