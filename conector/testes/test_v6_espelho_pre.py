"""carga-velocidade V6: o espelho (brasindice/simpro) pré-carregado num dicionário por catálogo e por edição, no lugar
de 1 a 2 consultas por linha em `_ligar_espelho`. Resultado idêntico ao caminho antigo (`CONECTOR_SEM_LOTE=1`, a
consulta por linha): unidade (atalho só com código ASCII alfanumérico e coluna `_ci`; edição; invalidação na inserção) e
equivalência na fatia sintética l8_03 ampliada com TBMATMED (ligados, código repetido que adota o item faturável,
código inexistente, tabela própria com o grupo): mesmas linhas, ids, conector_origem e pendências. Só dados falsos."""
import os
import time
import unittest

from sante_conector import carga_mapa, controle, sintetica
from sante_conector.sintetica_d import l8_03

N = int(os.environ.get("V6_N", "900"))
NESP = N // 6


class _Falso:
    """`_todas` falso: as consultas do pré-carregado sobre um espelho na memória."""
    def __init__(self, itens, precos, colacao="utf8mb4_uca1400_ai_ci"):
        self.itens, self.precos, self.colacao, self.idas = itens, precos, colacao, 0

    def __call__(self, sql, args=()):
        self.idas += 1
        if "COLLATION_NAME" in sql:
            return [(self.colacao,)]
        if "FROM item_referencia_matmed" in sql:
            return [(i, c) for i, f, c in self.itens if f == args[0]]
        return [(i,) for i, ed in self.precos if ed == args[0]]


def _cm(falso):
    cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    cm._todas = falso
    return cm


class PreCarregado(unittest.TestCase):
    def setUp(self):
        self.ant = os.environ.pop("CONECTOR_SEM_LOTE", None)

    def tearDown(self):
        if self.ant is not None:
            os.environ["CONECTOR_SEM_LOTE"] = self.ant

    def test_codigo_e_edicao(self):
        f = _Falso([(1, "brasindice", "100"), (2, "brasindice", "AB7"), (3, "brasindice", "200"),
                    (4, "brasindice", "200"), (5, "simpro", "100")], [(1, "E1"), (3, "E1"), (4, "E2")])
        cm = _cm(f)
        self.assertEqual(cm._esp_pre("brasindice", "100", ""), [1])
        self.assertEqual(cm._esp_pre("brasindice", "ab7", ""), [2])      # a igualdade _ci do banco
        self.assertEqual(sorted(cm._esp_pre("brasindice", "200", "")), [3, 4])  # ambíguo, como na consulta
        self.assertEqual(cm._esp_pre("brasindice", "999", ""), [])
        self.assertEqual(cm._esp_pre("brasindice", "200", "E1"), [3])
        self.assertEqual(cm._esp_pre("brasindice", "100", "E2"), [])
        self.assertEqual(cm._esp_pre("simpro", "100", ""), [5])
        idas = f.idas
        for _ in range(50):
            cm._esp_pre("brasindice", "100", "E1")
        self.assertEqual(f.idas, idas)  # nenhuma ida por linha

    def test_sem_atalho_volta_a_consulta(self):
        self.assertIsNone(_cm(_Falso([(1, "brasindice", "100")], []))._esp_pre("brasindice", "1-0", ""))
        self.assertIsNone(_cm(_Falso([(1, "brasindice", "10 ")], []))._esp_pre("brasindice", "10", ""))
        self.assertIsNone(_cm(_Falso([(1, "brasindice", "Çx")], []))._esp_pre("brasindice", "10", ""))
        self.assertIsNone(_cm(_Falso([(1, "brasindice", "10")], [], "utf8mb4_bin"))._esp_pre("brasindice", "10", ""))
        os.environ["CONECTOR_SEM_LOTE"] = "1"
        self.assertIsNone(_cm(_Falso([(1, "brasindice", "10")], []))._esp_pre("brasindice", "10", ""))

    def test_insercao_invalida(self):
        f = _Falso([(1, "brasindice", "100")], [(1, "E1")])
        cm = _cm(f)
        self.assertEqual(cm._esp_pre("brasindice", "100", "E1"), [1])
        cm._esp_inval("item_referencia_matmed", {"fonte_referencia": "outra"})
        self.assertIn("brasindice", cm._esp_cod)  # item próprio: o espelho não muda
        f.itens.append((9, "brasindice", "101"))
        cm._esp_inval("item_referencia_matmed", {"fonte_referencia": "BRASINDICE"})
        self.assertEqual(cm._esp_pre("brasindice", "101", ""), [9])
        f.precos.append((9, "E1"))
        cm._esp_inval("preco_referencia_matmed", {"item_referencia_matmed_id": 9})
        self.assertEqual(cm._esp_pre("brasindice", "101", "E1"), [9])


