"""X-3: a conciliação em fluxo (balde a balde) dá o mesmo resultado que o caminho antigo (estado inteiro na memória):
mesmo `conferido`, mesmas contagens, mesmas pendências de apagada e de edição, inclusive com divergência no destino.
Só dado sintético, sem banco (o destino relido vem de linhas falsas no lugar do SQL)."""
import hashlib
import unittest
from unittest import mock

from sante_conector import carga_mapa, conciliar_fluxo, depara_bloco, paralelo
from sante_conector.carga_mapa import canon
from sante_conector.depara_compacto import ResumoOrigem
from testes.test_s15_p_adotadas import grupos, rotear

T = "TBSINT"
N = 3000
COLS = [{"coluna": "VAL", "destino": "valor", "regra": "direta", "referencia": None, "depara": None}]


def resumo(v):
    return hashlib.sha256(canon(v).encode()).hexdigest()


def plano(desd=False):
    dts = ["d1"] if desd else ["d1", "d2"]
    return {"tabela": T, "destinos": dts, "colunas": {d: COLS for d in dts}, "duas_fases": set(),
            "opcoes": {"d1": {"desdobrar": True}} if desd else {}}


def cenario(divergir=False, desd=False, parcelas=False):
    """Estado e destino sintéticos: vistas e origem em partes no disco (CompactoPartes, com chave tirada pelo
    desfazer), recusadas, aguardam, apagada na origem (com e sem exclusão lógica), editada no destino."""
    ks = ["k%d" % i for i in range(N)]
    recus = set(ks[20:30])
    agu = set(ks[30:35])
    vistas = paralelo.CompactoPartes(set())
    origem = paralelo.CompactoPartes(ResumoOrigem())
    for j, k in enumerate(ks):
        vistas.add(k)
        if k not in recus and k not in agu and k != "k10":
            origem[k] = resumo("v" + k) if not desd else None
        if j % 700 == 699:
            vistas.despejar()
            origem.despejar()
    vistas.apags[1] = {"k10"}  # k10 tirada depois da parte 0: apagada na origem
    if desd:
        origem = paralelo.CompactoPartes(ResumoOrigem())
        for k in ks:
            if k not in recus and k not in agu and k != "k10":
                origem[k + "/a"] = resumo("a" + k)
    ext = {k: ((None, b"", None, "regra_x", "alta") if k in recus else (1, b"", None, None, None)) for k in ks}
    linhas = {"d1": [], "d2": []}
    for k in ks:
        if k in recus:
            continue
        if desd:
            linhas["d1"].append((k, None, 0))
            if k not in agu:
                linhas["d1"].append((k + "/d1/a", "a" + k, 0))
            continue
        v = "v" + k
        ed = 0
        if k == "k40":
            v, ed = "editado", 1
        if divergir and k == "k41":
            v = "mudou"
        if parcelas and k in ("k60", "k61"):  # DSO-C (1): registro com duas parcelas somadas, ambas com rastro
            v, ed = "soma", 1
        if parcelas and k in ("k70", "k71"):  # registro de duas linhas editado depois da última escrita
            v, ed = "outra", 1
        linhas["d1"].append((k, v, ed))
        if k not in agu and k != "k10":
            linhas["d2"].append((k + "/d2" if int(k[1:]) % 2 else k, "w" + k, 0))
    for extra in ("k9998", "k9999"):  # no destino e fora das vistas
        linhas["d1"].append(((extra, None, 0) if desd else (extra, "x", 0)))
    if parcelas:  # a última parcela guardou o registro relido (a soma); a anterior, o resumo de antes da soma
        origem["k61"] = resumo("soma")
    o2 = {k: resumo("w" + k) for k in ks if k not in recus and k not in agu and k != "k10"}
    if divergir:
        o2.pop("k50")  # apagada na origem do secundário (sobra no destino)
    st = {"vistas": {T: vistas}, "origem": {"d1": origem}, "aguardam": {"d1": set() if desd else set(agu)},
          "existente": {T: ext}, "_excluidas": {T: {"k9999"}}, "pular": set()}
    if not desd:
        st["origem"]["d2"] = o2
    return st, linhas


