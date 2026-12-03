"""X-1: memória da tabela-pai grande DURANTE a tabela (ensaio 11: o gravador da TBCABTRILHA, 32,9 M linhas, crescia
~290 B por linha: ~91 B de `vistas[t]`, ~83 B do de-para `existente[t]`, ~52 B de `origem[ent]`; a soltura da V-1 só age
no fim da tabela e o contêiner passou de 20 GiB).

Correção (`CargaMapa._x1_podar`, depois de cada commit da tabela INTEIRA grande do gravador): `vistas[t]` e
`origem[ent]` vão ao disco por partes (`paralelo.CompactoPartes`) e o de-para da tabela passa a ser lido do banco
(`depara_bloco.DeParaBloco`), com o prefetch da própria chave por bloco (`_x1_chaves`, no `_d7_iter`).

Prova sem banco: o conector_origem é um sqlite em arquivo atrás de um cursor falso (as mesmas consultas do
`_registrar`, do `_depara_ler`, do `_depara_contar` e do `_depara_inteiro`). O caminho real é o do laço da tabela:
`_d7_iter` (prefetch), `_situacao`, `_registrar` / `_recusar` + `_prop_recusa`, `origem` e o `_commit` da CargaMapa.
- o privado do processo de 1 M a 3 M linhas novas cresce no máximo 40 B por linha (X1_LINHAS muda o N; com
  X1_MODO=memoria mede o caminho antigo, sem afirmar);
- conciliação (vistas, origem, recusadas, descartadas e filtradas), de-para relido pela filha, placar e o canal
  (pickle) dão o MESMO resultado que o caminho em memória;
- a própria chave vai ao banco por bloco (nenhuma consulta pontual por linha)."""
import os
import pickle
import re
import sqlite3
import tempfile
import types
import unittest
from unittest import mock

from sante_conector import carga, carga_mapa, depara_bloco, memoria, paralelo
from sante_conector.depara_compacto import ResumoOrigem, tabela
from sante_conector.pendencia import Propagador

N = int(os.environ.get("X1_LINHAS", "1000000"))
T, DT, ENT = "TPAI", "pai", "pai"
P = {"tabela": T, "destinos": [DT], "chave": ["ID"], "opcoes": {}}
H, HD = bytes(range(16)), bytes(range(32))
_INS = re.compile(r"INSERT INTO \S+\.conector_origem")


class _Cur:
    def __init__(self, con):
        self.con, self.res, self.lastrowid, self.rowcount, self._result = con, [], 0, 1, None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def close(self):
        pass

    def execute(self, sql, args=()):
        db, self.res = self.con.db, []
        if _INS.match(sql):
            tab, ch, ent, i, h, hd, r, g, _img = args
            db.execute("INSERT OR REPLACE INTO co VALUES (?,?,?,?,?,?,?)", (tab, ch, i, h, hd, r, g))
        elif "conector_origem FORCE INDEX" in sql:
            ks = list(args[1:])
            self.con.lotes.append(len(ks))
            self.res = db.execute("SELECT ch, i, h, hd, r, g FROM co WHERE tab=? AND ch IN (%s)"
                                  % ",".join("?" * len(ks)), [args[0]] + ks).fetchall()
        elif "SELECT COUNT(*)" in sql and "conector_origem" in sql:
            self.res = db.execute("SELECT COUNT(*) FROM co WHERE tab=?", (args[0],)).fetchall()
        elif sql.startswith("SELECT chave_original") and "conector_origem" in sql:
            self.res = db.execute("SELECT ch, i, h, hd, r, g FROM co WHERE tab=?", (args[0],))
        # o resto (pendência, agregadas): nada a guardar

    def executemany(self, sql, linhas):
        pass

    def fetchall(self):
        return list(self.res)

    def fetchone(self):
        r = self.fetchall()
        return r[0] if r else None

    def fetchmany(self, n):
        return self.res.fetchmany(n) if hasattr(self.res, "fetchmany") else []


