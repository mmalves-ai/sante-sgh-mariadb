"""Recusas da carga, fase 3, rodada 2 (lote R2b, 28/11/2026): mecanismos do motor, com dados falsos e sem banco.
- comparador numérico no `so_se:`/`se:` (`COL>0`): nulo, zero, negativo e não numérico ficam fora;
- fechamento REDUNDANTE por linha (`pai_inexistente_redundante`): descartada_redundante, fechada como o lixo;
- `normalizar` na referência simples: par único com maiúsculas e sem espaços nas pontas (chave_normalizada);
- `por_pai` no destino secundário: uma linha do secundário por pai que casa;
- `somar_na_adocao:<chave>`: o saldo da variante de grafia do lote é somado na linha existente;
- `aplicar_em:<coluna>`: a linha atualiza todas as linhas do destino com a mesma coluna (sem criar)."""
import csv
import os
import unittest

from sante_conector import carga, carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa", "declarado", "colunas.d")
NN = (False, "bigint", None, False, None)


def _decl(arq, tab):
    with open(os.path.join(DECL, arq), encoding="utf-8") as f:
        return [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r["tabela"] == tab]


def _cm():
    return carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)


class Comparador(unittest.TestCase):
    def test_condicao(self):
        cd = mapa.condicao("QTDE>0!lote_quantidade_zero")
        self.assertEqual((cd["coluna"], cd["comparar"], cd["regra"]), ("QTDE", (">", "0"), "lote_quantidade_zero"))
        self.assertEqual(mapa.condicao("F>=1.5")["comparar"], (">=", "1.5"))
        self.assertIsNotNone(mapa.condicao("ITEM>GEITENS>COD")["passos"])  # a encadeada segue como era
        self.assertNotIn("comparar", mapa.condicao("ITEM>GEITENS>COD"))

    def test_cond(self):
        c, cd = _cm(), mapa.condicao("QTDE>0")
        dentro = [x for x in (None, 0, "0", -2, "abc", "", 3, "1,5", 0.01) if c._cond({"QTDE": x}, cd)]
        self.assertEqual(dentro, [3, "1,5", 0.01])

    def test_mapa_declarado(self):
        self.assertEqual([x for r in _decl("L7-08.tsv", "GERASVALSAIDLOTE") for x in r["via"].split(";")
                          if x.startswith("so_se:")], ["so_se:QTDE>0!lote_quantidade_zero"])  # S8-C2: + somar_na_adocao
        vias = [r["via"] for r in _decl("L7-07.tsv", "GEUNIPRESC") if r["via"].startswith("so_se:")]
        self.assertEqual(vias, ["so_se:FATOR_CONV>0!fator_conversao_zero"])
        self.assertIsNotNone(mapa.condicao(vias[0][6:]))


class FechamentoRedundante(unittest.TestCase):
    def test_constantes(self):
        self.assertIn(carga.DESCARTADA_REDUNDANTE, carga.FECHADAS)
        self.assertIn(carga.DESCARTADA_LIXO, carga.FECHADAS)
        self.assertTrue(carga.FECHADAS <= carga.AGREGADAS)
        self.assertIn("pai_inexistente_redundante", mapa.OPCOES_COLUNA)

    def _conv(self, **opc):
        c = _cm()
        c.subtipo = {}
        c._referencia = lambda *a, **k: (None, "pai_inexistente", "media")
        col = dict({"coluna": "COD", "regra": "chave_origem", "depara": "", "referencia": "PAI"}, **opc)
        pend = []
        return c._converter("T", "1", {"duas_fases": set()}, {"COD": "9"}, col, "9", pend), pend

    def test_pai_inexistente_fecha_redundante(self):
        (x, recusa, _), _ = self._conv(pai_inexistente_redundante=True)
        self.assertEqual(recusa, (carga.DESCARTADA_REDUNDANTE, "baixa"))
        (x, recusa, _), _ = self._conv(pai_inexistente_lixo=True)
        self.assertEqual(recusa, (carga.DESCARTADA_LIXO, "baixa"))
        (x, recusa, _), pend = self._conv()
        self.assertIsNone(recusa)
        self.assertEqual(pend, [("pai_inexistente", "media")])

    def test_mapa_declarado(self):
        r = [x for x in _decl("L7-04.tsv", "SIHISTVLREFELEMENTO") if x["destino"].endswith("faixa_referencia_id")]
        self.assertIn("pai_inexistente_redundante", r[0]["via"].split(";"))
        r = [x for x in _decl("L6-14.tsv", "RICONFIC") if x["destino"].endswith("modelo_documento_internacao_id")]
        self.assertIn("pai_inexistente_redundante", r[0]["via"].split(";"))


