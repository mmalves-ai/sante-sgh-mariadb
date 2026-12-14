"""J-10: soma de controle do registro de destino adotado por várias linhas da origem (`adotar:`). A linha que adota guarda
o resumo do registro relido depois da sua mescla; a linha anterior guardou o de antes, e a mescla seguinte (coluna vazia
preenchida, ADR 0007, sem perda) o deixa velho. Execução 48: alta_medica (165.097 registros adotados, 736.467 linhas),
titular_cobertura, solicitante_externo e guia_fonte_pagadora divergiam só na soma com a contagem fechada. O registro
coerente (o resumo atual é o de alguma das suas linhas) entra com o resumo do registro nos dois lados; o registro mudado
depois da última linha continua divergente. Caminho antigo e em fluxo (X-3). Só dado sintético, sem banco."""
import hashlib
import unittest
from unittest import mock

from sante_conector import carga_mapa, conciliar_fluxo, paralelo
from sante_conector.carga_mapa import canon
from sante_conector.depara_compacto import ResumoOrigem
from testes.test_s15_p_adotadas import grupos as controle, rotear

T = "TBALTA"
N = 3000
COLS = [{"coluna": "TXT", "destino": "valor", "regra": "direta", "referencia": None, "depara": None}]


def resumo(v):
    return hashlib.sha256(canon(v).encode()).hexdigest()


def rodar(fluxo, mudado=False, sem_grupo=False):
    # registro r por 3 linhas (k3r, k3r+1, k3r+2): a primeira guardou "v<r>" (antes da mescla), as outras "v<r>x"
    ks = ["k%d" % i for i in range(N)]
    vistas = paralelo.CompactoPartes(set())
    origem = paralelo.CompactoPartes(ResumoOrigem())
    for j, k in enumerate(ks):
        vistas.add(k)
        r = j // 3
        origem[k] = resumo("v%d" % r if j % 3 == 0 else "v%dx" % r)
        if j % 700 == 699:
            vistas.despejar()
            origem.despejar()
    final = lambda r: "v%dy" % r if mudado and r == 5 else "v%dx" % r  # noqa: E731
    linhas = [(k, final(j // 3), 0) for j, k in enumerate(ks)]
    grupos = [(k, 1000 + j // 3) for j, k in enumerate(ks)]
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"vistas": {T: vistas}, "origem": {"alta": origem}, "aguardam": {},
                       "existente": {T: {k: (1, b"", None, None, None) for k in ks}}, "_excluidas": {T: set()},
                       "pular": set(), "ctl": "ctl"})
    c._pendencia = lambda *a, **kw: None
    c._nome_ent = lambda t, dt: dt
    c._info = lambda dt: {"versao": (True,), "alterado_em": (True,), "valor": (True,)}

    def todas(sql, args):
        if "SELECT chave_original FROM" in sql:
            return []
        return list(linhas)
    ctl = controle(T, "alta", [] if sem_grupo else grupos)  # S15-P: as consultas da adoção no controle falso
    c._todas, c._linhas_fluxo = rotear(ctl, todas, lambda sql, args: iter(todas(sql, args)))
    p = {"tabela": T, "destinos": ["alta"], "colunas": {"alta": COLS}, "duas_fases": set(), "opcoes": {}}
    res = {}
    with mock.patch.object(conciliar_fluxo, "POR_BALDE", 97), mock.patch.object(conciliar_fluxo, "LOTE", 8):
        if fluxo:
            assert c._conciliar_em_fluxo(p)
            c._conciliar_tabela_fluxo(p, {T: N}, res)
        else:
            c._conciliar_tabela(p, {T: N}, res)
    return res["alta"]


class J10SomaAdocao(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict("os.environ", {"CONECTOR_ESTADO_MIN": "1000", "CONECTOR_X3": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_registro_adotado_coerente_fecha(self):
        for fluxo in (False, True):
            r = rodar(fluxo)
            self.assertTrue(r["conferido"], (fluxo, r))
            self.assertEqual((r["adotadas_coerentes"], r["registros_destino"]), (N, N))

    def test_sem_o_grupo_diverge_como_na_execucao_48(self):
        for fluxo in (False, True):
            self.assertFalse(rodar(fluxo, sem_grupo=True)["conferido"], fluxo)

    def test_registro_mudado_depois_da_ultima_linha_diverge(self):
        for fluxo in (False, True):
            r = rodar(fluxo, mudado=True)
            self.assertFalse(r["conferido"], fluxo)
            self.assertEqual(r["adotadas_coerentes"], N - 3)

    def test_antigo_e_fluxo_mesma_soma(self):
        a, b = rodar(False), rodar(True)
        self.assertEqual(a["adotadas_coerentes"], b["adotadas_coerentes"])
        self.assertEqual(a["conferido"], b["conferido"])


if __name__ == "__main__":
    unittest.main()


class J10DiagSoma(unittest.TestCase):
    def test_por_chave_separa_conta_de_perda(self):
        from sante_conector import diag_soma
        g = {"a1": "v", "a2": "vx", "a3": "vx", "b1": "w", "b2": "w", "s1": "z", "s2": "q"}  # resumo guardado
        d = {"a1": "vx", "a2": "vx", "a3": "vx", "b1": "wy", "b2": "wy", "s1": "z", "s2": "q2", "s3": "n"}
        reg = {"a1": 1, "a2": 1, "a3": 1, "b1": 2, "b2": 2}
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c.__dict__.update({"ctl": "ctl"})
        c._nome_ent = lambda t, dt: dt
        c._info = lambda dt: {"valor": (True,)}

        def sql(q, args):
            if "hash_destino" in q:
                return iter((k, hashlib.sha256(canon(v).encode()).digest()) for k, v in g.items())
            return iter((k, v, 0) for k, v in d.items())
        c._todas, c._linhas_fluxo = rotear(controle(T, "alta", list(reg.items())), None, sql)
        p = {"tabela": T, "destinos": ["alta"], "colunas": {"alta": COLS}, "duas_fases": set(), "opcoes": {}}
        r = diag_soma.por_chave(c, p, 0)
        self.assertEqual(r, {"chaves": 8, "iguais": 3, "dif_adotado_coerente": 1, "dif_adotado_incoerente": 2,
                             "dif_sem_adocao": 1, "so_no_destino": 1, "sem_resumo_guardado": 0})
        self.assertIn("entidade_destino='alta'", diag_soma.grupos_sql("ctl", "alta"))


class J10ColunaPendencias(unittest.TestCase):
    setUp = J10SomaAdocao.setUp

    def test_descartada_e_desviada_entram_na_coluna(self):
        f = carga_mapa.pendencias_coluna
        # solicitante_externo, execução 48: 7.660 lidas, 7.659 gravadas, 1 descartada_lixo
        r = {"registros_origem": 7660, "registros_destino": 7659, "recusados": 0, "descartados_provados": 1,
             "desviados": 0, "principal": True}
        self.assertEqual(r["registros_origem"] - r["registros_destino"] - f(r), 0)
        self.assertEqual(f({"recusados": 2, "descartados_provados": 3, "desviados": 5, "principal": True}), 10)
        self.assertEqual(f({"recusados": 0, "descartados_provados": 0, "desviados": 50, "principal": False}), 0)

    def test_conciliacao_traz_principal(self):
        for fluxo in (False, True):
            self.assertIn("principal", rodar(fluxo))
