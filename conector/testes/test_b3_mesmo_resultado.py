"""B3: a poda da X-1 nas tabelas de mais de um destino dá o MESMO destino e o mesmo de-para (conector_origem) que a
carga sem a poda (CONECTOR_X1=0), pelo caminho real do harness X-4 (só dados sintéticos): secundário adotado e agrupado
(TBVLRMEM), adotado de catálogo (PREVOLPAC) e opcional (FCLANEXT). Parte pequena (CONECTOR_X1_PARTE=2000) e LRU de 1 MB:
a poda age várias vezes e o de-para é relido do banco."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_x4_varredura_memoria as x4  # noqa: E402


@unittest.skipIf((os.environ.get("CONECTOR_SO") or "").startswith(("x4_medir:", "x2_medir:")), "só a medida")
class B3MesmoResultado(unittest.TestCase):
    def test_mesmo_resultado_sem_a_poda(self):
        for t in ("TBVLRMEM", "PREVOLPAC", "FCLANEXT"):
            reais = int((x4.TABS.get(t) or {}).get("registros") or 30000)
            podada, inteira = {}, {}
            r1 = x4.medir(t, 30000, reais, env_extra={"CONECTOR_X1_PARTE": "2000", "CONECTOR_DEPARA_LRU_MB": "1"},
                          retrato=podada)
            r2 = x4.medir(t, 30000, reais, env_extra={"CONECTOR_X1": "0"}, retrato=inteira)
            with self.subTest(tabela=t):
                self.assertIsNone(r1["erro"])
                self.assertIsNone(r2["erro"])
                self.assertGreater(podada["conector_origem"][0], 30000 // 2)
                self.assertEqual(podada, inteira)
                self.assertEqual((r1["destino"], r1["recusados"]), (r2["destino"], r2["recusados"]))



if __name__ == "__main__":
    unittest.main()
