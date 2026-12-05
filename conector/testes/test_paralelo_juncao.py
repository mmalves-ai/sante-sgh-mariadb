"""Junção da onda em partes (T4): o gravador manda a diferença em partes e o coordenador junta com batimento (que lê o
pedido de pausa) entre elas, com o mesmo resultado da junção inteira. Dados sintéticos, sem banco."""
import os
import types
import unittest
from multiprocessing.connection import Pipe

import hashlib
import time

from sante_conector import paralelo
from sante_conector.depara_compacto import DePara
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


def _dp(n, desloc=0):
    d = DePara()
    for i in range(n):
        h = hashlib.blake2b(str(i).encode(), digest_size=16).digest()
        d[str(i)] = (i + 1 + desloc, h, None if i % 3 else hashlib.sha256(h).digest(),
                     "pai_pendente" if i % 7 == 0 else None, None)
    return d


class JuncaoDeParaCompacto(unittest.TestCase):
    def test_de_para_compacto_grande_e_partido_com_a_classe_e_o_resultado_igual(self):
        n, parte = 5000, 1000
        ops = [("", "existente", "upd", "T", _dp(n, 7)), ("", "existente", "put", "U", _dp(10))]
        partes = list(paralelo._partir(ops, parte))
        fatias = [o[4] for p in partes for o in p if o[2] == "upd"]
        self.assertEqual(len(fatias), n // parte)  # partido, e não inteiro
        self.assertTrue(all(type(f) is DePara and len(f) <= parte for f in fatias))
        self.assertEqual(paralelo._tam("upd", ops[0][4]), n)
        guarda, paralelo.PARTE_JUNCAO = paralelo.PARTE_JUNCAO, parte
        try:
            a = types.SimpleNamespace(prop=types.SimpleNamespace(), existente={"T": _dp(n)})
            b = types.SimpleNamespace(prop=types.SimpleNamespace(), existente={"T": _dp(n)})
            paralelo._juntar(a, ops)
            batidas = []
            paralelo._juntar(b, ops, entre=lambda: batidas.append(1))
        finally:
            paralelo.PARTE_JUNCAO = guarda
        self.assertGreaterEqual(len(batidas), n // parte - 1)
        self.assertEqual(a.existente, b.existente)
        self.assertEqual(dict(b.existente["T"].items()), dict(_dp(n, 7).items()))
        self.assertIs(type(b.existente["T"]), DePara)


class DeParaSobDemanda(unittest.TestCase):
    def _novo(self):
        lidas = []

        def carregar(t):
            lidas.append(t)
            dict.__setitem__(d, t, {"k" + t: (1, b"h" * 16, None, None, None)})
        d = paralelo._DeParaSobDemanda(["A", "B"], carregar)
        dict.__setitem__(d, "C", {})
        return d, lidas

    def test_todas_as_operacoes_coerentes_com_in(self):
        for op in (len, list, lambda d: list(d.keys()), lambda d: dict(d.items()), lambda d: list(d.values()),
                   lambda d: d.copy(), lambda d: d == {}, dict):
            d, lidas = self._novo()
            self.assertIn("A", d)
            self.assertTrue(d)
            op(d)
            self.assertEqual(sorted(lidas), ["A", "B"])
            self.assertEqual(len(d), 3)
            self.assertEqual(sorted(d), ["A", "B", "C"])
            self.assertEqual(set(d.keys()), {"A", "B", "C"})
            self.assertEqual(dict(d.items())["B"], {"kB": (1, b"h" * 16, None, None, None)})
            self.assertEqual(sorted(lidas), ["A", "B"])  # cada uma lida uma vez só

    def test_maquinaria_da_onda_nao_forca_a_leitura(self):
        d, lidas = self._novo()
        cm = types.SimpleNamespace(prop=types.SimpleNamespace(_pend={}, _filhos={}), existente=d)
        paralelo._rastrear(cm)
        paralelo._pre_tocar(cm, frozenset(["A"]), tudo_pequeno=True)
        base = paralelo._base(cm)
        self.assertEqual(paralelo._delta(cm, base), [])
        self.assertEqual(lidas, [])
        self.assertEqual(d["A"], {"kA": (1, b"h" * 16, None, None, None)})
        self.assertEqual(lidas, ["A"])


class CompactoDaOnda(unittest.TestCase):
    def _onda(self, somar):
        """Gravador 1 junta vistas[T]; o gravador 2 pede depois o conteúdo de vistas[T] e de vistas[U]."""
        p1, f1 = Pipe()
        p2, f2 = Pipe()
        pid1 = os.fork()
        if pid1 == 0:
            try:
                p1.close(), p2.close(), f2.close()
                f1.send((0, "fim", ([("", "vistas", "uni", "T", {9})],)))
            finally:
                os._exit(0)
        pid2 = os.fork()
        if pid2 == 0:
            try:
                p1.close(), p2.close(), f1.close()
                time.sleep(1)  # depois da junção do gravador 1
                res = []
                for i, k in enumerate(("T", "U")):
                    f2.send((i + 1, "compacto", ("vistas", k)))
                    res.append(f2.recv()[1:])
                f2.send((0, "fim", ([("", "escalar", "set", None, res)],)))
            finally:
                os._exit(0)
        f1.close(), f2.close()
        cm = types.SimpleNamespace(prop=types.SimpleNamespace(), placar=None, escalar=None,
                                   vistas={"T": {1}, "U": {2}})
        self.assertEqual(paralelo._servir(cm, {p1: pid1, p2: pid2}, [], lambda f: None, somar), [])
        self.assertEqual(cm.vistas, {"T": {1, 9}, "U": {2}})
        return cm.escalar

    def test_recusa_a_chave_juntada_na_onda(self):
        (ok_t, msg), (ok_u, u) = self._onda(frozenset())
        self.assertFalse(ok_t)
        self.assertIn("juntado nesta onda", msg)
        self.assertEqual((ok_u, u), (True, {2}))

    def test_tabela_dividida_fica_fora_da_trava(self):
        (ok_t, t), (ok_u, u) = self._onda(frozenset({"T"}))
        self.assertEqual((ok_t, ok_u, u), (True, True, {2}))


class DesvioDosGravadores(unittest.TestCase):
    """I-2: o desvio (`senao_destino`) registrado por dois gravadores da mesma onda chega ao coordenador somado; antes,
    `self._desvio[t][chave] = alt` alterava o dicionário interno sem anotar a chave e a junção não levava nada."""

    def _onda(self, coord, chaves):
        import copy
        from sante_conector.carga_mapa import CargaMapa
        paralelo._rastrear(coord)
        opss = []
        for ch in chaves:  # cada gravador é uma cópia do coordenador (fork) que grava a sua parte
            g = CargaMapa.__new__(CargaMapa)
            g.prop = types.SimpleNamespace(_pend={}, _filhos={})
            g._desvio = copy.deepcopy(dict(coord._desvio))
            paralelo._rastrear(g)  # o fork herda o dicionário rastreado do coordenador
            base = paralelo._base(g)
            paralelo._ATIVO[0] = True  # só o gravador anota
            try:
                g._registrar_desvio("T", ch, "alt")
            finally:
                paralelo._ATIVO[0] = False
            opss.append(paralelo._delta(g, base))
        for ops in opss:
            paralelo._juntar(coord, ops)

    def test_dois_gravadores_somam_o_desvio(self):
        from sante_conector.carga_mapa import CargaMapa
        coord = CargaMapa.__new__(CargaMapa)
        coord.prop = types.SimpleNamespace(_pend={}, _filhos={})
        coord._desvio = {}
        self._onda(coord, ["k1", "k2"])  # tabela ainda sem desvio no coordenador
        self.assertEqual(dict(coord._desvio["T"]), {"k1": "alt", "k2": "alt"})
        self._onda(coord, ["k3", "k4"])  # tabela já com desvio: alteração no lugar da chave de cima
        self.assertEqual(dict(coord._desvio["T"]), {"k1": "alt", "k2": "alt", "k3": "alt", "k4": "alt"})
        self.assertEqual(coord._desvio_de("T", "k4"), "alt")


if __name__ == "__main__":
    unittest.main()
