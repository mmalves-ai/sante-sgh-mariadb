"""S8-C (sobras-876): variantes de grafia do mesmo lote no mesmo movimento nas tabelas de lote da nota (GERASVALNFS) e da
devolução (GERASVALDEVLOTE). O lote por local adota o mesmo lote físico; a 2ª linha batia na chave única movimento + lote
(`restricao_destino_1062`, 1 + 1 no ensaio_pc14, exec 87). Agora a quantidade soma no registro (como GECTRVMM, ESC-D).
A devolução sem lote na origem (1 linha) é filtrada com prova (`movimento_sem_lote`), como GECTRVMM. Sem banco."""
import unittest

from sante_conector import mapa
from testes.test_esc_d_parcelas_lote import CHAVE, _decl, _Motor


def _plano_decl(arq, tab):
    op = mapa.opcoes_destino(_decl(arq, tab))["movimento_lote"]
    return op, {"tabela": "T", "destinos": ["movimento_lote", "lote_insumo"], "chave": ["K"], "lidas": ["K"],
                "opcoes": {"movimento_lote": {k: op[k] for k in ("somar_chave", "somar", "somar_fonte")}},
                "colunas": {"movimento_lote": [{"coluna": "MOV", "destino": "movimento_estoque_id"},
                                               {"coluna": "LOTE", "destino": "lote_insumo_id"},
                                               {"coluna": "QTDE", "destino": "quantidade"}],
                            "lote_insumo": []}}


class VarianteDoLote(unittest.TestCase):
    def test_nota_e_devolucao_somam_a_variante_no_registro(self):
        for arq, tab in (("L7-07.tsv", "GERASVALNFS"), ("L7-08.tsv", "GERASVALDEVLOTE")):
            with self.subTest(tab=tab):
                op, p = _plano_decl(arq, tab)
                self.assertEqual((op["somar_chave"], op["somar"]), (CHAVE, ["quantidade"]))
                g = _Motor([("a", 1, 7, 2), ("b", 1, 7, 3), ("c", 1, 8, 4)])
                g._tabela(p)
                regs = sorted((r["movimento_estoque_id"], r["lote_insumo_id"], r["quantidade"])
                              for k, r in g.banco.items() if k != "updates")
                self.assertEqual(regs, [(1, 7, 5), (1, 8, 4)])  # nada perdido: 2 + 3 no mesmo lote
                self.assertEqual(g.recusas, [])
                self.assertIn(("b", "parcelas_somadas_no_registro", "baixa"), g.pend_)

    def test_devolucao_sem_lote_filtrada_com_prova(self):
        linha = [r for r in _decl("L7-08.tsv", "GERASVALDEVLOTE") if r["coluna"] == "ID_GEVALMEM"]
        self.assertEqual(len(linha), 1)
        self.assertIn("so_se:ID_GEVALMEM!movimento_sem_lote", linha[0]["via"])


if __name__ == "__main__":
    unittest.main()
