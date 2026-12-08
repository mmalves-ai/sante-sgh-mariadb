"""ESC-D (conciliacao-escritores): o mesmo lote dispensado em parcelas no mesmo movimento (GECTRVMM -> movimento_lote,
chave única movimento + lote). Antes, a 2ª parcela batia na chave única e ficava recusada (`restricao_destino_1062`,
31 linhas no ensaio_pc14); agora `somar_na_adocao:` no destino PRINCIPAL soma a quantidade no registro. Dados falsos,
sem banco: as linhas passam pelo `_tabela` do motor."""
import csv
import decimal
import os
import unittest
from unittest import mock

from sante_conector import carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa", "declarado", "colunas.d")
CHAVE = ["movimento_estoque_id", "lote_insumo_id"]


def _decl(arq, tab):
    with open(os.path.join(DECL, arq), encoding="utf-8") as f:
        return [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r["tabela"] == tab]


class _Cur:
    def __init__(self, banco):
        self.banco = banco

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):  # só o UPDATE da soma: `quantidade`=COALESCE(`quantidade`,0)+%s WHERE id=%s
        assert sql.startswith("UPDATE `movimento_lote` SET `quantidade`=COALESCE(`quantidade`,0)+%s"), sql
        q, rid = args
        self.banco[rid]["quantidade"] = (self.banco[rid]["quantidade"] or 0) + q
        self.banco["updates"] += 1


class _Motor(carga_mapa.CargaMapa):
    """CargaMapa falso: as `linhas` (chave, movimento, lote, quantidade) passam pelo `_tabela`; o destino é um dicionário
    com a chave única movimento + lote (a 2ª inserção com a mesma chave seria o 1062)."""

    def __init__(self, linhas, existente=None, sit=None):  # noqa: D401
        self._linhas, self._sit = linhas, sit or {}
        self.existente = {"T": dict(existente or {})}
        self.cont, self.origem, self.adiadas, self._fila = {"alteradas_aguardam": 0}, {}, [], []
        self._cab, self._avisos_ant, self.por_tabela, self.seq, self._bloco = set(), {}, {}, {}, None
        self._faixa_lim = self._salto = None
        self.sinc = False
        self.reg, self.pend_, self.recusas = [], [], []
        self.banco = {"updates": 0}
        self._ids_repetidos = lambda *a: {}

    def _nome_ent(self, t, dt): return dt
    def _preparar(self, p): pass
    def _colisoes(self, p): return set()
    def _colisoes_maiusculo(self, p): return set()
    def _montar_grupos(self, p): self._grupos = None
    def _montar_leituras(self, p): pass
    def _preparar_completar(self, p): pass
    def _preparar_seq_livre(self, p): return None
    def _adiavel(self, p, adotar=False): return False
    def _nulas_duas_fases(self, p): return ()
    def _preparar_salto(self, *a): return None
    def _commit(self): pass
    def _desfazer_ligacao(self, *a): pass
    def _adocao_presumida(self, *a): return None
    def _desdobrado(self, p, dt): return False
    def _alvos_aplicar(self, p, linha, vals): return [], None
    def _pendencia(self, t, chave, regra, grav, *a, **k): self.pend_.append((chave, regra, grav))
    def _linha_nova(self, t, chave, ent, h, gravar): return gravar()
    def _ent_registrada(self, t, chave): return None
    def _linha_adiada(self, *a): raise AssertionError("bloco")
    def _c(self): return _Cur(self.banco)

    def _linhas_mapa(self, p):
        for ch, mov, lote, q in self._linhas:
            yield {"K": ch, "MOV": mov, "LOTE": lote, "QTDE": q}, ch

    def _situacao(self, t, chave, h):
        return self._sit.get(chave, ("nova", None))

    def _valores(self, p, linha, chave):
        v = {"movimento_estoque_id": linha["MOV"], "lote_insumo_id": linha["LOTE"], "quantidade": linha["QTDE"]}
        return ({"movimento_lote": [("", v)], "lote_insumo": []}, {"movimento_lote": [([], [])], "lote_insumo": []},
                [], None, [])

    def _todas(self, sql, args):
        if sql.startswith("SELECT id FROM `movimento_lote` WHERE `movimento_estoque_id`=%s AND `lote_insumo_id`=%s"):
            return [(rid,) for rid, r in self.banco.items() if rid != "updates"
                    and (r["movimento_estoque_id"], r["lote_insumo_id"]) == tuple(args)][:2]
        if sql.startswith("SELECT `movimento_estoque_id`"):  # releitura do registro adotado (o resumo)
            r = self.banco[args[0]]
            return [tuple(r[c] for c in ("movimento_estoque_id", "lote_insumo_id", "quantidade"))]
        raise AssertionError(sql)

    def _gravar_ou_adotar(self, dt, v, *a, **k):
        if any((r["movimento_estoque_id"], r["lote_insumo_id"]) == (v["movimento_estoque_id"], v["lote_insumo_id"])
               for rid, r in self.banco.items() if rid != "updates"):
            raise AssertionError("1062: a chave única movimento + lote já existe")
        rid = 900 + len(self.banco)
        self.banco[rid] = dict(v)
        return rid, False

    def _recusar(self, *a):
        self.recusas.append(a)

    def _registrar(self, tab, chave, ent, rid, h, hd=None, recusa=None):
        self.reg.append((chave, ent, rid))
        self.existente.setdefault(tab, {})[chave] = (rid, h, hd, None, None)


