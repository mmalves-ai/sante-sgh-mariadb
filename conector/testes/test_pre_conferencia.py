"""Pré-conferência (L0): DDL despido, valor ausente e classificação (funções puras, dados falsos)."""
import datetime
import unittest

from sante_conector import pre_conferencia as pc

DDL = """CREATE TABLE `exame` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `codigo` varchar(20) NOT NULL,
  `dados` longtext DEFAULT NULL CHECK (json_valid(`dados`)),
  `pai_id` bigint(20) unsigned NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_exame_codigo` (`codigo`),
  KEY `ix_exame_pai` (`pai_id`),
  CONSTRAINT `fk_exame_pai` FOREIGN KEY (`pai_id`) REFERENCES `pai` (`id`),
  CONSTRAINT `ck_exame_codigo` CHECK (`codigo` <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""


class Despir(unittest.TestCase):
    def test_sem_restricoes(self):
        d = pc.despir_ddl(DDL, "exame")
        for x in ("NOT NULL", "CONSTRAINT", "FOREIGN KEY", "CHECK", "UNIQUE"):
            self.assertNotIn(x, d)
        self.assertIn("KEY `uq_exame_codigo` (`codigo`)", d)
        self.assertIn("PRIMARY KEY (`id`)", d)
        self.assertIn("KEY `ix_exame_pai` (`pai_id`)\n) ENGINE", d)  # sem vírgula sobrando


class Ausente(unittest.TestCase):
    def test_valores(self):
        for v in (None, "", "  ", b"", b" \x00", datetime.date(1899, 12, 30), datetime.datetime(1700, 1, 1)):
            self.assertTrue(pc.ausente(v), v)
        for v in ("x", 0, b"a", datetime.date(2020, 1, 1)):
            self.assertFalse(pc.ausente(v), v)


class Classe(unittest.TestCase):
    def test_a_so_com_prova_completa(self):
        self.assertEqual(pc.classificar("not_null:x", 5, 5, False, None, False)[0], "a")
        self.assertEqual(pc.classificar("not_null:x", 5, 4, False, None, False)[0], "c")
        self.assertEqual(pc.classificar("not_null:x", 5, 0, True, None, False)[0], "c")
        self.assertEqual(pc.classificar("motor:obrigatorio_ausente", 3, 3, False, None, False)[0], "a")

    def test_cascata(self):
        self.assertEqual(pc.classificar("motor:pai_pendente", 9, 0, False, "PAI (c)", False)[0], "b")
        self.assertEqual(pc.classificar("motor:pai_pendente", 9, 0, False, None, False)[0], "b_sem_raiz")
        self.assertEqual(pc.classificar("fk:fk_x", 9, 0, True, None, True)[0], "nao_avaliavel")

    def test_resto(self):
        for r in ("check:ck_x", "unique:uq_x", "fk:fk_x", "motor:1062"):
            self.assertEqual(pc.classificar(r, 2, 0, True, None, False)[0], "c")


if __name__ == "__main__":
    unittest.main()


class _Cur:
    def __init__(self, log, linhas):
        self.log, self.linhas = log, linhas

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.log.append((sql, tuple(args)))

    def __iter__(self):
        return iter(self.linhas)


class _LtFalso:
    """Leitor falso: grava o SQL; colunas ID (inteira) e COD (texto)."""

    def __init__(self, linhas=()):
        self.log, self.linhas, self.faixas_pedidas = [], list(linhas), []

    def _cur(self):
        return _Cur(self.log, self.linhas)

    def _select(self, t, colunas):
        cols = colunas or ["ID", "COD"]
        return cols, ", ".join('"%s"' % c for c in cols)

    def colunas(self, t):
        return [{"nome": "ID", "codigo_tipo": 8}, {"nome": "COD", "codigo_tipo": 37}]

    def faixas(self, t, pk, bloco=10000):
        self.faixas_pedidas.append(bloco)
        return iter([(0, bloco)])

    def ler_faixa(self, t, pk, ini, fim, colunas=None):
        return ["inteira"], iter([])

    def ler_tudo(self, t, colunas=None):
        return ["inteira"], iter([])

    def tabelas(self):
        return ["T"]


class AmostraNoServidor(unittest.TestCase):
    """L0b/U-l0: a amostra 1 a cada k sai do servidor (MOD/FIRST-SKIP), lida uma vez e servida ao laço."""

    def test_servida_uma_vez(self):
        lt = _LtFalso()
        la = pc._LeitorAmostra(lt, 1000)
        la.servida = ("T", ["ID"], [(3,), (6,)])
        self.assertEqual(list(la.faixas("T", "ID")), [(None, None)])
        nomes, it = la.ler_faixa("T", "ID", None, None, ["ID"])
        self.assertEqual((nomes, list(it)), (["ID"], [(3,), (6,)]))
        self.assertEqual(la.ler_tudo("T", ["ID"])[0], ["inteira"])  # servida já consumida: pai de si lido inteiro
        self.assertEqual(lt.log, [])  # nenhuma 2ª leitura no servidor

    def test_sem_coluna_inteira_first_skip(self):
        lt = _LtFalso()
        la = pc._LeitorAmostra(lt, 100000)
        la.passo = 10
        _n, _ls, metodo = la.amostra("T", ["COD"], ["COD"])
        self.assertEqual(metodo, "FIRST/SKIP")
        sqls = [s for s, _ in lt.log]
        self.assertEqual(len(sqls), 10)
        self.assertTrue(sqls[0].startswith("SELECT FIRST 1000 SKIP 0 "))
        self.assertTrue(sqls[-1].startswith("SELECT FIRST 1000 SKIP 90000 "))
        self.assertTrue(all(s.endswith(' ORDER BY "COD"') for s in sqls))
        self.assertEqual(sum(f for f, _ in pc.blocos_first_skip(100000, 10)), 10000)
        self.assertEqual(pc.blocos_first_skip(0, 10), [])
        # alvo pequeno: espalhado em 10 blocos, nunca um bloco só do início
        self.assertEqual(pc.blocos_first_skip(5000, 10), [(50, i * 500) for i in range(10)])

    def test_fracao_ok(self):
        self.assertTrue(pc.fracao_ok(1000, 10000, 10))
        self.assertTrue(pc.fracao_ok(500, 10000, 10) and pc.fracao_ok(2000, 10000, 10))
        self.assertFalse(pc.fracao_ok(0, 10000, 10) or pc.fracao_ok(10000, 10000, 10))

    def test_pai_so_pelos_valores_em_lotes(self):
        lt = _LtFalso()
        la = pc._LeitorAmostra(lt)
        vals = set(range(2500)) | {1 << 40}  # fora do INTEGER: não vai ao servidor
        list(la.ler_por_valores("T", "ID", vals, colunas=["ID"], lote=1000)[1])
        self.assertEqual(len(lt.log), 3)
        self.assertIn('WHERE "ID" IN (?', lt.log[0][0])
        self.assertEqual(sum(len(a) for _, a in lt.log), 2500)

    def test_pai_por_combinacao_de_colunas(self):  # PAR-A2 (3): a tupla do motor (parcelas) também é servida
        lt = _LtFalso()
        la = pc._LeitorAmostra(lt)
        list(la.ler_por_valores("T", ("ANO", "DOC"), [(2026, i) for i in range(5)], colunas=["ID"], lote=4)[1])
        self.assertEqual([len(a) for _, a in lt.log], [4, 4, 2])
        self.assertIn('("ANO" = ? AND "DOC" = ?) OR', lt.log[0][0])

    def test_valores_int(self):
        self.assertEqual(pc.valores_int([5, b" 12 ", "x", None, 3.0, 2.5, "-4", True]), {5, 12, 3, -4})


class Reclassificar(unittest.TestCase):
    """L0b: NOT NULL de FK com pai de origem amostrada -> b_amostra; o resto da c fica c com subclasse."""

    def test_classes(self):
        tabelas = {"ORIG_PAI": {"passo": 9, "fracao": "1/9", "avaliadas": {"pai": 1}},
                   "ORIG_P2": {"passo": 1, "avaliadas": {"pai2": 1}},
                   "ORIG_FILHO": {"passo": 1, "avaliadas": {"filho": 1}}}
        fks = {("filho", "pai_id"): "pai", ("filho", "pai2_id"): "pai2", ("filho", "fora_id"): "externa"}
        linhas = [("ORIG_FILHO", "filho", "not_null:pai_id", 10, 50, "c", "x"),
                  ("ORIG_FILHO", "filho", "not_null:pai2_id", 4, 50, "c", "x"),
                  ("ORIG_FILHO", "filho", "not_null:fora_id", 3, 50, "c", "x"),
                  ("ORIG_FILHO", "filho", "not_null:nome", 2, 50, "c", "x"),
                  ("ORIG_FILHO", "filho", "check:ck", 1, 50, "c", "x"),
                  ("ORIG_FILHO", "filho", "not_null:pai_id", 0, 50, "a", "x"),
                  ("ORIG_P2", "pai2", "check:ck2", 5, 50, "c", "x")]
        fonte = {("ORIG_FILHO", "filho", "not_null:pai_id"): (0, False)}
        r = pc.reclassificar(linhas, tabelas, fks, fonte)
        self.assertEqual([(x[5], x[7]) for x in r],
                         [("b_amostra", "b_amostra"), ("c", "c_pai_recusado"), ("c", "c_fk_pai_fora_da_cauda"),
                          ("c", "c_not_null_sem_fk"), ("c", ""), ("a", ""), ("c", "")])
        self.assertIn("ORIG_PAI 1/9", r[0][6])
        md = pc.resumo_md({"ref": "x", "limite": 9, "tabelas": tabelas, "segundos": 1}, r)
        self.assertIn("| b_amostra | 1 | 10 |", md)
        self.assertIn("| c | 5 | 15 |", md)
        self.assertIn("| c_not_null_sem_fk | 1 | 2 |", md)
        self.assertEqual(pc.fks_do_ddl({"filho": [("fk:f", ("fk", "pai", [("pai_id", "id")])),
                                                   ("not_null:x", ("nn", "x"))]}), {("filho", "pai_id"): "pai"})


class PaiPelaAmostra(unittest.TestCase):
    def test_coluna_pai_filtrada_e_encadeada(self):
        lt = _LtFalso(linhas=[(1, b"77"), (2, b"x")])
        cm = object.__new__(pc._PreConf)
        cm.lt, cm.chaves, cm._origem_pai, cm._pc_valores = pc._LeitorAmostra(lt), {"T": ["ID"]}, {}, {1, 2}
        m = cm._coluna_pai("T", "COD")
        self.assertEqual(m, {"1": b"77", "2": b"x"})
        self.assertIn('WHERE "ID" IN (?, ?)', lt.log[-1][0])
        self.assertIn(77, cm._pc_valores)  # o passo seguinte da referência encadeada filtra também pelo 77
        self.assertEqual(cm._pc_pais, 2)
        cm2 = object.__new__(pc._PreConf)
        cm2.lt, cm2.chaves, cm2._origem_pai = pc._LeitorAmostra(_LtFalso()), {"T": ["ID"]}, {}
        self.assertEqual(cm2._coluna_pai("T", "COD"), {})  # sem amostra: leitura inteira do leitor
        self.assertEqual(cm2.lt._lt.log, [])


class ReclassificarFkNulaNaOrigem(unittest.TestCase):
    """U-l0: a FK nula na própria origem nunca vira b_amostra (fonte ausente marcada na leitura)."""

    TAB = {"ORIG_PAI": {"passo": 9, "fracao": "1/9", "fracao_real": "1100/10000", "avaliadas": {"pai": 1}},
           "ORIG_FILHO": {"passo": 1, "avaliadas": {"filho": 1}}}
    FKS = {("filho", "pai_id"): "pai"}
    LN = [("ORIG_FILHO", "filho", "not_null:pai_id", 10, 50, "c", "x")]

    def r(self, fonte):
        return [(x[3], x[5], x[7]) for x in pc.reclassificar(self.LN, self.TAB, self.FKS, fonte)]

    def test_divide(self):
        k = ("ORIG_FILHO", "filho", "not_null:pai_id")
        self.assertEqual(self.r({k: (4, False)}), [(4, "c", "c_fk_nula_na_origem"), (6, "b_amostra", "b_amostra")])
        self.assertEqual(self.r({k: (10, False)}), [(10, "c", "c_fk_nula_na_origem")])
        self.assertEqual(self.r({k: (0, True)}), [(10, "c", "c_pai_amostrado_sem_fonte")])
        self.assertEqual(self.r({}), [(10, "c", "c_pai_amostrado_sem_fonte")])  # sem prova: c
        self.assertIn("ORIG_PAI 1100/10000", pc.reclassificar(self.LN, self.TAB, self.FKS, {k: (0, False)})[0][6])


# ----- imagem sintética (sqlite no papel do servidor): amostra no servidor x leitura completa -----
import re  # noqa: E402
import sqlite3  # noqa: E402

from sante_conector import carga_mapa  # noqa: E402


class _CurSql:
    def __init__(self, db):
        self.c = db.cursor()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.c.close()
        return False

    def execute(self, sql, args=()):
        m = re.match(r"SELECT FIRST (\d+) SKIP (\d+) (.*)$", sql, re.S)
        if m:
            sql = "SELECT %s LIMIT %s OFFSET %s" % (m.group(3), m.group(1), m.group(2))
        self.c.execute(sql, tuple(args))

    def __iter__(self):
        return iter(self.c)


class _LtSqlite:
    """Leitor sobre sqlite com a forma do leitor do servidor (só o que a amostra e o motor usam)."""

    def __init__(self, db, chaves):
        self.db, self.chaves, self.lidas_servidor = db, chaves, 0

    def _cur(self):
        self.lidas_servidor += 1
        return _CurSql(self.db)

    def _select(self, t, colunas):
        cols = colunas or [c["nome"] for c in self.colunas(t)]
        return cols, ", ".join('"%s"' % c for c in cols)

    def colunas(self, t):
        return [{"nome": r[1], "codigo_tipo": 8 if r[2] == "INTEGER" else 37, "subtipo": 0}
                for r in self.db.execute('PRAGMA table_info("%s")' % t)]

    def chave_primaria(self, t):
        return self.chaves[t]

    def tabelas(self):
        return [r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")]

    def ler_tudo(self, t, colunas=None):
        nomes, sel = self._select(t, colunas)
        return nomes, iter(self.db.execute('SELECT %s FROM "%s"' % (sel, t)).fetchall())

    def faixas(self, t, pk, bloco=10000):
        mx = self.db.execute('SELECT MAX("%s") FROM "%s"' % (pk, t)).fetchone()[0] or 0
        return iter([(i, i + bloco) for i in range(0, mx + 1, bloco)])

    def ler_faixa(self, t, pk, ini, fim, colunas=None):
        nomes, sel = self._select(t, colunas)
        return nomes, iter(self.db.execute('SELECT %s FROM "%s" WHERE "%s" >= ? AND "%s" < ? ORDER BY "%s"' % (
            sel, t, pk, pk, pk), (ini, fim)).fetchall())


def _imagem():
    db = sqlite3.connect(":memory:")
    db.create_function("MOD", 2, lambda a, b: None if a is None else a % b)
    db.execute('CREATE TABLE AVO ("ID" INTEGER, "NOME" TEXT)')
    db.execute('CREATE TABLE PAI ("ID" INTEGER, "AVO_ID" INTEGER, "NOME" TEXT)')
    db.execute('CREATE TABLE FILHO ("EST" INTEGER, "NUM" INTEGER, "PAI_ID" INTEGER, "OBS" TEXT)')
    db.execute('CREATE TABLE BAIXA ("EST" INTEGER, "COD" TEXT, "PAI_ID" INTEGER)')
    db.executemany("INSERT INTO AVO VALUES (?, ?)", [(5000 + i, "a%d" % i) for i in range(50)])
    db.executemany("INSERT INTO PAI VALUES (?, ?, ?)", [(1000 + i, 5000 + i % 50, "p%d" % i) for i in range(300)])
    # chave composta (EST, NUM): EST com 2 valores (MOD nele daria 0% ou 100%), NUM de alta cardinalidade
    db.executemany("INSERT INTO FILHO VALUES (?, ?, ?, ?)",
                   [(10 * (1 + n % 2), n, 1000 + (n * 7) % 300 if n % 13 else None, "o") for n in range(1, 4001)])
    # chave composta (EST, COD) só com inteira de 1 valor: o MOD não passa e a amostra cai no FIRST/SKIP
    db.executemany("INSERT INTO BAIXA VALUES (?, ?, ?)", [(10, "c%05d" % n, 1000 + n % 300) for n in range(3000)])
    return db, _LtSqlite(db, {"AVO": ["ID"], "PAI": ["ID"], "FILHO": ["EST", "NUM"], "BAIXA": ["EST", "COD"]})


def _motor(lt, t, total, passo):
    cm = object.__new__(pc._PreConf)
    cm.lt, cm._faixas_so, cm._origem_pai, cm._alt, cm._alt_lista = pc._LeitorAmostra(lt, total), None, {}, {}, {}
    cm.chaves = {"AVO": ["ID"], "PAI": ["ID"], "FILHO": ["EST", "NUM"], "BAIXA": ["EST", "COD"]}
    cm._pc_alvo, cm._pc_passo, cm._pc_lidas, cm._pc_aus, cm._pc_vistas = t, passo, 0, {}, set()
    return cm


class AmostraContraLeituraCompleta(unittest.TestCase):
    """U-l0 (achado 5): o laço do motor sobre a amostra do servidor, comparado com a leitura completa da imagem."""

    def setUp(self):
        self.db, self.lt = _imagem()

    def _laco(self, t, lidas, passo):
        total = self.db.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
        cm = _motor(self.lt, t, total, passo)
        p = {"tabela": t, "chave": self.lt.chaves[t], "lidas": lidas}
        antes = self.lt.lidas_servidor
        linhas = [d for d, _ in cm._linhas_mapa(p)]
        return cm, linhas, total, self.lt.lidas_servidor - antes

    def test_composta_mod_na_coluna_de_maior_cardinalidade(self):
        lidas = ["EST", "NUM", "PAI_ID", "OBS"]
        cm, linhas, total, consultas = self._laco("FILHO", lidas, 10)
        self.assertEqual(cm._pc_metodo, "MOD(NUM)")  # não a 1ª coluna inteira (EST, 2 valores)
        completa = [dict(zip(lidas, x)) for x in self.db.execute('SELECT "EST", "NUM", "PAI_ID", "OBS" FROM FILHO')]
        k = carga_mapa.CargaMapa._chave  # a ordem do laço do motor (chave em texto)
        esperado = sorted((d for d in completa if d["NUM"] % 10 == 0), key=lambda d: (k(d["EST"]), k(d["NUM"])))
        self.assertEqual(linhas, esperado)  # exatamente as linhas da leitura completa que a amostra promete
        self.assertTrue(pc.fracao_ok(cm._pc_lidas, total, 10))
        self.assertEqual(cm._pc_lidas, 400)
        # os valores do filtro são os da MESMA leitura do laço: todo pai citado é lido, e só eles
        citados = {d["PAI_ID"] for d in linhas if d["PAI_ID"] is not None}
        self.assertTrue(citados <= cm._pc_valores)
        m = cm._coluna_pai("PAI", "NOME")
        pais = {str(i): n for i, n in self.db.execute('SELECT "ID", "NOME" FROM PAI')}
        self.assertEqual(m, {k: v for k, v in pais.items() if int(k) in citados})
        # a fonte ausente marcada na leitura: as linhas com PAI_ID nulo na origem
        self.assertEqual(sum(1 for a in cm._pc_aus.values() if "PAI_ID" in a),
                         sum(1 for d in esperado if d["PAI_ID"] is None))
        self.assertEqual(consultas, 11)  # 10 blocos do recurso (medem a cardinalidade) + 1 MOD; o laço não relê

    def test_encadeada_refaz_o_cache_com_os_valores_novos(self):
        cm, linhas, _t, _c = self._laco("FILHO", ["EST", "NUM", "PAI_ID", "OBS"], 10)
        antes = cm._coluna_pai("AVO", "NOME")  # lido antes do pai: só os valores da amostra
        cm._coluna_pai("PAI", "AVO_ID")  # o pai lido soma os AVO_ID citados
        depois = cm._coluna_pai("AVO", "NOME")
        citados = {d["PAI_ID"] for d in linhas if d["PAI_ID"] is not None}
        avos = {str(a) for (i, a) in self.db.execute('SELECT "ID", "AVO_ID" FROM PAI') if i in citados}
        self.assertTrue(avos <= set(depois))
        self.assertTrue(set(antes) <= set(depois))
        self.assertIs(cm._coluna_pai("AVO", "NOME"), depois)  # sem valor novo: cache, sem leitura

    def test_inteira_de_um_valor_cai_no_first_skip_espalhado(self):
        lidas = ["EST", "COD", "PAI_ID"]
        cm, linhas, total, _c = self._laco("BAIXA", lidas, 10)
        self.assertEqual(cm._pc_metodo, "FIRST/SKIP")
        self.assertTrue(pc.fracao_ok(cm._pc_lidas, total, 10))
        ordem = [dict(zip(lidas, x)) for x in self.db.execute('SELECT "EST", "COD", "PAI_ID" FROM BAIXA ORDER BY "EST", "COD"')]
        esperado = [d for f, s in pc.blocos_first_skip(total, 10) for d in ordem[s:s + f]]
        self.assertEqual(linhas, sorted(esperado, key=lambda d: (d["EST"], d["COD"])))
        self.assertGreater(min(d["COD"] for d in linhas[-30:]), "c02000")  # espalhada, não só o início
        self.assertTrue({d["PAI_ID"] for d in linhas} <= cm._pc_valores)

    def test_chave_simples_pelas_faixas(self):
        cm, linhas, total, _c = self._laco("PAI", ["ID", "AVO_ID", "NOME"], 7)
        self.assertEqual(cm._pc_metodo, "MOD(ID)")
        esperado = [{"ID": i, "AVO_ID": a, "NOME": n} for i, a, n in
                    self.db.execute('SELECT "ID", "AVO_ID", "NOME" FROM PAI ORDER BY "ID"') if i % 7 == 0]
        self.assertEqual(linhas, esperado)
        self.assertIsNone(cm.lt.servida)
