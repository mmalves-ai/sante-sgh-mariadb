"""carga-m M6 (decisão 89): memória do coordenador e do gravador independente do número de pendências e de filhas.

Medida real da M5 (carga só de TBCTRMEM, TBMATMED, TBVERSAOBRASIN e TBVLRMEM, um gravador): o coordenador chegou a
11,0 GB privados com 4,7 GB de objetos Python, e a onda 2 tinha 4.657.349 pendências (105.997 na lista). Correção:
- as pendências vão ao banco de controle no commit, em lote, e saem da memória; ficam só contadores agregados, com no
  máximo `carga.DETALHES_MAX` detalhes distintos por (tabela, regra, gravidade) (o detalhe que muda por linha não faz
  o contador crescer por pendência);
- a filha recusada em cascata é linha LEVE no de-para (`DePara`): só a regra e a gravidade (meta <= 30 B por filha,
  sem contar a chave, que é o mesmo objeto de `vistas`);
- malloc_trim(0) a cada `carga.TRIM_PENDENCIAS` pendências soltas pelos commits.

Prova sem banco: os métodos reais (`_pendencia`, `_commit`, `_gravar_agregadas`, `_contar_cascata`, `_dobrar_pend`) com
um cursor falso; o privado do processo (smaps_rollup) medido com 1 M e com 3 M pendências não cresce. M6_PEND (padrão
1000000) muda a escala. Só dados sintéticos."""
import os
import pickle
import tracemalloc
import unittest
from unittest import mock

from sante_conector import carga, memoria
from sante_conector.depara_compacto import RESUMO_LEVE, DePara
from testes.test_pendencia_quadratica import _Con

N = int(os.environ.get("M6_PEND", "1000000"))
H, HD = bytes(range(16)), bytes(range(32))


class _Cur:
    def __init__(self, con):
        self.con, self.lastrowid, self.rowcount = con, 0, 1

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.con.n_exec += 1
        self.lastrowid = self.con.n_exec

    def executemany(self, sql, linhas):
        self.con.linhas += len(linhas)


class _ConM6(_Con):
    def __init__(self):
        super().__init__()
        self.n_exec = self.linhas = 0

    def cursor(self, *a):
        return _Cur(self)


def _carga():
    cg = object.__new__(carga.Carga)
    cg.cr, cg.ctl, cg.eid = _ConM6(), "`ctl`", 1
    cg.pend, cg._buf, cg._diario, cg._reemitidas = [], [], [], {}
    cg.pend_dobradas, cg.placar, cg.cont = {}, None, {}
    cg.progresso = carga.Batimento(lambda pct, etapa: None)
    return cg


def _empurrar(cg, ini, fim):
    """4 pendências por linha: aviso com detalhe fixo, aviso com detalhe por linha (como `sequencia_renumerada`),
    agregável com detalhe por linha e a cascata (pai_pendente da recusa)."""
    i = ini
    while i < fim:
        k = "%d|%d" % (i, 20240000 + i % 997)
        cg._pendencia("TMED", k, "secundario_ausente", "media", "coluna_x")
        cg._pendencia("TMED", k, "sequencia_renumerada", "baixa", "seq %d" % i)
        cg._nova_atual = ("TMED", k)
        cg._pendencia("TMED", k, "valor_presumido", "baixa", "presumido %d" % i)
        cg._nova_atual = None
        cg._pendencia("TFIL", k, "pai_pendente", "alta", None, recusa=True)
        i += 1
        if i % 1000 == 0:
            cg._commit()
    cg._commit()


