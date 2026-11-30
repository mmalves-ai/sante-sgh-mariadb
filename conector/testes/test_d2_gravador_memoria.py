"""carga-memoria D2: memória do gravador (medida) e trava de memória no `pegar` da fila.

Medida (tracemalloc, dados sintéticos, sem banco): o que o gravador guarda por linha da tabela em curso (de-para,
vistas, resumo da origem) e o de-para de um pai relido do banco. Só tamanhos."""
import os
import sys
import tracemalloc
import unittest

from sante_conector import paralelo
from sante_conector.depara_compacto import DePara, ResumoOrigem

N = int(os.environ.get("D2_N", "200000"))


def _medir(fazer):
    tracemalloc.start(1)
    try:
        a = tracemalloc.get_traced_memory()[0]
        obj = fazer()
        return obj, (tracemalloc.get_traced_memory()[0] - a) / N
    finally:
        tracemalloc.stop()


class Medida(unittest.TestCase):
    def test_bytes_por_linha(self):
        chaves = ["%d|%d" % (i, 20240000 + i % 997) for i in range(N)]  # chave típica (2 colunas)
        h, hd = bytes(16), bytes(32)
        _, b_chave = _medir(lambda: ["%d|%d" % (i, 20240000 + i % 997) for i in range(N)])
        _, b_ex = _medir(lambda: _de_para(chaves, h, hd))
        _, b_vi = _medir(lambda: set(chaves))
        _, b_or = _medir(lambda: _origem(chaves))
        print("\nD2 medida (B/linha): chave %.0f, de-para %.0f, vistas %.0f, origem %.0f, soma %.0f"
              % (b_chave, b_ex, b_vi, b_or, b_chave + b_ex + b_vi + b_or))
        self.assertLess(b_ex, 200)


class MedidaGravador(unittest.TestCase):
    """FCREFUND (fatia l8_01 ampliada, como test_m2) num gravador: o que cresce no processo durante a tabela, por linha
    de código (tracemalloc, diferença antes/depois da tabela)."""

    def test_crescimento_na_tabela(self):
        import time
        from sante_conector import carga_mapa, conferencia, memoria
        from sante_conector.sintetica_d import l8_01
        from testes import test_m2_lote_fcrefund as m2
        n = int(os.environ.get("D2_LINHAS", "20000"))
        cls, orig = carga_mapa.CargaMapa, carga_mapa.CargaMapa._tabela
        res = []

        def tabela(self, p):
            if p["tabela"] != "FCREFUND":
                return orig(self, p)
            memoria.liberar()
            if not tracemalloc.is_tracing():
                tracemalloc.start(1)
            a, m0, t0 = tracemalloc.take_snapshot(), memoria.medir(), time.perf_counter()
            try:
                return orig(self, p)
            finally:
                b, m1 = tracemalloc.take_snapshot(), memoria.medir()
                top = b.compare_to(a, "lineno")[:12]
                print("\nD2 gravador pid %d FCREFUND %d linhas %.1fs: privado +%s MB; por linha (B):" % (
                    os.getpid(), n, time.perf_counter() - t0,
                    (m1["privado_mb"] or 0) - (m0["privado_mb"] or 0)), file=sys.stderr)
                for s in top:
                    print("  %s:%d %.0f" % (os.path.basename(s.traceback[0].filename), s.traceback[0].lineno,
                                            s.size_diff / n), file=sys.stderr, flush=True)
        ant = {k: os.environ.get(k) for k in ("CONECTOR_GRAVADORES", "CONECTOR_V6B_TABELAS")}
        os.environ["CONECTOR_GRAVADORES"], os.environ["CONECTOR_V6B_TABELAS"] = "2", "TBMATMED,FCREFUND"
        l8_01.linhas, l8_01.PREPARO_DESTINO = (lambda r, ins: m2._linhas_mista(r, ins, 20, (4, 5), n)), m2.PREP
        cls._tabela = tabela
        try:
            r = conferencia.conferir("l8_01")
        finally:
            cls._tabela = orig
            l8_01.linhas, l8_01.PREPARO_DESTINO = m2._orig_linhas, m2._orig_prep
            for k, x in ant.items():
                os.environ.pop(k, None) if x is None else os.environ.__setitem__(k, x)
        res.append(r)