class _Con:
    """conector_origem num sqlite em arquivo (fora da memória medida, cache de 2 MB)."""
    def __init__(self, pasta):
        self.db = sqlite3.connect(os.path.join(pasta, "co.db"), isolation_level=None)
        self.db.execute("PRAGMA journal_mode=OFF")
        self.db.execute("PRAGMA synchronous=OFF")
        self.db.execute("CREATE TABLE co (tab TEXT, ch TEXT, i INTEGER, h BLOB, hd BLOB, r TEXT, g TEXT,"
                        " PRIMARY KEY (tab, ch)) WITHOUT ROWID")
        self.db.execute("BEGIN")
        self.lotes = []

    def cursor(self, *a):
        return _Cur(self)

    def commit(self):
        self.db.execute("COMMIT")
        self.db.execute("BEGIN")

    def rollback(self):
        pass


class _Ex(dict):
    depara_bloco = True  # o `existente` do gravador (`paralelo._DeParaSobDemanda`)


class _Placar:
    pausa_pedida = False

    def __init__(self):
        self.t = {}

    def somar(self, d):
        for t, a in d["t"].items():
            self.t[t] = [x + y for x, y in zip(self.t.get(t, [0] * 7), a)]


def _cm(pasta, podar):
    cm = object.__new__(carga_mapa.CargaMapa)
    cm.cr, cm.ctl, cm.eid, cm.img = _Con(pasta), "`ctl`", 1, 1
    cm.pend, cm._buf, cm._diario, cm._reemitidas = [], [], [], {}
    cm.pend_dobradas, cm.cont = {}, {"puladas_iguais": 0}
    cm.placar, cm.progresso = _Placar(), carga.Batimento(lambda pct, etapa: None)
    cm.existente, cm.vistas, cm.origem, cm.aguardam = _Ex(), {}, {}, {}
    cm.prop, cm._adiando, cm._fila, cm._esvaziando = Propagador(), False, [], False
    cm.sinc, cm._excluidas = False, {}
    cm.ent, cm.usadas = {(T, DT): ENT}, {ENT}
    cm.existente[T] = carga.DePara()
    cm._tab_atual = T
    cm._x1_grande = P if podar else None
    cm._d7_refs = None
    return cm


def _carregar(cm, ini, fim, lote=2000):
    """O laço da tabela: prefetch do bloco, commit entre linhas, situação, gravação (1 em 10 recusada pelo filtro do
    mapa, 1 em 37 por outra regra) e o resumo da origem."""
    n = 0
    for (i,) in cm._d7_iter(T, ["ID"], ((i,) for i in range(ini, fim))):
        if n and n % lote == 0:
            cm._commit()
        n += 1
        chave = cm._chave(i)
        cm.existente.get(T, {}).get(chave)  # o provisório, como no laço
        sit, _ant = cm._situacao(T, chave, H)
        assert sit == "nova"
        if i % 10 == 0:
            cm._recusar(T, chave, ENT, H, "movimento_sem_lote", "baixa")
            cm._prop_recusa(T, chave, "movimento_sem_lote", "baixa")
        elif i % 37 == 0:
            cm._recusar(T, chave, ENT, H, "regra_x", "media")
            cm._prop_recusa(T, chave, "regra_x", "media")
        else:
            cm._registrar(T, chave, ENT, 1000 + i, H, HD)
            tabela(cm.origem, ENT, ResumoOrigem)[chave] = HD.hex()
    cm._commit()


def _aberto(v):
    return v.abrir() if isinstance(v, paralelo.Compacto) else v


def _privado():
    memoria.liberar()
    return memoria.medir()["privado_mb"]


