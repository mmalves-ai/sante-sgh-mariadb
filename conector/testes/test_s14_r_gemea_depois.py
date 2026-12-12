"""S14-R (regra_documento_internacao RICONFIC 1048): a prova `redundante_gemea:` com a gêmea lida DEPOIS. A linha sem a
gêmea lida antes volta na 2ª fase (fim da tabela) pelo mesmo laço do `_tabela`: com a gêmea gravada, fecha como
redundante; sem ela, segue o caminho de sempre (recusa visível). Dados falsos, sem banco."""
import unittest

from sante_conector import carga
from testes.test_recusas_f3_r3a import _Grava, _plano_grava, _vals

COLS = ("COD", "CONV", "SELECAO")
COL = {"coluna": "K", "regra": "chave_origem", "depara": "", "referencia": "PAI", "pai_inexistente_redundante": True,
       "redundante_gemea": COLS}
ORFA = {"ID": 1, "CONTA": None, "K": "77|2", "COD": 5, "CONV": 0, "SELECAO": b"S"}  # texto cru em bytes (CAST OCTETS)
GEMEA = {"ID": 2, "CONTA": 10, "K": "5|1", "COD": 5.0, "CONV": 0, "SELECAO": "S "}
OUTRA = {"ID": 3, "CONTA": 10, "K": "5|1", "COD": 5, "CONV": 1, "SELECAO": "S"}  # outra fonte: não é gêmea


class _GravaGemea(_Grava):
    """Passa as linhas dadas pelo `_tabela`, com o `_converter` real da coluna de modelo (o pai da órfã não existe)."""

    def __init__(self, linhas):
        super().__init__(None)
        self._linhas, self.recusas, self.subtipo = linhas, [], {}
        self._referencia = lambda t, chave, nome, ref, raw, zero=False: (
            (None, "pai_inexistente", "media") if raw == "77|2" else (70, None, None))

    def _linhas_mapa(self, p):
        for d in self._linhas:
            yield dict(d), str(d["ID"])

    def _valores(self, p, linha, chave):
        pend = []
        x, recusa, _a = self._converter("T", chave, {"duas_fases": set()}, linha, COL, linha.get("K"), pend)
        if recusa is None and x is None:  # coluna obrigatória: o banco recusaria (1048)
            recusa = ("restricao_destino_1048", "critica")
        vals, campos = _vals(10)
        return (None if recusa else vals), campos, pend, recusa, []

    def _linha_adiada(self, t, chave, ent, h, fazer): return fazer()
    def _recusar(self, tab, chave, ent, h, regra, grav, *a): self.recusas.append((chave, regra, grav))
    def _prop_recusa(self, *a): pass


def _rodar(linhas):
    g = _GravaGemea(linhas)
    p = _plano_grava()
    p["gemeas"] = [COLS]
    g._tabela(p)
    return g


class GemeaDepois(unittest.TestCase):
    def test_gemea_lida_depois_fecha_redundante_na_segunda_fase(self):
        g = _rodar([ORFA, GEMEA])
        self.assertEqual(g.recusas, [("1", carga.DESCARTADA_REDUNDANTE, "baixa")])
        self.assertTrue(g.reg and all(r[1].split("/")[0] == "2" for r in g.reg))  # só a gêmea gravou
        self.assertEqual(g.cont["gemea_segunda_fase"], 1)
        self.assertNotIn("pai_inexistente", g.pend_)  # nada emitido na 1ª passada nem na 2ª
        self.assertIsNone(g._gemeas_adiadas)

    def test_sem_gemea_segue_a_recusa_visivel(self):
        g = _rodar([ORFA, OUTRA])
        self.assertEqual(g.recusas, [("1", "restricao_destino_1048", "critica")])
        # recusada uma vez só (na 2ª fase nunca adiada de novo); a outra fonte gravou
        self.assertTrue(g.reg and all(r[1].split("/")[0] == "3" for r in g.reg))
        self.assertEqual(g.cont["gemea_segunda_fase"], 1)

    def test_gemea_lida_antes_fecha_sem_segunda_fase(self):
        g = _rodar([GEMEA, ORFA])
        self.assertEqual(g.recusas, [("1", carga.DESCARTADA_REDUNDANTE, "baixa")])
        self.assertNotIn("gemea_segunda_fase", g.cont)

    def test_teto_da_segunda_fase(self):
        g = _GravaGemea([ORFA, GEMEA])
        g.GEMEAS_ADIADAS_MAX = 0  # acima do teto: o caminho de sempre (recusa visível, retentável)
        p = _plano_grava()
        p["gemeas"] = [COLS]
        g._tabela(p)
        self.assertEqual(g.recusas, [("1", "restricao_destino_1048", "critica")])


if __name__ == "__main__":
    unittest.main()
