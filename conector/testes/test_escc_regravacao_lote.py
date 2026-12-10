"""ESC-C: regravação em bloco quando o mapa muda (horario_administracao, PRCHKGERAL: 6,28 M linhas a ~350/s na exec 80,
cada linha alterada pela adoção com `ultima_vence:` uma a uma, ~10 idas ao banco por linha).

Pelo COMPORTAMENTO do motor (CargaMapa sobre SQLite, dados falsos), a regravação em bloco tem o MESMO efeito da linha a
linha: mesmas colunas do registro, mesma versão registrada (`versao_mescla_migracao`), nenhum histórico, mesmo resumo do
destino (relido depois do UPDATE) no controle, no de-para e no resumo da origem. A linha que exige decisão (duas versões,
histórico, chave de adoção mudada ou repetida, registro não criado pela migração, valor de tipo desconhecido) segue linha
a linha. A restrição do destino no bloco desfaz só a linha, como a linha a linha. Micro-benchmark sem banco: idas ao
banco por linha e custo do motor. O teste com MariaDB (`CONECTOR_TESTE_MARIADB=1`) mede linhas/s (meta >= 5.000)."""
import datetime
import decimal
import hashlib
import os
import sqlite3
import time
import unittest
from unittest import mock

import pymysql

from sante_conector import carga_mapa, mapa

T, DT, EV = "PRCHKGERAL", "horario_administracao", "horario_administracao_evento"
COMP = ("prescricao_item_material_id", "prescricao_item_medicamento_id", "prescricao_item_solucao_etapa_id",
        "prescricao_item_glicemia_id", "prescricao_item_procedimento_id", "prescricao_item_dieta_id",
        "prescricao_item_ventilacao_id", "prescricao_item_hemocomponente_id")
ADOTAR = ("prescricao_item_id", "previsto_em") + COMP
NOMES = ("prescricao_item_id", "previsto_em") + COMP + ("quantidade_administrada", "justificativa")
H = b"\x01" * 32
_PLANO = {}
sqlite3.register_adapter(decimal.Decimal, str)  # o decimal como o MariaDB recebe (texto exato)


def _plano():
    if not _PLANO:
        _PLANO.update(carga_mapa.planejar(mapa.carregar_execucao(), {T})[0])
    return _PLANO


class _Cur:
    def __init__(self, cx, log):
        self.c, self.log = cx.cursor(), log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.log.append(sql.split(" ", 1)[0])
        try:
            self.c.execute(sql.replace("%s", "?").replace("UTC_TIMESTAMP(3)", "'agora'").replace("<=>", " IS "),
                           tuple(args))
        except sqlite3.IntegrityError as e:  # a CHECK do destino, como o MariaDB (4025)
            raise pymysql.err.IntegrityError(4025, str(e))

    def fetchall(self):
        return self.c.fetchall()

    def fetchone(self):
        return self.c.fetchone()

    @property
    def lastrowid(self):
        return self.c.lastrowid