def _plano(somar=True):
    op = {"somar_chave": list(CHAVE), "somar": ["quantidade"],
          "somar_fonte": {"quantidade": ("QTDE", "decimal")}} if somar else {}
    return {"tabela": "T", "destinos": ["movimento_lote", "lote_insumo"], "chave": ["K"], "lidas": ["K"],
            "opcoes": {"movimento_lote": op},
            "colunas": {"movimento_lote": [{"coluna": "MOV", "destino": "movimento_estoque_id"},
                                           {"coluna": "LOTE", "destino": "lote_insumo_id"},
                                           {"coluna": "QTDE", "destino": "quantidade"}],
                        "lote_insumo": []}}


class MapaDeclarado(unittest.TestCase):
    def test_gectrvmm_soma_na_chave_unica(self):
        op = mapa.opcoes_destino(_decl("L7-05.tsv", "GECTRVMM"))["movimento_lote"]
        self.assertEqual((op["somar_chave"], op["somar"]), (CHAVE, ["quantidade"]))
        self.assertEqual(op["somar_fonte"]["quantidade"], ("QTDE", "decimal"))


class ParcelasDoMesmoLote(unittest.TestCase):
    def test_parcelas_somam_num_registro(self):
        g = _Motor([("a", 1, 7, 2), ("b", 1, 7, 3), ("c", 1, 8, 4), ("d", 2, 7, 1)])
        g._tabela(_plano())
        regs = [r for k, r in g.banco.items() if k != "updates"]
        self.assertEqual(sorted((r["movimento_estoque_id"], r["lote_insumo_id"], r["quantidade"]) for r in regs),
                         [(1, 7, 5), (1, 8, 4), (2, 7, 1)])  # 2 + 3 no mesmo movimento e lote
        self.assertEqual(g.recusas, [])
        ids = {k: rid for k, _, rid in g.reg}
        self.assertEqual(ids["a"], ids["b"])  # as duas parcelas apontam o mesmo registro (concilia como adotadas)
        self.assertEqual(len({ids["a"], ids["c"], ids["d"]}), 3)
        self.assertIn(("b", "parcelas_somadas_no_registro", "baixa"), g.pend_)
        self.assertFalse(any(r == "parcelas_somadas_no_registro" for k, r, _ in g.pend_ if k != "b"))

    def test_sem_a_opcao_a_segunda_parcela_bate_na_chave_unica(self):
        g = _Motor([("a", 1, 7, 2), ("b", 1, 7, 3)])
        with self.assertRaisesRegex(AssertionError, "1062"):
            g._tabela(_plano(somar=False))

    def test_sem_movimento_nao_soma(self):  # pai pendente: a chave incompleta segue o caminho comum
        g = _Motor([("a", None, 7, 2)])
        g._tabela(_plano())
        self.assertEqual(g.banco["updates"], 0)
        self.assertEqual(len(g.banco), 2)


class SincronizarRefazASoma(unittest.TestCase):
    def test_parcela_alterada_grava_a_soma_das_parcelas(self):
        existente = {"a": (55, b"x", b"y", None, None), "b": (55, b"x", b"y", None, None),
                     "a/lote_insumo": (55, b"x", b"y", None, None)}  # secundário de mesmo número: fora da soma
        g = _Motor([("a", 1, 7, decimal.Decimal("4"))], existente=existente, sit={"a": ("alterada", existente["a"])})
        g.sinc = True
        g._ler_pai = lambda t, cols: [("b", {"QTDE": decimal.Decimal("3")})]
        with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
                mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
                mock.patch.object(carga_mapa.sincronizar_mod, "alvo", return_value=55), \
                mock.patch.object(carga_mapa.sincronizar_mod, "conflito", return_value=False), \
                mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", return_value=55) as at:
            g._tabela(_plano())
        self.assertEqual(at.call_args[0][1:3], ("movimento_lote", 55))
        self.assertEqual(at.call_args[0][3]["quantidade"], decimal.Decimal("7"))  # 4 (nova) + 3 (a outra parcela)
        self.assertIn(("a", "parcelas_somadas_no_registro", "baixa"), g.pend_)


class Bloco(unittest.TestCase):
    def _cm(self):
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c._autoinc = {"movimento_lote": True, "lote_insumo": True}
        return c

    def test_chave_da_soma_vira_chave_do_bloco(self):
        c = self._cm()
        self.assertTrue(c._adiavel(_plano(), adotar=True))
        self.assertEqual(c._ad_lote, {"movimento_lote": tuple(CHAVE)})
        c._ad_chaves = {"movimento_lote": {carga_mapa._chave_adocao([1, 7])}}
        self.assertFalse(c._ad_livre({"movimento_lote": [("", {"movimento_estoque_id": 1, "lote_insumo_id": 7})]}))
        self.assertTrue(c._ad_livre({"movimento_lote": [("", {"movimento_estoque_id": 1, "lote_insumo_id": 8})]}))

    def test_divisao_por_faixa_fica_linha_a_linha(self):
        self.assertFalse(self._cm()._adiavel(_plano(), adotar=False))


if __name__ == "__main__":
    unittest.main()
