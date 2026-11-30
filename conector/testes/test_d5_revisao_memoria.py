"""carga-memoria D5 (revisão do D1 a D3): (1) a memória da CHECK é do processo (fora do estado e da mensagem) e as
sentinelas sobrevivem ao pickle com a identidade; (2) memória indexada pelo texto da cláusula e sem memorizar a CHECK
do servidor com função de tempo; (3) `_fim_onda` solta os caches de pai só das tabelas sem leitor; (4) a trava de
memória soma à tarefa o de-para dos pais que o gravador relê do banco. Só dados falsos."""
import os
import pickle
import unittest

from sante_conector import carga_mapa, paralelo

try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes.test_d3_branco_check import _motor_check
    from testes.test_continuar import _CM
except ImportError:
    from test_d3_branco_check import _motor_check
    from test_continuar import _CM


class MemoriaDaCheckLocal(unittest.TestCase):
    def test_fora_do_estado_e_sentinela_no_pickle(self):
        for n in ("_memo_check", "_meta_check"):
            self.assertIn(n, paralelo._FORA)
            self.assertIn(n, paralelo._NAO_ENVIA)
        for s in (carga_mapa._NAO_NULO, carga_mapa._NAO_SEI, carga_mapa._SEM_VALOR):
            self.assertIs(pickle.loads(pickle.dumps(s, protocol=pickle.HIGHEST_PROTOCOL)), s)
            self.assertIs(pickle.loads(pickle.dumps({(s, 1): s}))[(s, 1)], s)

    def test_indexada_pelo_texto_da_clausula(self):
        cm = _motor_check()
        cls, nulo = cm._meta_check["d"]
        v = {"operacao": "outra", "preco_fabrica": None, "preco_maximo_consumidor": None, "nome": "x", "fim": None,
             "ini": None}
        self.assertFalse(cm._cabe_check("d", v, set()))
        cm._meta_check["d"] = (list(reversed(cls)), nulo)  # outra ordem da lista: a memória não troca as cláusulas
        ok = dict(v, operacao="inclusao")
        sem = _motor_check()
        sem._meta_check["d"] = (list(reversed(cls)), nulo)
        self.assertEqual(cm._cabe_check("d", ok, set()), sem._cabe_check("d", ok, set()))
        self.assertTrue(all(k[1] in {c for c, _ in cls} for k in cm._memo_check))

    def test_funcao_de_tempo_no_servidor_nao_memoriza(self):
        cm = _motor_check()
        cl = "`fim` is null or `fim` <= curdate()"
        cm._meta_check = {"d": ([(cl, carga_mapa._check_tokens(cl))], {})}
        for _ in range(3):
            self.assertTrue(cm._cabe_check("d", {"fim": 5}, set()))
        self.assertEqual(cm.servidor, 3)
        cl2 = "char_length(`fim`) > 0"  # sem função de tempo: memoriza
        cm._meta_check = {"d": ([(cl2, carga_mapa._check_tokens(cl2))], {})}
        for _ in range(3):
            cm._cabe_check("d", {"fim": "x"}, set())
        self.assertEqual(cm.servidor, 4)


class CachesDePaiSoSemLeitor(unittest.TestCase):
    def test_solta_so_a_sem_leitor(self):
        ant = os.environ.get("CONECTOR_ESTADO_MIN")
        os.environ["CONECTOR_ESTADO_MIN"] = "20"
        try:
            cm = _CM(2, 50)
            cm._origem_pai = {("T0", "C"): {1: 1}, ("T1", "C"): {1: 1}}
            banco = set()
            paralelo._fim_onda(cm, 0, [0], None, log=False, livre=lambda j: j == 0, propria=lambda j: True,
                               banco=banco)
            self.assertNotIn("T0", cm.existente)
            self.assertNotIn("T1", cm.existente)  # solta por ser própria: vai ao banco
            self.assertEqual(banco, {"T1"})
            self.assertEqual(list(cm._origem_pai), [("T1", "C")])  # ainda lida: o cache fica
        finally:
            os.environ.pop("CONECTOR_ESTADO_MIN", None) if ant is None else \
                os.environ.__setitem__("CONECTOR_ESTADO_MIN", ant)


class TravaComDeParaDosPais(unittest.TestCase):
    def test_pais_somam_a_estimativa(self):
        t = paralelo.Trava(lambda: [], limite=16384, medir=lambda ps: 10000)
        self.assertAlmostEqual(t.depara_mb(14_000_000), 14_000_000 * 360 / 1048576)
        cabe = t.cabe()
        self.assertTrue(cabe(1000))
        self.assertTrue(cabe(1000, 0))
        self.assertFalse(cabe(1000, t.depara_mb(30_000_000)))  # ~8,3 GB > 5,36 GB livres
        f = paralelo._Fila({}, 2, set(), lambda i: [((10, 100)[i], (i, 0), i)])
        pais = {0: 0, 1: t.depara_mb(30_000_000)}
        self.assertEqual(f.pegar(None, cabe, pais.get)[1], 0)  # a maior (1) não cabe com o de-para do pai
        self.assertIsNone(f.pegar(None, cabe, pais.get))
        self.assertEqual(t.novos(4, 0, 0), 2)
        self.assertEqual(t.novos(4, 0, t.depara_mb(14_000_000)), 0)

    def test_agenda_pais_pelos_leitores_e_desconto(self):
        import types
        ag = types.SimpleNamespace(trava=paralelo.Trava(lambda: [], limite=1, medir=lambda ps: 0),
                                   cm=types.SimpleNamespace(plano=[{"tabela": "P"}, {"tabela": "Q"}, {"tabela": "F"}]),
                                   contagens={"P": 14_000_000, "Q": 10}, pais={2: {0, 1}}, tem={"g": {1}})
        ag._linhas = lambda j: paralelo._Agenda._linhas(ag, j)
        ag.n_depara = {}
        ag._n_depara = lambda j: paralelo._Agenda._n_depara(ag, j)
        from unittest import mock
        with mock.patch.dict(os.environ, {"CONECTOR_DEPARA_BLOCO_MIN": "0"}):  # pai inteiro (D7 desligado)
            mb = paralelo._Agenda._pais_mb(ag, 2)
            self.assertAlmostEqual(mb, (14_000_010) * 360 / 1048576)
            self.assertAlmostEqual(paralelo._Agenda._pais_mb(ag, 2, "g"), 14_000_000 * 360 / 1048576)
            self.assertEqual(paralelo._Agenda._pais_mb(ag, 0, "g"), 0)
        # D10: o pai por bloco (>= CONECTOR_DEPARA_BLOCO_MIN entradas) custa no máximo o LRU dele; o pequeno, inteiro
        with mock.patch.dict(os.environ, {"CONECTOR_DEPARA_BLOCO_MIN": "1000000", "CONECTOR_DEPARA_LRU_MB": "256"}):
            self.assertAlmostEqual(paralelo._Agenda._pais_mb(ag, 2), 256 + 10 * 360 / 1048576)
            self.assertAlmostEqual(paralelo._Agenda._pais_mb(ag, 2, "g"), 256)
        with mock.patch.dict(os.environ, {"CONECTOR_DEPARA_BLOCO_MIN": "1000000", "CONECTOR_DEPARA_LRU_MB": "9000"}):
            self.assertAlmostEqual(paralelo._Agenda._pais_mb(ag, 2, "g"), 14_000_000 * 360 / 1048576)  # LRU > tabela


if __name__ == "__main__":
    unittest.main()