_orig_linhas, _orig_prep = l8_03.linhas, l8_03.PREPARO_DESTINO


def _prep():
    vals = ",".join("(%d, 'brasindice', '%d', 'Item sintético do espelho %d', 'outro', UTC_TIMESTAMP(3))"
                    % (970000 + i, 5000 + i, i) for i in range(NESP))
    return _orig_prep.replace(" SET FOREIGN_KEY_CHECKS=1", " INSERT IGNORE INTO item_referencia_matmed (id,"
                              " fonte_referencia, codigo_referencia, descricao, tipo_produto, criado_em) VALUES %s;"
                              " SET FOREIGN_KEY_CHECKS=1" % vals)


def _linhas(r, ins):
    esp = _orig_linhas(r, ins)
    cols = l8_03.COLUNAS["TBMATMED"]
    for i in range(N):
        k = i % 6
        if k in (0, 1):    # licenciada, código no espelho (ligada); k=1 repete o código: adota o item faturável
            tab, cod = 1, 5000 + (i // 6) % NESP
        elif k == 2:       # licenciada, código fora do espelho: própria com espelho_codigo_inexistente
            tab, cod = 1, 800000 + i
        else:              # tabela própria (grupo da tabela 2)
            tab, cod = 2, 900000 + i
        kw = dict(ID=10000 + i, TAB=tab, COD=cod, CLASSIF=1 + (k == 1), NOME="Item sintético %d" % i, OPM="N",
                  SITUACAO="A", FATOR_Q=1.0, LAB=3)
        ins("TBMATMED", [kw.get(c) for c in cols])
    return esp


class EquivalenciaEspelho(unittest.TestCase):
    def _foto(self, cc, ctl, foto):
        with cc.cursor() as c:
            for tb in ("item_referencia_matmed", "item_faturavel", "grupo_faturamento"):
                c.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND"
                          " TABLE_NAME=%s AND COLUMN_NAME NOT IN ('criado_em', 'alterado_em') ORDER BY"
                          " ORDINAL_POSITION", (tb,))
                cols = [x[0] for x in c.fetchall()]
                foto[tb + "#colunas"] = cols  # recusas-e2 Y3: o teste da TUSS lê a foto pelo nome da coluna
                c.execute("SELECT %s FROM `%s` ORDER BY 1" % (", ".join("`%s`" % x for x in cols), tb))
                foto[tb] = [tuple(x) for x in c.fetchall()]
            c.execute("SELECT tabela_origem, chave_original, entidade_destino, id_destino, hash_linha, hash_destino,"
                      " regra_recusa, gravidade_recusa FROM `%s`.conector_origem ORDER BY 1, 2, 3" % ctl)
            foto["conector_origem"] = [tuple(x) for x in c.fetchall()]
            c.execute("SELECT tabela_origem, chave_original, regra, gravidade, detalhe, quantidade FROM `%s`.pendencia"
                      " ORDER BY 1, 2, 3, 4, 5" % ctl)
            foto["pendencia"] = [tuple(x) for x in c.fetchall()]

    def test_pre_carregado_igual_a_consulta_por_linha(self):
        """Três cargas da mesma fatia: `novo` (bloco e pré-carregado), `sem_pre` (bloco, consulta por linha) e
        `antigo` (`CONECTOR_SEM_LOTE=1`). novo = sem_pre em tudo (isola o V6); novo = antigo em tudo o que a TBMATMED
        grava (itens, itens faturáveis, grupos, conector_origem e pendências da TBMATMED)."""
        from sante_conector import conferencia
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo("l8_03"))
        cls = carga_mapa.CargaMapa
        orig_tab, orig_todas, orig_pre = cls._tabela, cls._todas, cls._esp_pre
        med = {}

        def tabela(self, p):
            if p["tabela"] != "TBMATMED" or "t" in med:
                return orig_tab(self, p)
            med["idas"], t0 = {}, time.perf_counter()
            try:
                return orig_tab(self, p)
            finally:
                med["t"] = time.perf_counter() - t0

        def todas(self, sql, args=()):
            if "idas" in med and "t" not in med:
                k = " ".join(sql.split()[:4])[:60]
                med["idas"][k] = med["idas"].get(k, 0) + 1
            return orig_todas(self, sql, args)
        fotos, res, ant = {}, {}, (os.environ.get("CONECTOR_SEM_LOTE"), os.environ.get("CONECTOR_GRAVADORES"))
        os.environ["CONECTOR_GRAVADORES"] = "1"
        l8_03.linhas, l8_03.PREPARO_DESTINO = _linhas, _prep()
        cls._tabela, cls._todas = tabela, todas
        try:
            for modo, sem in (("novo", ""), ("sem_pre", ""), ("antigo", "1")):
                os.environ["CONECTOR_SEM_LOTE"] = sem
                cls._esp_pre = (lambda self, cat, cod, ed: None) if modo == "sem_pre" else orig_pre
                fotos[modo] = {}
                med.clear()
                r = conferencia.conferir("l8_03", depois_da_primeira=lambda cc, f=fotos[modo]: self._foto(cc, ctl, f))
                res[modo] = (sorted(map(str, r["erros"])), med.get("t"), med.get("idas"))
        finally:
            l8_03.linhas, l8_03.PREPARO_DESTINO = _orig_linhas, _orig_prep
            cls._tabela, cls._todas, cls._esp_pre = orig_tab, orig_todas, orig_pre
            for nome, x in zip(("CONECTOR_SEM_LOTE", "CONECTOR_GRAVADORES"), ant):
                if x is None:
                    os.environ.pop(nome, None)
                else:
                    os.environ[nome] = x
        n = N + 8
        for modo in res:
            idas = res[modo][2]
            print("V6 %s: TBMATMED %d linhas em %.2f s (%.0f linhas/s), %d consultas; mais frequentes %s" % (
                modo, n, res[modo][1], n / res[modo][1], sum(idas.values()),
                sorted(idas.items(), key=lambda x: -x[1])[:4]))
        lig = sum(1 for x in fotos["novo"]["conector_origem"] if x[0] == "TBMATMED" and x[3] is not None
                  and 970000 <= x[3] < 970000 + NESP and x[2] == "item_referencia_matmed")
        self.assertGreater(lig, N // 6)  # os ligados existem no ensaio
        # o espelho: 2 consultas (colação e catálogo) no lugar de uma por código distinto (ligados e inexistentes)
        self.assertEqual(res["novo"][2].get("SELECT i.id FROM item_referencia_matmed"), None)
        self.assertGreater(res["sem_pre"][2].get("SELECT i.id FROM item_referencia_matmed"), N // 3)
        self.assertEqual(res["novo"][0], res["sem_pre"][0])
        self.assertEqual(sorted(fotos["novo"]), sorted(fotos["sem_pre"]))
        for tb in fotos["novo"]:
            self.assertEqual(fotos["novo"][tb], fotos["sem_pre"][tb], tb)
        for tb in fotos["novo"]:
            a, b = fotos["novo"][tb], fotos["antigo"][tb]
            if tb in ("conector_origem", "pendencia"):
                a, b = [x for x in a if x[0] == "TBMATMED"], [x for x in b if x[0] == "TBMATMED"]
            self.assertEqual(a, b, tb)


if __name__ == "__main__":
    unittest.main()