class TravaNoPegar(unittest.TestCase):
    def _fila(self, ests):
        return paralelo._Fila({}, len(ests), set(), lambda i: [(ests[i], (i, 0), i)])

    def test_cede_a_maior_que_cabe_e_espera_com_outra_correndo(self):
        f = self._fila([10, 5_000_000, 100])
        cabe = lambda est: est <= 1000  # noqa: E731
        self.assertEqual(f.pegar(None, cabe)[1], 2)  # a maior que cabe (a de 5 M não cabe)
        self.assertEqual(f.pegar(None, cabe)[1], 0)
        self.assertIsNone(f.pegar(None, cabe))  # só a grande, e outras correndo: espera
        f.relatar(2)
        f.relatar(0)
        self.assertEqual(f.pegar(None, cabe)[1], 1)  # nada correndo: a maior vai (a carga nunca para)

    def test_sem_trava_igual_ao_anterior(self):
        a, b = self._fila([10, 500, 100]), self._fila([10, 500, 100])
        self.assertEqual([a.pegar()[1] for _ in range(3)], [b.pegar(None, None)[1] for _ in range(3)])

    def test_projecao(self):
        med = {"mb": 14000.0}
        t = paralelo.Trava(lambda: [1, 2], limite=16384, medir=lambda ps: med["mb"])
        t.frac_grav = 0  # H1: a medida falsa dá o mesmo total para qualquer pid; aqui vale só a base fixa
        self.assertEqual((t.folga, t.kb, t.base_grav), (1024, 0.5, 2048))
        cabe = t.cabe()
        self.assertTrue(cabe(2_000_000))   # 14000 + ~977 MB <= 15360
        self.assertFalse(cabe(4_000_000))  # 14000 + ~1953 MB > 15360
        self.assertEqual(t.novos(3), 0)    # 1360 MB livres: nenhum gravador novo de 2048
        med["mb"] = 8000.0
        self.assertEqual(t.novos(5), 3)
        self.assertIsNone(paralelo.Trava(lambda: [], limite=0).cabe())
        self.assertEqual(paralelo.Trava(lambda: [], limite=0).novos(4), 4)
        self.assertGreater(paralelo._privado_mb(os.getpid()), 0)


class SoltarPosTarefa(unittest.TestCase):
    def test_solta_depara_lido_e_cache_de_pai_grande(self):
        import types
        lidas = []
        cm = types.SimpleNamespace()
        cm.existente = paralelo._DeParaSobDemanda([], lambda t: (lidas.append(t), dict.__setitem__(
            cm.existente, t, {"k%d" % i: i for i in range(30)})))
        dict.__setitem__(cm.existente, "PAI", {"k%d" % i: i for i in range(30)})
        dict.__setitem__(cm.existente, "MINHA", {"k%d" % i: i for i in range(30)})
        dict.__setitem__(cm.existente, "PEQ", {"k": 1})
        cm._origem_pai = paralelo._Rastreado({("ORIG", "C"): {i: i for i in range(30)}, ("P2", "C"): {1: 1}})
        cm._grupos = ("dt", {}, {})
        ant_min, ant_so = os.environ.get("CONECTOR_ESTADO_MIN"), set(paralelo._SO_CACHE)
        os.environ["CONECTOR_ESTADO_MIN"] = "20"
        paralelo._SO_CACHE.clear()
        paralelo._SO_CACHE.update({"PAI", "PEQ"})
        try:
            soltos = paralelo._soltar_pos_tarefa(cm, "MINHA")
            self.assertEqual(soltos, {"PAI", "ORIG"})
            self.assertFalse(dict.__contains__(cm.existente, "PAI"))
            self.assertTrue(dict.__contains__(cm.existente, "MINHA"))  # a da tarefa e a pequena ficam
            self.assertTrue(dict.__contains__(cm.existente, "PEQ"))
            self.assertEqual(list(dict.keys(cm._origem_pai)), [("P2", "C")])
            self.assertIsNone(cm._grupos)
            self.assertIn("PAI", cm.existente)  # relido sob demanda, com o conteúdo do banco
            self.assertEqual(cm.existente["PAI"]["k3"], 3)
            self.assertEqual(lidas, ["PAI"])
        finally:
            paralelo._SO_CACHE.clear()
            paralelo._SO_CACHE.update(ant_so)
            os.environ.pop("CONECTOR_ESTADO_MIN", None) if ant_min is None else \
                os.environ.__setitem__("CONECTOR_ESTADO_MIN", ant_min)


def _de_para(chaves, h, hd):
    d = DePara()
    for i, k in enumerate(chaves):
        d[k] = (i + 1, h, hd, None, None)
    return d


def _origem(chaves):
    d = ResumoOrigem()
    for k in chaves:
        d[k] = "ab" * 32
    return d


if __name__ == "__main__":
    unittest.main()