def _motor(n=20):
    cx = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES, isolation_level=None)
    cx.executescript("""
        CREATE TABLE horario_administracao (id INTEGER PRIMARY KEY, prescricao_item_id INT, previsto_em TIMESTAMP,
            %s, quantidade_administrada INT CHECK (quantidade_administrada IS NULL OR quantidade_administrada >= 0),
            justificativa TEXT, origem TEXT DEFAULT 'migracao', criado_em TEXT);
        CREATE TABLE historico_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            coluna TEXT, valor_origem TEXT, tabela_origem TEXT, chave_origem TEXT, criado_em TEXT);
        CREATE TABLE versao_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            tabela_origem TEXT, chave_origem TEXT, ordem TEXT, preenchidas TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, tabela_origem, chave_origem));
        CREATE TABLE horario_administracao_evento (id INTEGER PRIMARY KEY, horario_administracao_id INT,
            evento TEXT, versao INT NOT NULL DEFAULT 1, alterado_em TEXT);
        ATTACH ':memory:' AS ctl;
        CREATE TABLE ctl.reg (tab TEXT, chave TEXT, ent TEXT, id INT, h BLOB, hd BLOB, regra TEXT, grav TEXT,
            img TEXT, criado_em TEXT, PRIMARY KEY (tab, chave));""" % ", ".join("%s INT" % c for c in COMP))
    log = []
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"cont": {"recusas_por_restricao": 0}, "_criadas": {"historico_mescla_migracao",
                                                                          "versao_mescla_migracao"},
                       "_fila": [], "_esvaziando": False, "_adiando": False, "cr": mock.Mock(cursor=lambda *a: _Cur(cx, log)),
                       "pend": [], "_diario": [], "_buf": [], "origem": {}, "adiadas": [], "_filho_pai": {},
                       "_prox_id": {}, "existente": {T: {}}, "img": None, "ctl": "ctl", "prop": mock.Mock(),
                       "_rl_rid": None, "_rl_cache": {}, "pends": [], "recusas": []})
    c._rl = (T, DT, ADOTAR, frozenset(COMP), ("ID",), (EV,), True)
    c._info = lambda dt: {"origem": (True,), "versao": (True,), "alterado_em": (True,)}
    c.sinc_res = {"atualizadas": 0}
    c._faixa_lim, c._faixa_dts = None, ()
    c._pendencia = lambda t, k, regra, grav, *a, **kw: c.pends.append((t, k, regra))
    c._sql_reg = lambda: ("INSERT OR REPLACE INTO ctl.reg VALUES ", "(%s,%s,%s,%s,%s,%s,%s,%s,%s,'agora')", "")
    c._recusar = lambda t, k, ent, h, regra, grav, det=None: c.recusas.append((k, regra))
    base = datetime.datetime(2026, 1, 1, 8, 0, 0)
    for i in range(1, n + 1):  # registro i criado pela migração, só com a versão da chave i
        cx.execute("INSERT INTO horario_administracao (id, prescricao_item_id, previsto_em,"
                   " prescricao_item_medicamento_id, quantidade_administrada) VALUES (?,?,?,?,?)", (i, i, base, 5, 1))
        cx.execute("INSERT INTO versao_mescla_migracao (tabela_destino, registro_id, tabela_origem, chave_origem,"
                   " ordem, preenchidas, criado_em) VALUES (?,?,?,?,?,?,'antes')",
                   (DT, i, T, str(i), carga_mapa._ordem_versao(i, str(i)), "quantidade_administrada"))
        c.existente[T][str(i)] = (i, b"\x00" * 32, b"\x02" * 32, None, None)
        if i % 2:  # o evento do horário (secundário), registrado `chave/destino`
            cx.execute("INSERT INTO horario_administracao_evento (id, horario_administracao_id, evento) VALUES (?,?,?)",
                       (100 + i, i, "A"))
            c.existente[T]["%d/%s" % (i, EV)] = (100 + i, b"\x00" * 32, b"\x03" * 32, None, None)
    return c, cx, log


def _v(i, qt=3, js="retificado", **kw):
    v = {"prescricao_item_id": i, "previsto_em": datetime.datetime(2026, 1, 1, 8, 0, 0),
         "quantidade_administrada": qt, "justificativa": js}
    v.update({x: (5 if x == "prescricao_item_medicamento_id" else None) for x in COMP})
    v.update(kw)
    return v


def _linha_a_linha(c, k, v):
    """O caminho de sempre de `gravar` (adoção com `ultima_vence:`, resumo relido do registro adotado)."""
    c._linha = (T, k)
    rid, adot = c._gravar_ou_adotar(DT, dict(v), ADOTAR, False, nulo=COMP, ultima=carga_mapa._ordem_versao(
        int(k), k), ordem_col="ID")
    cs = c._todas("SELECT %s FROM horario_administracao WHERE id=%%s" % ", ".join(NOMES), (rid,))[0]
    _evento(c, k, rid)
    return rid, hashlib.sha256("|".join(carga_mapa.canon(x) for x in cs).encode()).digest()


