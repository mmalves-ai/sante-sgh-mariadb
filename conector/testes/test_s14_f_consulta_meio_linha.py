"""S14-F: queda do Sincronizar na GECTRVMM (exec 108, `GravadorFalhou ... IndexError` em `_linha_adiada`).

Causa: no Sincronizar, a linha de movimento_lote regravada em bloco (ESC-C, `_adiar_linha`) cujo registro tem parcelas
consulta as outras parcelas pelo controle (`_soma_das_variantes` -> `_parcelas_rids`/`_parcelas_outras` -> `_todas` ->
`_c`) no meio do `fazer()`. O `_c` esvaziava a fila INTEIRA, inclusive a linha em montagem; a inserção seguinte dela
(`_fila[-1]`) dava IndexError e o `except` repetia no `pop`. Só agora: a coluna nova da S14-A2 (L7-05.tsv) mudou o plano
e o Sincronizar regravou ~100 mil linhas da GECTRVMM pelo bloco.

Pelo COMPORTAMENTO do motor (CargaMapa real sobre SQLite: `_linha_adiada`, `_inserir`, `_registrar`, `_esvaziar`,
`_gravar_recs`, `_soma_das_variantes` com o controle), a consulta no meio da linha grava só as linhas ANTERIORES do
bloco (e as vê), a linha em montagem segue na fila com os ids reservados, e a memória (de-para, pendências, contadores)
de uma linha anterior recusada pela restrição e da própria linha em montagem é desfeita só no que é dela. A soma das
parcelas é a soma da origem (nunca a quantidade já gravada somada de novo)."""
import decimal
import re
import sqlite3
import unittest
from unittest import mock

import pymysql

from sante_conector import carga_mapa

T, DT = "GECTRVMM", "movimento_lote"
H = b"\x01" * 32
OP = {"somar_chave": ["movimento_estoque_id", "lote_insumo_id"], "somar": ["quantidade"],
      "somar_fonte": {"quantidade": ("QTDE", "decimal")}}
sqlite3.register_adapter(decimal.Decimal, str)


class _Cur:
    def __init__(self, cx):
        self.c = cx.cursor()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        if sql.startswith("SELECT GREATEST("):  # o próximo id (sem information_schema no SQLite)
            sql, args = "SELECT COALESCE(MAX(id), 0) + 1 FROM `%s`" % re.search(r"FROM `(\w+)`$", sql).group(1), ()
        try:
            self.c.execute(sql.replace("%s", "?").replace("UTC_TIMESTAMP(3)", "'agora'"), tuple(args))
        except sqlite3.IntegrityError as e:  # a CHECK do destino, como o MariaDB (4025)
            raise pymysql.err.IntegrityError(4025, str(e))

    def fetchall(self):
        return self.c.fetchall()

    def fetchone(self):
        return self.c.fetchone()


def _motor():
    cx = sqlite3.connect(":memory:", isolation_level=None)
    cx.executescript("""
        CREATE TABLE movimento_lote (id INTEGER PRIMARY KEY, movimento_estoque_id INT, lote_insumo_id INT,
            quantidade NUMERIC CHECK (quantidade > 0), origem TEXT DEFAULT 'migracao', criado_em TEXT);
        ATTACH ':memory:' AS ctl;
        CREATE TABLE ctl.conector_origem (tabela_origem TEXT, chave_original TEXT, entidade_destino TEXT,
            id_destino INT, hash_linha BLOB, hash_destino BLOB, regra_recusa TEXT, gravidade_recusa TEXT,
            imagem_id TEXT, criado_em TEXT, excluido_em TEXT, PRIMARY KEY (tabela_origem, chave_original));
        INSERT INTO movimento_lote (id, movimento_estoque_id, lote_insumo_id, quantidade) VALUES (1, 10, 7, 5);
        INSERT INTO ctl.conector_origem (tabela_origem, chave_original, entidade_destino, id_destino)
            VALUES ('GECTRVMM', 'a', 'movimento_lote', 1), ('GECTRVMM', 'b', 'movimento_lote', 1);""")
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"cont": {"recusas_por_restricao": 0, "x": 0}, "_fila": [], "_esvaziando": False,
                       "_adiando": False, "cr": mock.Mock(cursor=lambda *a: _Cur(cx)), "pend": [], "_diario": [],
                       "_buf": [], "origem": {}, "adiadas": [], "_filho_pai": {}, "_prox_id": {}, "img": None,
                       "ctl": "ctl", "prop": mock.Mock(), "_rl": None, "_rl_rid": None, "_rl_cache": {},
                       "recusas": [], "_faixa_lim": None, "_faixa_dts": (), "sinc_res": {"atualizadas": 0},
                       "existente": {T: {"a": (1, b"\x00" * 32, None, None, None),
                                         "b": (1, b"\x00" * 32, None, None, None)}},
                       # as parcelas na origem (a releitura filtrada pelas chaves já feita): a = 2, b = 3
                       "_parcelas_lidas": {(T, ("QTDE",)): {"a": {"QTDE": decimal.Decimal(2)},
                                                            "b": {"QTDE": decimal.Decimal(3)}}}})
    c._nome_ent = lambda t, dt: dt
    c._sql_reg = lambda: ("INSERT OR REPLACE INTO ctl.conector_origem (tabela_origem, chave_original, entidade_destino,"
                          " id_destino, hash_linha, hash_destino, regra_recusa, gravidade_recusa, imagem_id, criado_em)"
                          " VALUES ", "(%s,%s,%s,%s,%s,%s,%s,%s,%s,'agora')", "")

    def pendencia(t, k, regra, grav, *a, **kw):
        c.pend.append((k, regra))
        c._buf.append((t, k, regra))
        c.cont["x"] += 1

    def recusar(t, k, ent, h, regra, grav, det=None):
        c.recusas.append((k, regra))
        c.existente[t][k] = (None, h, None, regra, grav)  # como o `_registrar` da recusa (fora do bloco)
        pendencia(t, k, regra, grav)
    c._pendencia, c._recusar = pendencia, recusar
    return c, cx


