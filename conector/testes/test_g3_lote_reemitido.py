"""Rodada G, achado G3-3 (30/11/2026): o lote TISS com o número reemitido na origem (mesma fonte e número, outra data)
entra com o número intacto e emissao_numero > 1 só no migrado (12_FAT/99zx, precedente da decisão 72) E deixa o aviso
lote_tiss_numero_reemitido por linha (`pendencia_se_reemissao:` na via do `#grupo_seq@`), pelo COMPORTAMENTO do motor de
colunas com a declaração real de L8-06.tsv. Só dados falsos."""
import csv
import os
import unittest

try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa", "declarado", "colunas.d", "L8-06.tsv")
NOME = "#grupo_seq@ID_TBCONVEN,NUM_LOTE"


def _col():
    with open(DECL, encoding="utf-8") as f:
        r = next(r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
                 if r["tabela"] == "FCTISSLOTEPROT" and r["coluna"] == NOME)
    via = r["via"].split(";") if r["via"] else []
    c = {"coluna": NOME, "destino": r["destino"].split(".", 1)[1], "depara": "", "valores": None, "regra": "",
         "referencia": ""}
    psq = [x[23:] for x in via if x.startswith("pendencia_se_reemissao:")]
    if psq:
        c["pendencia_se_reemissao"] = psq[0]
    return c


class LoteReemitidoComAviso(unittest.TestCase):
    LINHAS = [{"ID": 1, "ID_TBCONVEN": 7, "NUM_LOTE": "100"}, {"ID": 2, "ID_TBCONVEN": 7, "NUM_LOTE": "101"},
              {"ID": 3, "ID_TBCONVEN": 7, "NUM_LOTE": "100"}, {"ID": 4, "ID_TBCONVEN": 8, "NUM_LOTE": "100"}]

    def test_declaracao_liga_o_aviso(self):
        self.assertEqual(_col().get("pendencia_se_reemissao"), "lote_tiss_numero_reemitido")

    def test_so_a_reemissao_deixa_o_aviso(self):
        cm = motor()
        c = _col()
        p = {"tabela": "FCTISSLOTEPROT", "chave": ["ID"], "destinos": ["lote_tiss"], "opcoes": {"lote_tiss": {}},
             "colunas": {"lote_tiss": [c]}, "duas_fases": set()}
        cm.subtipo = {}
        cm._linhas_mapa = lambda p_: [(dict(x), None) for x in self.LINHAS]
        cm._montar_leituras(p)
        cm.info = {"lote_tiss": {c["destino"]: (True, "int", None, False, None)}}
        out = {}
        for x in self.LINHAS:
            vals, _, pend, recusa, _ = cm._valores(p, dict(x), str(x["ID"]))
            out[x["ID"]] = (vals["lote_tiss"][0][1][c["destino"]], [r for r, _ in pend], recusa)
        self.assertEqual({k: v[0] for k, v in out.items()}, {1: 1, 2: 1, 3: 2, 4: 1})
        self.assertEqual([k for k, v in out.items() if "lote_tiss_numero_reemitido" in v[1]], [3])
        self.assertEqual({v[2] for v in out.values()}, {None})


if __name__ == "__main__":
    unittest.main()
