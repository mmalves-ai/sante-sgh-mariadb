"""J-8: a conciliação conta a linha do principal gravada só no destino alternativo (`senao_destino` do principal) como
`desviada`: o principal fecha com lidas = gravadas + recusadas + descartadas + desviadas e o alternativo confere que
cada desviada está no destino dele. Execução 48: RECONTAS 5.443 (conta_hospitalar_etapa/trilha_auditoria#38) e GEUSERS
11 (local_estoque_usuario/trilha_auditoria#12) faziam as duas entidades divergirem. Mesmo resultado no caminho antigo e no
em fluxo (X-3). Só dado sintético, sem banco (o controle e o destino relidos vêm de linhas falsas no lugar do SQL)."""
import hashlib
import unittest
from unittest import mock

from sante_conector import carga_mapa, conciliar_fluxo, paralelo
from sante_conector.carga_mapa import canon
from sante_conector.depara_compacto import ResumoOrigem

T = "TBSINT"
N = 3000
COLS = [{"coluna": "VAL", "destino": "valor", "regra": "direta", "referencia": None, "depara": None}]
DESV = {"k%d" % i for i in range(100, 150)}
RECUS = {"k%d" % i for i in range(20, 30)}


def resumo(v):
    return hashlib.sha256(canon(v).encode()).hexdigest()


def plano():
    return {"tabela": T, "destinos": ["princ", "alt"], "colunas": {"princ": COLS, "alt": COLS}, "duas_fases": set(),
            "opcoes": {"princ": {"senao_destino": {"destino": "alt", "coluna": "valor"}}}}


def rodar(fluxo, falta_no_alt=False, perdida=False, sem_j8=False, errada=False, editada=False, pend=None, aguardam=None):
    ks = ["k%d" % i for i in range(N)]
    vistas = paralelo.CompactoPartes(set())
    origem = paralelo.CompactoPartes(ResumoOrigem())
    for j, k in enumerate(ks):
        vistas.add(k)
        if k not in RECUS:  # a pulada desviada leva o resumo ao principal (_secundarias_ja_carregadas)
            origem[k] = resumo(("w" if k in DESV else "v") + k)
        if j % 700 == 699:
            vistas.despejar()
            origem.despejar()
    ext = {k: ((None, b"", None, "regra_x", "alta") if k in RECUS else (1, b"", None, None, None)) for k in ks}
    linhas = {"princ": [(k, "v" + k, 0) for k in ks if k not in RECUS and k not in DESV and not (perdida and k == "k7")],
              "alt": [(k, ("zz" if (errada or editada) and k == "k130" else "w") + k, int(editada and k == "k130"))
                      for k in sorted(DESV)
                      if not (falta_no_alt and k == "k120")]
              + [("k7/alt", "x7", 0)]}  # um secundário normal da mesma tabela no alternativo (chave com /alt)
    ctl = [(k,) for k in sorted(DESV)] + [("k5/alt",)]
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    o_alt = ResumoOrigem()
    o_alt["k7"] = resumo("x7")
    c.__dict__.update({"vistas": {T: vistas}, "origem": {"princ": origem, "alt": o_alt},
                       "aguardam": aguardam or {}, "existente": {T: ext}, "_excluidas": {T: set()}, "pular": set(), "ctl": "ctl"})
    c._pendencia = lambda *a, **kw: None if pend is None else pend.append(a[:3])
    c._nome_ent = lambda t, dt: dt
    c._info = lambda dt: {"versao": (True,), "alterado_em": (True,), "valor": (True,)}

    def todas(sql, args):
        if "HAVING" in sql:  # J-10: nenhum registro adotado por várias linhas
            return []
        if "SELECT chave_original FROM" in sql:
            return [] if sem_j8 else list(ctl)
        return list(linhas[args[1]])
    c._todas = todas
    c._indice_destino = lambda t, e: "chave"  # CPE-B3: pela chave (a entidade está no test_cpe_b_conciliacao_paginada)
    c._linhas_fluxo = lambda sql, args: iter(todas(sql, args))
    res = {}
    with mock.patch.object(conciliar_fluxo, "POR_BALDE", 97), mock.patch.object(conciliar_fluxo, "LOTE", 8):
        if fluxo:
            assert c._conciliar_em_fluxo(plano())
            c._conciliar_tabela_fluxo(plano(), {T: N}, res)
        else:
            c._conciliar_tabela(plano(), {T: N}, res)
    return res


class J8ConciliacaoDesvio(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict("os.environ", {"CONECTOR_ESTADO_MIN": "1000", "CONECTOR_X3": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_desviadas_fecham_principal_e_alternativo(self):
        for fluxo in (False, True):
            r = rodar(fluxo)
            self.assertTrue(r["princ"]["conferido"] and r["alt"]["conferido"], (fluxo, r))
            self.assertEqual((r["princ"]["desviados"], r["alt"]["desviados"]), (50, 50))
            self.assertEqual(r["princ"]["registros_destino"] + r["princ"]["recusados"] + 50, N)

    def test_sem_a_conta_das_desviadas_diverge_como_na_execucao_48(self):
        for fluxo in (False, True):
            r = rodar(fluxo, sem_j8=True)
            self.assertFalse(r["princ"]["conferido"] or r["alt"]["conferido"], (fluxo, r))

    def test_desviada_sem_linha_no_alternativo_diverge(self):
        for fluxo in (False, True):
            r = rodar(fluxo, falta_no_alt=True)
            self.assertTrue(r["princ"]["conferido"], fluxo)
            self.assertFalse(r["alt"]["conferido"], fluxo)
            self.assertEqual(r["alt"]["desviados"], 49)

    def test_perda_real_no_principal_continua_divergente(self):
        for fluxo in (False, True):
            self.assertFalse(rodar(fluxo, perdida=True)["princ"]["conferido"], fluxo)

    def test_desviada_com_conteudo_errado_no_alternativo_diverge(self):
        """I-2: a desviada não sai simplesmente da conferência: o resumo dela contra o destino do alternativo."""
        for fluxo in (False, True):
            r = rodar(fluxo, errada=True)
            self.assertTrue(r["princ"]["conferido"], fluxo)
            self.assertFalse(r["alt"]["conferido"], fluxo)
            self.assertEqual(r["alt"]["desviados"], 50)

    def test_recusada_registrada_no_alternativo_nao_e_desviada(self):
        """I-2: o controle guarda também a recusada/descartada (id_destino nulo) na entidade do alternativo; só a
        gravada é desviada."""
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c.ctl = "ctl"
        ctl = [("k1", 10), ("k2", None), ("k3/alt", 11)]  # gravada, recusada, secundário normal

        def todas(sql, args):  # o controle simulado aplica o filtro que a consulta pedir
            return [(k,) for k, i in ctl if i is not None or "id_destino IS NOT NULL" not in sql]
        c._todas = todas
        self.assertEqual(c._desviadas_conc(plano()), ("alt", frozenset({"k1"})))

    def test_antigo_e_fluxo_iguais(self):
        a, b = rodar(False), rodar(True)
        self.assertEqual({e: {k: v for k, v in r.items() if not k.startswith("soma_")} for e, r in a.items()},
                         {e: {k: v for k, v in r.items() if not k.startswith("soma_")} for e, r in b.items()})


if __name__ == "__main__":
    unittest.main()
