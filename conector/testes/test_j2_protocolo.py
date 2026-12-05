"""Rodada J (J-2): o item da origem sem prescrição NEM planejamento e com protocolo (8.496 itens dos 377 protocolos,
contagem na origem) é item do PROTOCOLO: grava em protocolo_prescricao_item (nunca em prescricao_item), e os detalhes
dele (medicamento, procedimento, dieta) completam essa linha. Linhas SINTÉTICAS (valores inventados, nenhum dado real).
- O item normal (com prescrição ou planejamento) segue igual: o mesmo destino e as mesmas colunas lidas (o hash).
- A guarda: o filho que NÃO completa o protocolo (glicemia, horário, característica da dieta...) nunca liga ao id do
  protocolo (seria FK para a linha errada): segue pai_pendente, como antes.
"""
import os
import unittest

from sante_conector import carga_mapa, mapa

PROT = "protocolo_prescricao_item"
FILHOS = {"PRPRESCMED": "prescricao_item_medicamento", "PRPRESCPROCED": "prescricao_item_procedimento",
          "PRPRESCDIETA": "prescricao_item_dieta"}
# colunas lidas (base do hash da linha) antes da J-2 (conferidas no host contra o mapa de 8e5accc28)
LIDAS_ANTES = os.path.join(os.path.dirname(__file__), "dados_j2_lidas.txt")


def _plano():
    tabs = {"PRLANGERAL", "PRITENSGERAL", "PRCARACTLAN"} | set(FILHOS)
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), tabs)}


class _Motor(carga_mapa.CargaMapa):
    """Sem banco: o de-para (`existente`) e o desvio vêm prontos; a encadeada da origem não é usada."""

    def __init__(self, existente=None, desvio=None):  # noqa: D401
        self.existente, self._desvio, self._cod = existente or {}, desvio or {}, {}

    def _todas(self, *a, **k):
        raise AssertionError("sem banco")


def _pend(regra, dt=None, dc=None, dest=None):
    x = carga_mapa._PendCol((regra, "media" if regra != "pai_desviado" else "baixa"))
    x.col, x.dest, x.det, x.val = ((dt, dc) if dt else None), dest, None, None
    return x


