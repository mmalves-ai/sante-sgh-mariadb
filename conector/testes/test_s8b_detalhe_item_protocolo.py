"""S8-B (sobras-876, 09/12/2026), pelo COMPORTAMENTO do motor com o plano real (L6-13) e dados falsos:
- a faixa de glicemia repetida (mesmo item e mesmo início; na ProntoCardio 28, todas gêmeas exatas de uma faixa anterior)
  ADOTA a faixa já gravada (um registro, nunca 1062); faixa de outro início grava a sua;
- os detalhes do item de PROTOCOLO (solução, componentes da solução, velocidade por etapa, escala de glicemia,
  condição se necessário) seguem o pai desviado para as tabelas do protocolo (pai_desviado), em vez de pai_pendente;
- a migração é idempotente e cria as tabelas do protocolo."""
import os
import sqlite3
import unittest
from unittest import mock

try:
    from testes.test_j14_alta_ultima import _Cur
    from testes.test_j2b_componente_protocolo import _Motor, _pend
except ImportError:
    from test_j14_alta_ultima import _Cur
    from test_j2b_componente_protocolo import _Motor, _pend
from sante_conector import carga_mapa, mapa

PROT = "protocolo_prescricao_item"
# tabela -> (principal, coluna do pai no principal, destino alternativo, tabela do pai, coluna da origem, coluna de ligação)
FILHOS = {
    "PRPRESCSOL": ("prescricao_item_solucao", "prescricao_item_id", PROT, "PRLANGERAL", "ID_PRLANGERAL", "id"),
    "PRITENSESQ": ("prescricao_item_solucao_etapa", "prescricao_item_solucao_id", PROT + "_componente", "PRPRESCSOL",
                   "ID_PRPRESCSOL", "protocolo_prescricao_item_id"),
    "PRVELOCINFUSAO": ("prescricao_item_velocidade", "prescricao_item_solucao_id", PROT + "_velocidade", "PRPRESCSOL",
                       "ID_PRPRESCSOL", "protocolo_prescricao_item_id"),
    "PRITENSGLICEMIA": ("prescricao_item_glicemia", "prescricao_item_id", PROT + "_glicemia", "PRPRESCPROCED",
                        "ID_PRPRESCPROCED", "protocolo_prescricao_item_id"),
    "PRSENECESSARIO_PRPRESCMED": ("prescricao_item_se_necessario", "prescricao_item_id", PROT + "_se_necessario",
                                  "PRPRESCMED", "ID_PRPRESCMED", "protocolo_prescricao_item_id"),
}
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MIG = "db/migracoes/06_PEP/99zz_s8b_detalhe_item_protocolo_tabelas.sql"
_PLANO = {}


def _plano():
    if not _PLANO:
        _PLANO.update({p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(FILHOS))})
    return _PLANO


class DetalheDoItemDeProtocolo(unittest.TestCase):
    def test_declarado(self):
        for t, (dt, dc, alt, ref, _, liga) in FILHOS.items():
            p = _plano()[t]
            self.assertEqual(p["destinos"][0], dt, t)
            self.assertEqual(p["opcoes"][dt]["senao_destino"], {"destino": alt, "coluna": dc}, t)
            c = [c for c in p["colunas"][alt] if c["destino"] == liga]
            self.assertEqual([x["referencia"] for x in c], [ref], t)
            if alt != PROT:
                self.assertEqual(c[0]["pai_em"], PROT, t)
            else:
                self.assertTrue(p["opcoes"][alt]["complementa"], t)

    def _ref(self, p, d, c, ref, nome, cpai, m):
        m._sd_cols = frozenset((x, o["senao_destino"]["coluna"]) for x, o in p["opcoes"].items()
                               if (o or {}).get("senao_destino"))
        m._pai_em = {(x, k["destino"]): k["pai_em"] for x in p["destinos"] for k in p["colunas"][x] if k.get("pai_em")}
        m._col_atual = (d, c, nome, cpai, False)
        return m._referencia_chave(p["tabela"], "1", nome, ref, cpai)

    def test_referencia_pelo_motor(self):
        for t, (dt, dc, alt, ref, nome, liga) in FILHOS.items():
            p = _plano()[t]
            ex = {ref: {"70": (900, b"", b"", None, None), "71": (41, b"", b"", None, None),
                        "72": (None, b"", b"", "regra_qualquer", "media")}}
            m = _Motor(ex, {ref: {"70": PROT}})
            self.assertEqual(self._ref(p, dt, dc, ref, nome, "70", m), (None, "pai_desviado", "baixa"), t)
            if alt != PROT:
                self.assertEqual(self._ref(p, alt, liga, ref, nome, "70", m), (900, None, None), t)
            self.assertEqual(self._ref(p, dt, dc, ref, nome, "71", m), (41, None, None), t)   # prescrição: como antes
            self.assertEqual(self._ref(p, dt, dc, ref, nome, "72", m), (None, "pai_pendente", "media"), t)

    def test_destino_pelo_motor(self):
        for t, (dt, dc, alt, _, _, _) in FILHOS.items():
            p = _plano()[t]
            dts = p["destinos"]
            v = {d: [("", {"x": 1})] for d in dts}
            c = {d: [([], [])] for d in dts}
            v[dt][0][1][dc] = None
            pend = [_pend("pai_desviado", dt, dc)]
            self.assertEqual(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, pend, None), (dt, alt), t)
            self.assertEqual(v[dt], [], t)
            self.assertTrue(v[alt], t)
            v = {d: [("", {"x": 1})] for d in dts}
            v[dt][0][1][dc] = 41
            self.assertIsNone(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, [], None), t)