def _evento(c, k, rid):
    """O secundário de `gravar` no Sincronizar/regravação: o registrado `chave/destino` reaplicado no mesmo id."""
    e = c.existente[T].get("%s/%s" % (k, EV))
    if e is not None:
        carga_mapa.sincronizar_mod.atualizar(c, EV, e[0], {"horario_administracao_id": rid, "evento": "S"})


def _em_bloco(c, k, v, rid):
    """O caminho de `gravar` na linha decidida por `_rl_decidir` (adiada; resumo relido no bloco)."""
    def fazer():
        c._linha = (T, k)
        c._rl_rid = rid
        r, adot = c._gravar_ou_adotar(DT, dict(v), ADOTAR, False, nulo=COMP, ultima=carga_mapa._ordem_versao(
            int(k), k), ordem_col="ID")
        assert adot and c._rl_rid is None
        _evento(c, k, r)
        c._registrar(T, k, DT, r, H, carga_mapa._HD_RELER)
        c._fila[-1].setdefault("reler", []).append((DT, r, NOMES, T, k, DT, DT, k, len(c._fila[-1]["reg"]) - 1))
        return [r]
    ant = c.existente[T][k]
    c._rl_bloco = True
    c._linha_adiada(T, k, DT, H, fazer)
    c._rl_bloco = False
    c.origem.setdefault(DT, {})[k] = carga_mapa._HD_RELER.hex()
    c._fila[-1]["origem"] = [(DT, k)]
    c._fila[-1]["ao_falhar"] = lambda: c.recusas.append((k, "ao_falhar", ant))


def _estado(cx):
    return (cx.execute("SELECT * FROM horario_administracao ORDER BY id").fetchall(),
            cx.execute("SELECT * FROM horario_administracao_evento ORDER BY id").fetchall(),
            cx.execute("SELECT tabela_destino, registro_id, tabela_origem, chave_origem, ordem, preenchidas"
                       " FROM versao_mescla_migracao ORDER BY 2, 4").fetchall(),
            cx.execute("SELECT * FROM historico_mescla_migracao ORDER BY id").fetchall())


