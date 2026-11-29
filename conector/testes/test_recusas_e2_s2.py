"""recusas-e2 (S2): equivalência mat/med x TUSS de tabela licenciada Simpro liga ao item do espelho do cliente pelo
código (L8-03, TBREFMEMTUSS.COD_FCREFUND: `espelho:simpro;se:TAB_FCREFUND>TBCTRMEM>REF_SIMP=S,T`, commit 6f140b86).
Só dados falsos: a declaração é a real do mapa; a origem (TBCTRMEM) e o espelho são simulados em memória."""
import csv
import unittest
from pathlib import Path

from sante_conector import carga_mapa, mapa

_TSV = Path(__file__).resolve().parents[1] / "mapa" / "declarado" / "colunas.d" / "L8-03.tsv"


def _via():
    with open(_TSV, encoding="utf-8") as f:
        for r in csv.reader(f, delimiter="\t"):
            if r[:2] == ["TBREFMEMTUSS", "COD_FCREFUND"] and len(r) > 5 and "espelho:" in r[5]:
                return r[5].split(";")
    return None


class _Carga(carga_mapa.CargaMapa):
    """Só o necessário para `_cond` e `_ligar_espelho`, sem banco: TBCTRMEM falsa e espelho Simpro falso."""

    def __init__(self, marcas, espelho):
        self._esp = {}
        self._marcas = marcas      # {COD da tabela de mat/med: REF_SIMP}
        self._espelho = espelho    # {(fonte, código): [ids]}
        self.consultas = 0

    def _coluna_pai(self, tab, col):
        assert (tab, col) == ("TBCTRMEM", "REF_SIMP"), (tab, col)
        return self._marcas

    def _todas(self, sql, args):
        self.consultas += 1
        assert "item_referencia_matmed" in sql and "preco_referencia" not in sql  # sem edição declarada
        return [(i,) for i in self._espelho.get(tuple(args), [])]


class LigacaoSimpro(unittest.TestCase):
    def setUp(self):
        via = _via()
        self.assertIsNotNone(via, "declaração espelho:simpro da TBREFMEMTUSS.COD_FCREFUND sumiu do L8-03")
        self.esp = [mapa.espelho_spec(x) for x in via if x.startswith("espelho:")][0]
        self.se = [mapa.condicao(x[3:]) for x in via if x.startswith("se:")][0]
        self.c = _Carga({"10": "S", "11": "T", "12": "N", "13": "F", "14": None},
                        {("simpro", "900001"): [501], ("simpro", "900002"): [502, 503],
                         ("brasindice", "900003"): [504]})

    def test_declaracao(self):
        self.assertEqual(self.esp["catalogo"], "simpro")
        self.assertFalse(self.esp["edicao"])
        self.assertFalse(self.esp["edicao_coluna"])
        self.assertEqual(self.se["coluna"], "TAB_FCREFUND")
        self.assertEqual(sorted(self.se["valores"]), ["S", "T"])

    def test_filtro_pela_marca_da_tabela(self):
        for tab, dentro in (("10", True), ("11", True), ("12", False), ("13", False), ("14", False)):
            pend = []
            self.assertEqual(self.c._cond({"TAB_FCREFUND": tab}, self.se, pend), dentro, tab)
            self.assertEqual(pend, [], tab)

    def test_tabela_inexistente_fica_fora_com_pendencia(self):
        pend = []
        self.assertFalse(self.c._cond({"TAB_FCREFUND": "99"}, self.se, pend))
        self.assertEqual(pend, [("pai_inexistente", "media")])

    def test_liga_ao_item_do_espelho_pelo_codigo(self):
        pend = []
        self.assertEqual(self.c._ligar_espelho(self.esp, " 900001 ", {}, pend), 501)
        self.assertEqual(pend, [])
        self.c._ligar_espelho(self.esp, "900001", {}, pend)
        self.assertEqual(self.c.consultas, 1)  # cache por código

    def test_sem_par_ou_ambiguo_fica_nulo_e_visivel(self):
        for cod, regra in (("900003", "espelho_codigo_inexistente"),  # só no Brasíndice: não liga ao Simpro
                           ("900009", "espelho_codigo_inexistente"),
                           ("900002", "espelho_ambiguo")):
            pend = []
            self.assertIsNone(self.c._ligar_espelho(self.esp, cod, {}, pend), cod)
            self.assertEqual(pend, [(regra, "media")], cod)


if __name__ == "__main__":
    unittest.main()
