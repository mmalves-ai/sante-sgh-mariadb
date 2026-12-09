"""S8-C2 (sobras-876): a saída com duas linhas da origem do mesmo lote (variantes de grafia) agora soma a quantidade num
registro (`somar_na_adocao` na GERASVALSAIDLOTE, antes 6 `restricao_destino_1062`), e as duas linhas da líquida
(GEQTDELOTEVALLOTEDOCSAIDA, `complementa`, antes 6 `pai_pendente`) gravam a SOMA das líquidas no registro
(`somar_no_complemento`): a da 2ª parcela nunca apaga a da 1ª. Teste de comportamento pelo motor (`_tabela`), sem banco."""
import decimal
import unittest

from sante_conector import mapa, sincronizar
from testes.test_esc_d_parcelas_lote import CHAVE, _decl, _Motor

D = decimal.Decimal


class _Cur:
    def __init__(self, banco):
        self.banco = banco

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):  # UPDATE `movimento_lote` SET `quantidade_liquida`=%s WHERE id=%s
        assert sql == "UPDATE `movimento_lote` SET `quantidade_liquida`=%s WHERE id=%s", sql
        q, rid = args
        self.banco[rid]["quantidade_liquida"] = q
        self.banco["updates"] += 1


class _Compl(_Motor):
    """Linhas (chave, id do registro do pai, líquida); o registro do pai já existe no `banco`."""

    def __init__(self, linhas, banco, ctl=None):
        super().__init__([])
        self._cl = linhas
        self.banco.update(banco)
        self.ctl_chaves = dict(ctl or {})
        self.origem_ = {k: q for k, _, q in linhas}
        self.existente = {"GEQTDELOTEVALLOTEDOCSAIDA": {}}

    def _c(self): return _Cur(self.banco)

    def _todas(self, sql, args):
        # S8-CC: o controle real já traz as parcelas desta execução gravadas (com o id; a recusada fica sem id)
        if sql.startswith("SELECT chave_original FROM ctl.conector_origem WHERE entidade_destino=%s AND id_destino=%s"):
            self.consultas.append(sql)
            ks = list(self.ctl_chaves.get(args[1], ())) + [k for k, _, r in self.reg if r == args[1]]
            return [(k,) for k in dict.fromkeys(ks) if k != args[3]]
        return super()._todas(sql, args)

    def _linhas_mapa(self, p):
        for ch, rid, q in self._cl:
            yield {"K": ch, "PAI": rid, "QTDE": q}, ch

    def _valores(self, p, linha, chave):
        v = {"id": linha["PAI"], "quantidade_liquida": linha["QTDE"]}
        return ({"movimento_lote": [("", v)]}, {"movimento_lote": [([], [])]}, [], None, [])

    def _ler_chaves(self, t, colunas, ks):
        return [(k, {"QTDE": self.origem_.get(k)}) for k in ks]

    def _gravar_ou_adotar(self, dt, v, adotar, complementa=False, *a, **k):
        assert complementa and set(v) == {"id", "quantidade_liquida"}, v
        with self._c() as c:
            c.execute("UPDATE `movimento_lote` SET `quantidade_liquida`=%s WHERE id=%s", [v["quantidade_liquida"], v["id"]])
        return v["id"], False


def _plano():
    op = mapa.opcoes_destino(_decl("L7-08.tsv", "GEQTDELOTEVALLOTEDOCSAIDA"))["movimento_lote"]
    return op, {"tabela": "GEQTDELOTEVALLOTEDOCSAIDA", "destinos": ["movimento_lote"], "chave": ["K"], "lidas": ["K"],
                "opcoes": {"movimento_lote": op},
                "colunas": {"movimento_lote": [{"coluna": "PAI", "destino": "id"},
                                               {"coluna": "QTDE", "destino": "quantidade_liquida"}]}}


def _pai():
    return {901: {"movimento_estoque_id": 1, "lote_insumo_id": 7, "quantidade": D(5), "quantidade_liquida": None},
            902: {"movimento_estoque_id": 1, "lote_insumo_id": 8, "quantidade": D(4), "quantidade_liquida": None}}


class SaidaDoLote(unittest.TestCase):
    def test_mapa_declarado(self):
        op = mapa.opcoes_destino(_decl("L7-08.tsv", "GERASVALSAIDLOTE"))["movimento_lote"]
        self.assertEqual((op["somar_chave"], op["somar"]), (CHAVE, ["quantidade"]))
        op, _ = _plano()
        self.assertTrue(op["complementa"] and op["somar_compl"])
        self.assertEqual(op["somar_fonte"]["quantidade_liquida"], ("QTDE", "decimal"))

    def test_a_liquida_da_segunda_parcela_nao_apaga_a_da_primeira(self):
        _, p = _plano()
        g = _Compl([("a", 901, D(2)), ("b", 901, D("2.5")), ("c", 902, D(4))], _pai())
        g._tabela(p)
        self.assertEqual(g.banco[901]["quantidade_liquida"], D("4.5"))  # 2 + 2,5, nunca só 2,5
        self.assertEqual(g.banco[902]["quantidade_liquida"], D(4))      # parcela única: o valor dela
        self.assertLessEqual(g.banco[901]["quantidade_liquida"], g.banco[901]["quantidade"])
        self.assertEqual(g.recusas, [])
        self.assertIn(("b", "parcelas_somadas_no_registro", "baixa"), g.pend_)

    def test_parcela_de_execucao_anterior_entra_na_soma(self):
        _, p = _plano()  # Sincronizar: só a 2ª linha é nova; a 1ª está no controle e é relida da origem
        g = _Compl([("b", 901, D(3))], _pai(), ctl={901: ("a", "b")})
        g.origem_["a"] = D(1)
        g._tabela(p)
        self.assertEqual(g.banco[901]["quantidade_liquida"], D(4))

    def test_sem_a_opcao_a_ultima_apagaria_a_primeira(self):
        _, p = _plano()
        for x in ("somar_compl", "somar", "somar_fonte"):
            p["opcoes"]["movimento_lote"] = {k: y for k, y in p["opcoes"]["movimento_lote"].items() if k != x}
        g = _Compl([("a", 901, D(2)), ("b", 901, D("2.5"))], _pai())
        g._tabela(p)
        self.assertEqual(g.banco[901]["quantidade_liquida"], D("2.5"))  # o defeito que a opção corrige

    def test_sincronizar_trata_a_parcela_apagada(self):
        import inspect
        src = inspect.getsource(sincronizar)
        self.assertIn('op.get("somar_compl") and op.get("complementa")', src)


if __name__ == "__main__":
    unittest.main()