class RegravacaoEmBloco(unittest.TestCase):
    def test_plano_real_do_horario_vai_ao_bloco(self):
        p = _plano()
        c, _cx, _ = _motor(1)
        c._rl_preparar(p, True)
        self.assertEqual(c._rl[:2], (T, DT))
        self.assertEqual(c._rl[5], (EV,))
        self.assertEqual(sorted(c._rl[2]), sorted(ADOTAR))
        c._rl_preparar(p, False)  # carga sem regravação: nada muda
        self.assertIsNone(c._rl)
        with mock.patch.dict(os.environ, {"CONECTOR_REGRAVAR_LINHA": "1"}):
            c._rl_preparar(p, True)
        self.assertIsNone(c._rl)

    def _massa(self, c, cx):
        """Casos que exigem decisão por linha (todos linha a linha) e o novo valor de cada chave."""
        base = datetime.datetime(2026, 1, 1, 8, 0, 0)
        cx.execute("INSERT INTO versao_mescla_migracao (tabela_destino, registro_id, tabela_origem, chave_origem, ordem,"
                   " preenchidas, criado_em) VALUES (?,?,?,?,?,?,'antes')", (DT, 2, T, "99", "x", ""))  # 2 versões
        cx.execute("INSERT INTO historico_mescla_migracao (tabela_destino, registro_id, coluna, valor_origem,"
                   " tabela_origem, chave_origem) VALUES (?,?,?,?,?,?)", (DT, 3, "justificativa", "a", T, "77"))
        cx.execute("INSERT INTO horario_administracao (id, prescricao_item_id, previsto_em,"
                   " prescricao_item_medicamento_id) VALUES (?,?,?,?)", (500, 5, base, 5))  # chave do 5 repetida
        cx.execute("UPDATE horario_administracao SET origem='cliente' WHERE id=6")
        novos = {str(i): _v(i, qt=i % 4, js=None if i % 3 else "retificado") for i in range(1, 21)}
        novos["6"] = _v(6, qt=1, js=None)                      # não criado pela migração: mescla (sem conflito)
        novos["4"] = _v(40)                                    # chave de adoção mudada: outro caminho
        novos["7"] = _v(7, qt=2.5)                             # ponto flutuante: linha a linha
        novos["8"] = _v(8, previsto_em="2026-01-01 08:00:00")  # data em texto: linha a linha
        novos["9"] = _v(9, quantidade_administrada=decimal.Decimal("2"))
        return novos, {"2", "3", "4", "5", "6", "7", "8"}

    def test_mesmo_efeito_da_linha_a_linha(self):
        ref, cxr, _ = _motor()
        lote, cxl, log = _motor()
        novos, decidir = self._massa(ref, cxr)
        self._massa(lote, cxl)
        hd_ref = {k: _linha_a_linha(ref, k, v)[1] for k, v in novos.items()}
        lote._rl_prefetch(list(novos))
        rec = set()
        for k, v in novos.items():
            rid = lote._rl_decidir(T, k, lote.existente[T][k], v, frozenset())
            if rid is None:
                rec.add(k)
                _linha_a_linha(lote, k, v)
                lote._rl_cache.clear()  # como o laço: gravação linha a linha invalida o lido em lote
            else:
                _em_bloco(lote, k, v, rid)
        lote._esvaziar()
        self.assertEqual(rec, decidir)
        self.assertEqual(lote.sinc_res, ref.sinc_res)
        self.assertEqual(_estado(cxl), _estado(cxr))
        regs = {k: (i, hd) for _t, k, _e, i, _h, hd, *_ in cxl.execute("SELECT * FROM ctl.reg").fetchall()}
        self.assertEqual(set(regs), set(novos) - decidir)
        for k, (i, hd) in regs.items():  # o resumo relido depois do UPDATE, no controle, no de-para e na origem
            self.assertEqual((i, hd), (int(k), hd_ref[k]), k)
            self.assertEqual(lote.existente[T][k][2], hd_ref[k])
            self.assertEqual(lote.origem[DT][k], hd_ref[k].hex())
        self.assertFalse(lote.recusas)

    def test_sem_decisao_previa_a_linha_nao_vai_ao_bloco(self):
        c, _cx, _ = _motor(2)
        pnul = frozenset({DT + ".prescricao_item_glicemia_id"})  # componente nulo por pendência (J-20): barrada
        self.assertIsNone(c._rl_decidir(T, "1", c.existente[T]["1"], _v(1), pnul))
        self.assertIsNone(c._rl_decidir(T, "1", (None, H, None, "r", "alta"), _v(1), frozenset()))
        self.assertEqual(c._rl_decidir(T, "2", c.existente[T]["2"], _v(2), frozenset()), 2)

    def test_restricao_no_bloco_desfaz_so_a_linha(self):
        c, cx, _ = _motor(20)
        antes = _estado(cx)
        for i in range(1, 21):
            k = str(i)
            v = _v(i, qt=-1 if i == 7 else 3)
            _em_bloco(c, k, v, c._rl_decidir(T, k, c.existente[T][k], v, frozenset()))
        ant7 = (7, b"\x00" * 32, b"\x02" * 32, None, None)
        c._esvaziar()
        depois = _estado(cx)
        self.assertEqual(depois[0][6], antes[0][6])  # o registro 7 fica como estava (versão também)
        self.assertEqual([r for r in depois[1] if r[0] == 107], [r for r in antes[1] if r[0] == 107])  # e o evento
        self.assertTrue(all(r[2] == "S" and r[3] == 2 for r in depois[1] if r[0] != 107))  # versão +1 nos outros
        self.assertIn((DT, 7, T, "7", carga_mapa._ordem_versao(7, "7"), "quantidade_administrada"), depois[2])
        self.assertEqual(c.sinc_res["atualizadas"], 9)  # 10 eventos, o do 7 desfeito
        self.assertTrue(all(r[COLQT] == 3 for r in depois[0] if r[0] != 7))
        self.assertEqual(c.recusas, [("7", "restricao_destino_4025"), ("7", "ao_falhar", ant7)])
        self.assertEqual(c.existente[T]["7"], ant7)  # memória desfeita
        self.assertNotIn("7", c.origem[DT])
        self.assertEqual(c.cont["recusas_por_restricao"], 1)
        c.prop.registrar.assert_not_called()  # a linha antiga fica: não propaga recusa aos filhos


