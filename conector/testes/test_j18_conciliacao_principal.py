"""J-18: o nome da entidade do destino principal (`dt` ou `dt#N`, pela ordem do plano) fica gravado no conector_origem
só na inserção da linha (o ON DUPLICATE KEY não troca `entidade_destino`). Execução 52 do ensaio_pc14: depois da J-15b
(opção `principal` na trilha e nova ordem da SIASSLAUDO_IMPRESSAO), o controle guardava as 10.681 linhas como
`trilha_auditoria#6` e a conciliação, com o nome novo pela ordem (`trilha_auditoria`), lia 0 no destino. Agora o nome que
o controle já guarda para a tabela vale antes da ordem do plano: a entidade da conciliação é a do controle (resumo da
origem e destino pelo mesmo nome), no caminho antigo e no em fluxo (X-3). Só dado sintético, sem banco."""
import hashlib
import unittest
from unittest import mock

from sante_conector import carga_mapa, conciliar_fluxo, mapa, paralelo
from sante_conector.carga_mapa import canon
from sante_conector.depara_compacto import ResumoOrigem

T, OUTRA = "TBIMP", "TBOUTRA"
N = 3000
COLS = [{"coluna": "VAL", "destino": "valor", "regra": "direta", "referencia": None, "depara": None}]
DECL = [{"coluna": "VAL", "destino": "emissao_laudo.valor", "via": "emissao_laudo"},
        {"coluna": "VAL", "destino": "trilha_auditoria.valor", "via": "trilha_auditoria;principal"}]
SEC = {"k%d" % i for i in range(0, N, 2)}  # linhas que também gravam o secundário


def resumo(v):
    return hashlib.sha256(canon(v).encode()).hexdigest()


def plano_imp():
    dts = mapa.principal_e_destinos("emissao_laudo", DECL)  # `principal` no segundo destino declarado
    return {"tabela": T, "destinos": dts, "colunas": {dt: COLS for dt in dts}, "duas_fases": set(), "opcoes": {}}


def plano_outra():  # tabela anterior no plano com o mesmo destino principal (pega o nome sem sufixo pela ordem)
    return {"tabela": OUTRA, "destinos": ["trilha_auditoria"], "colunas": {"trilha_auditoria": COLS},
            "duas_fases": set(), "opcoes": {}}


def nomear(c, com_controle=True):
    if com_controle:
        c._nomes_do_controle()
    for p in c.plano:  # o mesmo laço de CargaMapa.executar
        for dt in p["destinos"]:
            c._nome_ent(p["tabela"], dt)


def montar(nome_ctl="trilha_auditoria#6", com_controle=True):
    ks = ["k%d" % i for i in range(N)]
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"plano": [plano_outra(), plano_imp()], "ent": {}, "usadas": set(), "ctl": "ctl",
                       "aguardam": {}, "_excluidas": {T: set()}, "pular": set()})
    sqls = []

    def todas(sql, args):
        sqls.append((sql, args))
        if "LIMIT 1" in sql:  # J-18: o nome que o controle guarda para a tabela (só a TBIMP já foi carregada)
            return [(nome_ctl,)] if args[0] == T and nome_ctl else []
        if "HAVING" in sql or "SELECT chave_original FROM" in sql:
            return []
        if args == (T, nome_ctl):  # principal: as linhas do controle com o nome gravado
            return [(k, "v" + k, 0) for k in ks]
        if args == (T, "emissao_laudo"):
            return [(k + "/emissao_laudo", "e" + k, 0) for k in sorted(SEC)]
        return []
    c._todas = todas
    c._indice_destino = lambda t, e: "chave"  # CPE-B3: pela chave (a entidade está no test_cpe_b_conciliacao_paginada)
    c._linhas_fluxo = lambda sql, args: iter(todas(sql, args))
    nomear(c, com_controle)
    vistas = paralelo.CompactoPartes(set())
    o_pr = paralelo.CompactoPartes(ResumoOrigem())
    for j, k in enumerate(ks):
        vistas.add(k)
        o_pr[k] = resumo("v" + k)
        if j % 700 == 699:
            vistas.despejar()
            o_pr.despejar()
    o_sec = ResumoOrigem()
    for k in SEC:
        o_sec[k] = resumo("e" + k)
    ent0 = c._nome_ent(T, "trilha_auditoria")
    c.__dict__.update({"vistas": {T: vistas}, "origem": {ent0: o_pr, c._nome_ent(T, "emissao_laudo"): o_sec},
                       "existente": {T: {k: (1, b"", None, None, None) for k in ks}}})
    c._pendencia = lambda *a, **kw: None
    c._info = lambda dt: {"versao": (True,), "alterado_em": (True,), "valor": (True,)}
    return c, sqls


