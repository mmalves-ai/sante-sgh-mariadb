"""Rodada J (J-2b, decisão 118 do dono): os materiais (PRITENSGERAL) e as características da dieta (PRCARACTLAN) do item
de PROTOCOLO (o pai desviado a protocolo_prescricao_item pela J-2) gravam no componente do item de protocolo
(protocolo_prescricao_item_componente), ligados ao id do item de protocolo; o filho do item de PRESCRIÇÃO segue no
destino de antes; o filho de pai recusado segue pai_pendente. Decisão 119: o item de protocolo vindo de procedimento
fica com o tipo 'procedimento'. Linhas SINTÉTICAS (valores inventados, nenhum dado real), pelo motor (CargaMapa).
"""
import os
import unittest

from sante_conector import carga_mapa, mapa

PROT = "protocolo_prescricao_item"
COMP = "protocolo_prescricao_item_componente"
FILHOS = {"PRITENSGERAL": ("prescricao_item_material", "prescricao_item_id", "PRLANGERAL", "ID_PRLANGERAL"),
          "PRCARACTLAN": ("prescricao_item_dieta_caracteristica", "prescricao_item_dieta_id", "PRPRESCDIETA",
                          "ID_PRPRESCDIETA")}
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _plano():
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(FILHOS) | {"PRPRESCMED"})}


class _Prop:
    def gravidade_pai(self, *a):
        return "media"


class _Motor(carga_mapa.CargaMapa):
    """Sem banco: o de-para (`existente`) e o desvio vêm prontos."""

    def __init__(self, existente, desvio):  # noqa: D401
        self.existente, self._desvio, self._cod, self.prop = existente, desvio, {}, _Prop()

    def _todas(self, *a, **k):
        raise AssertionError("sem banco")


def _pend(regra, dt=None, dc=None, dest=None):
    x = carga_mapa._PendCol((regra, "baixa" if regra == "pai_desviado" else "media"))
    x.col, x.dest, x.det, x.val = ((dt, dc) if dt else None), dest, None, None
    return x


