"""U-c: o compactado (vistas/origem/aguardam de tabela grande) sai do heap do coordenador quando a última tabela
leitora termina (`livre`), vai ao arquivo de despejo e a conciliação ainda o abre igual. Teste sintético, sem banco."""
import hashlib
import io
import os
import pickle
import random
import types
import unittest
from contextlib import redirect_stderr
from unittest import mock

from sante_conector import paralelo


def _anon_mb():
    """Memória anônima (privada) do processo, em MB."""
    with open("/proc/self/smaps_rollup") as f:
        for ln in f:
            if ln.startswith("Anonymous:"):
                return int(ln.split()[1]) / 1024
    return None


def _resumo(x):
    return hashlib.sha256(repr(sorted(x.items()) if isinstance(x, dict) else sorted(x)).encode()).hexdigest()


class CM:
    def __init__(self, plano):
        self.plano, self.vistas, self.origem, self.aguardam, self.existente = plano, {}, {}, {}, {}

    def _nome_ent(self, t, dt):
        return "%s>%s" % (t, dt)


class UcCompactadoDisco(unittest.TestCase):
    def setUp(self):
        os.environ["CONECTOR_ESTADO_MIN"] = "1000"

    def tearDown(self):
        os.environ.pop("CONECTOR_ESTADO_MIN", None)

    def test_compactado_volta_a_zero_e_privado_cai(self):
        rnd = random.Random(7)
        plano = [{"tabela": "T%d" % i, "destinos": ["d%d" % i]} for i in range(3)]
        cm = CM(plano)
        esperado = {}
        for i, p in enumerate(plano):  # 3 x 2 conjuntos de 400 mil chaves aleatórias (comprimem pouco)
            t, e = p["tabela"], cm._nome_ent(p["tabela"], p["destinos"][0])
            cm.vistas[t] = {rnd.getrandbits(62) for _ in range(400000)}
            cm.origem[e] = {rnd.getrandbits(62): i for _ in range(400000)}
            esperado[t] = (_resumo(cm.vistas[t]), _resumo(cm.origem[e]), len(cm.origem[e]))
            paralelo._compactar_tabela(cm, p)  # como o gravador devolve a tabela inteira: já compactada
            self.assertIsInstance(cm.vistas[t], paralelo.Compacto)
        paralelo.memoria.liberar()
        antes = _anon_mb()
        feitas = set()
        # leitores: T0 é lida por T2; T1 sem leitor; T2 sem leitor
        leit = {0: {2}, 1: set(), 2: set()}
        livre = lambda j: j in feitas and leit[j] <= feitas  # noqa: E731
        med = []
        sem_banco = types.SimpleNamespace(Connection=type("SemBanco", (), {}))  # stub do pymysql sem `connections`
        with redirect_stderr(io.StringIO()), \
                mock.patch.object(paralelo.pymysql, "connections", sem_banco, create=True):
            for i in range(3):
                feitas.add(i)
                paralelo._fim_onda(cm, i, [i], None, log=False, livre=livre, propria=lambda j: j in feitas,
                                   banco=set())
                m = paralelo.medir(cm)
                med.append((m["compactado_mb"], m["compactado_disco_mb"], _anon_mb()))
        esperado_mb = med[0][0]
        self.assertGreater(esperado_mb, 1.0)
        print("U-c medida: anon_mb antes", round(antes, 1), "; (compactado_mb, compactado_disco_mb, anon_mb) por onda:",
              [(a, b, round(c, 1)) for a, b, c in med])
        # onda 1: nada ao disco (T0 espera a leitora T2); onda 2: T1, sem leitor, já foi ao disco
        self.assertEqual(med[0][1], 0.0)
        self.assertGreater(med[1][1], 0.0)
        self.assertAlmostEqual(med[1][0] + med[1][1], esperado_mb, delta=0.2)
        # fim: a última leitora (T2) terminou: nada compactado no heap, tudo no disco
        self.assertEqual(med[2][0], 0.0)
        self.assertAlmostEqual(med[2][1], esperado_mb, delta=0.2)
        # o privado do processo cai em pelo menos 3/4 dos compactados soltos (malloc_trim em memoria.liberar)
        self.assertLess(med[2][2], antes - 0.75 * med[2][1])
        # a conciliação ainda abre igual (e o pickle ao gravador leva os bytes)
        for i, p in enumerate(plano):
            t, e = p["tabela"], cm._nome_ent(p["tabela"], p["destinos"][0])
            self.assertTrue(cm.vistas[t].no_disco())
            self.assertEqual(_resumo(cm.vistas[t].abrir()), esperado[t][0])
            c = pickle.loads(pickle.dumps(cm.origem[e]))
            self.assertFalse(c.no_disco())
            self.assertEqual(_resumo(c.abrir()), esperado[t][1])
            self.assertEqual(len(c), esperado[t][2])

    def test_pequeno_e_longe_nao_vao_ao_disco(self):
        c = paralelo._Longe("vistas", "X", 5)
        self.assertEqual(c.para_disco(), 0)
        self.assertFalse(c.no_disco())
        cm = CM([{"tabela": "P", "destinos": ["d"]}])
        cm.vistas["P"] = {1, 2}
        self.assertEqual(paralelo.compactos_para_disco(cm, cm.plano[0]), 0)
        self.assertEqual(cm.vistas["P"], {1, 2})


if __name__ == "__main__":
    unittest.main()