class X1PaiGrande(unittest.TestCase):
    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory(dir=os.environ.get("CONECTOR_TRABALHO_DIR") or None)
        self.addCleanup(self._pasta.cleanup)
        if not hasattr(carga.pymysql, "connections"):  # pymysql de teste sem o módulo das conexões
            p = mock.patch.object(carga.pymysql, "connections", types.SimpleNamespace(Connection=type("C", (), {})),
                                  create=True)
            p.start()
            self.addCleanup(p.stop)

    def test_privado_por_linha(self):
        podar = os.environ.get("X1_MODO") != "memoria"
        env = {"CONECTOR_X1_PARTE": "50000"}  # LRU padrão (256 MB): a poda o esvazia
        with mock.patch.dict(os.environ, env):
            cm = _cm(self._pasta.name, podar)
            _carregar(cm, 0, N)
            p1 = _privado()
            _carregar(cm, N, 3 * N)
            p3 = _privado()
        por_linha = (p3 - p1) * 2 ** 20 / (2 * N)
        print("\nX-1 privado (%s): %d M linhas %d MB; %d M %d MB; %.0f B por linha (consultas em lote %d)"
              % ("poda" if podar else "memória", N // 10 ** 6, p1, 3 * N // 10 ** 6, p3, por_linha,
                 len(cm.cr.lotes)))
        self.assertEqual(len(cm.vistas[T]), 3 * N)
        if not podar:
            return
        self.assertIsInstance(cm.vistas[T], paralelo.CompactoPartes)
        self.assertIsInstance(cm.existente[T], depara_bloco.DeParaBloco)
        # a própria chave por bloco (também o resto do bloco em que o de-para foi ao banco): nenhuma pontual por linha
        self.assertLessEqual(sum(1 for x in cm.cr.lotes if x == 1), 2)
        self.assertLessEqual(len(cm.cr.lotes), 3 * N // depara_bloco.LOTE + 3 * N // 50000 + 3)  # + 1 por poda
        self.assertLess(cm.existente[T]._lru_b, 2 * 50000 * 400)  # o LRU fica em uma parte e um bloco
        self.assertLess(por_linha, 40, "o privado cresceu %.0f B por linha: %d -> %d MB" % (por_linha, p1, p3))

    def test_mesmo_resultado_que_em_memoria(self):
        n = 23456
        res = {}
        for podar in (False, True):
            with mock.patch.dict(os.environ, {"CONECTOR_X1_PARTE": "1500", "CONECTOR_DEPARA_LRU_MB": "1"}):
                pasta = tempfile.mkdtemp(dir=self._pasta.name)
                cm = _cm(pasta, podar)
                _carregar(cm, 0, n, lote=700)
                meio = len(cm.vistas[T])
                if podar:  # o canal do gravador (pickle) no meio da tabela leva tudo
                    self.assertEqual(_aberto(pickle.loads(pickle.dumps(cm.vistas[T]))), set(map(str, range(n))))
                _carregar(cm, n, 2 * n, lote=700)
                paralelo._compactar_tabela(cm, P, 10)  # o fim da tabela no gravador
                if podar:
                    v = cm.vistas[T]
                    self.assertIsInstance(v, paralelo.CompactoPartes)
                    self.assertGreater(len(v.partes), 10)
                    self.assertEqual(len(v.atual), 0)
                    self.assertTrue(v.no_disco())
                    self.assertIsInstance(cm.existente[T], depara_bloco.DeParaBloco)
                    self.assertIsNone(cm.existente[T]._cheio)  # nunca leu o de-para inteiro durante a tabela
                    canal = pickle.loads(pickle.dumps(cm.origem[ENT]))
                    self.assertEqual(dict(canal.abrir().items()), dict(_aberto(cm.origem[ENT]).items()))
                    canal.para_disco()
                    self.assertTrue(canal.no_disco())
                vistas, origem = _aberto(cm.vistas[T]), _aberto(cm.origem[ENT])
                ex = cm._depara_inteiro(T)  # o que a conciliação relê do conector_origem
                filha = [cm._referencia_chave("F", "9", "c", T, str(k)) for k in (0, 1, 37, 70, n, 2 * n - 1, 2 * n)]
                if podar:
                    del cm.existente[T]  # V-1: solto no fim; a filha relê
                    self.assertEqual(filha, [cm._referencia_chave("F", "9", "c", T, str(k))
                                             for k in (0, 1, 37, 70, n, 2 * n - 1, 2 * n)])
                    ex_mem = ex
                else:
                    ex_mem = dict(cm.existente[T].items())
                    self.assertEqual(dict(ex.items()), ex_mem)
                res[podar] = {"meio": meio, "vistas": vistas, "n": len(cm.vistas[T]),
                              "origem": dict(origem.items()), "depara": dict(ex.items()),
                              "recusadas": carga.contar_recusadas(ex_mem, vistas, True),
                              "filha": filha, "placar": cm.placar.t, "pend": cm._pend_total(),
                              "prop": len(cm.prop._pend), "cont": dict(cm.cont)}
                cm.cr.db.close()
        a, b = res[False], res[True]
        for k in a:
            self.assertEqual(a[k], b[k], k)
        self.assertEqual(a["n"], 2 * n)
        rec = sum(1 for i in range(2 * n) if i % 10 == 0 or i % 37 == 0)
        self.assertEqual(a["recusadas"], (rec, 0, sum(1 for i in range(2 * n) if i % 10 == 0)))
        self.assertEqual(a["placar"][T][0], 2 * n)  # lidas
        self.assertEqual(a["placar"][T][1], 2 * n - rec)  # gravadas

    def test_desfazer_do_lote_e_repetida(self):
        v = paralelo.CompactoPartes(set())
        for k in ("a", "b", "b"):
            v.add(k)
        v.despejar()
        v.add("b")  # a repetida da leitura em ordem pela chave, logo depois da parte
        v.add("c")
        self.assertEqual(len(v), 3)
        self.assertEqual(v.abrir(), {"a", "b", "c"})
        o = paralelo.CompactoPartes(ResumoOrigem())
        o["k1"] = HD.hex()
        o.despejar()
        o["k2"] = H.hex() * 2
        self.assertEqual(o.pop("k2", None), H.hex() * 2)  # o desfazer do bloco adiado: só o lote em memória
        self.assertEqual(dict(o.abrir().items()), {"k1": HD.hex()})


class X1bRevisao(unittest.TestCase):
    """X-1b (revisão adversarial do 04b4dd7b1): cada caso falhava antes da correção."""
    def setUp(self):
        X1PaiGrande.setUp(self)

    def _cheio(self, cm, n=10):
        for i in range(n):
            cm.existente[T][str(i)] = (i, H, HD, None, None)

    def test_fora_da_poda_na_duvida(self):  # pontos 1, 2, 3 e 6
        auto = {"coluna": "PAI", "regra": "chave_origem", "referencia": T}
        planos = {
            "autorreferencia": dict(P, colunas={DT: [auto]}),
            "passos_na_propria": dict(P, colunas={DT: [{"coluna": "X", "passos": [{"tabela": T}]}]}),
            "filtro_na_propria": dict(P, filtros=[{"coluna": "X", "passos": [{"tabela": T}]}]),
            "agrupada": dict(P, opcoes={DT: {"agrupar": ["A"]}}),
            # B3: secundário com opção fora de X1_OPCOES_SEGURAS continua fora
            "sec_desdobrada": dict(P, destinos=[DT, "sec"], opcoes={"sec": {"desdobrar": {"x": "y"}}}),
            "sec_por_pai": dict(P, destinos=[DT, "sec"], opcoes={"sec": {"por_pai": "TOUTRA"}}),
            "sec_somar": dict(P, destinos=[DT, "sec"], opcoes={"sec": {"adotar": ["c"], "somar_chave": ["c"]}}),
            "desdobrada": dict(P, opcoes={DT: {"desdobrar": {"x": "y"}}}),
            "por_pai": dict(P, opcoes={DT: {"por_pai": "TOUTRA"}}),
            "provisorio": dict(P, tabela="TBCONVEN"),
            "sem_chave": dict(P, chave=[]),
        }
        for nome, p in planos.items():
            cm = _cm(tempfile.mkdtemp(dir=self._pasta.name), True)
            cm.existente[p["tabela"]] = cm.existente[T]
            self._cheio(cm)
            self.assertFalse(cm._x1_depara(p, 1), nome)
            self.assertNotIsInstance(cm.existente[p["tabela"]], depara_bloco.DeParaBloco, nome)
            self.assertEqual(cm.cr.lotes, [], nome)  # nenhuma consulta (pontual ou não)
        cm = _cm(tempfile.mkdtemp(dir=self._pasta.name), True)
        self._cheio(cm)
        self.assertTrue(cm._x1_depara(P, 1))  # a tabela simples continua podando
        for ops in ({}, {"sec": {"opcional": True}}, {"sec": {"adotar": ["c"], "antes": True}},
                    {"sec": {"antes": True, "agrupar": ["A"]}}):  # B3: mais de um destino entra
            self.assertFalse(carga_mapa.CargaMapa._x1_fora(dict(P, destinos=[DT, "sec"], opcoes=ops)), ops)
        d = cm.existente[T]
        d._apag.add("velho")  # ponto 6: o apagamento vai adiante na poda seguinte
        d["novo"] = (1, H, HD, None, None)
        self.assertTrue(cm._x1_depara(P, 1))
        self.assertIn("velho", d._apag)
        d._cheio = carga.DePara()  # já lido inteiro: não troca (os apagamentos estão só nele)
        self.assertFalse(cm._x1_depara(P, 1))
        self.assertIs(cm.existente[T], d)

    def test_autorreferencia_sem_pontual(self):  # ponto 1: a tabela fora da poda não vai ao banco por linha
        cm = _cm(self._pasta.name, True)
        cm._x1_grande = dict(P, colunas={DT: [{"coluna": "PAI", "referencia": T}]})
        with mock.patch.dict(os.environ, {"CONECTOR_X1_PARTE": "500"}):
            _carregar(cm, 0, 3000, lote=200)
        self.assertEqual([x for x in cm.cr.lotes if x == 1], [])
        self.assertNotIsInstance(cm.existente[T], depara_bloco.DeParaBloco)

    def test_bloco_inteiro_na_troca(self):  # ponto 4: o resto do bloco (12 mil linhas, 3 lotes) vai inteiro
        cm = _cm(self._pasta.name, True)
        self._cheio(cm)
        pre = cm._x1_chaves(T, ["ID"])
        pre([{"ID": i} for i in range(12000)])
        self.assertTrue(cm._x1_depara(P, 1))
        self.assertEqual(sum(cm.cr.lotes), 12000)
        self.assertNotIn(1, cm.cr.lotes)

    def test_desfazer_alcanca_parte_anterior(self):  # ponto 5
        o = paralelo.CompactoPartes(ResumoOrigem())
        o["a"], o["b"] = HD.hex(), HD.hex()
        o.despejar()
        o["c"] = HD.hex()
        o.pop("b", None)  # o desfazer do lote: a chave estava na parte anterior
        o.despejar()
        o["b"] = H.hex() * 2  # gravada de novo depois: vale
        o.pop("a", None)
        esperado = {"c": HD.hex(), "b": H.hex() * 2}
        self.assertEqual(dict(o.abrir().items()), esperado)
        self.assertEqual(dict(pickle.loads(pickle.dumps(o)).abrir().items()), esperado)
        v = paralelo.CompactoPartes(set())
        v.add("k")
        v.despejar()
        v.add("k")  # repetida logo depois da parte: o placar a acha (`tem`)
        self.assertTrue(v.tem("k"))
        self.assertFalse(v.tem("z"))

    def test_medir_e_no_disco(self):  # ponto 7
        v = paralelo.CompactoPartes(set())
        self.assertFalse(v.no_disco())
        v.add("a")
        v.add("b")
        cm = types.SimpleNamespace(vistas={T: v}, origem={}, aguardam={}, existente={})
        self.assertEqual(paralelo.medir(cm)["vistas_linhas"], 2)
        v.despejar()
        self.assertTrue(v.no_disco())


class X1cPlanoReal(unittest.TestCase):
    """X-1c: a exclusão olha o VALOR das opções (o plano real traz cada destino com o dicionário de opções vazio ou
    com chaves falsas): pelo mapa real, o pai grande sem opção (evento_auditoria, origem TBCABTRILHA) entra na poda;
    o de mais de um destino (TBVLRMEM) e o agrupado (GEKONCDC) ficam fora."""

    def test_pai_grande_do_mapa_entra_na_poda(self):
        from sante_conector import mapa
        me = mapa.carregar_execucao()
        alvo = {"TBCABTRILHA", "TBVLRMEM", "GEKONCDC", "PREVOLPAC", "FCLANEXT", "PRCHKGERAL"}
        pres = {t["tabela"] for t in me.get("tabelas", [])} | alvo
        pl = {p["tabela"]: p for p in carga_mapa.planejar(me, pres)}
        self.assertFalse(carga_mapa.CargaMapa._x1_fora(pl["TBCABTRILHA"]))
        for t in ("TBVLRMEM", "PREVOLPAC", "FCLANEXT", "PRCHKGERAL"):  # B3: mais de um destino entra
            self.assertFalse(carga_mapa.CargaMapa._x1_fora(pl[t]), t)
        self.assertTrue(carga_mapa.CargaMapa._x1_fora(pl["GEKONCDC"]))

    def test_opcao_com_chaves_falsas_nao_exclui(self):
        p = {"tabela": "PAI_X", "chave": ["ID"], "destinos": ["pai_x"], "colunas": {"pai_x": []},
             "opcoes": {"pai_x": {"agrupar": None, "adotar": [], "desdobrar": False}}}
        self.assertFalse(carga_mapa.CargaMapa._x1_fora(p))
        p["opcoes"]["pai_x"]["agrupar"] = ["ANO"]
        self.assertTrue(carga_mapa.CargaMapa._x1_fora(p))


if __name__ == "__main__":
    unittest.main()