class ItemDeProtocolo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()
        cls.p = cls.plano["PRLANGERAL"]
        cls.se = cls.p["opcoes"][PROT]["se"]

    def test_destinos(self):
        self.assertEqual(self.p["destinos"][0], "prescricao_item")          # o item normal: mesmo principal
        self.assertIn(PROT, self.p["destinos"])
        self.assertEqual(self.p["opcoes"]["prescricao_item"]["senao_destino"],
                         {"destino": PROT, "coluna": "prescricao_id"})
        dcs = {c["destino"] for c in self.p["colunas"][PROT]}
        self.assertTrue({"protocolo_prescricao_id", "sequencia"} <= dcs)

    def test_condicao_so_sem_prescricao_nem_planejamento_e_com_protocolo(self):
        m = _Motor()
        self.assertTrue(m._cond({"ID_PRPRESC": None, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": 9}, self.se))
        self.assertFalse(m._cond({"ID_PRPRESC": 5, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": 9}, self.se))
        self.assertFalse(m._cond({"ID_PRPRESC": None, "ID_PRPLANPRESC": 6, "ID_PRPROTGERAL": 9}, self.se))
        self.assertFalse(m._cond({"ID_PRPRESC": None, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": None}, self.se))
        self.assertFalse(m._cond({"ID_PRPRESC": 5, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": None}, self.se))

    def _vals(self, prescricao, protocolo_grava):
        vals = {dt: [] for dt in self.p["destinos"]}
        campos = {dt: [] for dt in self.p["destinos"]}
        vals["prescricao_item"] = [("", {"prescricao_id": prescricao, "inicio_em": "2020-01-01"})]
        campos["prescricao_item"] = [([], [])]
        if protocolo_grava:  # o `_valores` só preenche o alternativo com o destino_se valendo
            vals[PROT] = [("", {"protocolo_prescricao_id": 3, "sequencia": 1})]
            campos[PROT] = [([], [])]
        return vals, campos

    def test_item_de_protocolo_grava_so_no_protocolo(self):
        vals, campos = self._vals(None, True)
        pend = [_pend("valor_presumido", dest="prescricao_item"), _pend("chave_normalizada", dest=PROT)]
        r = carga_mapa.CargaMapa._senao_destino(self.p, self.p["destinos"], vals, campos, pend, None)
        self.assertEqual(r, ("prescricao_item", PROT))
        self.assertEqual(vals["prescricao_item"], [])                        # nunca em prescricao_item
        self.assertEqual(vals[PROT][0][1]["protocolo_prescricao_id"], 3)
        self.assertEqual([x[0] for x in pend], ["chave_normalizada", "destino_alternativo"])  # a presunção saiu

    def test_item_normal_nao_muda(self):
        for presc in (5, None):  # com prescrição; ou sem ela e sem protocolo (segue a recusa visível de hoje)
            vals, campos = self._vals(presc, False)
            antes = repr(vals["prescricao_item"])
            pend = [_pend("valor_presumido", dest="prescricao_item")]
            self.assertIsNone(carga_mapa.CargaMapa._senao_destino(self.p, self.p["destinos"], vals, campos, pend,
                                                                  None))
            self.assertEqual(repr(vals["prescricao_item"]), antes)
            self.assertEqual([x[0] for x in pend], ["valor_presumido"])

    def test_colunas_lidas_e_principal_dos_filhos_nao_mudam(self):
        with open(LIDAS_ANTES, encoding="utf-8") as f:
            antes = dict(x.rstrip("\n").split("\t", 1) for x in f if x.strip())
        for t, p in self.plano.items():
            self.assertEqual(" ".join(sorted(p["lidas"])), antes[t], t)
        for t, dt in FILHOS.items():
            self.assertEqual(self.plano[t]["destinos"][0], dt)


class FilhoCompletaOProtocolo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()

    def _m(self):
        ex = {"PRLANGERAL": {"70": (900, b"", b"", None, None), "71": (41, b"", b"", None, None)}}
        return _Motor(ex, {"PRLANGERAL": {"70": PROT}})

    def _ref(self, m, dt, dc, sd_cols, cpai):
        m._col_atual, m._sd_cols = (dt, dc, "ID_PRLANGERAL", cpai, False), sd_cols
        return m._referencia_chave("X", "1", "ID_PRLANGERAL", "PRLANGERAL", cpai)

    def test_guarda_da_referencia(self):
        m = self._m()
        sdc = {("prescricao_item_medicamento", "prescricao_item_id")}
        self.assertEqual(self._ref(m, "prescricao_item_medicamento", "prescricao_item_id", sdc, "70"),
                         (None, "pai_desviado", "baixa"))                  # segue o pai (senao_destino)
        self.assertEqual(self._ref(m, PROT, "id", sdc, "70"), (900, None, None))  # o complemento acha a linha
        self.assertEqual(self._ref(m, "prescricao_item_glicemia", "prescricao_item_id", frozenset(), "70"),
                         (None, "pai_pendente", "media"))                  # outro filho: como antes, nunca o id
        self.assertEqual(self._ref(m, "prescricao_item_medicamento", "prescricao_item_id", sdc, "71"),
                         (41, None, None))                                 # pai normal: nada muda

    def test_filhos_declarados(self):
        for t, dt in FILHOS.items():
            p = self.plano[t]
            self.assertEqual(p["opcoes"][dt]["senao_destino"], {"destino": PROT, "coluna": "prescricao_item_id"}, t)
            self.assertTrue(p["opcoes"][PROT]["complementa"], t)
            self.assertIn("tipo_item", {c["destino"] for c in p["colunas"][PROT]}, t)
        med = {c["destino"] for c in self.plano["PRPRESCMED"]["colunas"][PROT]}
        self.assertTrue({"id", "item_prescritivel_id", "dose_padrao", "formula_calculo_dose_id"} <= med)
        for t in ("PRPRESCPROCED", "PRPRESCDIETA"):
            self.assertIn("descricao", {c["destino"] for c in self.plano[t]["colunas"][PROT]})

    def test_filho_do_protocolo_completa_e_o_normal_grava_no_proprio(self):
        p = self.plano["PRPRESCMED"]
        dts = p["destinos"]

        def vals():
            v = {dt: [] for dt in dts}
            c = {dt: [] for dt in dts}
            for dt in ("prescricao_item_medicamento", PROT):
                v[dt], c[dt] = [("", {"x": 1})], [([], [])]
            v["prescricao_item_medicamento"][0][1]["prescricao_item_id"] = None
            return v, c
        v, c = vals()
        pend = [_pend("pai_desviado", "prescricao_item_medicamento", "prescricao_item_id"),
                _pend("valor_fora_do_dominio", dest="unidade_prescricao")]
        self.assertEqual(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, pend, None),
                         ("prescricao_item_medicamento", PROT))
        self.assertEqual(v["prescricao_item_medicamento"], [])
        self.assertTrue(v[PROT])                                            # complementa a linha do protocolo
        self.assertEqual([x[0] for x in pend], ["destino_alternativo"])
        v, c = vals()
        v["prescricao_item_medicamento"][0][1]["prescricao_item_id"] = 41   # pai normal
        self.assertIsNone(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, [], None))
        self.assertEqual(v[PROT], [])                                       # o protocolo nunca é tocado
        self.assertEqual(v["prescricao_item_medicamento"][0][1]["prescricao_item_id"], 41)

    def test_material_e_caracteristica_seguem_como_antes(self):
        for t in ("PRITENSGERAL", "PRCARACTLAN"):
            self.assertNotIn(PROT, self.plano[t]["destinos"], t)            # decisão pendente do dono


class Migracao(unittest.TestCase):
    def test_nulo_so_no_migrado(self):
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        rel = "db/migracoes/06_PEP/99zw_j2_protocolo_item_migrado_tabelas.sql"
        arq = os.path.join(raiz, rel)  # no container do conector, db/migracoes fica em /app/db/migracoes (I-1)
        with open(arq if os.path.exists(arq) else os.path.join("/app", rel),
                  encoding="utf-8") as f:
            sql = f.read()
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_protocolo_prescricao_item_conteudo", sql)  # idempotente
        self.assertIn("OR origem = 'migracao'", sql)
        self.assertIn("ck_protocolo_prescricao_item_tipo_migrado CHECK (tipo_item IS NOT NULL OR origem = 'migracao')",
                      sql)


if __name__ == "__main__":
    unittest.main()
