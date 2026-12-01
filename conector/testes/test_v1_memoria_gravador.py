"""V-1: memória do gravador da tabela grande (ensaio 10, exec 43: o gravador da TBVLRMEM ficou com 8,4 GB privados
depois do fim da tabela, somado ao gravador seguinte e à junção do coordenador).

Mede o PRIVADO do processo (smaps_rollup: Anonymous + Pss_Shmem), com o despejo num diretório em DISCO
(CONECTOR_TRABALHO_DIR ao lado do teste, nunca o /tmp em tmpfs), com 1 M e 3 M linhas: o que fica depois do fim da tabela
não cresce com N. Também: os grupos da tabela agrupada sem índice por linha (R: `_montar_grupos`), a marca `_NoBanco`
da tabela dividida só com a faixa (R1-3 da U) e o `_NoDisco` herdado num filho de fork (R1-2 da U). Sem banco."""
import os
import shutil
import tempfile
import tracemalloc
import unittest

from sante_conector import carga_mapa, paralelo


def _privado_mb():
    """Memória privada do processo, em MB: anônima mais a compartilhada em memória (tmpfs/shm) que ele mapeia."""
    tot = 0
    with open("/proc/self/smaps_rollup") as f:
        for ln in f:
            if ln.startswith(("Anonymous:", "Pss_Shmem:")):
                tot += int(ln.split()[1])
    return tot / 1024


class CM:
    def __init__(self, plano):
        self.plano, self.vistas, self.origem, self.aguardam = plano, {}, {}, {}
        self.carregadas = []
        self.existente = paralelo._DeParaSobDemanda((), self._carregar)
        self._grupos = ("d", None, {})

    def _carregar(self, t):
        self.carregadas.append(t)
        dict.__setitem__(self.existente, t, {"1": (1, b"", None, None, None)})

    def _nome_ent(self, t, dt):
        return "%s>%s" % (t, dt)


class _Disco(unittest.TestCase):
    def setUp(self):
        # em disco: a pasta de trabalho do contêiner (volume) ou, no host, a pasta do teste (nunca o /tmp em tmpfs)
        aqui = os.path.dirname(os.path.abspath(__file__))
        self.dir = tempfile.mkdtemp(prefix="v1-despejo-", dir=os.environ.get("CONECTOR_TRABALHO_DIR")
                                    if not os.access(aqui, os.W_OK) else aqui)
        self.env = {k: os.environ.get(k) for k in ("CONECTOR_TRABALHO_DIR", "CONECTOR_ESTADO_MIN")}
        os.environ["CONECTOR_TRABALHO_DIR"] = self.dir
        os.environ["CONECTOR_ESTADO_MIN"] = "1000"
        self.arq0 = list(paralelo._NoDisco._arq)

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if paralelo._NoDisco._arq[0] is not None and paralelo._NoDisco._arq[0] is not self.arq0[0]:
            paralelo._NoDisco._arq[0].close()
        paralelo._NoDisco._arq[:] = self.arq0
        paralelo._GRANDES[0] = frozenset()
        paralelo._N_GRANDE.clear()
        paralelo._FILTRO.clear()
        shutil.rmtree(self.dir, ignore_errors=True)


