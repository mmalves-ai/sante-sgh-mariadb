"""CPE-D (08/12/2026): órfãos provados pela origem fecham como descartada_lixo pelo motor, sobre linha falsa.
- FCDIAINT: formulário de internação cujo código de conta não existe em RICONTAS nem FCCTAEXT (tipo I ou E) em
  NENHUMA competência (CPE-D2: o código é único na tabela); com o código em qualquer competência, nunca lixo (conta
  reapresentada fica pai_inexistente visível).
- SDGELANNFS: complemento fiscal de item de nota que não existe em GELANNFS.
- GECONITL: consolidação mensal sem o saldo (GEARMLOC) do item no local na competência."""
import unittest

from sante_conector import carga, carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

LIXO = (carga.DESCARTADA_LIXO, "baixa")


class OrfaosCpeD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(
            mapa.carregar_execucao(), {"FCDIAINT", "SDGELANNFS", "GECONITL"})}

    def _cols(self, tab, dt, dc):
        return [c for c in self.plano[tab]["colunas"][dt] if c["destino"] == dc]

    def test_formulario_internacao_sem_conta_e_lixo_com_conta_nao(self):
        cols = self._cols("FCDIAINT", "conta_hospitalar_segurado", "conta_hospitalar_id")
        self.assertEqual(len(cols), 6)  # S13-A: + as 3 pelo código só (outra competência, presumidas)
        linha = {"ANOPRO": 2020, "MESPRO": 5, "COD": 30}
        casos = (({}, True),
                 ({"RICONTAS": (["ID", "ANOPRO", "MESPRO", "COD"], [(1, 2020, 5, 30)])}, False),
                 ({"FCCTAEXT": (["ID", "ANOPRO", "MESPRO", "TIPO_CTA", "COD"], [(1, 2020, 5, "I", 30)])}, False),
                 ({"FCCTAEXT": (["ID", "ANOPRO", "MESPRO", "TIPO_CTA", "COD"], [(1, 2020, 5, "E", 30)])}, False),
                 # CPE-D2: o mesmo código noutra competência (conta reapresentada) nunca é lixo
                 ({"FCCTAEXT": (["ID", "ANOPRO", "MESPRO", "TIPO_CTA", "COD"], [(1, 2020, 6, "I", 30)])}, False),
                 ({"FCCTAEXT": (["ID", "ANOPRO", "MESPRO", "TIPO_CTA", "COD"], [(1, 2019, 2, "E", 30)])}, False),
                 ({"RICONTAS": (["ID", "ANOPRO", "MESPRO", "COD"], [(1, 2020, 8, 30)])}, False),
                 # outro código em qualquer competência: lixo
                 ({"RICONTAS": (["ID", "ANOPRO", "MESPRO", "COD"], [(1, 2020, 5, 31)]),
                   "FCCTAEXT": (["ID", "ANOPRO", "MESPRO", "TIPO_CTA", "COD"], [(1, 2020, 5, "I", 31)])}, True))
        for tabs, lixo in casos:
            base = {"RICONTAS": (["ID", "ANOPRO", "MESPRO", "COD"], []),
                    "FCCTAEXT": (["ID", "ANOPRO", "MESPRO", "TIPO_CTA", "COD"], [])}
            base.update(tabs)
            for c in cols:
                self.assertTrue(c.get("pai_inexistente_lixo") and len(c.get("lixo_se") or ()) == 3, c["coluna"])
                cm = motor(base)
                pend = []
                v, rec, _ = cm._converter("FCDIAINT", "1", self.plano["FCDIAINT"], linha, c, linha[c["coluna"]], pend)
                self.assertEqual(rec == LIXO, lixo, (c["coluna"], tabs, rec))
                if not lixo and rec is not None:
                    self.assertEqual(rec[0], "pai_inexistente", (c["coluna"], tabs, rec))

    def test_complemento_fiscal_sem_item_da_nota_e_lixo(self):
        (c,) = self._cols("SDGELANNFS", "nota_entrada_item", "id")
        self.assertTrue(c.get("pai_inexistente_lixo"))
        cm = motor({"GELANNFS": (["ID_GELANNFS"], [])})
        pend = []
        v, rec, _ = cm._converter("SDGELANNFS", "1", self.plano["SDGELANNFS"], {"ID_GELANNFS": 77}, c, 77, pend)
        self.assertEqual(rec, LIXO)
        self.assertIsNone(v)

    def test_consolidacao_sem_saldo_e_lixo(self):
        (c,) = self._cols("GECONITL", "saldo_estoque_mensal", "id")
        self.assertTrue(c.get("pai_inexistente_lixo"))
        cm = motor({"GEARMLOC": (["ANO", "MES", "ITEM", "LOCAL"], [])})
        pend = []
        linha = {"ANO": 2020, "MES": 5, "ITEM": 9, "LOCAL": 3}
        v, rec, _ = cm._converter("GECONITL", "1", self.plano["GECONITL"], linha, c, 2020, pend)
        self.assertEqual(rec, LIXO)


if __name__ == "__main__":
    unittest.main()
