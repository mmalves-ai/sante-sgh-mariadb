"""carga-m M3 (decisão 89, achados ALTA 1 e 2 e MÉDIA 3 da revisão M2): a filha recusada em cascata (`pai_pendente` de
pai recusado) não guarda nada por filha no propagador (`prop._pend`) nem na lista `pend`, pelo CAMINHO REAL:
`CargaMapa.executar` -> `_tabela` -> `_converter` -> `_recusar` -> `_commit` -> `_placar_commit`, num processo só,
sobre a imagem sintética `exemplo_m3` (pais recusados pela restrição do destino, filhas e netas em cascata).

- a carga: o propagador fica só com as raízes; a conciliação origem = gravadas + recusadas + descartadas fecha por
  tabela; a pendência segue gravada linha a linha (a tela e o diferencial a leem); o placar conta as filhas como
  recusas e nenhuma como aviso;
- a próxima sincronização (diferencial) ainda acha cada filha (recusada, no conector_origem) e o propagador segue só
  com as raízes;
- a medida: amostra da memória do processo (RSS e privado, smaps_rollup) durante a carga, com a cascata antiga (o
  registro por filha, `_prop_recusa` antigo) e com a nova. M3_FILHAS (padrão 6000) sobe para a medida real (3 M).
- a carga base (carga.Carga, atendimento de paciente recusado): a `Cascata` vai ao buffer e à linha da pendência,
  às contagens (`pend_dobradas`) e ao placar como recusa, nunca à lista `pend`.
Só dados falsos e contagens."""
import json
import os
import threading
import time
import unittest
from unittest import mock

from sante_conector import carga, carga_mapa
from sante_conector.sintetica_d import exemplo_m3 as ex

CODIGO = "m3cas"


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001
        return False


def _filhos():
    """Processos filhos deste (os gravadores do fork)."""
    pids = []
    for tid in os.listdir("/proc/self/task"):
        try:
            with open("/proc/self/task/%s/children" % tid) as f:
                pids += f.read().split()
        except OSError:
            pass
    return pids


def _mem(pid="self"):
    """(RSS, privado) do processo em MB (smaps_rollup: Private_Clean + Private_Dirty)."""
    rss = priv = 0
    try:
        with open("/proc/%s/smaps_rollup" % pid) as f:
            for ln in f:
                p = ln.split()
                if p[0] == "Rss:":
                    rss = int(p[1])
                elif p[0] in ("Private_Clean:", "Private_Dirty:"):
                    priv += int(p[1])
    except OSError:
        pass
    return rss / 1024.0, priv / 1024.0


