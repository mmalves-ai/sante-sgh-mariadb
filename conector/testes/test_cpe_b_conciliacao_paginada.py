"""CPE-B (08/12/2026): a conciliação em fluxo lê o destino em páginas pela chave, pelo índice (tabela_origem,
chave_original), com o controle liderando a junção, e nunca mais pelo cursor sem dica (que varria o conector_origem
inteiro: EXPLAIN no ensaio_pc14, TBCABTRILHA type ALL em 210,5 M linhas). O resultado da conciliação não muda: o mesmo
`conferido`, as mesmas contagens e as mesmas pendências do caminho antigo (estado inteiro na memória), com páginas
pequenas de verdade (a falsa do banco respeita o `chave_original > %s ORDER BY ... LIMIT`). Sem banco."""
import os
import re
import unittest
from unittest import mock

from sante_conector import carga_mapa, conciliar_fluxo, depara_bloco

from testes.test_x3_conciliacao_fluxo import N, T, cenario, plano, sem_soma


def rodar(fluxo, divergir=False, desd=False, podado=False, pagina=7):
    st, linhas = cenario(divergir, desd)
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update(st)
    pend, sqls = [], []
    c._pendencia = lambda t, k, r, g, *a, **kw: pend.append((t, k, r))
    c._nome_ent = lambda t, dt: dt
    c._info = lambda dt: {"versao": (True,), "alterado_em": (True,), "valor": (True,)}
    c.ctl = "ctl"
    c._PAGINA_DESTINO = pagina
    ext = st["existente"][T]

    def todas(sql, args):
        sqls.append(sql)
        rs = linhas[args[1]]
        if "LIMIT" not in sql:  # caminho antigo: a tabela inteira de uma vez
            return list(rs)
        rs = sorted(rs, key=lambda r: r[0])
        if "chave_original >" in sql:
            rs = [r for r in rs if r[0] > args[2]]
        return rs[:int(re.search(r"LIMIT (\d+)", sql).group(1))]
    c._todas = todas

    def fluxo_sql(sql, args):
        sqls.append(sql)
        if "HAVING" in sql:  # J-10: nenhum registro adotado por várias linhas
            return iter([])
        if "id_destino IS NULL" in sql:  # o de-para podado relido do banco
            return iter([(k, v[0] is None, v[3], v[4]) for k, v in ext.items() if k != "k25"])
        raise AssertionError("destino lido pelo cursor sem página: " + sql)
    c._linhas_fluxo = fluxo_sql
    if podado:
        d = depara_bloco.DeParaBloco(T, lambda ks: [(k, ext[k]) for k in ks if k in ext and k != "k25"],
                                     lambda: None, lambda: len(ext))
        d._loc["k25"] = ext["k25"]
        d._apag.add("k26")
        c.existente = {T: d}
    res = {}
    with mock.patch.object(conciliar_fluxo, "POR_BALDE", 97), mock.patch.object(conciliar_fluxo, "LOTE", 8):
        if fluxo:
            assert c._conciliar_em_fluxo(plano(desd))
            c._conciliar_tabela_fluxo(plano(desd), {T: N - 1}, res)
        else:
            c._conciliar_tabela(plano(desd), {T: N - 1}, res)
    return res, sorted(pend), sqls


class ConciliacaoPaginada(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, {"CONECTOR_ESTADO_MIN": "1000", "CONECTOR_X3": ""})
        p.start()
        self.addCleanup(p.stop)

    def comparar(self, **kw):
        a, pa, _ = rodar(False, **kw)
        b, pb, sqls = rodar(True, **kw)
        self.assertEqual(sem_soma(a), sem_soma(b))
        self.assertEqual(pa, pb)
        for e in b:
            self.assertEqual(a[e]["soma_origem"] == a[e]["soma_destino"], b[e]["soma_origem"] == b[e]["soma_destino"])
        dest = [s for s in sqls if " JOIN `" in s and "HAVING" not in s]
        self.assertGreater(len(dest), N // 7)  # páginas de verdade, não uma leitura só
        for s in dest:
            self.assertTrue(s.startswith("SELECT STRAIGHT_JOIN "), s)
            self.assertIn("conector_origem co FORCE INDEX (uq_conector_origem_chave) JOIN", s)
            self.assertIn("ORDER BY co.chave_original LIMIT 7", s)
        for s in sqls:
            if "id_destino IS NULL" in s:
                self.assertIn("conector_origem FORCE INDEX (uq_conector_origem_chave) WHERE tabela_origem=", s)
        return a, pa

    def test_igual_ao_antigo(self):
        a, pa = self.comparar()
        self.assertTrue(a)
        self.assertTrue(pa)

    def test_divergencia_detectada_igual(self):
        a, _ = self.comparar(divergir=True)
        self.assertFalse(all(r.get("conferido") for r in a.values()))

    def test_depara_podado(self):
        self.comparar(podado=True)

    def test_desdobrado(self):
        self.comparar(desd=True)

    def test_tamanho_da_pagina_nao_muda_nada(self):
        """Página de 1 linha, de 7 e maior que a tabela (uma leitura só): o mesmo resultado, inclusive a soma em fluxo
        (independente da ordem), e o mesmo do caminho antigo fora da soma."""
        a, pa, _ = rodar(False, divergir=True)
        ref = None
        for pagina in (1, 7, 10 * N):
            b, pb, _ = rodar(True, divergir=True, pagina=pagina)
            self.assertEqual(sem_soma(a), sem_soma(b))
            self.assertEqual(pa, pb)
            ref = ref or b
            self.assertEqual(ref, b)


if __name__ == "__main__":
    unittest.main()
