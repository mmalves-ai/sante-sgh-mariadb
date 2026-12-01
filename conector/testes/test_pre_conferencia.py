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
    """L0b: a amostra 1 a cada k sai do servidor (MOD/FIRST-SKIP), nunca de ler a tabela inteira."""

    def test_laco_pela_faixa_com_mod(self):
        lt = _LtFalso()
        la = pc._LeitorAmostra(lt, 1000000)
        la.passo, la.laco = 7, "T"
        list(la.faixas("T", "ID"))
        self.assertEqual(lt.faixas_pedidas, [70000])
        nomes, it = la.ler_faixa("T", "ID", 0, 70000, colunas=["ID"])
        list(it)
        sql, args = lt.log[-1]
        self.assertIn('MOD("ID", 7) = 0', sql)
        self.assertIn('"ID" >= ? AND "ID" < ?', sql)
        self.assertEqual(args, (0, 70000))
        la.laco = None  # fora do laço: leitura do leitor, sem amostra
        self.assertEqual(la.ler_faixa("T", "ID", 0, 10, None)[0], ["inteira"])

    def test_ler_tudo_armado_uma_vez(self):
        lt = _LtFalso()
        la = pc._LeitorAmostra(lt, 1000)
        la.passo, la.armado = 3, ("T", ["COD", "ID"])
        list(la.ler_tudo("T", ["ID"])[1])
        self.assertIn('WHERE MOD("ID", 3) = 0', lt.log[-1][0])  # 1ª coluna INTEIRA da chave
        self.assertEqual(la.ler_tudo("T", ["ID"])[0], ["inteira"])  # desarmado: pai de si lido inteiro

    def test_sem_coluna_inteira_first_skip(self):
        lt = _LtFalso()
        la = pc._LeitorAmostra(lt, 100000)
        la.passo = 10
        list(la.amostra("T", ["COD"], ["COD"])[1])
        sqls = [s for s, _ in lt.log]
        self.assertEqual(len(sqls), 10)
        self.assertTrue(sqls[0].startswith("SELECT FIRST 1000 SKIP 0 "))
        self.assertTrue(sqls[-1].startswith("SELECT FIRST 1000 SKIP 90000 "))
        self.assertEqual(sum(f for f, _ in pc.blocos_first_skip(100000, 10)), 10000)
        self.assertEqual(pc.blocos_first_skip(0, 10), [])

    def test_pai_so_pelos_valores_em_lotes(self):
        lt = _LtFalso()
        la = pc._LeitorAmostra(lt)
        vals = set(range(2500)) | {1 << 40}  # fora do INTEGER: não vai ao servidor
        list(la.ler_por_valores("T", "ID", vals, colunas=["ID"], lote=1000)[1])
        self.assertEqual(len(lt.log), 3)
        self.assertIn('WHERE "ID" IN (?', lt.log[0][0])
        self.assertEqual(sum(len(a) for _, a in lt.log), 2500)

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
        r = pc.reclassificar(linhas, tabelas, fks)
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
