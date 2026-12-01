"""U-b (ensaio 9, 01/12/2026): memória do GRAVADOR na tabela grande e na junção.

Medida real: o gravador da TBVLRMEM (6,19 M linhas, 3 destinos, `agrupar:TAB`) chegou a ~8,8 GB privados e a junção
dela levou a VM ao pico de 17 GiB (gravador + coordenador). Este teste mede, só com dados sintéticos e sem banco, com as
classes reais (`DePara`, `ResumoOrigem`, `_Rastreado`, `_delta`, `_partir`, `_Agenda.sem_depara_grande`):
- o estado que o gravador guarda por linha da tabela em curso, por parte (chave, vistas, de-para dos 3 destinos com as
  chaves `chave/destino`, resumo da origem, grupos do `_montar_grupos`), em bytes por linha (tracemalloc);
- o pico da diferença da junção (`_partir(_delta(...))`) por linha, antes (de-para inteiro picado em lista de pares) e
  depois da correção (só a marca `_NoBanco`, porque o coordenador nunca guarda o de-para da tabela grande, D1);
- que o coordenador trata a marca como tratava o de-para (nome em `banco`, contagem em `tocadas`, nada juntado).
U_B_N (padrão 300000) muda a escala. Só tamanhos."""
import os
import tracemalloc
import types
import unittest

from sante_conector import paralelo
from sante_conector.depara_compacto import DePara, ResumoOrigem

N = int(os.environ.get("U_B_N", "300000"))
T = "TVLR"
DTS = ("fonte_x", "edicao_x")  # destinos secundários (antes) da tabela; o principal usa a chave da linha
H, HD = bytes(range(16)), bytes(range(32))


def _medir(fazer):
    tracemalloc.start(1)
    try:
        a = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        obj = fazer()
        atual, pico = tracemalloc.get_traced_memory()
        return obj, (atual - a) / N, (pico - a) / N
    finally:
        tracemalloc.stop()


def _cm():
    cm = types.SimpleNamespace(existente={}, cont={}, prop=types.SimpleNamespace(_pend={}, _filhos={}))
    paralelo._rastrear(cm)
    return cm


def _encher(ex):
    d = DePara()
    for i in range(N):
        k = "%d|%d|2024-%02d-%02d" % (1 + i % 7, 20000 + i, 1 + i % 12, 1 + i % 28)
        d[k] = (i + 1, H, HD, None, None)
        for dt in DTS:
            d["%s/%s" % (k, dt)] = (1 + i % 7, H, HD, None, None)
    ex[T] = d
    return d


class EstadoPorLinha(unittest.TestCase):
    def test_partes_do_estado(self):
        ks = []
        _, b_ch, _ = _medir(lambda: ks.extend("%d|%d|2024-%02d-%02d" % (1 + i % 7, 20000 + i, 1 + i % 12, 1 + i % 28)
                                              for i in range(N)))
        _, b_vi, _ = _medir(lambda: set(ks))

        def depara():
            d = DePara()
            for i, k in enumerate(ks):
                d[k] = (i + 1, H, HD, None, None)
                for dt in DTS:
                    d["%s/%s" % (k, dt)] = (1, H, HD, None, None)
            return d
        _, b_ex, _ = _medir(depara)

        def origem():
            r = []
            for e in ("p",) + DTS:
                d = ResumoOrigem()
                for k in ks:
                    d[k if e == "p" else "%s/%s" % (k, e)] = "ab" * 32
                r.append(d)
            return r
        _, b_or, _ = _medir(origem)

        def grupos():  # `CargaMapa._montar_grupos`: {chave: (grupo, posição)} e os membros de cada grupo
            por_linha, membros = {}, {}
            for k in ks:
                g = k.split("|", 1)[0]
                ms = membros.setdefault(g, [])
                por_linha[str(k)] = (g, len(ms) + 1)
                ms.append(k)
            return por_linha, membros
        _, b_gr, _ = _medir(grupos)
        soma = b_ch + b_vi + b_ex + b_or + b_gr
        print("\nU-b estado por linha (B): chave %.0f, vistas %.0f, de-para 3 destinos %.0f, origem 3 entidades %.0f,"
              " grupos %.0f; soma %.0f (6,19 M linhas: %.1f GB)"
              % (b_ch, b_vi, b_ex, b_or, b_gr, soma, soma * 6.19e6 / 1e9))
        self.assertLess(soma, 1500)


class Juncao(unittest.TestCase):
    def tearDown(self):
        paralelo._GRANDES[0] = frozenset()
        paralelo._ATIVO[0] = False

    def _pico(self, grandes):
        paralelo._GRANDES[0] = frozenset(grandes)
        cm = _cm()
        base = paralelo._base(cm)
        paralelo._ATIVO[0] = True
        _encher(cm.existente)
        paralelo._ATIVO[0] = False
        partes, _, pico = _medir(lambda: [len(p) for p in paralelo._partir(paralelo._delta(cm, base))])
        return cm, base, partes, pico

    def test_juncao_sem_o_depara_da_tabela_grande(self):
        _, _, partes_antes, antes = self._pico(())
        cm, base, partes, depois = self._pico({T})
        print("\nU-b junção: pico da diferença %.0f B por linha antes (%d partes), %.1f B depois (%d parte)"
              % (antes, len(partes_antes), depois, len(partes)))
        ops = paralelo._delta(cm, base)
        ex = [o for o in ops if o[1] == "existente"]
        self.assertEqual(len(ex), 1)
        self.assertIsInstance(ex[0][4], paralelo._NoBanco)
        self.assertEqual(int(ex[0][4]), 3 * N)
        self.assertLess(depois, 1.0, "a junção ainda carrega o de-para da tabela grande")
        self.assertGreater(antes, 100)

    def test_coordenador_trata_a_marca(self):
        paralelo._GRANDES[0] = frozenset({T})
        cm = _cm()
        cm.existente = {T: {"velho": 1}, "PEQ": {}}
        ag = object.__new__(paralelo._Agenda)
        ag.antigo, ag.grandes, ag.banco, ag.tocadas, ag.cm = False, frozenset({T}), set(), {}, cm
        ops = [("", "existente", "put", T, paralelo._NoBanco(7)), ("", "existente", "upd", "PEQ", {"a": 1}),
               ("", "cont", "add", "x", 1)]
        resto = ag.sem_depara_grande(ops)
        self.assertEqual(resto, ops[1:])
        self.assertEqual(ag.banco, {T})
        self.assertEqual(ag.tocadas, {T: 7})
        self.assertNotIn(T, cm.existente)

    def test_estado_leva_as_grandes(self):
        import pickle
        paralelo._GRANDES[0] = frozenset({T})
        cm = types.SimpleNamespace(existente={}, cont={})
        est = pickle.loads(paralelo._estado_gravador(cm))
        self.assertEqual(est["grandes"], frozenset({T}))


if __name__ == "__main__":
    unittest.main()