class _Amostra(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.pico, self.grav, self.parar = (0.0, 0.0), (0.0, 0.0), threading.Event()

    def run(self):
        while not self.parar.is_set():
            m = _mem()
            self.pico = (max(self.pico[0], m[0]), max(self.pico[1], m[1]))
            for pid in _filhos():
                g = _mem(pid)
                self.grav = (max(self.grav[0], g[0]), max(self.grav[1], g[1]))
            self.parar.wait(0.2)


def _prop_recusa_antigo(self, t, chave, regra, gravidade):  # antes da M3: toda recusa registrada, cascata inclusive
    self.prop.registrar(t, chave, regra, gravidade)


@unittest.skipUnless(_mariadb(), "sem MariaDB")
class CascataCaminhoReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from sante_conector import sintetica
        cls.filhas, cls.raizes = ex.tamanhos()
        d = os.path.join(os.environ.get("CONECTOR_TRABALHO_DIR", "/trabalho"), "m3-" + CODIGO)
        os.makedirs(d, exist_ok=True)
        cls.arq = os.path.join(d, "m3-%d-%d.fdb" % (cls.filhas, cls.raizes))
        if not os.path.exists(cls.arq):
            sintetica.gerar(cls.arq, versao=1, fatias=["exemplo_m3"])
        cls.medidas = {}

    @classmethod
    def tearDownClass(cls):
        print("\nM3 CASCATA (caminho real, %d filhas, %d raízes): %s" % (cls.filhas, cls.raizes,
                                                                         json.dumps(cls.medidas, sort_keys=True)))

    def setUp(self):
        from sante_conector import banco, controle
        self.cliente, self.ctl = "cliente_" + CODIGO, controle.nome_ctl(CODIGO)
        self.root = banco.conectar(None, multi=True)
        with self.root.cursor() as c:
            for b in (self.cliente, self.ctl):
                c.execute("DROP DATABASE IF EXISTS `%s`" % b)
            c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.cliente)
        controle.preparar(self.root, CODIGO, self.cliente)
        self.root.select_db(self.cliente)
        banco.aplicar_script(self.root, ex.DDL_DESTINO)
        self.root.commit()

    def tearDown(self):
        with self.root.cursor() as c:
            for b in (self.cliente, self.ctl):
                c.execute("DROP DATABASE IF EXISTS `%s`" % b)
        self.root.close()

    def _x(self, sql, args=()):
        with self.root.cursor() as c:
            c.execute(sql.replace("{b}", "`%s`" % self.ctl), args)
            r = c.fetchall()
        self.root.commit()
        return r

    def _rodar(self, eid, sinc):
        from sante_conector import abridor, banco
        from sante_conector.leitor import Leitor
        with abridor.abrir(self.arq, modo="snapshot", cow_mb=64) as ab, Leitor(ab.dispositivo) as lt:
            presentes = {ex.PAI, ex.FILHA, ex.NETA}
            contagens = {t: lt.contar(t) for t in presentes}
            cc = banco.conectar(self.cliente, autocommit=False)
            pl, am = carga.Placar(), _Amostra()
            base = _mem()
            am.start()
            try:
                cm = carga_mapa.CargaMapa(lt, cc, self.ctl, eid, eid, ex.MAPA_TESTE, sincronizar=sinc, placar=pl)
                t0 = time.monotonic()
                res = cm.executar(presentes, contagens)
                seg = time.monotonic() - t0
            finally:
                am.parar.set()
                am.join()
                cc.close()
        mem = {"rss_base_mb": round(base[0]), "rss_pico_mb": round(am.pico[0]), "priv_base_mb": round(base[1]),
               "priv_pico_mb": round(am.pico[1]), "gravador_rss_pico_mb": round(am.grav[0]),
               "gravador_priv_pico_mb": round(am.grav[1]), "segundos": round(seg, 1)}
        return cm, res, pl, contagens, mem

    def _conferir(self, cm, res, pl, contagens, eid, sinc):
        ruins = [k for k, r in res["entidades"].items() if not r["conferido"]]
        self.assertEqual(ruins, [], "conciliação divergiu")
        # o propagador cresce só com as raízes: nenhuma filha nem neta. W-1 (161094dd3): a raiz cuja recusa o de-para da
        # própria linha já guarda (mesma regra e gravidade: o sincronizar, que relê as raízes recusadas na carga) não
        # entra no propagador; `gravidade_pai` a lê do de-para, e as filhas seguem pai_pendente (conferido abaixo)
        raizes = 0 if sinc else self.raizes
        self.assertEqual({k[0] for k in cm.prop._pend}, {ex.PAI} if raizes else set())
        self.assertEqual(len(cm.prop._pend), raizes)
        self.assertEqual(cm.prop._filhos, {})
        self.assertFalse([p for p in cm.pend if p[2] == "pai_pendente"])
        dob = sum(n for (t, r, _, _), n in (cm.__dict__.get("pend_dobradas") or {}).items() if r == "pai_pendente")
        # origem = gravadas + recusadas + descartadas, por tabela, no conector_origem desta base
        for t, (grav, rec) in {ex.PAI: (ex.BONS, self.raizes), ex.FILHA: (ex.BONS, self.filhas),
                               ex.NETA: (ex.BONS, ex.NETAS)}.items():
            n = dict(self._x("SELECT id_destino IS NULL, COUNT(*) FROM {b}.conector_origem WHERE tabela_origem=%s"
                             " GROUP BY 1", (t,)))
            self.assertEqual(contagens[t], grav + rec)
            self.assertEqual((n.get(0, 0), n.get(1, 0)), (grav, rec), t)
        # M6 (achado MÉDIA 1 da revisão M4): a gravidade GRAVADA da filha e da neta é a da recusa da raiz (o neto lê a
        # da filha no de-para dela, a linha leve guarda a regra e a gravidade), no conector_origem e na pendência
        if self.raizes:
            gr = {r[0] for r in self._x("SELECT DISTINCT gravidade_recusa FROM {b}.conector_origem WHERE"
                                        " tabela_origem=%s AND id_destino IS NULL", (ex.PAI,))}
            self.assertEqual(len(gr), 1, gr)
            self.assertIsNotNone(next(iter(gr)))
            for t in (ex.FILHA, ex.NETA):
                co = self._x("SELECT regra_recusa, gravidade_recusa, COUNT(*) FROM {b}.conector_origem WHERE"
                             " tabela_origem=%s AND id_destino IS NULL GROUP BY 1, 2", (t,))
                self.assertEqual([(r[0], r[1]) for r in co], [("pai_pendente", next(iter(gr)))], t)
                pg = self._x("SELECT DISTINCT gravidade FROM {b}.pendencia WHERE execucao_id=%s AND tabela_origem=%s"
                             " AND regra='pai_pendente'", (eid, t))
                self.assertEqual({r[0] for r in pg}, gr, t)
                dp = dict.get(cm.existente, t) if isinstance(cm.existente, dict) else None
                if dp:  # a memória (de-para leve) devolve a mesma gravidade
                    mem = {v[4] for _, v in zip(range(1000), dp.values()) if v[0] is None}
                    self.assertTrue(mem <= gr, (t, mem))
        # a pendência segue linha a linha na base de controle (a tela e o diferencial a leem)
        pp = dict(self._x("SELECT tabela_origem, COUNT(*) FROM {b}.pendencia WHERE execucao_id=%s AND"
                          " regra='pai_pendente' GROUP BY 1", (eid,)))
        if not sinc:
            self.assertEqual(pp, {ex.FILHA: self.filhas, ex.NETA: ex.NETAS})
            self.assertEqual(dob, self.filhas + ex.NETAS)
            f = pl.tabela(ex.FILHA)
            self.assertEqual((f["gravadas"], f["recusadas"], f["pendencias_aviso"]), (ex.BONS, self.filhas, 0))
        return dob, pp

    def test_cascata_carga_e_sincronizar(self):
        cm, res, pl, cont, mem = self._rodar(1, False)
        self._conferir(cm, res, pl, cont, 1, False)
        self.medidas["carga"] = mem
        del cm, res
        cm, res, pl, cont, mem = self._rodar(2, True)  # diferencial: cada filha segue achada (recusada)
        _, pp = self._conferir(cm, res, pl, cont, 2, True)
        aberta = self._x("SELECT COUNT(DISTINCT chave_original) FROM {b}.pendencia WHERE tabela_origem=%s AND"
                         " regra='pai_pendente'", (ex.FILHA,))[0][0]
        self.assertEqual(aberta, self.filhas)
        self.medidas["sincronizar"] = dict(mem, pendencias_cascata_exec2=pp)

    def test_cascata_com_gravadores(self):
        """M6 (achado MÉDIA 2 da revisão M4): a mesma cascata com CONECTOR_GRAVADORES>1 (filhas e netas em gravadores
        filhos, a diferença juntada no coordenador): mesma conciliação, mesmas contagens e gravidades, propagador só
        com as raízes."""
        env = {"CONECTOR_GRAVADORES": "3", "CONECTOR_ONDAS": "", "CONECTOR_FILA_PRECEDENCIA": "",
               "CONECTOR_ESTADO_MIN": "50"}
        with mock.patch.dict(os.environ, env):
            cm, res, pl, cont, mem = self._rodar(1, False)
        self._conferir(cm, res, pl, cont, 1, False)
        self.medidas["gravadores_3"] = mem

    @unittest.skipUnless(os.environ.get("M3_ANTES") == "1", "medida antes x depois só com M3_ANTES=1")
    def test_medida_antes(self):
        """A cascata antiga (registro por filha no propagador) no mesmo caminho, para a medida antes x depois."""
        with mock.patch.object(carga_mapa.CargaMapa, "_prop_recusa", _prop_recusa_antigo):
            cm, _, _, _, mem = self._rodar(1, False)
        self.assertEqual(len(cm.prop._pend), self.raizes + self.filhas + ex.NETAS)
        self.medidas["antes"] = mem