class CascataDoLixo(unittest.TestCase):
    def test_filho_de_pai_lixo_fecha_como_lixo(self):
        # SHBOLSA/SHBOLSAHIST: o pai (SHDOACAO, SHBOLSA) fechado como lixo fecha o filho em cascata
        c = _cm()
        c.existente = {"PAI": {"5": (None, None, None, carga.DESCARTADA_LIXO, "baixa"), "6": (60, None, None, None, None)}}
        self.assertEqual(c._referencia_chave("T", "1", "C", "PAI", "5"), (None, carga.DESCARTADA_LIXO, "baixa"))
        self.assertEqual(c._referencia_chave("T", "1", "C", "PAI", "6"), (60, None, None))
        self.assertEqual(c._referencia_chave("T", "1", "C", "PAI", "7"), (None, "pai_inexistente", "media"))


class Normalizar(unittest.TestCase):
    def _c(self):
        c = _cm()
        c.existente = {"UNI": {"UN": (1,), " cx": (2,), "Cx": (3,), "Kg ": (4,), "Kg /x": (5,)}}
        return c

    def test_par_unico(self):
        c = self._c()
        self.assertEqual(c._chave_normalizada("UNI", "un "), "UN")
        self.assertEqual(c._chave_normalizada("UNI", "KG"), "Kg ")
        self.assertIsNone(c._chave_normalizada("UNI", "CX"))   # duas: nunca escolhe
        self.assertIsNone(c._chave_normalizada("UNI", "LT"))

    def test_converter(self):
        c = self._c()
        c.subtipo = {}
        c._referencia = lambda *a, **k: (None, "pai_inexistente", "media")
        c._referencia_chave = lambda t, ch, col, ref, k: ({"UN": 11}.get(k), None, None)
        pend = []
        col = {"coluna": "U", "regra": "chave_origem", "depara": "", "referencia": "UNI", "normalizar": True}
        x, recusa, _ = c._converter("T", "1", {"duas_fases": set()}, {"U": "un"}, col, "un", pend)
        self.assertEqual((x, recusa, pend), (11, None, [("chave_normalizada", "baixa")]))


class PorPaiSecundario(unittest.TestCase):
    def test_um_item_por_pai(self):
        c = _cm()
        c._info = lambda dt: {"analito": {"codigo": NN}, "exame_analito": {"analito_id": NN, "exame_id": NN}}[dt]
        c._converter = lambda t, ch, p, linha, col, raw, pend, **k: (raw, None, None)
        c._cond = lambda *a, **k: True
        c._por_pai = lambda t, ch, linha, col, pend: ([("A", [7]), ("B", [8])], None)
        p = {"tabela": "T", "destinos": ["analito", "exame_analito"],
             "opcoes": {"exame_analito": {"por_pai": True}},
             "colunas": {"analito": [{"coluna": "COD", "destino": "codigo"}],
                         "exame_analito": [{"coluna": "@id", "destino": "analito_id"},
                                           {"coluna": "CODPRC", "destino": "exame_id", "por_pai": True}]}}
        vals, _, pend, recusa, _ = c._valores(p, {"COD": 1, "CODPRC": "X"}, "1")
        self.assertIsNone(recusa)
        self.assertEqual(vals["exame_analito"], [("A", {"exame_id": 7}), ("B", {"exame_id": 8})])
        self.assertEqual(vals["analito"], [("", {"codigo": 1})])

    def test_mapa(self):
        r = [x for x in _decl("L7-03.tsv", "SITABELE") if x["destino"] == "exame_analito.exame_id"]
        self.assertIn("por_pai", r[0]["via"].split(";"))
        self.assertEqual([x["coluna"] for x in _decl("L7-03.tsv", "SITABELE") if x["destino"] == "analito.nome"],
                         ["NOME", "CODALFA"])


class _Cur:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.log.append((sql, list(args)))


