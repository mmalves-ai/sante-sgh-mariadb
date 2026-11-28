"""Junção da onda em partes (T4): o gravador manda a diferença em partes e o coordenador junta com batimento (que lê o
pedido de pausa) entre elas, com o mesmo resultado da junção inteira. Dados sintéticos, sem banco."""
import os
import types
import unittest
from multiprocessing.connection import Pipe

from sante_conector import paralelo
from sante_conector.carga import Batimento, Placar

N = 300_000  # linhas sintéticas da tabela grande


def _ops():
    return [
        ("", "existente", "upd", "T", {("k%d" % i,): (i, "h", "hd", None, True) for i in range(N)}),
        ("", "vistas", "uni", "T", set(range(N))),
        ("", "pend", "ext", None, [("T", i, "regra") for i in range(N // 3)]),
        ("", "contador", "add", "T", 7),
        ("", "por_tabela", "put", "T", {"linhas": N, "segundos": 2.0, "linhas_por_segundo": N / 2}),
        ("", "escalar", "set", None, 42),
        ("", "existente", "del", "velha", None),
    ]


def _cm():
    cm = types.SimpleNamespace(prop=types.SimpleNamespace(), placar=None)
    cm.existente, cm.vistas, cm.pend = {"T": {("k0",): "antigo"}, "velha": {}}, {}, [("X", 0, "r")]
    cm.contador, cm.por_tabela, cm.escalar = {"T": 3}, {}, 0
    return cm


class Juncao(unittest.TestCase):
    def test_partes_dao_o_mesmo_resultado(self):
        a, b = _cm(), _cm()
        paralelo._juntar(a, _ops())
        batidas = []
        paralelo._juntar(b, _ops(), entre=lambda: batidas.append(1))
        for at in ("existente", "vistas", "pend", "contador", "por_tabela", "escalar"):
            self.assertEqual(getattr(a, at), getattr(b, at), at)
        self.assertGreaterEqual(len(batidas), (N + N + N // 3) // paralelo.PARTE_JUNCAO - 1)
        partes = list(paralelo._partir(_ops()))
        self.assertTrue(all(sum(paralelo._tam(o[2], o[4]) for o in p) <= paralelo.PARTE_JUNCAO for p in partes))
        self.assertEqual(sum(len(o[4]) for p in partes for o in p if o[2] == "upd"), N)

    def test_coordenador_pulsa_e_le_a_pausa_durante_a_juncao_grande(self):
        """Um gravador (fork) manda a diferença grande em partes; o batimento (intervalo 0) roda durante a junção e o
        progresso, que lê o pedido de pausa da plataforma, é chamado; o resultado é o da junção inteira."""
        pai, filho = Pipe()
        pid = os.fork()
        if pid == 0:
            try:
                pai.close()
                for parte in paralelo._partir(_ops()):
                    filho.send((0, "parte", (parte,)))
                filho.send((0, "fim", ([],)))
            finally:
                os._exit(0)
        filho.close()
        cm, ref = _cm(), _cm()
        paralelo._juntar(ref, _ops())
        cm.placar = Placar()
        chamadas = []

        def progresso(frac, etapa):  # como o motor: o progresso lê o pedido de pausa da plataforma
            chamadas.append(etapa)
            if len(chamadas) == 3:
                cm.placar.pedir_pausa()
        cm.progresso = Batimento(progresso)
        cm.progresso(0.5, "carregando em paralelo")
        chamadas.clear()
        intervalo, Batimento.INTERVALO = Batimento.INTERVALO, 0
        try:
            pausados = paralelo._servir(cm, {pai: pid}, [], lambda f: None)
        finally:
            Batimento.INTERVALO = intervalo
        self.assertEqual(pausados, [])
        self.assertGreaterEqual(len(chamadas), 10)  # batimentos ao longo das partes e da junção
        self.assertTrue(cm.placar.pausa_pedida)  # a pausa foi lida durante a junção
        for at in ("existente", "vistas", "pend", "contador", "por_tabela", "escalar"):
            self.assertEqual(getattr(cm, at), getattr(ref, at), at)


if __name__ == "__main__":
    unittest.main()
