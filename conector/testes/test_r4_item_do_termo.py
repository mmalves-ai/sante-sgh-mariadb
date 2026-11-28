"""recusas-fase3 (R4, correção): `cod_tiss:<n>` (termo só na terminologia de número TISS) e `cria_item_do_termo`
(o termo sem item faturável ganha o item próprio ativo, com pendência visível). Dados falsos, sem banco."""
import csv
import os
import unittest

from sante_conector import carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa", "declarado", "colunas.d")


class _Cursor:
    def __init__(self, banco):
        self.banco, self.lastrowid = banco, None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args):
        tab = "grupo_faturamento" if "INTO grupo_faturamento" in sql else "item_faturavel"
        linhas = self.banco.setdefault(tab, {})
        if args[0] not in linhas:  # ON DUPLICATE KEY pelo código único: devolve o id já gravado
            linhas[args[0]] = (len(linhas) + 100, args)
        self.lastrowid = linhas[args[0]][0]


class _Falso(carga_mapa.CargaMapa):
    def __init__(self, termos, tiss):  # noqa: D401
        self._cod, self._termos, self._tiss, self.banco, self.consultas = {}, termos, tiss, {}, 0

    def _todas(self, sql, args=()):
        self.consultas += 1
        if "JOIN terminologia" in sql:
            return [(i,) for i in self._tiss.get((args[0], args[1]), [])]
        if "FROM termo_terminologia WHERE id" in sql:
            t = self._termos.get(args[0])
            return [t] if t else []
        raise AssertionError(sql)

    def _c(self):
        return _Cursor(self.banco)


class TermoTiss(unittest.TestCase):
    def test_so_na_tuss_22(self):
        g = _Falso({}, {("22", "10101012"): [40], ("22", "30303030"): [41, 42]})
        pend = []
        self.assertEqual(g._resolver_termo_tiss("22", "10101012", pend), 40)
        self.assertEqual(pend, [])
        self.assertIsNone(g._resolver_termo_tiss("22", "20202020", pend))  # só em outra terminologia: ausente
        self.assertEqual(pend, [("codigo_inexistente_destino", "media")])
        pend = []
        self.assertIsNone(g._resolver_termo_tiss("22", "30303030", pend))  # repetido na própria TUSS 22
        self.assertEqual(pend, [("pai_ambiguo", "media")])
        n = g.consultas
        g._resolver_termo_tiss("22", "10101012", [])
        self.assertEqual(g.consultas, n)  # cache


class ItemDoTermo(unittest.TestCase):
    def test_cria_o_item_proprio_ativo_com_pendencia(self):
        g = _Falso({40: ("10101012", "Consulta sintética")}, {})
        pend = []
        r = g._criar_item_do_termo(40, pend)
        self.assertEqual(pend, [("item_faturavel_criado_do_termo", "media")])
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["item_faturavel_criado_do_termo"], "media")
        rid, args = g.banco["item_faturavel"]["tuss_10101012"]
        self.assertEqual(r, rid)
        grupo = g.banco["grupo_faturamento"][g.GRUPO_ITEM_DO_TERMO][0]
        self.assertEqual(args, ("tuss_10101012", "Consulta sintética", grupo, 40))
        # o termo seguinte acha o item pelo cache do `cod_depois` (sem criar de novo)
        self.assertEqual(g._cod[("item_faturavel", "termo_terminologia_id", 40)], r)
        # de novo (outro gravador): o código único devolve o mesmo item e o mesmo grupo
        self.assertEqual(g._criar_item_do_termo(40, []), r)
        self.assertEqual(len(g.banco["item_faturavel"]), 1)
        self.assertEqual(len(g.banco["grupo_faturamento"]), 1)

    def test_descricao_vazia_e_termo_sumido(self):
        g = _Falso({41: ("20202020", "  ")}, {})
        g._criar_item_do_termo(41, [])
        self.assertEqual(g.banco["item_faturavel"]["tuss_20202020"][1][1], "Procedimento 20202020")
        pend = []
        self.assertIsNone(g._criar_item_do_termo(99, pend))
        self.assertEqual(pend, [("codigo_inexistente_destino", "media")])


class Validador(unittest.TestCase):
    def _erros(self, via):
        return mapa.erros_especiais_e_opcoes([{"tabela": "T", "coluna": "C", "destino": "d.c", "regra": "",
                                               "depara": "", "via": via, "motivo": "m"}], {}, {})

    def test_opcoes(self):
        self.assertIn("cria_item_do_termo", mapa.OPCOES_COLUNA)
        boa = ("cod:termo_terminologia.codigo_termo;cod_tiss:22;cod_depois:item_faturavel.termo_terminologia_id;"
               "cria_item_do_termo")
        self.assertFalse([e for e in self._erros(boa) if "cod_tiss" in e or "cria_item" in e])
        self.assertTrue(any("cod_tiss" in e for e in self._erros("cod:x.y;cod_tiss:22")))
        self.assertTrue(any("cod_tiss" in e for e in self._erros("cod:termo_terminologia.codigo_termo;cod_tiss:T")))
        self.assertTrue(any("cria_item_do_termo" in e
                            for e in self._erros("cod:termo_terminologia.codigo_termo;cria_item_do_termo")))

    def test_declaracao_tbesppro(self):
        with open(os.path.join(DECL, "L5-04.tsv"), encoding="utf-8") as f:
            r = [x for x in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
                 if x["tabela"] == "TBESPPRO" and x["destino"] == "especialidade_procedimento.item_faturavel_id"]
        self.assertEqual(len(r), 3)
        via = r[2]["via"].split(";")
        self.assertEqual(via[0], "concorrente")  # só quando as duas anteriores não deram o item
        self.assertIn("cod_tiss:22", via)
        self.assertIn("cria_item_do_termo", via)
        self.assertFalse(mapa.erros_especiais_e_opcoes(r, {}, {}))


if __name__ == "__main__":
    unittest.main()