class SomarEAplicar(unittest.TestCase):
    def _c(self, ids):
        c, log, pend = _cm(), [], []
        c._todas = lambda sql, args: ids
        c._c = lambda: _Cur(log)
        c._pendencia = lambda t, ch, r, g, *a, **k: pend.append((r, g))
        return c, log, pend

    def test_opcoes(self):
        op = mapa.opcoes_destino(_decl("L7-07.tsv", "GEVALMEM"))["saldo_lote"]
        self.assertEqual((op["somar_chave"], op["somar"]),
                         (["local_estoque_id", "lote_insumo_id"], ["quantidade", "quantidade_em_kit"]))
        op = mapa.opcoes_destino(_decl("L7-06.tsv", "GEUSERS"))["local_estoque_usuario"]
        self.assertEqual(op["aplicar_em"]["coluna"], "usuario_id")
        self.assertEqual((op["aplicar_em"]["se"]["coluna"], op["aplicar_em"]["se"]["valores"]), ("LOC_ARM", ["0"]))

    def test_somar(self):
        op = {"somar_chave": ["local_estoque_id", "lote_insumo_id"], "somar": ["quantidade", "quantidade_em_kit"]}
        c, log, pend = self._c([(42,)])
        v = {"local_estoque_id": 1, "lote_insumo_id": 2, "quantidade": 5, "quantidade_em_kit": None}
        self.assertEqual(c._somar_na_adocao("T", "1", "saldo_lote", v, op), 42)
        self.assertEqual(log, [("UPDATE `saldo_lote` SET `quantidade`=COALESCE(`quantidade`,0)+%s WHERE id=%s", [5, 42])])
        self.assertEqual(pend, [("lote_variante_grafia", "baixa")])
        c, log, pend = self._c([])
        self.assertIsNone(c._somar_na_adocao("T", "1", "saldo_lote", v, op))  # sem a linha: grava como antes
        self.assertEqual((log, pend), ([], []))

    def test_aplicar(self):
        op = {"aplicar_em": {"coluna": "usuario_id", "se": mapa.condicao("LOC_ARM=0")},
              "adotar": ["local_estoque_id", "usuario_id"]}
        p = {"destinos": ["leu"], "opcoes": {"leu": op}}
        vals = {"leu": [("", {"usuario_id": 9, "local_estoque_id": None, "padrao": False, "visualiza_preco": True,
                               "origem": "migracao"})]}
        c, log, pend = self._c([(3,), (5,)])
        self.assertEqual(c._alvos_aplicar(p, {"LOC_ARM": 0}, vals), ([3, 5], None))
        self.assertEqual(c._alvos_aplicar(p, {"LOC_ARM": 4}, vals), ([], None))  # o `se:` fora: caminho comum
        self.assertEqual(c._aplicar_em("T", "1", "leu", vals["leu"][0][1], op, [3, 5]), 3)
        self.assertEqual(log, [("UPDATE `leu` SET `padrao`=%s, `visualiza_preco`=%s WHERE id IN (%s, %s)",
                                [False, True, 3, 5])])
        c, log, pend = self._c([])
        self.assertEqual(c._alvos_aplicar(p, {"LOC_ARM": 0}, vals), ([], ("aplicar_em_sem_linha", "media")))


# ---------------------------------------------------------------- correção do R2b (revisão adversarial)
def _conv_prova(c, col, linha):
    c.subtipo = {}
    c._referencia = lambda *a, **k: (None, "pai_inexistente", "media")
    col = dict({"coluna": "K", "regra": "chave_origem", "depara": "", "referencia": "PAI"}, **col)
    pend = []
    return c._converter("T", "1", {"duas_fases": set()}, linha, col, linha.get("K"), pend), pend


