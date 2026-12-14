"""S15-P: `_adotadas_conc` (J-10) sem a autojunção do conector_origem que passou de 35 min na conferência da execução 111
(PREVOLPAC x modelo_campo_opcao, 28,7 M entradas na entidade). Equivalência com a consulta antiga num controle falso
com várias tabelas na mesma entidade, id_destino nulo, outras entidades, secundário com `/<destino>`, registro gigante
paginado e registro com uma linha só da tabela (não sai). Forma das consultas: o índice ix e a chave primária. Sem
banco: o EXPLAIN no controle do ensaio_pc15 está na devolução da S15-P."""
import random
import re
import unittest
from unittest import mock

from sante_conector import carga_mapa


class ControleFalso:
    """conector_origem em memória que responde às consultas do `_adotadas_linhas` (e só a elas)."""

    def __init__(self, linhas):
        self.linhas = sorted(linhas, key=lambda r: r[0])  # (id, tabela_origem, chave_original, entidade, id_destino)
        self.sqls = []

    def fluxo(self, sql, args):
        self.sqls.append(sql)
        assert "GROUP BY id_destino HAVING COUNT(*) > 1" in sql and "FORCE INDEX (ix_conector_origem_destino)" in sql
        n = {}
        for _i, _t, _k, e, rid in self.linhas:
            if e == args[0] and rid is not None:
                n[rid] = n.get(rid, 0) + 1
        return iter([(r, c) for r, c in sorted(n.items()) if c > 1])

    def todas(self, sql, args):
        self.sqls.append(sql)
        args = list(args)
        if "AND id_destino=%s AND id > %s ORDER BY id LIMIT" in sql:
            lim = int(re.search(r"LIMIT (\d+)", sql).group(1))
            e, rid, ult = args
            return [(i,) for i, _t, _k, en, r in self.linhas if en == e and r == rid and i > ult][:lim]
        if "AND id_destino IN (" in sql:
            e, lote = args[0], set(args[1:])
            return [(i,) for i, _t, _k, en, r in self.linhas if en == e and r in lote]
        if "WHERE tabela_origem=%s AND id IN (" in sql:
            t, ids = args[0], set(args[1:])
            assert len(ids) <= carga_mapa._ADOTADAS_LOTE_ID
            return [(r, k) for i, tb, k, _e, r in self.linhas if i in ids and tb == t]
        raise AssertionError(sql)


_SQL_ADOTADAS = ("AND id_destino=%s AND id > %s ORDER BY id LIMIT", "AND id_destino IN (", "WHERE tabela_origem=%s AND id IN (")


def rotear(ctl, todas, fluxo):
    """Para os falsos de outros testes (J-10, X-3): as consultas do `_adotadas_linhas` vão ao controle falso."""
    def t(sql, args=()):
        return ctl.todas(sql, args) if any(x in sql for x in _SQL_ADOTADAS) else todas(sql, args)

    def f(sql, args=()):
        return ctl.fluxo(sql, args) if "HAVING COUNT(*) > 1" in sql else fluxo(sql, args)
    return t, f


def grupos(t, e, pares):
    """Controle falso com as linhas (chave, id_destino) de `t` em `e`."""
    return ControleFalso([(i + 1, t, k, e, r) for i, (k, r) in enumerate(pares)])


def antiga(linhas, t, e):
    """A consulta antiga: linhas de `t` em `e` cujo id_destino tem COUNT(*) > 1 entre as linhas de `t` em `e`."""
    n = {}
    for _i, tb, _k, en, r in linhas:
        if tb == t and en == e and r is not None:
            n[r] = n.get(r, 0) + 1
    return sorted((k, r) for _i, tb, k, en, r in linhas if tb == t and en == e and r is not None and n[r] > 1)


def carga(ctl, desdobrado=False):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"ctl": "ctl"})
    c._todas = ctl.todas
    c._linhas_fluxo = ctl.fluxo
    c._desdobrado = lambda p, dt: desdobrado
    return c


def sinteticas(semente, n=3000):
    rnd = random.Random(semente)
    linhas, i = [], 0
    for j in range(n):
        i += rnd.randint(1, 3)
        tb = rnd.choice(("TA", "TA", "TA", "TB", "TC"))
        ent = rnd.choice(("opcao", "opcao", "opcao", "outra"))
        sec = rnd.random() < 0.3
        rid = None if rnd.random() < 0.05 else (7 if rnd.random() < 0.3 else rnd.randint(100, 900))
        linhas.append((i, tb, "k%d" % j + ("/opcao" if sec else ""), ent, rid))
    linhas.append((i + 1, "TB", "so_uma_de_TA", "opcao", 5))  # registro 5: uma linha de TA e uma de TB
    linhas.append((i + 2, "TA", "so_uma", "opcao", 5))
    return linhas


class AdotadasEquivalencia(unittest.TestCase):
    def _rodar(self, linhas, t, e, principal=True):
        ctl = ControleFalso(linhas)
        p = {"tabela": t, "destinos": ["opcao"]}
        r = list(carga(ctl)._adotadas_conc(p, "opcao", e, principal))
        return r, ctl

    def test_igual_a_consulta_antiga(self):
        for semente in range(6):
            linhas = sinteticas(semente)
            for pag, lote in ((50000, 5000), (7, 3), (1, 1)):  # pequeno: o registro 7 (gigante) vai por página
                with mock.patch.object(carga_mapa, "_ADOTADAS_PAGINA", pag), \
                        mock.patch.object(carga_mapa, "_ADOTADAS_LOTE_ID", lote):
                    for t in ("TA", "TB", "TZ"):
                        r, _ = self._rodar(linhas, t, "opcao")
                        self.assertEqual(len(r), len(set(r)), (semente, pag, t))  # nenhuma linha repetida
                        self.assertEqual(sorted(r), antiga(linhas, t, "opcao"), (semente, pag, t))

    def test_registro_com_uma_linha_da_tabela_nao_sai(self):
        r, _ = self._rodar(sinteticas(1), "TA", "opcao")
        self.assertNotIn(("so_uma", 5), r)

    def test_secundario_sem_o_destino_na_chave(self):
        linhas = [(1, "TA", "a/opcao", "opcao", 9), (2, "TA", "b/opcao", "opcao", 9), (3, "TA", "c/opcao", "opcao", 8)]
        ctl = ControleFalso(linhas)
        r = list(carga(ctl)._adotadas_conc({"tabela": "TA", "destinos": ["x", "opcao"]}, "opcao", "ent", False))
        self.assertEqual(sorted(r), [("a", 9), ("b", 9)])

    def test_principal_desdobrado_fica_de_fora(self):
        ctl = ControleFalso([(1, "TA", "a", "e", 9), (2, "TA", "b", "e", 9)])
        self.assertEqual(list(carga(ctl, True)._adotadas_conc({"tabela": "TA", "destinos": ["e"]}, "e", "e", True)), [])
        self.assertEqual(ctl.sqls, [])

    def test_so_indice_e_chave_primaria(self):
        with mock.patch.object(carga_mapa, "_ADOTADAS_PAGINA", 7), mock.patch.object(carga_mapa, "_ADOTADAS_LOTE_ID", 3):
            _r, ctl = self._rodar(sinteticas(2), "TA", "opcao")
        for s in ctl.sqls:
            self.assertNotIn("JOIN", s)
            if "tabela_origem=" in s:  # a ida à linha é pela chave primária, nunca pela tabela
                self.assertIn("AND id IN (", s)
            else:
                self.assertIn("FORCE INDEX (ix_conector_origem_destino) WHERE entidade_destino=%s", s)


if __name__ == "__main__":
    unittest.main()