def rodar(fluxo, divergir=False, desd=False, podado=False, parcelas=False):
    st, linhas = cenario(divergir, desd, parcelas)
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update(st)
    pend = []
    c._pendencia = lambda t, k, r, g, *a, **kw: pend.append((t, k, r))
    c._nome_ent = lambda t, dt: dt
    c._info = lambda dt: {"versao": (True,), "alterado_em": (True,), "valor": (True,)}
    c.ctl = "ctl"
    # o SQL do destino: a linha (chave, valor, editado) da entidade pedida
    c._todas = lambda sql, args: list(linhas[args[1]])
    c._indice_destino = lambda t, e: "chave"  # CPE-B3: pela chave (a entidade está no test_cpe_b_conciliacao_paginada)
    ext = st["existente"][T]

    def fluxo_sql(sql, args):
        if "id_destino IS NULL" in sql:  # o de-para podado relido do banco
            return iter([(k, v[0] is None, v[3], v[4]) for k, v in ext.items() if k != "k25"])
        return iter(linhas[args[1]])
    # J-10: nenhum registro adotado por várias linhas (DSO-C: os dois do cenário `parcelas`), pelo controle falso
    ctl = grupos(T, "d1", [("k60", 900), ("k61", 900), ("k70", 901), ("k71", 901)] if parcelas else [])
    c._todas, c._linhas_fluxo = rotear(ctl, c._todas, fluxo_sql)
    if podado == "ausente":  # de-para não lido no coordenador: só o banco
        c.existente = {}
        c._carregar_existente = lambda t: c.existente.__setitem__(t, {k: v for k, v in ext.items() if k != "k25"})
    elif podado:  # X-1: DeParaBloco (o get iria ao banco chave a chave); k25 só no `_loc`, k26 tirada (`_apag`)
        d = depara_bloco.DeParaBloco(T, lambda ks: [(k, ext[k]) for k in ks if k in ext and k != "k25"],
                                     lambda: None, lambda: len(ext))
        d._loc["k25"] = ext["k25"]
        d._apag.add("k26")
        c.existente = {T: d}
    res = {}
    with mock.patch.object(conciliar_fluxo, "POR_BALDE", 97), mock.patch.object(conciliar_fluxo, "LOTE", 8):
        if fluxo:
            self_ok = c._conciliar_em_fluxo(plano(desd))
            c._conciliar_tabela_fluxo(plano(desd), {T: N - 1}, res)
        else:
            self_ok = None
            c._conciliar_tabela(plano(desd), {T: N - 1}, res)
    return res, sorted(pend), self_ok


def sem_soma(res):
    return {e: {k: v for k, v in r.items() if not k.startswith("soma_")} for e, r in res.items()}


class X3Conciliacao(unittest.TestCase):
    def comparar(self, divergir=False, desd=False, podado=False, parcelas=False):
        a, pa, _ = rodar(False, divergir, desd, podado, parcelas)
        b, pb, grande = rodar(True, divergir, desd, podado, parcelas)
        self.assertTrue(grande)  # N >= estado_min (com CONECTOR_ESTADO_MIN do teste) ou o padrão
        self.assertEqual(sem_soma(a), sem_soma(b))
        self.assertEqual(pa, pb)
        for e in b:
            self.assertEqual(a[e]["soma_origem"] == a[e]["soma_destino"], b[e]["soma_origem"] == b[e]["soma_destino"])
        return a, pa

    def setUp(self):
        p = mock.patch.dict("os.environ", {"CONECTOR_ESTADO_MIN": "1000", "CONECTOR_X3": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_igual_ao_antigo(self):
        a, pa = self.comparar()
        self.assertTrue(a["d1"]["conferido"] and a["d2"]["conferido"], a)
        self.assertEqual(a["d1"]["apagados_na_origem"], 3)  # k10, k9998, k9999
        self.assertEqual(a["d1"]["editados_no_destino"], 1)
        self.assertEqual(a["d1"]["recusados"], 10)
        self.assertIn((T, "k10", "apagada_aguarda_sincronizar"), pa)
        self.assertNotIn((T, "k9999", "apagada_aguarda_sincronizar"), pa)  # exclusão lógica: sem pendência
        self.assertIn((T, "k40", "edicao_no_destino"), pa)

    def test_parcelas_somadas_coerentes_sem_edicao(self):
        """DSO-C (1): exec 84 e 85, GECTRVMM: o registro de parcelas somadas (J-10 coerente: o destino é o resumo da
        última parcela) com rastro de edição dava `edicao_no_destino` na parcela anterior só no fluxo (a edição era
        julgada antes do registro). Agora igual ao antigo: nenhuma pendência; o registro mudado depois continua."""
        a, pa = self.comparar(parcelas=True)
        self.assertTrue(a["d1"]["conferido"], a)
        self.assertEqual(a["d1"]["adotadas_coerentes"], 2)
        self.assertNotIn((T, "k60", "edicao_no_destino"), pa)
        self.assertNotIn((T, "k61", "edicao_no_destino"), pa)
        self.assertIn((T, "k70", "edicao_no_destino"), pa)
        self.assertIn((T, "k71", "edicao_no_destino"), pa)
        self.assertEqual(a["d1"]["editados_no_destino"], 3)  # k40, k70, k71

    def test_divergencia_detectada_igual(self):
        a, _ = self.comparar(divergir=True)
        self.assertFalse(a["d1"]["conferido"])  # k41 mudou no destino sem rastro de edição
        self.assertFalse(a["d2"]["conferido"])  # k50 sobra no destino do secundário

    def test_depara_podado(self):
        a, _ = self.comparar(podado=True)
        self.assertEqual(a["d1"]["recusados"], 10)  # k26 tirada conta como sem destino (como no get)

    def test_depara_ausente(self):
        a, _ = self.comparar(podado="ausente")
        self.assertEqual(a["d1"]["recusados"], 10)

    def test_desdobrado(self):
        a, _ = self.comparar(desd=True)
        self.assertTrue(a["d1"]["conferido"], a)

    def test_pequena_fica_no_antigo(self):
        with mock.patch.dict("os.environ", {"CONECTOR_ESTADO_MIN": str(N + 1)}):
            st, _ = cenario()
            c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
            c.__dict__.update(st)
            self.assertFalse(c._conciliar_em_fluxo(plano()))
        with mock.patch.dict("os.environ", {"CONECTOR_X3": "0"}):
            self.assertFalse(c._conciliar_em_fluxo(plano()))


if __name__ == "__main__":
    unittest.main()
