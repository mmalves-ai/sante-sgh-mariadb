"""Ordenação com transbordo em disco (importação inteira da ProntoCardio, execução 27, 28/11/2026).

Sintoma: a tabela de auditoria sem chave (17 milhões de linhas) era lida inteira e ordenada pelo resumo da linha com
`sorted`, todas as linhas na memória, e levou o container ao teto (24 GB) e a VM à troca. Correção: `ordenar` faz a
mesma ordem do `sorted` (estável) com blocos ordenados num arquivo temporário e fundidos; as chaves das linhas sem
chave (`h:<resumo>#n`) contam a ocorrência pela sequência corrente. Só dados falsos, sem banco."""
import os
import random
import unittest
from unittest import mock

from sante_conector import carga_mapa


class Ordenar(unittest.TestCase):
    def _itens(self, n=2000):
        r = random.Random(7)
        return [(r.randrange(50), i, "x%d" % r.randrange(5)) for i in range(n)]  # muitos empates na chave

    def test_mesma_ordem_do_sorted_com_transbordo(self):
        itens = self._itens()
        for chave in (None, lambda x: x[0], lambda x: (x[2], x[0])):
            for lim in ("1", "7", "333", "100000"):
                with mock.patch.dict(os.environ, {"CONECTOR_ORDENAR_MEMORIA": lim}):
                    self.assertEqual(list(carga_mapa.ordenar(iter(itens), key=chave)), sorted(itens, key=chave))

    def test_transborda_num_arquivo_temporario_fechado_no_fim(self):
        faixas, arqs = [], []
        orig, tf = carga_mapa._despejar, carga_mapa.tempfile.TemporaryFile

        def despejar(f, itens):
            faixas.append(len(itens))
            return orig(f, itens)

        def temporario(**kw):
            arqs.append(tf(**kw))
            return arqs[-1]

        with mock.patch.dict(os.environ, {"CONECTOR_ORDENAR_MEMORIA": "100"}), \
                mock.patch.object(carga_mapa, "_despejar", despejar), \
                mock.patch.object(carga_mapa.tempfile, "TemporaryFile", temporario):
            g = carga_mapa.ordenar(iter(self._itens(1000)), key=lambda x: x[0])
            next(g)
            self.assertEqual(faixas, [100] * 10)  # o bloco final vazio não vai ao disco
            self.assertEqual(len(arqs), 1)  # um arquivo só, por mais blocos que haja
            g.close()  # consumidor que para no meio (pausa): o arquivo fecha
        self.assertTrue(arqs[0].closed)
        with mock.patch.dict(os.environ, {"CONECTOR_ORDENAR_MEMORIA": "100"}), \
                mock.patch.object(carga_mapa.tempfile, "TemporaryFile", temporario):
            self.assertEqual(len(list(carga_mapa.ordenar(iter(self._itens(99))))), 99)
        self.assertEqual(len(arqs), 1)  # abaixo do limite, nada vai ao disco

    def test_valores_variados(self):
        import datetime
        import decimal
        itens = [(i % 3, (decimal.Decimal("1.5"), datetime.date(2020, 1, i % 28 + 1), b"\x00", None, "ç"))
                 for i in range(50)]
        with mock.patch.dict(os.environ, {"CONECTOR_ORDENAR_MEMORIA": "4"}):
            self.assertEqual(list(carga_mapa.ordenar(iter(itens), key=lambda x: x[0])),
                             sorted(itens, key=lambda x: x[0]))


class _Lt:
    def __init__(self, linhas):
        self.linhas = linhas

    def colunas(self, t):
        return [{"nome": "A", "codigo_tipo": 37}, {"nome": "B", "codigo_tipo": 37}]

    def chave_primaria(self, t):
        return []

    def ler_tudo(self, t, colunas=None):
        return ["A", "B"], iter(self.linhas)

    def ler_faixa_pai(self, t, col, lo, hi, colunas=None):  # carga-velocidade L2: A é a coluna do pai
        return ["A", "B"], iter([x for x in self.linhas if (x[0] is None and lo is None) or (
            x[0] is not None and (lo is None or x[0] >= lo) and (hi is None or x[0] < hi))])


class LinhasSemChave(unittest.TestCase):
    def _ler(self, linhas, lim):
        cm = object.__new__(carga_mapa.CargaMapa)
        cm.lt = _Lt(linhas)
        p = {"tabela": "TFALSA", "lidas": ["A", "B"], "chave": []}
        with mock.patch.dict(os.environ, {"CONECTOR_ORDENAR_MEMORIA": lim}):
            return [(tuple(d.values()), ch) for d, ch in cm._linhas_mapa(p)]

    def test_chaves_iguais_com_e_sem_transbordo(self):
        r = random.Random(3)
        linhas = [("v%d" % r.randrange(30), "w%d" % r.randrange(3)) for _ in range(500)]  # repetidas
        memoria, disco = self._ler(linhas, "100000"), self._ler(linhas, "9")
        self.assertEqual(disco, memoria)
        chaves = [ch for _, ch in disco]
        self.assertEqual(len(set(chaves)), len(linhas))  # ocorrência conta cada repetida: chaves distintas
        self.assertTrue(any(ch.endswith("#3") for ch in chaves))
        # a ocorrência é a mesma de antes (dicionário por hash, sobre a mesma ordem)
        vistos, esperado = {}, []
        for (_, ch) in memoria:
            h = ch[2:].split("#")[0]
            vistos[h] = vistos.get(h, 0) + 1
            esperado.append("h:%s#%d" % (h, vistos[h]))
        self.assertEqual(chaves, esperado)

    def test_partes_pelo_pai_dao_as_mesmas_chaves(self):
        """L2: a tabela sem chave lida em partes pela faixa do pai (A) dá as mesmas chaves `h:<hash>#n` de cada linha
        e a mesma ordem dentro de cada pai que a leitura inteira (as linhas idênticas têm o mesmo pai)."""
        r = random.Random(5)
        linhas = [(r.choice([None, 3, 15000, 15001, 29999, 41000]), "w%d" % r.randrange(3)) for _ in range(400)]
        inteira = self._ler(linhas, "9")
        partes = []
        for lim in ((None, 10000), (10000, 30000), (30000, None)):
            cm = object.__new__(carga_mapa.CargaMapa)
            cm.lt, cm._faixa_lim = _Lt(linhas), lim
            p = {"tabela": "TFALSA", "lidas": ["A", "B"], "chave": [], "destinos": ["d"],
                 "colunas": {"d": [{"coluna": "#seq:A", "destino": "s"}, {"coluna": "B", "destino": "b"}]}}
            with mock.patch.dict(os.environ, {"CONECTOR_ORDENAR_MEMORIA": "9"}):
                partes += [(tuple(d.values()), ch) for d, ch in cm._linhas_mapa(p)]
        self.assertEqual(sorted(partes, key=lambda x: x[1]), sorted(inteira, key=lambda x: x[1]))
        por_pai = lambda xs: {a: [ch for (x, ch) in xs if x[0] == a] for a in {x[0][0] for x in xs}}
        self.assertEqual(por_pai(partes), por_pai(inteira))  # mesma ordem por pai: a mesma sequência `#seq:A`


if __name__ == "__main__":
    unittest.main()