COLQT = 2 + 1 + len(COMP)


class MicroBenchmark(unittest.TestCase):
    """Sem banco: idas ao banco por linha regravada (contadas no cursor) e linhas/s do motor só em Python."""

    def test_idas_ao_banco_e_custo_do_motor(self):
        n = 2000
        ref, _cxr, logr = _motor(n)
        lote, _cxl, logl = _motor(n)
        ks = [str(i) for i in range(1, n + 1)]
        for k in ks:
            _linha_a_linha(ref, k, _v(int(k)))
        lote._rl_prefetch(ks)
        for k in ks:
            _em_bloco(lote, k, _v(int(k)), lote._rl_decidir(T, k, lote.existente[T][k], _v(int(k)), frozenset()))
        lote._esvaziar()
        por_linha_ref, por_linha_lote = len(logr) / n, len(logl) / n
        print("\nESC-C idas ao banco por linha: linha a linha %.2f, em bloco %.3f" % (por_linha_ref, por_linha_lote))
        self.assertGreaterEqual(por_linha_ref, 8)
        self.assertLess(por_linha_lote, 0.1)

        # custo do motor sem banco: cursor que só aceita (o tempo é o do Python da regravação em bloco)
        class _Nulo:
            def __init__(self):
                self.rows = []

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args=()):
                self.rows = [(r, 1, datetime.datetime(2026, 1, 1, 8)) + (5,) * len(COMP) + (3, None)
                             for r in args] if sql.startswith("SELECT id,") else []

            def fetchall(self):
                return self.rows
        c, _cx, _ = _motor(1)
        c.cr = mock.Mock(cursor=lambda *a: _Nulo())
        m = 20000
        for i in range(1, m + 1):
            c.existente[T][str(i)] = (i, b"\x00" * 32, b"\x02" * 32, None, None)
        c._rl_cache = {i: (tuple(_v(i)[a] for a in ADOTAR), "migracao", 0, [(T, str(i), "o")], False)
                       for i in range(1, m + 1)}
        t0 = time.perf_counter()
        for i in range(1, m + 1):
            k = str(i)
            v = _v(i)
            _em_bloco(c, k, v, c._rl_decidir(T, k, c.existente[T][k], v, frozenset()))
            if i % carga_mapa.LOTE_COMMIT == 0:
                c._esvaziar()
        c._esvaziar()
        lps = m / (time.perf_counter() - t0)
        print("ESC-C motor sem banco: %.0f linhas/s" % lps)
        self.assertGreater(lps, 5000)