class _CurSqlite(_Cur):
    """O `ON DUPLICATE KEY UPDATE` do MariaDB vira o `ON CONFLICT DO NOTHING` do SQLite (só o histórico usa)."""
    def execute(self, sql, args=()):
        i = sql.find(" ON DUPLICATE KEY UPDATE")
        if i >= 0:
            sql, args = sql[:i] + " ON CONFLICT DO NOTHING", tuple(args)[:sql[:i].count("%s")]
        return super().execute(sql, args)


def _motor_glicemia():
    cx = sqlite3.connect(":memory:")
    cx.executescript("""CREATE TABLE prescricao_item_glicemia (id INTEGER PRIMARY KEY, prescricao_item_id INT,
        sequencia INT, glicemia_minima INT, glicemia_maxima INT, dose NUMERIC, origem TEXT DEFAULT 'migracao',
        UNIQUE (prescricao_item_id, glicemia_minima));
        CREATE TABLE historico_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            coluna TEXT, valor_origem TEXT, tabela_origem TEXT, chave_origem TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, coluna, tabela_origem, chave_origem));""")
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"cont": {}, "_criadas": {"historico_mescla_migracao"}, "_fila": None, "_esvaziando": False,
                       "cr": mock.Mock(cursor=lambda: _CurSqlite(cx)), "pends": []})
    c._info = lambda dt: {"origem": (True,)}
    c._pendencia = lambda t, k, regra, grav, *a, **kw: c.pends.append((t, k, regra, grav))

    def inserir(dt, v):
        cur = cx.cursor()
        cur.execute("INSERT INTO %s (%s) VALUES (%s)" % (dt, ", ".join(v), ", ".join("?" * len(v))), list(v.values()))
        return cur.lastrowid
    c._inserir = inserir
    return c, cx


class FaixaRepetidaAdota(unittest.TestCase):
    def test_plano_adota_pelo_item_e_inicio(self):
        op = _plano()["PRITENSGLICEMIA"]["opcoes"]["prescricao_item_glicemia"]
        self.assertEqual(op["adotar"], ["prescricao_item_id", "glicemia_minima"])

    def test_gemea_exata_adota_e_outra_faixa_grava(self):
        op = _plano()["PRITENSGLICEMIA"]["opcoes"]["prescricao_item_glicemia"]
        c, cx = _motor_glicemia()
        ids = []
        for k, (seq, mn, mx, dose) in ((10, (1, 70, 150, 2)), (11, (2, 151, None, 4)), (12, (3, 70, 150, 2))):
            c._linha = ("PRITENSGLICEMIA", str(k))
            v = {"prescricao_item_id": 1, "sequencia": seq, "glicemia_minima": mn, "glicemia_maxima": mx, "dose": dose}
            ids.append(c._gravar_ou_adotar("prescricao_item_glicemia", v, op["adotar"])[0])
        self.assertEqual(ids[0], ids[2])                               # a gêmea (chave mais nova) adota a faixa
        self.assertNotEqual(ids[0], ids[1])
        self.assertEqual(cx.execute("SELECT COUNT(*) FROM prescricao_item_glicemia").fetchone()[0], 2)
        # só a ordem da faixa difere (a gêmea vem depois no #seq): guardada no histórico da mescla, nada se perde
        self.assertEqual(cx.execute("SELECT chave_origem, coluna FROM historico_mescla_migracao").fetchall(),
                         [("12", "sequencia")])


class Migracao(unittest.TestCase):
    def test_idempotente_e_tabelas(self):
        with open(os.path.join(RAIZ, MIG), encoding="utf-8") as f:
            sql = f.read()
        for t in ("velocidade", "glicemia", "se_necessario"):
            self.assertIn("CREATE TABLE IF NOT EXISTS %s_%s (" % (PROT, t), sql)
        self.assertNotIn("CREATE TABLE %s" % PROT, sql.replace("IF NOT EXISTS ", "X"))
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_protocolo_prescricao_item_componente_tipo", sql)
        self.assertIn("'componente_solucao'", sql)
        self.assertNotIn("TRIGGER", sql.upper())


if __name__ == "__main__":
    unittest.main()