class ComponenteDoItemDeProtocolo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()

    def test_declarado(self):
        for t, (dt, dc, ref, _) in FILHOS.items():
            p = self.plano[t]
            self.assertEqual(p["destinos"][0], dt, t)                       # o principal de antes
            self.assertEqual(p["opcoes"][dt]["senao_destino"], {"destino": COMP, "coluna": dc}, t)
            liga = [c for c in p["colunas"][COMP] if c["destino"] == "protocolo_prescricao_item_id"]
            self.assertEqual([(c["referencia"], c["pai_em"]) for c in liga], [(ref, PROT)], t)
        self.assertIn("unidade_prescricao", carga_mapa._usados_pelo(self.plano["PRITENSGERAL"], COMP))
        self.assertEqual(carga_mapa._usados_pelo(self.plano["PRPRESCMED"], PROT), set())  # a J-2 não muda

    def _motor(self, ref):
        ex = {ref: {"70": (900, b"", b"", None, None), "71": (41, b"", b"", None, None),
                    "72": (None, b"", b"", "regra_qualquer", "media")}}
        return _Motor(ex, {ref: {"70": PROT}})

    def _ref(self, m, p, dt, dc, ref, nome, cpai):
        m._sd_cols = frozenset((d, o["senao_destino"]["coluna"]) for d, o in p["opcoes"].items()
                               if (o or {}).get("senao_destino"))
        m._pai_em = {(d, c["destino"]): c["pai_em"] for d in p["destinos"] for c in p["colunas"][d] if c.get("pai_em")}
        m._col_atual = (dt, dc, nome, cpai, False)
        return m._referencia_chave(p["tabela"], "1", nome, ref, cpai)

    def test_referencia_pelo_motor(self):
        for t, (dt, dc, ref, nome) in FILHOS.items():
            p, m = self.plano[t], self._motor(ref)
            r = lambda d, c, k: self._ref(m, p, d, c, ref, nome, k)  # noqa: E731
            self.assertEqual(r(dt, dc, "70"), (None, "pai_desviado", "baixa"), t)    # o principal segue o pai
            self.assertEqual(r(COMP, "protocolo_prescricao_item_id", "70"), (900, None, None), t)  # liga ao protocolo
            self.assertEqual(r(dt, dc, "71"), (41, None, None), t)                   # item de prescrição: como antes
            self.assertEqual(r(dt, dc, "72"), (None, "pai_pendente", "media"), t)    # pai recusado: como antes
            self.assertEqual(r(COMP, "protocolo_prescricao_item_id", "72"), (None, "pai_pendente", "media"), t)
            m._pai_em = {}  # sem `pai_em:` a guarda da J-2 vale (nunca liga ao id do alternativo)
            m._col_atual = (COMP, "protocolo_prescricao_item_id", nome, "70", False)
            self.assertEqual(m._referencia_chave(t, "1", nome, ref, "70"), (None, "pai_pendente", "media"), t)

    def _vals(self, p, dt, dc, pai):
        v = {d: [] for d in p["destinos"]}
        c = {d: [] for d in p["destinos"]}
        for d in p["destinos"]:
            v[d], c[d] = [("", {"x": 1})], [([], [])]
        v[dt][0][1][dc] = pai
        return v, c

    def test_destino_pelo_motor(self):
        for t, (dt, dc, _, _) in FILHOS.items():
            p = self.plano[t]
            dts = p["destinos"]
            v, c = self._vals(p, dt, dc, None)                               # filho de item de protocolo
            pend = [_pend("pai_desviado", dt, dc), _pend("valor_presumido", dest=dt)]
            self.assertEqual(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, pend, None), (dt, COMP), t)
            self.assertEqual(v[dt], [], t)                                   # nunca no item de prescrição
            self.assertTrue(v[COMP], t)                                      # grava no componente
            if "unidade_prescricao" in dts:
                self.assertTrue(v["unidade_prescricao"], t)                  # a unidade que o componente usa fica
            self.assertEqual([x[0] for x in pend], ["destino_alternativo"], t)
            v, c = self._vals(p, dt, dc, 41)                                 # filho de item de prescrição
            self.assertIsNone(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, [], None), t)
            self.assertEqual(v[COMP], [], t)                                 # o componente nunca é tocado
            self.assertEqual(v[dt][0][1][dc], 41, t)
            v, c = self._vals(p, dt, dc, None)                               # pai recusado: a recusa segue
            self.assertIsNone(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, [], ("pai_pendente", "media")), t)
            self.assertEqual(v[COMP], [], t)

    def test_colunas_lidas_nao_mudam(self):
        with open(os.path.join(RAIZ, "conector/testes/dados_j2_lidas.txt"), encoding="utf-8") as f:
            antes = dict(x.rstrip("\n").split("\t", 1) for x in f if x.strip())
        for t in FILHOS:
            self.assertEqual(" ".join(sorted(self.plano[t]["lidas"])), antes[t], t)


class Decisao119(unittest.TestCase):
    def test_procedimento_fica_procedimento(self):
        with open(os.path.join(RAIZ, "conector/mapa/declarado/colunas.d/L6-12.tsv"), encoding="utf-8") as f:
            linhas = [x.split("\t") for x in f]
        self.assertIn(["PRPRESCPROCED", "=procedimento", PROT + ".tipo_item"], [x[:3] for x in linhas])
        p = {x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"PRPRESCPROCED"})}["PRPRESCPROCED"]
        self.assertIn(("=procedimento", "tipo_item"), [(c["coluna"], c["destino"]) for c in p["colunas"][PROT]])


class Migracao(unittest.TestCase):
    def test_tabela_idempotente(self):
        with open(os.path.join(RAIZ, "db/migracoes/06_PEP/99zw_j2b_componente_item_protocolo_tabelas.sql"),
                  encoding="utf-8") as f:
            sql = f.read()
        self.assertIn("CREATE TABLE IF NOT EXISTS %s" % COMP, sql)
        self.assertIn("REFERENCES protocolo_prescricao_item (id)", sql)
        self.assertIn("CHECK (tipo_componente IN ('material','caracteristica_dieta'))", sql)


if __name__ == "__main__":
    unittest.main()