def _linha(c, k, *qts, meio=None):
    """Linha nova adiada: inserções de movimento_lote (uma por quantidade), `meio` entre a 1ª e as outras."""
    def fazer():
        c._pendencia(T, k, "aviso_" + k, "baixa")
        rid = c._inserir(DT, {"movimento_estoque_id": 20, "lote_insumo_id": len(c._diario), "quantidade": qts[0]})
        r = meio() if meio else None
        for q in qts[1:]:
            c._inserir(DT, {"movimento_estoque_id": 21, "lote_insumo_id": 9, "quantidade": q})
        c._registrar(T, k, DT, rid, H)
        return [rid], r
    return c._linha_adiada(T, k, DT, H, fazer)


def _soma_da_parcela_a(c):
    """O caminho da GECTRVMM no Sincronizar: a parcela `a` (valor novo 6) do registro 1 refaz a soma pelo controle."""
    return c._soma_das_variantes(T, "a", DT, OP, {"quantidade": decimal.Decimal(6)}, 1, principal=())


class ConsultaNoMeioDaLinhaAdiada(unittest.TestCase):
    def test_grava_so_as_anteriores_e_a_linha_segue(self):
        c, cx = _motor()
        _linha(c, "c", 4)
        _linha(c, "d", -1)  # CHECK (4025): recusada na consulta do meio da linha seguinte
        (ids, v) = _linha(c, "e", 1, 2, meio=lambda: _soma_da_parcela_a(c))
        self.assertEqual(v["quantidade"], decimal.Decimal(9))  # 6 (nova) + 3 (b): nunca 5 + 6, nem 2 de novo
        self.assertEqual(len(c._fila), 1)  # só a linha em montagem ficou na fila
        self.assertEqual(c.recusas, [("d", "restricao_destino_4025")])  # já na consulta do meio
        c._esvaziar()
        self.assertEqual(cx.execute("SELECT id, quantidade FROM movimento_lote ORDER BY id").fetchall(),
                         [(1, 5), (2, 4), (4, 1), (5, 2)])  # ids de "e" reservados antes e depois da consulta
        self.assertEqual(ids, [4])
        self.assertEqual(sorted(r[0] for r in cx.execute("SELECT chave_original FROM ctl.conector_origem")),
                         ["a", "b", "c", "e"])
        self.assertEqual(c.existente[T]["d"][0::3], (None, "restricao_destino_4025"))
        self.assertEqual(c.existente[T]["e"][0], 4)
        self.assertEqual(c.pend, [("c", "aviso_c"), ("d", "restricao_destino_4025"), ("e", "aviso_e"),
                                  ("a", "parcelas_somadas_no_registro")])
        self.assertEqual(len(c._buf), 4)
        self.assertEqual((c.cont["x"], c.cont["recusas_por_restricao"]), (4, 1))

    def test_linha_em_montagem_recusada_depois_desfaz_so_o_dela(self):
        c, cx = _motor()
        _linha(c, "c", 4)
        _linha(c, "d", -1)
        _linha(c, "e", 1, -2, meio=lambda: _soma_da_parcela_a(c))  # a 2ª inserção de "e" fere a CHECK no fim
        c._esvaziar()
        self.assertEqual(c.recusas, [("d", "restricao_destino_4025"), ("e", "restricao_destino_4025")])
        self.assertEqual(cx.execute("SELECT id FROM movimento_lote ORDER BY id").fetchall(), [(1,), (2,)])
        self.assertEqual({k: x[0] for k, x in c.existente[T].items()}, {"a": 1, "b": 1, "c": 2, "d": None, "e": None})
        # o aviso de "e" e a pendência da soma (da linha em montagem) saem com ela; a recusa de "d" fica
        self.assertEqual(c.pend, [("c", "aviso_c"), ("d", "restricao_destino_4025"), ("e", "restricao_destino_4025")])
        self.assertEqual((c.cont["x"], c.cont["recusas_por_restricao"]), (3, 2))

    def test_erro_da_linha_nao_vira_indexerror(self):
        c, _cx = _motor()

        def fazer():
            c._fila.clear()  # a fila esvaziada por outro caminho: o erro da linha sobe como é
            raise ValueError("erro da linha")
        with self.assertRaises(ValueError):
            c._linha_adiada(T, "z", DT, H, fazer)


if __name__ == "__main__":
    unittest.main()
