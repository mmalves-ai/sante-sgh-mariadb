"""Rodada L (L1, 30/11/2026): recusas da prescrição pela pré-conferência L0. Dados falsos; só o mapa e o motor.
- O medicamento padronizado leva o item prescritível do insumo (PRITEM_GEITENS), como a solução, a glicemia e a
  receita; o item prescritível só vai quando não há item não padronizado (CHECK: exatamente um dos dois).
- A faixa da glicemia com fim 0 é faixa sem limite superior: o máximo fica nulo (CHECK máxima >= mínima).
- O modo da ventilação prescrita (PRMODOVENT) vai também ao catálogo de modos ventilatórios do produto, que a
  prescrição referencia; pelo nome no cadastro respiratório nenhum modo achava par."""
import unittest

from sante_conector import carga_mapa, mapa, sentinela

_T = ("PRPRESCMED", "PRITENSESQ", "PRITENSGLICEMIA", "PRMODOVENT", "PRPRESCVI", "PRPRESCVNI")


class PrescricaoL1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(_T))}

    def _col(self, tab, dest, coluna):
        cs = [c for c in self.plano[tab]["colunas"][dest] if c["destino"] == coluna]
        self.assertEqual(len(cs), 1, (tab, dest, coluna))
        return cs[0]

    def test_item_prescritivel_so_sem_nao_padronizado(self):
        cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        for tab, dest in (("PRPRESCMED", "prescricao_item_medicamento"), ("PRITENSESQ", "prescricao_item_solucao_etapa")):
            c = self._col(tab, dest, "item_prescritivel_id")
            self.assertEqual(c["via"].split(";")[0], "ref:PRITEM_GEITENS/item_prescritivel", tab)
            se = c.get("se") or mapa.condicao("ID_PRITEMNAOPAD=,0")
            self.assertEqual(se["coluna"], "ID_PRITEMNAOPAD", tab)
            for naopad, vai in ((None, True), (0, True), (7, False)):
                self.assertEqual(bool(cm._cond({"ID_GEITENS": 5, "ID_PRITEMNAOPAD": naopad}, se)), vai, (tab, naopad))
            self.assertEqual(self._col(tab, dest, "item_nao_padronizado_id")["coluna"], "ID_PRITEMNAOPAD")

    def test_glicemia_fim_zero_e_sem_limite(self):
        c = self._col("PRITENSGLICEMIA", "prescricao_item_glicemia", "glicemia_maxima")
        self.assertEqual(c["regra"], "inteiro_zero_nulo")
        self.assertEqual(sentinela.aplicar("inteiro_zero_nulo", 0), (None, None))
        self.assertEqual(sentinela.aplicar("inteiro_zero_nulo", 180)[0], 180)
        self.assertEqual(self._col("PRITENSGLICEMIA", "prescricao_item_glicemia", "glicemia_minima")["regra"], "inteiro")

    def test_modo_ventilatorio_pelo_modo_da_prescricao(self):
        p = self.plano["PRMODOVENT"]
        self.assertIn("modo_ventilatorio", p["colunas"])
        cod = self._col("PRMODOVENT", "modo_ventilatorio", "codigo")
        self.assertEqual(cod["coluna"], "NOME")
        self.assertEqual(self._col("PRMODOVENT", "modo_ventilatorio", "descricao")["coluna"], "NOME")
        self.assertIn("modo_ventilacao_mecanica", p["colunas"])  # o catálogo próprio continua
        for t in ("PRPRESCVI", "PRPRESCVNI"):
            c = self._col(t, "prescricao_item_ventilacao", "modo_ventilatorio_id")
            self.assertEqual(c["via"].split(";")[0], "ref:PRMODOVENT/modo_ventilatorio", t)


if __name__ == "__main__":
    unittest.main()
