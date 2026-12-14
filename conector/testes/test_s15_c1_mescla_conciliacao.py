"""S15-C1: conferência do registro completado por OUTRA tabela da origem (execução 111 do ensaio do zero: pessoa_juridica
por TBCOOPER, guia_fonte_pagadora por RICGUIAS, conta_hospitalar_item por REPROEXT). A linha divergente só sai da
divergência com prova linha a linha: outra tabela tem no controle o mesmo registro e o resumo guardado é o do registro de
hoje com colunas que essa tabela escreve pelo mapa vazias (vazio preenchido) ou com o valor que o histórico da mescla
guarda desta linha ("última vence"). Valor apagado sem histórico (a técnica do item de conta), coluna que a outra
tabela não escreve, histórico de outra linha e registro sem outra tabela continuam divergentes. Caminho antigo e em
fluxo (X-3). Só dado sintético, sem banco."""
import datetime
import hashlib
import unittest
from unittest import mock

from sante_conector import carga_mapa, conciliar_fluxo, paralelo
from sante_conector.carga_mapa import canon
from sante_conector.depara_compacto import ResumoOrigem

T, T2, DT = "TBA", "TBB", "reg"
N = 1500
COL = lambda c, d: {"coluna": c, "destino": d, "regra": "direta", "referencia": None, "depara": None}  # noqa: E731
COLS = [COL("A", "a"), COL("B", "b"), COL("C", "c")]
D1, D2 = datetime.date(2020, 1, 2), datetime.date(2021, 3, 4)


def resumo(vals):
    return hashlib.sha256("|".join(canon(x) for x in vals).encode()).hexdigest()


# chave -> (guardado na gravação, registro de hoje, outra tabela adotou, histórico {coluna: (chave, valor)})
CASOS = {
    "vazio_preenchido": (("x", None, D1), ("x", "B", D1), True, {}),
    "ultima_vence": (("x", "A", D1), ("x", "B", D1), True, {"b": ("ultima_vence", "A")}),
    "ultima_vence_data": (("x", "B", D1), ("x", "B", D2), True, {"c": ("ultima_vence_data", D1.isoformat())}),
    "ultima_vence_vazio": (("x", "A", D1), ("x", None, D1), True, {"b": ("ultima_vence_vazio", "A")}),
}
RUINS = {
    # a técnica do item de conta: hoje vazia, as duas origens preenchidas, nada no histórico -> perda real
    "apagado_sem_historico": (("x", "A", D1), ("x", None, D1), True, {}),
    "sem_outra_tabela": (("x", None, D1), ("x", "B", D1), False, {}),
    "coluna_que_a_outra_nao_escreve": (("q", None, D1), ("x", "B", D1), True, {}),
    "historico_de_outra_linha": (("x", "A", D1), ("x", "B", D1), True, {"b": ("k0", "A")}),
    "trocado_sem_historico": (("x", "A", D1), ("x", "B", D1), True, {}),
}


