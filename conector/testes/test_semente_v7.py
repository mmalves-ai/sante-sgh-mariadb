"""carga-velocidade V7 (d): a semente do espelho lê cada fonte UMA vez e distribui as linhas aos catálogos cujo
`#so_se` as aceita (`semente_espelho._ler_fontes`). Equivalência com a leitura por catálogo
(CONECTOR_SEMENTE_LEITURA_UNICA=0, a de antes): o mesmo resultado (inclusive a ordem das chaves), as mesmas linhas
gravadas no espelho, na mesma ordem, e as mesmas instruções; metade das leituras. Dados sintéticos (sem banco)."""
import datetime
import json
import os
import unittest
from unittest import mock

from sante_conector import semente_espelho
from testes.test_recusas_f3_r2c import _Cx, _Lic

D1, D2, D3 = datetime.date(2024, 3, 1), datetime.date(2024, 5, 1), datetime.date(1899, 12, 30)
# (ID, MARCA, COD, VALOR, VALOR2, DATA): a marca decide o catálogo; códigos repetidos entre as fontes e na mesma fonte
FONTES = {
    "FCX": [(1, "B", "A", 10, 1, D1), (2, "S", "A", 11, 2, D1), (3, "B", "C", 0, 3, D2), (4, "S", "", 5, 4, D2),
            (5, "B", "A", 12, 5, D2), (6, "X", "Z", 1, 1, D1), (7, "S", "Q", 9, 0, D3)],
    "TVX": [(1, "B", "A", 0, 6, D1), (2, "S", "A", 13, 7, D1), (3, "B", "C", 14, 8, D2), (4, "S", "R", 0, 9, D3),
            (5, "B", "", 1, 1, D2), (6, "S", "Q", 15, 10, D2)],
}
_TODAS = ["ID", "MARCA", "COD", "VALOR", "VALOR2", "DATA"]


class _LtV7:
    def __init__(self):
        self.leituras = []

    def tabelas(self):
        return list(FONTES)

    def chave_primaria(self, t):
        return ["ID"]

    def ler_tudo(self, t, colunas):
        self.leituras.append((t, tuple(colunas)))
        return colunas, iter([tuple(r[_TODAS.index(c)] for c in colunas) for r in FONTES[t]])


def _campos(marca, valor):
    return {"codigo": "COD", "descricao": "=x", "tipo_produto": "=outro", "preco_maximo_consumidor": valor,
            "#edicao": "DATA", "#vigencia": "DATA", "#so_se": "MARCA=" + marca}


DECL = {"brasindice": {"fontes": [{"tabela": "FCX", "campos": _campos("B", "VALOR")},
                                  {"tabela": "TVX", "campos": _campos("B", "VALOR")}]},
        # simpro declara as fontes na ordem inversa e lê outra coluna de preço (a leitura única lê a união)
        "simpro": {"fontes": [{"tabela": "TVX", "campos": _campos("S", "VALOR2")},
                              {"tabela": "FCX", "campos": _campos("S", "VALOR2")}]},
        "ausente": {"fontes": [{"tabela": "NAO_HA", "campos": _campos("B", "VALOR")}]}}


class _LicV7(_Lic):
    FONTES = {"brasindice": ("matmed", "Brasindice"), "simpro": ("matmed", "Simpro"), "ausente": ("matmed", "X")}


class _CxLog(_Cx):
    def __init__(self, lic):
        super().__init__(lic)
        self.log, ex = [], self.c.execute

        def execute(sql, args=()):
            self.log.append((sql, tuple(args)))
            return ex(sql, args)
        self.c.execute = execute


def _rodar(unica):
    lic, lt = _LicV7(), _LtV7()
    cx = _CxLog(lic)
    with mock.patch.dict(os.environ, {"CONECTOR_SEMENTE_LEITURA_UNICA": "1" if unica else "0"}):
        res = semente_espelho.semear(lt, cx, decl=DECL, lic=lic, chaves=True)
    return res, lic.gravadas, cx.log, lt.leituras


class LeituraUnica(unittest.TestCase):
    def test_mesmo_resultado_e_metade_das_leituras(self):
        res0, grav0, log0, lei0 = _rodar(False)
        res1, grav1, log1, lei1 = _rodar(True)
        self.assertEqual(json.dumps(res1, default=str), json.dumps(res0, default=str))  # inclusive a ordem
        self.assertEqual(list(grav1.items()), list(grav0.items()))  # as mesmas linhas no espelho, na mesma ordem
        self.assertEqual(log1, log0)
        self.assertEqual(len(lei0), 4)
        self.assertEqual(sorted(t for t, _c in lei1), ["FCX", "TVX"])  # cada fonte uma vez
        self.assertTrue(all("VALOR" in c and "VALOR2" in c for _t, c in lei1))
        # o teste exercita o que importa: dois catálogos com linhas, cobertas e recusas por linha
        self.assertEqual(res1["ausente"], {"situacao": "tabela_ausente_na_origem"})
        self.assertTrue(grav1[("brasindice", "2024-03-01")][1] and grav1[("simpro", "2024-03-01")][1])
        self.assertTrue(res1["_recusas_linhas"] and res1["_cobertos"])
        print("semente V7: leituras %d -> %d; %d edições gravadas, %d linhas no espelho"
              % (len(lei0), len(lei1), len(grav1), sum(len(v[1]) for v in grav1.values())))


if __name__ == "__main__":
    unittest.main()
