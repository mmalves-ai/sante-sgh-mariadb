"""X-2 (ensaio pc17, exec 114): a pausa que levanta DENTRO de `_servir` (commit do coordenador em `juntou`, ou o
batimento) não pula a marca das tabelas já relatadas pelos gravadores. Sem banco: a agenda e o serviço são falsos."""
import unittest
from unittest import mock

from sante_conector import carga, carga_mapa, paralelo


class _Agenda:
    def __init__(self, *a, **kw):
        self.vivos, self.cons = {}, []
        self.marcou = 0
        _Agenda.ultima = self

    def lancar(self):
        pass

    def somar(self, *a):
        pass

    def marcar_relatadas(self):
        self.marcou += 1


class _Cm:
    def __init__(self):
        self.commits, self._parando = 0, False

    def _commit(self):
        self.commits += 1


class MarcaNaPausa(unittest.TestCase):
    def _rodar(self, erro):
        cm = _Cm()

        def servir(*a, **kw):
            raise erro
        with mock.patch.object(paralelo, "_Agenda", _Agenda), mock.patch.object(paralelo, "_servir", servir), \
                mock.patch.object(paralelo, "_placar", lambda cm: None):
            with self.assertRaises(type(erro)):
                paralelo._carregar_fila(cm, {}, None, 1, {}, [], set())
        return cm, _Agenda.ultima

    def test_pausa_dentro_do_servico_marca_as_relatadas(self):
        cm, ag = self._rodar(carga.PausaPedida())
        self.assertEqual(ag.marcou, 1)
        self.assertTrue(cm._parando)  # o commit da marca não levanta a pausa de novo
        self.assertEqual(cm.commits, 1)

    def test_erro_na_marca_mantem_a_pausa(self):
        class Falha(_Agenda):
            def marcar_relatadas(self):
                raise RuntimeError("banco")
        cm, linhas = _Cm(), []

        def servir(*a, **kw):
            raise carga.PausaPedida()
        with mock.patch.object(paralelo, "_Agenda", Falha), mock.patch.object(paralelo, "_servir", servir), \
                mock.patch.object(paralelo, "_placar", lambda cm: None), \
                mock.patch.object(paralelo, "_linha_log", lambda c, t: linhas.append(t)):
            with self.assertRaises(carga.PausaPedida):
                paralelo._carregar_fila(cm, {}, None, 1, {}, [], set())
        self.assertEqual(len(linhas), 1)
        self.assertIn("RuntimeError", linhas[0])

    def test_erro_nao_marca(self):
        cm, ag = self._rodar(RuntimeError("falha"))
        self.assertEqual(ag.marcou, 0)
        self.assertEqual(cm.commits, 0)


class AndamentoDaConferencia(unittest.TestCase):
    """X-3 (ensaio pc17, exec 116: 5 h de conferência sem linha no log): a conferência escreve o andamento."""

    def test_linhas_de_andamento(self):
        linhas = []
        cm = mock.MagicMock()
        cm.plano = [{"tabela": "T%d" % i, "destinos": ["d"]} for i in range(3)]
        cm._conciliar_em_fluxo.return_value, cm._ids_repetidos.return_value = False, {}
        cm._herdadas, cm.pular, cm.continuar_de = None, set(), None
        cm.pend, cm.pend_repetidas, cm.cont, cm.por_tabela, cm.__dict__["pend_dobradas"] = [], [], {}, {}, None
        with mock.patch.object(paralelo, "_linha_log", lambda c, t: linhas.append(t)), \
                mock.patch.object(carga_mapa, "CONCILIACAO_LOG_S", 0), \
                mock.patch.object(carga, "resumo_pendencias", lambda *a: {}), \
                mock.patch.object(carga, "contar_recusadas", lambda *a: (0, 0, 0)):
            carga_mapa.CargaMapa.conciliar(cm, {})
        self.assertEqual([x.split(",")[0] for x in linhas],
                         ["conferência: 1 de 3 tabelas", "conferência: 2 de 3 tabelas", "conferência: 3 de 3 tabelas",
                          "conferência das tabelas: 3 tabelas", "conferência: pendências herdadas e agregadas",
                          "conferência: resumo das pendências"])
        self.assertTrue(all("última T" in x for x in linhas[:3]))


class MedidaDaJuncao(unittest.TestCase):
    """X-1: a diferença grande vai ao log por atributo (nomes do código e contagens, nunca chaves nem valores)."""

    def test_pequena_nao_mede_grande_mede_por_atributo(self):
        self.assertEqual(paralelo._tamanho_diferenca([("", "vistas", "set", "T", {1, 2})]), {})
        with mock.patch.object(paralelo, "JUNCAO_LOG_MIN", 5):
            por = paralelo._tamanho_diferenca([("", "vistas", "upd", "T", {1, 2, 3}), ("", "ocorr", "upd", "T", {"a": 1}),
                                               ("", "ocorr", "upd", "U", {"b": 1, "c": 2}), ("x", "y", "set", None, 7)])
        self.assertEqual(por, {"vistas": [1, 3], "ocorr": [2, 3], "x.y": [1, 1]})
        linhas = []
        with mock.patch.object(paralelo, "_linha_log", lambda c, t: linhas.append(t)):
            paralelo._log_juncao_grande(None, por, {"rss_mb": 10}, None)
        self.assertEqual(len(linhas), 1)
        self.assertIn("memoria juncao: rss 10 ->", linhas[0])
        self.assertNotIn('"T"', linhas[0])

    def test_soma_das_partes_do_mesmo_gravador(self):  # a diferença chega em partes de até PARTE_JUNCAO elementos
        medida = {}
        with mock.patch.object(paralelo.memoria, "medir", lambda: {"rss_mb": 1}):
            for _ in range(3):
                paralelo._somar_diferenca(medida, "g1", [("", "vistas", "upd", "T", {1, 2})])
            paralelo._somar_diferenca(medida, "g2", [("", "vistas", "upd", "T", {1})])
        self.assertEqual(medida["g1"], [{"vistas": [3, 6]}, {"rss_mb": 1}, 6])
        self.assertEqual(medida["g2"][2], 1)


if __name__ == "__main__":
    unittest.main()