def rodar(fluxo, casos, editado=()):
    ks = ["k%d" % i for i in range(N)] + list(casos)
    rid = {k: 10 + j for j, k in enumerate(ks)}
    guard = {k: ("x", "y", D1) for k in ks}
    hoje = dict(guard)
    adot, hist = set(), []
    for k, (g, h, ad, hi) in casos.items():
        guard[k], hoje[k] = g, h
        if ad:
            adot.add(rid[k])
        for col, (ch, val) in hi.items():
            hist.append((rid[k], col, ch, val))
    vistas = paralelo.CompactoPartes(set())
    origem = paralelo.CompactoPartes(ResumoOrigem())
    for j, k in enumerate(ks):
        vistas.add(k)
        origem[k] = resumo(guard[k])
        if j % 700 == 699:
            vistas.despejar()
            origem.despejar()
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"vistas": {T: vistas}, "origem": {DT: origem}, "aguardam": {},
                       "existente": {T: {k: (1, b"", None, None, None) for k in ks}}, "_excluidas": {T: set()},
                       "pular": set(), "ctl": "ctl"})
    c._pendencia = lambda *a, **kw: None
    c._nome_ent = lambda t, dt: dt if t == T else dt + "#2"
    c._info = lambda dt: {"versao": (True,), "alterado_em": (True,), "a": (True,), "b": (True,), "c": (True,)}
    c._garantir = lambda *a: None
    sqls = []

    def todas(sql, args):
        sqls.append(sql)
        if "HAVING" in sql or "SELECT chave_original FROM" in sql:
            return []
        if "COUNT(*)" in sql:
            return [(1,)]
        if "chave_original IN (" in sql:
            assert args[:2] == (T, DT), args
            return [(k, rid[k]) + tuple(hoje[k]) for k in args[2:] if k in hoje]
        if "SELECT DISTINCT entidade_destino" in sql:
            assert args == ("reg#%",), args
            return [("reg#2",)]
        if "SELECT DISTINCT id_destino, tabela_origem" in sql:
            assert "entidade_destino IN (%s,%s)" in sql and args[:2] == ("reg", "reg#2") and args[-1] == T, (sql, args)
            return [(r, T2) for r in args[2:-1] if r in adot]
        if "historico_mescla_migracao" in sql:
            assert args[:2] == (DT, T), args
            return [h for h in hist if h[0] in args[2:]]
        return [(k,) + tuple(hoje[k]) + (1 if k in editado else 0,) for k in ks]
    c._todas = todas
    c._linhas_fluxo = lambda sql, args: iter(todas(sql, args))
    p = {"tabela": T, "destinos": [DT], "colunas": {DT: COLS}, "duas_fases": set(), "opcoes": {}}
    p2 = {"tabela": T2, "destinos": [DT], "colunas": {DT: [COL("@id", "id"), COL("B", "b"), COL("C", "c")]},
          "duas_fases": set(), "opcoes": {}}
    c.plano = [p, p2]
    res = {}
    with mock.patch.object(conciliar_fluxo, "POR_BALDE", 97), mock.patch.object(conciliar_fluxo, "LOTE", 8):
        if fluxo:
            assert c._conciliar_em_fluxo(p)
            c._conciliar_tabela_fluxo(p, {T: len(ks)}, res)
        else:
            c._conciliar_tabela(p, {T: len(ks)}, res)
    return res[DT], sqls


class S15C1MesclaConciliacao(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict("os.environ", {"CONECTOR_ESTADO_MIN": "1000", "CONECTOR_X3": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_completado_por_outra_tabela_com_prova_fecha(self):
        for fluxo in (False, True):
            r, sqls = rodar(fluxo, CASOS)
            self.assertTrue(r["conferido"], (fluxo, r))
            self.assertEqual(r["mesclados_por_adocao"], len(CASOS), fluxo)
            # só as linhas divergentes vão à prova (releitura por chave), nunca a tabela inteira
            ins = [s for s in sqls if "chave_original IN (" in s]
            self.assertEqual(len(ins), 1, fluxo)
            self.assertIn("FORCE INDEX (uq_conector_origem_chave)", ins[0])

    def test_sem_prova_continua_divergente(self):
        for nome, caso in RUINS.items():
            for fluxo in (False, True):
                r, _ = rodar(fluxo, dict(CASOS, **{nome: caso}))
                self.assertFalse(r["conferido"], (nome, fluxo))
                self.assertEqual(r["mesclados_por_adocao"], len(CASOS), (nome, fluxo))

    def test_linha_editada_no_destino_nao_vai_a_prova(self):
        for fluxo in (False, True):
            r, _ = rodar(fluxo, CASOS, editado={"vazio_preenchido"})
            self.assertEqual((r["mesclados_por_adocao"], r["editados_no_destino"]), (len(CASOS) - 1, 1), fluxo)

    def test_antigo_e_fluxo_iguais(self):
        for casos in (CASOS, dict(CASOS, **RUINS)):
            a, b = rodar(False, casos)[0], rodar(True, casos)[0]
            self.assertEqual((a["conferido"], a["mesclados_por_adocao"]), (b["conferido"], b["mesclados_por_adocao"]))

    def test_canon_do_historico(self):
        f = carga_mapa.CargaMapa._canon_hist
        self.assertIn(canon(D1), f(D1.isoformat()))
        self.assertIn(canon(12), f(carga_mapa._valor_legivel(12)))
        self.assertIn(canon("abc"), f("abc"))
        self.assertEqual(f("sha256:00"), [])


if __name__ == "__main__":
    unittest.main()
