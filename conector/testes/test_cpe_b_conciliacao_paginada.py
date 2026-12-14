"""CPE-B (08/12/2026): a conciliação em fluxo lê o destino em páginas pela chave, pelo índice (tabela_origem,
chave_original), com o controle liderando a junção, e nunca mais pelo cursor sem dica (que varria o conector_origem
inteiro: EXPLAIN no ensaio_pc14, TBCABTRILHA type ALL em 210,5 M linhas). O resultado da conciliação não muda: o mesmo
`conferido`, as mesmas contagens e as mesmas pendências do caminho antigo (estado inteiro na memória), com páginas
pequenas de verdade (a falsa do banco respeita o `chave_original > %s ORDER BY ... LIMIT`). Sem banco.

CPE-B3 (08/12/2026): o destino com menos linhas da entidade que da tabela é lido pela entidade (ix_conector_origem_destino,
páginas por `(id_destino, id)`): o mesmo resultado da leitura pela chave e do caminho antigo, com id_destino repetido
cortado entre páginas, tabela vazia, tabela com número de linhas múltiplo exato da página e `X` com `X/d2` na mesma chave
(vale a com sufixo, em qualquer ordem), na conciliação e no estado do destino do Sincronizar."""
import hashlib
import os
import re
import unittest
import zlib
from unittest import mock

from sante_conector import carga_mapa, conciliar_fluxo, depara_bloco, sincronizar

from testes.test_x3_conciliacao_fluxo import N, T, cenario, plano, sem_soma


def colidir(linhas):
    """`X` e `X/d2` no secundário com destinos diferentes: a com sufixo traz o valor certo (o da origem), a sem sufixo um
    valor errado. Vão no fim da lista (o caminho antigo lê nessa ordem: a sem sufixo por último) e a sem sufixo com o
    maior id_destino (na ordem da entidade, numa passada só, ela viria por último)."""
    d2 = linhas["d2"]
    for k in ("k60", "k61", "k62", "k63", "k64"):
        certa = [r for r in d2 if r[0] in (k, k + "/d2")][0]
        d2.remove(certa)
        d2.extend([(k + "/d2", certa[1], 0), (k, "errado" + k, 0)])