class MemoriaPendencias(unittest.TestCase):
    def test_privado_nao_cresce_de_1m_a_3m(self):
        cg = _carga()
        por = N // 4
        _empurrar(cg, 0, por)                       # 1 M pendências
        memoria.liberar()
        p1 = memoria.medir()["privado_mb"]
        _empurrar(cg, por, 3 * por)                 # +2 M
        memoria.liberar()
        p3 = memoria.medir()["privado_mb"]
        print("\nM6 privado: %d MB com %d pendências, %d MB com %d (lista %d, contadores %d chaves)"
              % (p1, N, p3, 3 * N, len(cg.pend), len(cg.pend_dobradas)))
        self.assertEqual(cg._pend_total(), 3 * N)  # nada se perde: a soma fecha
        self.assertEqual(cg.cr.linhas, 3 * N - 3 * por)  # as por linha (a agregável vai agregada) foram ao banco
        self.assertLessEqual(len(cg.pend), carga.pend_memoria())
        self.assertLessEqual(len(cg.pend_dobradas), 3 * (carga.DETALHES_MAX + 1) + 1)
        self.assertLessEqual(len(cg._agreg), carga.DETALHES_MAX + 1)
        self.assertLess(p3 - p1, 40, "o privado cresceu com as pendências: %d -> %d MB" % (p1, p3))

    def test_detalhe_excedente_conta_junto(self):
        cg = _carga()
        n = carga.DETALHES_MAX + 500
        for i in range(n):
            cg._pendencia("T", str(i), "sequencia_renumerada", "baixa", "seq %d" % i)
        cg._commit()
        with mock.patch.dict(os.environ, {"CONECTOR_PEND_MEMORIA": "10"}):
            cg._dobrar_pend()
        d = cg.pend_dobradas
        self.assertEqual(sum(d.values()), n)
        self.assertEqual(d[("T", "sequencia_renumerada", "baixa", carga.DETALHE_DEMAIS)], 500)
        res = carga.resumo_pendencias(cg.pend, [], lambda t: t, d)
        self.assertEqual(res["total"], n)


class DeParaLeve(unittest.TestCase):
    def test_filha_da_cascata_ate_30_bytes(self):
        n = max(100000, N)
        ks = ["%d|%d" % (i, 20240000 + i % 997) for i in range(n)]  # a chave já existe (vistas): fora da medida
        tracemalloc.start(1)
        try:
            a = tracemalloc.get_traced_memory()[0]
            dp = DePara()
            for k in ks:
                dp[k] = (None, H, None, "pai_pendente", "alta")
            b = tracemalloc.get_traced_memory()[0]
        finally:
            tracemalloc.stop()
        por = (b - a) / n
        print("\nM6 de-para: %.1f B por filha da cascata (%d filhas)" % (por, n))
        self.assertLessEqual(por, 30)
        self.assertEqual(dp[ks[7]], (None, RESUMO_LEVE, None, "pai_pendente", "alta"))
        self.assertEqual(carga.contar_recusadas(dp, ks), (n, 0))

    def test_leve_e_completa_convivem(self):
        dp = DePara()
        dp["a"] = (5, H, HD, None, None)
        dp["b"] = (None, H, None, "pai_pendente", "critica")
        dp["c"] = (None, H, None, "restricao_x", "alta")       # recusa da raiz: completa (resumo guardado)
        dp["d"] = (None, H, None, "pai_pendente", "media")
        self.assertEqual(dp["a"], (5, H, HD, None, None))
        self.assertEqual(dp["b"], (None, RESUMO_LEVE, None, "pai_pendente", "critica"))
        self.assertEqual(dp["c"], (None, H, None, "restricao_x", "alta"))
        dp["b"] = (9, H, HD, None, None)                       # a filha leve gravada depois: completa
        dp["a"] = (None, H, None, "pai_pendente", "alta")      # a completa recusada em cascata: leve
        self.assertEqual(dp["b"], (9, H, HD, None, None))
        self.assertEqual(dp["a"], (None, RESUMO_LEVE, None, "pai_pendente", "alta"))
        del dp["c"]
        for i in range(50):                                    # força a compactação das colunas
            dp["x%d" % i] = (i, H, None, None, None)
        del dp["x3"]
        dp2 = pickle.loads(pickle.dumps(dp))
        for d in (dp, dp2):
            self.assertEqual(d["b"], (9, H, HD, None, None))
            self.assertEqual(d["a"], (None, RESUMO_LEVE, None, "pai_pendente", "alta"))
            self.assertEqual(d["d"], (None, RESUMO_LEVE, None, "pai_pendente", "media"))
            self.assertEqual(d["x49"], (49, H, None, None, None))
            self.assertNotIn("c", d)
            self.assertEqual(len(d), 52)
        dp2._refazer()
        self.assertEqual(dict(dp2.items()), dict(dp.items()))

    def test_estado_de_antes_restaura(self):
        from array import array
        from sante_conector.depara_compacto import _restaurar
        est = (array("q", [7]), bytearray(H), bytearray(32), array("H", [0]), [(None, None)])
        d = _restaurar(DePara, ["k"], est, {})
        self.assertEqual(d["k"], (7, H, None, None, None))


if __name__ == "__main__":
    unittest.main()