class _Cur:
    def __init__(self, conta):
        self.conta = conta

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        if ".pendencia" in sql and sql.lstrip().upper().startswith("INSERT"):
            self.conta["linhas"] += sql.count("UTC_TIMESTAMP(3)") if "VALUES" in sql else 0

    def executemany(self, sql, linhas):
        if ".pendencia" in sql:
            self.conta["linhas"] += len(linhas)


class _Con:
    def __init__(self):
        self.conta = {"linhas": 0}

    def cursor(self, *a):
        return _Cur(self.conta)

    def commit(self):
        pass


class CascataCargaBase(unittest.TestCase):
    """Achado MÉDIA 3: a `Cascata` na carga base (carga.Carga: atendimento de paciente recusado, `_recusar` com
    `pai_pendente`), pelo `_recusar` -> `_commit` -> `_placar_commit` reais."""
    N, LOTES = 2000, 4

    def test_cascata_na_carga_base(self):
        cg = object.__new__(carga.Carga)
        cg.cr, cg.ctl, cg.eid = _Con(), "`ctl`", 1
        cg.pend, cg._buf, cg._diario, cg._reemitidas, cg.pend_dobradas = [], [], [], {}, {}
        cg.existente, cg.cont, cg.vistas, cg._tab_atual = {}, {}, {"ATCABECATEND": set()}, "ATCABECATEND"
        pl = cg.placar = carga.Placar()
        pl.contagens = {"ATCABECATEND": self.N * self.LOTES + 1}
        cg._placar_rebase()
        reg = []
        cg._registrar = lambda tab, chave, ent, idd, h, recusa=None: (
            reg.append((tab, chave, recusa)), cg._diario.append((tab, chave, None)), cg.vistas[tab].add(chave),
            cg.existente.setdefault(tab, {}).__setitem__(chave, (idd, h, None) + (recusa or (None, None))))
        for lote in range(self.LOTES):
            for i in range(self.N):
                cg._recusar("ATCABECATEND", "%d-%d" % (lote, i), "atendimento", bytes(16), "pai_pendente", "critica")
            cg._commit()
        cg._recusar("ATCABECATEND", "outra", "atendimento", bytes(16), "estabelecimento_ausente", "critica")
        cg._commit()
        total = self.N * self.LOTES
        self.assertEqual([p[2] for p in cg.pend], ["estabelecimento_ausente"])  # a cascata nunca na lista
        self.assertEqual(cg.pend_dobradas, {("ATCABECATEND", "pai_pendente", "critica", None): total})
        self.assertEqual(cg.cr.conta["linhas"], total + 1)  # a pendência linha a linha, como antes
        self.assertEqual(cg._pend_total(), total + 1)
        self.assertEqual(cg._buf, [])
        self.assertNotIn("_cascata_commit", cg.__dict__)
        t = pl.tabela("ATCABECATEND")
        self.assertEqual((t["processadas"], t["recusadas"], t["pendencias_aviso"]), (total + 1, total + 1, 0))
        self.assertEqual(len(reg), total + 1)


if __name__ == "__main__":
    unittest.main()