def montar(linhas, sqls, pagina, indice):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c._nome_ent = lambda t, dt: dt
    c._info = lambda dt: {"versao": (True,), "alterado_em": (True,), "valor": (True,)}
    c.ctl = "ctl"
    c._PAGINA_DESTINO = pagina
    ids = {}  # (ent, chave) -> (id_destino, id): id_destino repetido (~3 linhas cada); o da sem sufixo da colisão, maior
    for ent, rs in linhas.items():
        for j, r in enumerate(rs):
            base = r[0].split("/")[0]
            idd = zlib.crc32(base.encode()) % max(1, len(rs) // 3) + 1
            if ent == "d2" and "errado" in str(r[1]):
                idd = 10 ** 6 + j
            ids[(ent, r[0])] = (idd, j + 1)

    def todas(sql, args):
        sqls.append(sql)
        if sql.startswith("SELECT COUNT(*)"):  # o `_indice_destino` de verdade, sobre contagens falsas
            return [(0 if indice == "entidade" and "entidade_destino=%s LIMIT" in sql else 1,)]
        rs = linhas[args[1]]
        if "LIMIT" not in sql:  # caminho antigo: a tabela inteira de uma vez
            return list(rs)
        n = int(re.search(r"LIMIT (\d+)", sql).group(1))
        if "ix_conector_origem_destino" not in sql:
            rs = sorted(rs, key=lambda r: r[0])
            if "chave_original >" in sql:
                rs = [r for r in rs if r[0] > args[2]]
            return rs[:n]
        resto = list(args[2:])
        m = re.search(r"BINARY RIGHT\(co.chave_original, (\d+)\) (<>|=) %s", sql)
        if m:
            marca = resto.pop(0)
            assert len(marca) == int(m.group(1))
            rs = [r for r in rs if r[0].endswith(marca) == (m.group(2) == "=")]
        rs = sorted((ids[(args[1], r[0])] + tuple(r) for r in rs), key=lambda r: r[:2])
        if resto:
            assert "AND (co.id_destino > %s OR co.id_destino = %s AND co.id > %s)" in sql
            u0, _, u1 = resto
            rs = [r for r in rs if r[:2] > (u0, u1)]
        return rs[:n]
    c._todas = todas
    return c


def rodar(fluxo, divergir=False, desd=False, podado=False, pagina=7, indice="chave", colisao=False):
    st, linhas = cenario(divergir, desd)
    if colisao:
        colidir(linhas)
    pend, sqls = [], []
    c = montar(linhas, sqls, pagina, indice)
    c.__dict__.update(st)
    c._pendencia = lambda t, k, r, g, *a, **kw: pend.append((t, k, r))
    ext = st["existente"][T]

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

    def comparar(self, indice="chave", **kw):
        a, pa, _ = rodar(False, **kw)
        b, pb, sqls = rodar(True, indice=indice, **kw)
        self.assertEqual(sem_soma(a), sem_soma(b))
        self.assertEqual(pa, pb)
        for e in b:
            self.assertEqual(a[e]["soma_origem"] == a[e]["soma_destino"], b[e]["soma_origem"] == b[e]["soma_destino"])
        # S15-C1: a releitura por chave das linhas divergentes (prova da mescla) não é página
        dest = [s for s in sqls if " JOIN `" in s and "HAVING" not in s and "chave_original IN (" not in s]
        self.assertGreater(len(dest), N // 7)  # páginas de verdade, não uma leitura só
        for s in dest:
            self.assertTrue(s.startswith("SELECT STRAIGHT_JOIN "), s)
            if indice == "chave":
                self.assertIn("conector_origem co FORCE INDEX (uq_conector_origem_chave) JOIN", s)
                self.assertIn("ORDER BY co.chave_original LIMIT 7", s)
            else:
                self.assertTrue(s.startswith("SELECT STRAIGHT_JOIN co.id_destino, co.id, co.chave_original"), s)
                self.assertIn("conector_origem co FORCE INDEX (ix_conector_origem_destino) JOIN", s)
                self.assertIn("ORDER BY co.id_destino, co.id LIMIT 7", s)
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


    # ----- CPE-B3: pela entidade -----
    def test_entidade_igual_ao_antigo_e_a_chave(self):
        for kw in ({}, {"divergir": True}, {"podado": True}, {"desd": True}):
            a, pa = self.comparar(indice="entidade", **kw)
            b, _, _ = rodar(True, indice="chave", **kw)
            self.assertEqual(rodar(True, indice="entidade", **kw)[0], b)  # inclusive a soma em fluxo

    def test_entidade_tamanho_da_pagina(self):
        """Página de 1 e 2 (id_destino repetido cortado entre páginas), de 7, maior que a tabela, e do tamanho exato
        da tabela (a página cheia pede mais uma, que volta vazia)."""
        st, linhas = cenario(True, False)
        ref, _, _ = rodar(True, divergir=True)
        for pagina in (1, 2, 7, len(linhas["d1"]), len(linhas["d2"]), 10 * N):
            b, _, sqls = rodar(True, divergir=True, pagina=pagina, indice="entidade")
            self.assertEqual(ref, b, pagina)

    def test_paginas_da_entidade_cortando_id_repetido_e_multiplo_exato(self):
        for n, pagina in ((0, 3), (6, 3), (7, 3), (9, 1), (5, 10)):
            rs = sorted(((j // 2 + 1, j + 1, "c%d" % j, "t") for j in range(n)))  # id_destino repetido: 2 linhas cada
            vistas = []

            def todas(sql, args, rs=rs):
                vistas.append(args)
                lim = int(re.search(r"LIMIT (\d+)", sql).group(1))
                if len(args) > 2:
                    rs = [r for r in rs if r[:2] > (args[2], args[4])]
                return rs[:lim]
            c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
            c._todas, c._PAGINA_DESTINO = todas, pagina
            lidas = list(c._paginas_destino_entidade("SELECT co.id_destino, co.id, x WHERE a=%s AND b=%s", ("T", "e")))
            self.assertEqual(lidas, [r[2:] for r in rs])
            self.assertEqual(len(vistas), n // pagina + 1)  # página cheia pede a próxima (vazia no múltiplo exato)
            for a in vistas:
                self.assertEqual(a[:2], ("T", "e"))

    def test_tabela_vazia(self):
        for indice in ("chave", "entidade"):
            c = montar({"d1": [], "d2": []}, [], 7, indice)
            p = plano(False)
            for i, dt in enumerate(p["destinos"]):
                self.assertEqual(list(c._destino_linhas(p, dt, dt, i == 0, paginado=True)), [])

    def test_indice_pela_contagem(self):
        for ne, nt, esperado in ((0, 0, "chave"), (0, 5, "entidade"), (5, 5, "chave"), (9, 5, "chave")):
            c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
            c.ctl, sqls = "ctl", []
            c._todas = lambda sql, a, ne=ne, nt=nt: (sqls.append(sql) or [(ne if "entidade_destino" in sql else nt,)])
            self.assertEqual(c._indice_destino("T", "e"), esperado)
            self.assertIn("FORCE INDEX (ix_conector_origem_destino) WHERE entidade_destino=%s LIMIT 100000", sqls[0])
            self.assertIn("FORCE INDEX (uq_conector_origem_chave) WHERE tabela_origem=%s LIMIT 100000", sqls[1])

    def test_colisao_vale_a_com_sufixo_em_qualquer_ordem(self):
        """`X` e `X/d2` na mesma chave: a conciliação (antiga, pela chave e pela entidade) dá o resultado de quando só a
        com sufixo existe; com a sem sufixo vencendo, o d2 divergiria."""
        sem, psem, _ = rodar(True)
        for fluxo, indice in ((False, "chave"), (True, "chave"), (True, "entidade")):
            com, pcom, _ = rodar(fluxo, indice=indice, colisao=True)
            self.assertEqual(sem_soma(sem), sem_soma(com), (fluxo, indice))
            self.assertEqual(psem, pcom)
            if fluxo:
                self.assertEqual(sem, com)  # inclusive a soma em fluxo
        self.assertTrue(all(r.get("conferido") for r in sem.values()))

    def test_sincronizar_igual_nos_dois_caminhos(self):
        """O estado do destino do Sincronizar: o mesmo pela chave e pela entidade, com e sem colisão, e o da colisão é o
        de quando só a com sufixo existe."""
        def estado(indice, colisao, pagina=7):
            _, linhas = cenario(False, False)
            if colisao:
                colidir(linhas)
            c = montar(linhas, [], pagina, indice)
            p = plano(False)
            ex = {}
            for i, dt in enumerate(p["destinos"]):
                for r in linhas[dt]:
                    base = r[0][:-3] if r[0].endswith("/d2") else r[0]
                    ex[sincronizar._chave_ctl(base, base, dt, i == 0, False)] = (1, None, hashlib.sha256(b"z").digest())
            c.existente = {T: ex}
            c._desdobrado = lambda p, dt: False
            sincronizar.estado_destino(c, p, list(p["destinos"]))
            return c._estado
        ref = estado("chave", False)
        self.assertGreater(len(ref), N)
        for indice in ("chave", "entidade"):
            for pagina in (1, 7, 10 * N):
                self.assertEqual(estado(indice, False, pagina), ref, (indice, pagina))
                self.assertEqual(estado(indice, True, pagina), ref, (indice, pagina))


if __name__ == "__main__":
    unittest.main()