class V1FimDaTabelaGrande(_Disco):
    def _rodada(self, n):
        t, plano = "TGRANDE", [{"tabela": "TGRANDE", "destinos": ["d1", "d2", "d3"]}]
        paralelo._GRANDES[0] = frozenset([t])
        paralelo.memoria.liberar()
        base = _privado_mb()
        cm = CM(plano)
        val = (7, b"\x01" * 32, b"\x02" * 32, None, None)  # forma da entrada do de-para (id, hash, resumo, recusa, ...)
        dp, vs = {}, set()
        for i in range(n):
            k = "%d|%d" % (i // 7, i)
            dp[k] = val
            vs.add(k)
        dict.__setitem__(cm.existente, t, dp)
        cm.vistas[t] = vs
        cm.origem["TGRANDE>d1"] = dict.fromkeys(vs, "ab" * 32)
        del dp, vs
        cheio = _privado_mb() - base
        paralelo._compactar_tabela(cm, plano[0])  # como o gravador no fim da tabela inteira
        soltas = paralelo._soltar_tabela_grande(cm, plano[0])
        fica = _privado_mb() - base
        self.assertEqual(soltas, n)
        self.assertIsNone(dict.get(cm.existente, t))  # de-para fora da memória...
        self.assertIn(t, cm.existente)  # ...e relido sob demanda do banco se uma filha precisar
        self.assertEqual(paralelo._n_marca(cm.existente, t), n)  # a marca `_NoBanco` mantém a contagem
        self.assertTrue(cm.vistas[t].no_disco() and cm.origem["TGRANDE>d1"].no_disco())
        self.assertEqual(len(cm.vistas[t].abrir()), n)  # a conciliação ainda abre igual
        self.assertIsNone(cm._grupos)
        cm.existente.get(t)
        self.assertEqual(cm.carregadas, [t])
        return cheio, fica

    def test_privado_depois_do_fim_nao_cresce_com_n(self):
        cheio1, fica1 = self._rodada(1000000)
        cheio3, fica3 = self._rodada(3000000)
        print("\nV-1 privado (MB): 1M cheio %.1f -> fica %.1f; 3M cheio %.1f -> fica %.1f"
              % (cheio1, fica1, cheio3, fica3))
        self.assertGreater(cheio3, 2.5 * cheio1 * 0.8)  # a medida enxerga o estado (cresce com N enquanto vivo)
        self.assertLess(fica1, 0.1 * cheio1)
        self.assertLess(fica3, 0.1 * cheio3)
        self.assertLess(abs(fica3 - fica1), 40)  # o que fica não cresce com N

    def test_tabela_pequena_nao_muda(self):
        cm = CM([{"tabela": "TP", "destinos": ["d"]}])
        dict.__setitem__(cm.existente, "TP", {"1": 1})
        self.assertEqual(paralelo._soltar_tabela_grande(cm, cm.plano[0]), 0)
        self.assertEqual(dict.get(cm.existente, "TP"), {"1": 1})


class V1MarcaDaFaixa(_Disco):
    def test_marca_conta_so_a_faixa(self):
        ex = {"T": {"5": 1, "50": 1, "150": 1, "250/d2": 1, "99/d2": 1}}
        paralelo._FILTRO[("existente", "T")] = [(0, 100)]
        self.assertEqual(paralelo._n_marca(ex, "T"), 3)  # R1-3: as chaves das outras partes (relidas) não contam
        paralelo._FILTRO.clear()
        self.assertEqual(paralelo._n_marca(ex, "T"), 5)


class V1NoDiscoNoFork(_Disco):
    def test_trecho_herdado_le_o_arquivo_do_pai(self):
        a = paralelo._NoDisco.gravar(b"pai" * 1000)
        pid = os.fork()
        if pid == 0:  # filho: grava o próprio arquivo; o trecho herdado ainda lê o do pai
            ok = False
            try:
                b = paralelo._NoDisco.gravar(b"filho" * 1000)
                ok = a.ler() == b"pai" * 1000 and b.ler() == b"filho" * 1000 and a.arq is not b.arq
            finally:
                os._exit(0 if ok else 1)
        _, st = os.waitpid(pid, 0)
        self.assertEqual(os.waitstatus_to_exitcode(st), 0)
        self.assertEqual(a.ler(), b"pai" * 1000)


class _Grp:
    _montar_grupos = carga_mapa.CargaMapa._montar_grupos
    _grupo_de = carga_mapa.CargaMapa._grupo_de
    _grupo_linha = carga_mapa.CargaMapa._grupo_linha
    _chave = staticmethod(carga_mapa.CargaMapa._chave)

    def __init__(self, n, existente=None):
        self.n, self.existente, self.subtipo = n, existente or {}, {}

    def _linhas(self):
        for i in range(self.n):
            yield {"ID": i, "TAB": None if i % 1000 == 0 else "T%d" % (i % 9)}, str(i)

    _linhas_mapa = lambda self, p: self._linhas()  # noqa: E731


P = {"tabela": "T", "destinos": ["d"], "opcoes": {"d": {"agrupar": ["TAB"]}}, "colunas": {"d": []}, "chave": ["ID"]}


class V1GruposSemIndicePorLinha(unittest.TestCase):
    def _retido(self, n):
        g = _Grp(n)
        tracemalloc.start()
        a = tracemalloc.get_traced_memory()[0]
        g._montar_grupos(P)
        r = tracemalloc.get_traced_memory()[0] - a
        tracemalloc.stop()
        return r, g

    def test_grupos_nao_crescem_com_n_e_posicao_igual(self):
        r1, _ = self._retido(200000)
        r3, g = self._retido(600000)
        print("\nV-1 grupos retidos (B): 200 mil %d; 600 mil %d" % (r1, r3))
        # só os grupos "linha:" (TAB vazio, 1 a cada 1000) crescem com N; antes eram ~130 B por linha
        self.assertLess(r3 - r1, 400000 * 2)
        grupos = g._grupos[2]
        self.assertEqual(grupos["T1"][0]["#grupo_contar"], sum(1 for i in range(600000) if i % 9 == 1 and i % 1000))
        self.assertEqual(grupos["T1"][1], ())  # 1ª carga: sem lista de membros
        vistos = {}
        for linha, ch in g._linhas():  # a posição no laço é a mesma da montagem antiga (ordem de leitura no grupo)
            grp, pos = g._grupo_linha(linha, ch)
            vistos[grp] = vistos.get(grp, 0) + 1
            self.assertEqual(pos, vistos[grp])
        self.assertEqual(vistos["T1"], grupos["T1"][0]["#grupo_contar"])
        self.assertEqual(g._grupo_linha({"ID": 0, "TAB": None}, "0")[0], "linha:0")

    def test_com_de_para_anterior_guarda_membros(self):
        g = _Grp(30, existente={"T": {"1": (5, b"", None, None, None)}})
        g._montar_grupos(P)
        self.assertEqual(g._grupos[2]["T1"][1], ["1", "10", "19", "28"])


if __name__ == "__main__":
    unittest.main()
