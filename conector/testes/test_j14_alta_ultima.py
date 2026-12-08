"""J-14 (decisão 128): a alta médica com várias versões na origem fica com a ÚLTIMA (`ultima_vence:<COLUNA>` junto de
`adotar:`): a mais recente pela data da versão e, no empate, pela chave da origem, inteira (a coluna vazia dela também
vale). As versões anteriores ficam em `historico_mescla_migracao` (só as colunas preenchidas que diferem da vigente),
com a pendência do conflito. O resultado não depende da ordem de leitura nem da divisão em faixas (todas as ordens dão o
mesmo registro e o mesmo histórico), e passar as linhas de novo não muda nada. Pelo motor (`CargaMapa._gravar_ou_adotar`)
sobre um banco em memória (SQLite), só com dados sintéticos."""
import datetime
import itertools
import sqlite3
import unittest
from unittest import mock

from sante_conector import carga_mapa, mapa, sincronizar

sqlite3.register_adapter(datetime.datetime, lambda d: d.strftime("%Y-%m-%d %H:%M:%S.%f"))
sqlite3.register_converter("DATAHORA", lambda b: datetime.datetime.fromisoformat(b.decode()))

T, DT = "TBALTA", "alta_medica"
D = datetime.datetime
# chave -> (data da alta da versão, valores do destino)
VERSOES = {
    "101": (None, {"prevista_para": D(2026, 1, 1, 10), "observacao": "a", "diagnostico": None}),
    "102": (None, {"prevista_para": D(2026, 1, 2, 10), "observacao": None, "diagnostico": "d2"}),
    "103": (D(2026, 1, 3, 8), {"prevista_para": D(2026, 1, 3, 9), "observacao": "c", "diagnostico": None}),
    "99": (None, {"prevista_para": D(2026, 1, 1, 10), "observacao": "a", "diagnostico": None}),  # outra alta
}
ATEND = {"101": 7, "102": 7, "103": 7, "99": 8}


class _Cur:
    def __init__(self, cx):
        self.c = cx.cursor()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.c.execute(sql.replace("%s", "?").replace("UTC_TIMESTAMP(3)", "CURRENT_TIMESTAMP"), tuple(args))

    def fetchall(self):
        return self.c.fetchall()


def motor():
    cx = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
    cx.executescript("""
        CREATE TABLE alta_medica (id INTEGER PRIMARY KEY, atendimento_id INT, prevista_para DATAHORA,
            observacao TEXT, diagnostico TEXT, origem TEXT DEFAULT 'migracao');
        CREATE TABLE historico_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            coluna TEXT, valor_origem TEXT, tabela_origem TEXT, chave_origem TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, coluna, tabela_origem, chave_origem));
        CREATE TABLE versao_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            tabela_origem TEXT, chave_origem TEXT, ordem TEXT, preenchidas TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, tabela_origem, chave_origem));""")
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"cont": {}, "_criadas": {"historico_mescla_migracao", "versao_mescla_migracao"},
                       "_fila": None, "_esvaziando": False, "cr": mock.Mock(cursor=lambda: _Cur(cx)), "pends": []})
    c._info = lambda dt: {"origem": (True,)}
    c._pendencia = lambda t, k, regra, grav, *a, **kw: c.pends.append((t, k, regra, grav))

    def inserir(dt, v):
        cur = cx.cursor()
        cur.execute("INSERT INTO alta_medica (%s) VALUES (%s)" % (", ".join(v), ", ".join("?" * len(v))), list(v.values()))
        return cur.lastrowid
    c._inserir = inserir
    return c, cx


def passar(c, chaves):
    op = mapa.opcoes_destino([{"tabela": T, "coluna": "ID", "destino": DT + ".atendimento_id",
                               "via": "adotar:atendimento_id;ultima_vence:DATA_ALTA"}])[DT]
    for k in chaves:
        data, vals = VERSOES[k]
        linha = {"ID": k, "DATA_ALTA": data}
        v = dict(vals, atendimento_id=ATEND[k])
        c._linha = (T, k)
        c._gravar_ou_adotar(DT, v, op["adotar"], nulo=op["adotar_nulo"],
                            ultima=carga_mapa._ordem_versao(linha.get(op["ultima_vence"]), k))


def retrato(cx):
    reg = cx.execute("SELECT atendimento_id, prevista_para, observacao, diagnostico FROM alta_medica"
                     " ORDER BY atendimento_id").fetchall()
    hist = sorted(cx.execute("SELECT chave_origem, coluna, valor_origem FROM historico_mescla_migracao").fetchall())
    return reg, hist