@unittest.skipUnless(os.environ.get("CONECTOR_TESTE_MARIADB") == "1", "teste com MariaDB: CONECTOR_TESTE_MARIADB=1")
class ComMariaDB(unittest.TestCase):
    """Escrito, não rodado nesta rodada: no banco de teste (conexão do conector, `banco.conectar`), regravação de
    20.000 horários pelo bloco e pela linha a linha, mesmo estado final e linhas/s do bloco >= 5.000."""

    def test_linhas_por_segundo_e_mesmo_estado(self):
        from sante_conector import banco
        n, res = 20000, {}
        for modo in ("linha", "bloco"):
            cx = banco.conectar(os.environ.get("CONECTOR_TESTE_BANCO", "conector_teste_escc"), autocommit=False)
            cur = cx.cursor()
            cur.execute("DROP TABLE IF EXISTS horario_administracao, versao_mescla_migracao, historico_mescla_migracao,"
                        " reg")
            cur.execute("CREATE TABLE horario_administracao (id BIGINT UNSIGNED PRIMARY KEY, prescricao_item_id BIGINT,"
                        " previsto_em DATETIME, %s, quantidade_administrada DECIMAL(12,3), justificativa VARCHAR(200),"
                        " origem VARCHAR(20) NOT NULL DEFAULT 'migracao', KEY ix_ad (prescricao_item_id, previsto_em))"
                        % ", ".join("%s BIGINT" % x for x in COMP))
            from sante_conector import continuidade
            cur.execute(continuidade.DDL_VERSAO_MESCLA)
            cur.execute(continuidade.DDL_MESCLA)
            cur.execute("CREATE TABLE reg (tab VARCHAR(63), chave VARCHAR(500), ent VARCHAR(64), id BIGINT, h BINARY(32),"
                        " hd BINARY(32), regra VARCHAR(80), grav VARCHAR(10), img BIGINT, criado_em DATETIME(3),"
                        " PRIMARY KEY (tab, chave))")
            base = datetime.datetime(2026, 1, 1, 8)
            cur.executemany("INSERT INTO horario_administracao (id, prescricao_item_id, previsto_em,"
                            " prescricao_item_medicamento_id, quantidade_administrada) VALUES (%s,%s,%s,5,1)",
                            [(i, i, base) for i in range(1, n + 1)])
            cur.executemany("INSERT INTO versao_mescla_migracao (tabela_destino, registro_id, tabela_origem,"
                            " chave_origem, ordem, preenchidas, criado_em) VALUES (%s,%s,%s,%s,%s,'',NOW(3))",
                            [(DT, i, T, str(i), carga_mapa._ordem_versao(i, str(i))) for i in range(1, n + 1)])
            cx.commit()
            c, _x, _ = _motor(0)
            c.cr = cx
            c._criadas = set()
            c._sql_reg = lambda: ("INSERT INTO reg VALUES ", "(%s,%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(3))",
                                  " ON DUPLICATE KEY UPDATE hd=VALUES(hd)")
            for i in range(1, n + 1):
                c.existente[T][str(i)] = (i, b"\x00" * 32, b"\x02" * 32, None, None)
            ks = [str(i) for i in range(1, n + 1)]
            t0 = time.perf_counter()
            for j, k in enumerate(ks):
                v = _v(int(k), qt=decimal.Decimal("3.5"))
                if modo == "linha":
                    _linha_a_linha(c, k, v)
                else:
                    if j % carga_mapa.depara_bloco.LOTE == 0:
                        c._rl_prefetch(ks[j:j + carga_mapa.depara_bloco.LOTE])
                    _em_bloco(c, k, v, c._rl_decidir(T, k, c.existente[T][k], v, frozenset()))
                if (j + 1) % carga_mapa.LOTE_COMMIT == 0:
                    c._esvaziar()
                    cx.commit()
            c._esvaziar()
            cx.commit()
            res[modo] = n / (time.perf_counter() - t0)
            cur.execute("SELECT * FROM horario_administracao ORDER BY id")
            h = cur.fetchall()
            cur.execute("SELECT registro_id, tabela_origem, chave_origem, ordem, preenchidas FROM"
                        " versao_mescla_migracao ORDER BY registro_id")
            res[modo + "_estado"] = (h, cur.fetchall())
            cx.close()
        print("\nESC-C MariaDB: linha a linha %.0f linhas/s, em bloco %.0f linhas/s" % (res["linha"], res["bloco"]))
        self.assertEqual(res["linha_estado"], res["bloco_estado"])
        self.assertGreaterEqual(res["bloco"], 5000)


if __name__ == "__main__":
    unittest.main()