class RedundanteComProva(unittest.TestCase):
    PRE = "ID_SITABELE_CODPRC>SITABELE(ID_SITABELE_CODPRC,ID_SITABELE_CODELE)>"

    def _c(self, pai):
        """pai: None (inexistente) ou {coluna: valor} do analito na origem."""
        c = _cm()

        def seguir(linha, col, passos, pend=None, **k):
            if pai is None:
                return None, None, "pai_inexistente"
            return pai.get(passos[-1]["coluna"]), None, None
        c._seguir = seguir
        return c

    def _col(self):
        return {"pai_inexistente_redundante": True, "redundante_se": [
            mapa.condicao(self.PRE + "REFINI=0,"), mapa.condicao(self.PRE + "REFFIN=0,"),
            mapa.condicao(self.PRE + "VLRREF=")]}

    def test_analito_sem_faixa_fecha_redundante(self):
        import decimal
        c = self._c({"REFINI": decimal.Decimal("0.000"), "REFFIN": None, "VLRREF": "  "})
        (x, recusa, _), _ = _conv_prova(c, self._col(), {"K": "9", "ID_SITABELE_CODPRC": 1})
        self.assertEqual(recusa, (carga.DESCARTADA_REDUNDANTE, "baixa"))

    def test_analito_com_faixa_nao_gravada_fica_visivel(self):
        for pai in ({"REFINI": 1, "REFFIN": 0, "VLRREF": None}, {"REFINI": 0, "REFFIN": 0, "VLRREF": "texto"}):
            (x, recusa, _), pend = _conv_prova(self._c(pai), self._col(), {"K": "9", "ID_SITABELE_CODPRC": 1})
            self.assertIsNone(recusa)  # sem fechamento: a coluna fica NULL e o NOT NULL recusa (retentável)
            self.assertEqual(pend, [("pai_inexistente", "media")])

    def test_analito_inexistente_fica_visivel(self):
        (x, recusa, _), pend = _conv_prova(self._c(None), self._col(), {"K": "9", "ID_SITABELE_CODPRC": 1})
        self.assertIsNone(recusa)
        self.assertEqual(pend, [("pai_inexistente", "media")])

    def test_mapa_declarado(self):
        r = [x for x in _decl("L7-04.tsv", "SIHISTVLREFELEMENTO") if x["destino"].endswith("faixa_referencia_id")][0]
        rse = [x[14:] for x in r["via"].split(";") if x.startswith("redundante_se:")]
        self.assertEqual(len(rse), 3)
        self.assertTrue(all(mapa.condicao(x) and mapa.condicao(x)["passos"] for x in rse))
        with open(os.path.join(DECL, "..", "remapear.tsv"), encoding="utf-8") as f:
            self.assertIn("SITABELE", [l.split("\t")[0] for l in f])


class RedundanteComGemea(unittest.TestCase):
    COLS = ("COD", "CONV", "SELECAO")

    def test_sem_e_com_gemea(self):
        c = _cm()
        col = {"pai_inexistente_redundante": True, "redundante_gemea": self.COLS}
        linha = {"K": "9", "COD": 5, "CONV": 0, "SELECAO": "S"}
        (x, recusa, _), pend = _conv_prova(c, col, linha)
        self.assertIsNone(recusa)  # sem gêmea gravada: pai_inexistente visível, nunca 'redundante' em silêncio
        self.assertEqual(pend, [("pai_inexistente", "media")])
        p = {"tabela": "T", "gemeas": [self.COLS]}
        c._marcar_gemeas(p, {"COD": 5, "CONV": 1, "SELECAO": "S"})  # outra fonte: não é gêmea
        self.assertIsNone(_conv_prova(c, col, linha)[0][1])
        c._marcar_gemeas(p, {"COD": 5.0, "CONV": 0, "SELECAO": "S"})
        self.assertEqual(_conv_prova(c, col, linha)[0][1], (carga.DESCARTADA_REDUNDANTE, "baixa"))

    def test_mapa_declarado(self):
        r = [x for x in _decl("L6-14.tsv", "RICONFIC") if x["destino"].endswith("modelo_documento_internacao_id")][0]
        self.assertIn("redundante_gemea:COD,CONV,SELECAO", r["via"].split(";"))


