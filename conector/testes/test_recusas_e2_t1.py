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
# U1: a TUSS de procedimentos do espelho é o rol (termo_terminologia não a guarda: 0 termos de 8 dígitos, 29/11)
LIXO_TUSS = "lixo_se:~CODAMB@cod:rol_procedimento_ans.codigo_tuss"
# U1: as tabelas de código da origem que a decisão 76 cita e o conector lê, cada uma conferida na carga
LIXO_ORIGEM = {"TBTABTHM.COD": "COD", "TBTABTHM.PROC_REF_TUSS": "COD", "TBTABDTH.COD": "OPE",
               "TBTABDTH.OPE": "OPE", "TBMATMED.COD": "COD"}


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
                         ("CODAMB", ("rol_procedimento_ans", "codigo_tuss"), True))
        self.assertNotIn("termo_terminologia", com[0]["via"])
        lixo = [x for x in via if x.startswith("lixo_se:")]
        self.assertEqual(len(lixo), 2 + len(LIXO_ORIGEM))
        for alt, col in LIXO_ORIGEM.items():
            spec = "lixo_se:~CODAMB>%s>%s" % (alt, col)
            self.assertIn(spec, via)
            cd = mapa.condicao(spec[8:])
            tab, k = alt.split(".")
            self.assertTrue(cd.get("negar"))
            self.assertEqual((cd["coluna"], cd["passos"][0]["tabela"], cd["passos"][-1]["coluna"]), ("CODAMB", tab, col))

    def test_fecho_so_com_todas_as_provas(self):
        origem = [mapa.condicao("~CODAMB>%s>%s" % (a, c)) for a, c in LIXO_ORIGEM.items()]
        c = {"pai_inexistente_lixo": True, "lixo_se": [mapa.condicao(LIXO_EXAME[8:]), mapa.condicao(LIXO_TUSS[8:])]}
        cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        # U1: código achado (ou ambíguo) em qualquer tabela de código da origem: não fecha
        for i in range(len(origem) + 1):
            cm._cond = lambda linha, cd, i=i: not (cd in origem and origem.index(cd) == i)
            esperado = carga.DESCARTADA_LIXO if i == len(origem) else None
            self.assertEqual(cm._fecho_l("SIREFCON", "1|URI|1|A", {}, dict(c, lixo_se=c["lixo_se"] + origem)),
                             esperado, i)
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