class UltimaVence(unittest.TestCase):
    def test_mapa(self):
        o = mapa.opcoes_destino([{"tabela": T, "coluna": "A", "destino": "d.a",
                                  "via": "adotar:a;ultima_vence:DATA_HORA_X"}])["d"]
        self.assertEqual((o["adotar"], o["ultima_vence"]), (["a"], "DATA_HORA_X"))
        self.assertIn("ultima_vence", carga_mapa._ADOTAR_FORA_DO_LOTE)  # linha a linha, nunca no bloco
        self.assertIsNone(sincronizar.alvo(mock.Mock(existente={T: {"101": (5,)}}), T, "101", DT,
                                           {"adotar": ["a"], "ultima_vence": "X"}))  # refazer: a ordem decide

    def test_ordem(self):
        o = carga_mapa._ordem_versao
        self.assertLess(o(None, "102"), o(D(2020, 1, 1), "101"))       # sem data antes de qualquer data
        self.assertLess(o(None, "99"), o(None, "101"))                 # empate: a chave numérica como número
        self.assertLess(o(D(2026, 1, 3), "999"), o(D(2026, 1, 3, 0, 0, 1), "1"))

    def test_ultima_vence_em_qualquer_ordem_e_repetir_da_igual(self):
        esperado = None
        for ordem in itertools.permutations(["101", "102", "103", "99"]):
            c, cx = motor()
            passar(c, ordem[:2])  # duas "faixas" com as versões repartidas
            passar(c, ordem[2:])
            r = retrato(cx)
            if esperado is None:
                esperado = r
            self.assertEqual(r, esperado, ordem)
            self.assertEqual({k for _t, k, regra, _g in c.pends if regra == "mescla_conflito_origem_guardada"},
                             {"101", "102"}, ordem)
            passar(c, list(reversed(ordem)))  # a carga de novo: nada muda
            self.assertEqual(retrato(cx), esperado, ordem)
        reg, hist = esperado
        self.assertEqual(reg, [(7, D(2026, 1, 3, 9), "c", None), (8, D(2026, 1, 1, 10), "a", None)])
        self.assertEqual([(k, col) for k, col, _x in hist],
                         [("101", "observacao"), ("101", "prevista_para"),
                          ("102", "diagnostico"), ("102", "prevista_para")])
        self.assertEqual(dict(((k, col), x) for k, col, x in hist)[("102", "diagnostico")], "d2")

    def test_registro_que_ja_existia_fica_na_mescla(self):
        c, cx = motor()
        cx.execute("INSERT INTO alta_medica (atendimento_id, observacao, origem) VALUES (7, 'do hospital', 'sistema')")
        with mock.patch.object(carga_mapa.CargaMapa, "_mesclar") as m:
            passar(c, ["103"])
        m.assert_called_once()
        self.assertEqual(cx.execute("SELECT observacao FROM alta_medica").fetchall(), [("do hospital",)])


    def test_diferencial_em_registro_anterior_a_j14_nao_apaga_o_legado_nem_vence_sem_comparar(self):
        """J-16: registro carregado antes da J-14 (mescla antiga: sem versões registradas, histórico legado da 102).
        O diferencial relê só a versão B (102, mais antiga): A (103, vigente e mais nova pela data da origem) continua,
        e o histórico legado fica intacto. Relida a 103 depois (vence), o vigente anterior vai para o histórico."""
        c, cx = motor()
        cx.execute("ATTACH ':memory:' AS ctl")
        cx.execute("CREATE TABLE ctl.conector_origem (tabela_origem TEXT, chave_original TEXT, entidade_destino TEXT,"
                   " id_destino INT, excluido_em TEXT)")
        cx.execute("INSERT INTO alta_medica (atendimento_id, prevista_para, observacao, diagnostico) VALUES"
                   " (7, '2026-01-03 09:00:00.000000', 'c', 'd2')")  # a 103 completada pela 102 (regra antiga)
        rid = cx.execute("SELECT id FROM alta_medica").fetchone()[0]
        cx.executemany("INSERT INTO ctl.conector_origem (tabela_origem, chave_original, entidade_destino, id_destino) VALUES (?, ?, ?, ?)",
                       [(T, k, DT, rid) for k in ("101", "102", "103")])
        cx.execute("INSERT INTO historico_mescla_migracao (tabela_destino, registro_id, coluna, valor_origem,"
                   " tabela_origem, chave_origem, criado_em) VALUES (?, ?, 'prevista_para', 'legado', ?, '102', 'x')",
                   (DT, rid, T))
        c.ctl = "ctl"
        c._origem_pai = {(T, "DATA_ALTA"): {k: d for k, (d, _v) in VERSOES.items()}}
        op = mapa.opcoes_destino([{"tabela": T, "coluna": "ID", "destino": DT + ".atendimento_id",
                                   "via": "adotar:atendimento_id;ultima_vence:DATA_ALTA"}])[DT]

        def reler(k):
            data, vals = VERSOES[k]
            c._linha = (T, k)
            c._gravar_ou_adotar(DT, dict(vals, atendimento_id=7), op["adotar"], nulo=op["adotar_nulo"],
                                ultima=carga_mapa._ordem_versao(data, k), ordem_col=op["ultima_vence"])

        reg0 = cx.execute("SELECT prevista_para, observacao, diagnostico FROM alta_medica").fetchall()
        reler("102")
        self.assertEqual(cx.execute("SELECT prevista_para, observacao, diagnostico FROM alta_medica").fetchall(), reg0)
        hist = dict(((k, col), x) for k, col, x in retrato(cx)[1])
        self.assertEqual(hist[("102", "prevista_para")], "legado")  # o legado nunca é apagado
        self.assertEqual(sorted(cx.execute("SELECT chave_origem, preenchidas IS NULL FROM versao_mescla_migracao")),
                         [("101", 1), ("102", 0), ("103", 0)])  # vigente registrada, a outra sem colunas conhecidas
        reler("103")  # a vigente relida (a mais nova): vence; o 'd2' que a mescla antiga deixou fica guardado
        reg, hist = retrato(cx)
        self.assertEqual(reg, [(7, D(2026, 1, 3, 9), "c", None)])
        hist = dict(((k, col), x) for k, col, x in hist)
        self.assertEqual(hist[("102", "prevista_para")], "legado")
        self.assertIn("d2", [x for (_k, col), x in hist.items() if col == "diagnostico"])


if __name__ == "__main__":
    unittest.main()