class AplicarNaOrdemDeCarga(unittest.TestCase):
    """GEUSERS (ordem 505) carrega ANTES da GELOCUSU (506): na hora da GEUSERS não há par nenhum do usuário."""

    def _p(self):
        op = {"aplicar_em": {"coluna": "usuario_id", "se": mapa.condicao("LOC_ARM=0"), "origem": "USUARIO",
                             "fonte": ("GELOCUSU", "USUARIO")}, "adotar": ["local_estoque_id", "usuario_id"]}
        return {"destinos": ["leu"], "opcoes": {"leu": op}}

    def test_geusers_antes_da_gelocusu(self):
        c, log, pend = SomarEAplicar._c(None, [])
        c._chave_alternativa = lambda t, col: {"U1": "U1|3|E"} if (t, col) == ("GELOCUSU", "USUARIO") else {}
        vals = {"leu": [("", {"usuario_id": 9, "local_estoque_id": None, "pode_alterar_valor_unitario": True})]}
        # 1) GEUSERS: o usuário tem par na origem da GELOCUSU (que vem depois): redundante, nada gravado
        self.assertEqual(c._alvos_aplicar(self._p(), {"LOC_ARM": 0, "USUARIO": "U1"}, vals),
                         ([], (carga.DESCARTADA_REDUNDANTE, "baixa")))
        # sem par em lugar nenhum: visível
        self.assertEqual(c._alvos_aplicar(self._p(), {"LOC_ARM": 0, "USUARIO": "U2"}, vals),
                         ([], ("aplicar_em_sem_linha", "media")))
        # 2) GELOCUSU: o par nasce com a permissão do usuário pela referência à GEUSERS
        c.subtipo = {}
        c._seguir = lambda linha, col, passos, pend=None, **k: ("S", None, None)
        col = {"coluna": "USUARIO", "regra": "booleano_sn", "depara": "", "referencia": "",
               "passos": mapa.passos_ref("GEUSERS>DIG_VLR_LAN")}
        x, recusa, _ = c._converter("GELOCUSU", "U1|3|E", {"duas_fases": set()}, {"USUARIO": "U1"}, col, "U1", [])
        self.assertEqual((x, recusa), (True, None))
        # 3) GEUSERS mudou depois (Sincronizar): os pares já existem, as permissões vão a todos
        c._todas = lambda sql, args: [(3,), (5,)]
        self.assertEqual(c._alvos_aplicar(self._p(), {"LOC_ARM": 0, "USUARIO": "U1"}, vals), ([3, 5], None))

    def test_mapa_declarado(self):
        op = mapa.opcoes_destino(_decl("L7-06.tsv", "GEUSERS"))["local_estoque_usuario"]
        self.assertEqual((op["aplicar_em"]["fonte"], op["aplicar_em"]["origem"]), (("GELOCUSU", "USUARIO"), "USUARIO"))
        her = {r["destino"].split(".")[1]: r["via"] for r in _decl("L7-06.tsv", "GELOCUSU")
               if r["via"].startswith("ref:GEUSERS>")}
        self.assertEqual(set(her), {"pode_alterar_valor_unitario", "visualiza_preco", "pode_autorizar_pedido",
                                    "pode_desbloquear_fechamento"})

    def test_sincronizar_segue_o_ramo_aplicar(self):
        # a linha com aplicar_em já gravada e alterada (self._atualizar definido) atualiza todas as linhas pelo
        # _aplicar_em, nunca pelo sincronizar.atualizar com a coluna de adoção nula
        import inspect
        src = inspect.getsource(carga_mapa.CargaMapa._tabela)
        self.assertIn("elif i == 0 and aplicar:", src)
        self.assertNotIn("aplicar and self._atualizar is None", src)


class SomaNoSincronizar(unittest.TestCase):
    def test_soma_refeita(self):
        c, log, pend = SomarEAplicar._c(None, [])
        c.existente = {"GEVALMEM": {"1": (40,), "1/saldo_lote": (42,), "2/saldo_lote": (42,), "3/saldo_lote": (7,)}}
        c._ler_pai = lambda t, cols: [("1", {"QTDE": 5, "QTDE_KIT": None}), ("2", {"QTDE": 3, "QTDE_KIT": 1}),
                                      ("3", {"QTDE": 9, "QTDE_KIT": 0})]
        op = {"somar_chave": ["local_estoque_id", "lote_insumo_id"], "somar": ["quantidade", "quantidade_em_kit"],
              "somar_fonte": {"quantidade": ("QTDE", "decimal_nao_negativo"),
                              "quantidade_em_kit": ("QTDE_KIT", "decimal_nao_negativo")}}
        v = {"quantidade": 10, "quantidade_em_kit": None, "local_estoque_id": 1}
        c._soma_das_variantes("GEVALMEM", "1", "saldo_lote", op, v, 42)  # a linha 1 mudou de 5 para 10
        self.assertEqual((v["quantidade"], v["quantidade_em_kit"]), (13, 1))  # 10 (nova) + 3 (variante 2)
        self.assertEqual(pend, [("lote_variante_grafia", "baixa")])
        v = {"quantidade": 4, "quantidade_em_kit": 2}
        c._soma_das_variantes("GEVALMEM", "3", "saldo_lote", op, v, 7)  # sem outra linha ligada: o valor dela
        self.assertEqual((v["quantidade"], v["quantidade_em_kit"]), (4, 2))

    def test_opcoes(self):
        op = mapa.opcoes_destino(_decl("L7-07.tsv", "GEVALMEM"))["saldo_lote"]
        self.assertEqual(op["somar_fonte"], {"quantidade": ("QTDE", "decimal_nao_negativo"),
                                             "quantidade_em_kit": ("QTDE_KIT", "decimal_nao_negativo")})


if __name__ == "__main__":
    unittest.main()