def conciliar(c, fluxo):
    res = {}
    with mock.patch.object(conciliar_fluxo, "POR_BALDE", 97), mock.patch.object(conciliar_fluxo, "LOTE", 8):
        if fluxo:
            assert c._conciliar_em_fluxo(plano_imp())
            c._conciliar_tabela_fluxo(plano_imp(), {T: N}, res)
        else:
            c._conciliar_tabela(plano_imp(), {T: N}, res)
    return res


class J18ConciliacaoPrincipal(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict("os.environ", {"CONECTOR_ESTADO_MIN": "1000", "CONECTOR_X3": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_principal_pela_opcao_e_o_segundo_declarado(self):
        self.assertEqual(plano_imp()["destinos"], ["trilha_auditoria", "emissao_laudo"])

    def test_nome_do_controle_antes_da_ordem(self):
        c, sqls = montar()
        self.assertEqual(c._nome_ent(T, "trilha_auditoria"), "trilha_auditoria#6")
        self.assertEqual(c._nome_ent(OUTRA, "trilha_auditoria"), "trilha_auditoria")  # a ordem segue para o resto
        self.assertEqual(c._nome_ent(T, "emissao_laudo"), "emissao_laudo")
        sonda = [a for s, a in sqls if "LIMIT 1" in s]
        self.assertEqual(sonda[1], (T, "trilha_auditoria", "trilha\\_auditoria#%"))  # `_` literal no LIKE

    def test_conciliacao_fecha_pelo_nome_do_controle(self):
        for fluxo in (False, True):
            with self.subTest(fluxo=fluxo):
                res = conciliar(montar()[0], fluxo)
                self.assertNotIn("trilha_auditoria", res)
                r = res["trilha_auditoria#6"]
                self.assertTrue(r["principal"])
                self.assertEqual((r["registros_origem"], r["registros_destino"]), (N, N))
                self.assertTrue(r["conferido"])
                s = res["emissao_laudo"]
                self.assertEqual((s["registros_origem"], s["registros_destino"]), (len(SEC), len(SEC)))
                self.assertTrue(s["conferido"])

    def test_sem_o_controle_reproduz_a_execucao_52(self):
        """Sem J-18 (nome só pela ordem): a entidade `trilha_auditoria` com a origem inteira e 0 no destino."""
        for fluxo in (False, True):
            with self.subTest(fluxo=fluxo):
                c = montar(com_controle=False)[0]
                self.assertEqual(c._nome_ent(T, "trilha_auditoria"), "trilha_auditoria#2")
                c2 = montar(nome_ctl="trilha_auditoria#6")[0]
                c2.ent, c2.usadas = {}, set()
                c2.plano = [plano_imp()]  # a ordem nova: a TBIMP é a primeira com a trilha
                nomear(c2, com_controle=False)
                c2.origem = {"trilha_auditoria": c2.origem["trilha_auditoria#6"],
                             "emissao_laudo": c2.origem["emissao_laudo"]}
                r = conciliar(c2, fluxo)["trilha_auditoria"]
                self.assertEqual((r["registros_origem"], r["registros_destino"]), (N, 0))
                self.assertFalse(r["conferido"])

    def test_tabela_nova_e_nome_ocupado_seguem_a_ordem(self):
        c = montar(nome_ctl=None)[0]  # nada no controle: o nome pela ordem, como antes
        self.assertEqual(c._nome_ent(T, "trilha_auditoria"), "trilha_auditoria#2")
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c.__dict__.update({"plano": [plano_imp()], "ent": {}, "usadas": {"trilha_auditoria#6"}, "ctl": "ctl"})
        c._todas = lambda sql, args: [("trilha_auditoria#6",)]
        nomear(c)  # nome do controle já usado por outra entidade (da carga antiga): não é reaproveitado
        self.assertEqual(c._nome_ent(T, "trilha_auditoria"), "trilha_auditoria")


if __name__ == "__main__":
    unittest.main()
