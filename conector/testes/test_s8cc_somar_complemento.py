"""S8-CC (sobras-876, volta única da revisão RC2 sobre o `somar_no_complemento` da S8-C2), pelo motor, sem banco:
(1) a linha comum (registro sem parcela) não consulta o controle (pré-filtro PAR-A(3));
(2) o visto por id custa no máximo 40 B por linha (bit por id, liberado ao fim da tabela);
(3) a parcela recusada fica fora da soma (só a gravada, com id no controle, conta);
(4) Sincronizar: parcela apagada, reativada e a última apagada (a líquida volta a NULL);
(5) pai e complemento apagados juntos: a líquida sai antes da bruta, nunca acima dela (CHECK líquida <= bruta)."""
import decimal
import gc
import tracemalloc
import unittest

from sante_conector import carga_mapa, mapa, sincronizar
from testes.test_esc_d_parcelas_lote import _decl
from testes.test_s8c2_somar_complemento import _Compl, _pai, _plano

D = decimal.Decimal
COMPL, PAI = "GEQTDELOTEVALLOTEDOCSAIDA", "GERASVALSAIDLOTE"
Q_OUTRAS = "SELECT chave_original FROM ctl.conector_origem WHERE entidade_destino=%s AND id_destino=%s"


class _Recusa(_Compl):
    """A gravação das chaves em `falhar` é desfeita como na restrição do destino: banco de volta, registro sem id."""

    def __init__(self, *a, falhar=(), **k):
        super().__init__(*a, **k)
        self.falhar = set(falhar)
        self.prop = type("P", (), {"registrar": lambda *a: None})()

    def _linha_nova(self, t, chave, ent, h, gravar):
        if chave not in self.falhar:
            return gravar()
        antes, n = {k: dict(r) for k, r in self.banco.items() if k != "updates"}, len(self.reg)
        gravar()
        self.banco.update(antes)
        del self.reg[n:]
        self._registrar(t, chave, ent, None, h)  # recusada: no controle sem id_destino
        return None


class Importar(unittest.TestCase):
    def test_op_traz_o_pai_do_complemento(self):
        op, _ = _plano()
        self.assertEqual(op["complementa_pai"], PAI)

    def test_linha_comum_nao_consulta_o_controle(self):
        _, p = _plano()
        g = _Compl([("c", 902, D(4)), ("d", 903, D(1))], {**_pai(), 903: dict(_pai()[902])})
        g._tabela(p)
        self.assertEqual(sum(1 for q in g.consultas if q.startswith(Q_OUTRAS)), 0)
        self.assertEqual(g.banco[902]["quantidade_liquida"], D(4))
        self.assertNotIn("_compl_vistos", g.__dict__)  # liberado ao fim da tabela

    def test_pai_somado_nesta_execucao_consulta(self):
        _, p = _plano()  # a parcela do controle (execução anterior) e o pai que ganhou a 2ª parcela agora
        g = _Compl([("b", 901, D(3))], _pai(), ctl={901: ("a",)})
        g.origem_["a"] = D(1)
        g._parcelas_novas = {PAI: {901}}
        g._tabela(p)
        self.assertEqual(g.banco[901]["quantidade_liquida"], D(4))

    def test_sem_sinal_de_parcela_nao_soma_a_do_controle(self):
        _, p = _plano()  # uma parcela no controle e o pai sem 2ª parcela: o registro é só desta linha
        g = _Compl([("b", 901, D(3))], _pai(), ctl={901: ("a",)})
        g.origem_["a"] = D(1)
        g._tabela(p)
        self.assertEqual(g.banco[901]["quantidade_liquida"], D(3))
        self.assertEqual(sum(1 for q in g.consultas if q.startswith(Q_OUTRAS)), 0)

    def test_parcela_recusada_fica_fora_da_soma(self):
        _, p = _plano()
        g = _Recusa([("a", 901, D(2)), ("b", 901, D("2.5"))], _pai(), falhar={"a"})
        g._tabela(p)
        self.assertEqual(g.banco[901]["quantidade_liquida"], D("2.5"))  # nunca 4,5 (a recusada não está no destino)

    def test_memoria_por_linha_ate_40_bytes(self):
        op, _ = _plano()
        g = _Compl([], {})
        g._parcelas_rids = lambda t, dt: set()
        n, base = 200000, 5000000
        gc.collect()
        tracemalloc.start()
        try:
            a = tracemalloc.get_traced_memory()[0]
            for i in range(n):
                g._somar_complemento(COMPL, "k", "movimento_lote", op, {"id": base + i, "quantidade_liquida": D(1)})
            gc.collect()
            b = tracemalloc.get_traced_memory()[0]
        finally:
            tracemalloc.stop()
        self.assertLessEqual((b - a) / n, 40, "%.1f B por linha" % ((b - a) / n))

    def test_bits_vistos(self):
        r = carga_mapa._RidsVistos()
        self.assertEqual([r.ver(7), r.ver(7), r.ver(32768 * 3 + 7), r.ver(8), r.ver("x")], [False, True, False, False, True])


class _Cm(carga_mapa.CargaMapa):
    """Sincronizar sobre um controle e um destino em memória; o destino confere o CHECK líquida <= bruta."""

    def __init__(self, ctl, banco, origem):
        op_c = mapa.opcoes_destino(_decl("L7-08.tsv", COMPL))["movimento_lote"]
        op_p = mapa.opcoes_destino(_decl("L7-08.tsv", PAI))["movimento_lote"]
        self.plano = [{"tabela": PAI, "destinos": ["movimento_lote"], "opcoes": {"movimento_lote": op_p}},
                      {"tabela": COMPL, "destinos": ["movimento_lote"], "opcoes": {"movimento_lote": op_c}}]
        self.ctl, self.ctl_ = "ctl", ctl  # ctl_: [id, tabela, chave, entidade, rid, excluído]
        self.banco, self.origem_, self.pend_ = banco, origem, []
        self.sinc_res = {"excluidas": 0, "alertas_exclusao_em_massa": []}
        self.existente = {t: {r[2]: (r[4], None, None, None, None) for r in ctl if r[1] == t} for t in (PAI, COMPL)}
        self.vistas, self._excluidas, self.info = {}, {}, {}
        self.limite_exclusao, self.limite_global = (1.0, 10 ** 9), 10 ** 9
        self.confirmar_massa = True

    def _nome_ent(self, t, dt): return dt + ("#5" if t == COMPL else "")
    def _info(self, dt): return {"excluido_em": {}}
    def _commit(self): pass
    def _pendencia(self, t, chave, regra, grav, *a, **k): self.pend_.append((chave, regra, grav))
    def _ler_chaves(self, t, colunas, ks): return [(k, {"QTDE": self.origem_[t].get(k)}) for k in ks]

    def _todas(self, sql, args):
        if sql.startswith("SELECT id, entidade_destino, id_destino, chave_original FROM ctl.conector_origem"):
            return [(r[0], r[3], r[4], r[2]) for r in self.ctl_ if r[1] == args[0] and r[2] == args[1]]
        if sql.startswith(Q_OUTRAS):
            return [(r[2],) for r in self.ctl_ if (r[3], r[4], r[1]) == tuple(args[:3]) and not r[5] and r[0] != args[3]]
        raise AssertionError(sql)

    def _c(self):
        cm = self

        class C:
            def __enter__(self): return self
            def __exit__(self, *a): return False

            def execute(self, sql, args=()):
                if sql.startswith("UPDATE ctl.conector_origem SET excluido_em="):
                    next(r for r in cm.ctl_ if r[0] == args[0])[5] = not sql.startswith(
                        "UPDATE ctl.conector_origem SET excluido_em=NULL")
                    return
                col = sql.split("`")[3]
                assert sql == "UPDATE `movimento_lote` SET `%s`=%%s WHERE id=%%s" % col, sql
                r = cm.banco[args[1]]
                r[col] = args[0]
                if r["quantidade_liquida"] is not None and r["quantidade_liquida"] > r["quantidade"]:
                    raise AssertionError("4025: ck líquida <= bruta")
        return C()


def _cenario(liq_excl=()):
    ctl = [[1, PAI, "p1", "movimento_lote", 901, False], [2, PAI, "p2", "movimento_lote", 901, False],
           [3, COMPL, "c1", "movimento_lote#5", 901, False], [4, COMPL, "c2", "movimento_lote#5", 901, False]]
    for r in ctl:
        if r[2] in liq_excl:
            r[5] = True
    banco = {901: {"quantidade": D(5), "quantidade_liquida": D(5)}}
    origem = {PAI: {"p1": D(3), "p2": D(2)}, COMPL: {"c1": D(3), "c2": D(2)}}
    return _Cm(ctl, banco, origem)


class Sincronizar(unittest.TestCase):
    def test_parcela_apagada_sai_da_soma(self):
        cm = _cenario()
        sincronizar._marcar(cm, COMPL, "c2", True)
        self.assertEqual(cm.banco[901]["quantidade_liquida"], D(3))
        self.assertTrue(cm.ctl_[3][5])

    def test_parcela_reativada_volta_a_soma(self):
        cm = _cenario(liq_excl=("c2",))
        cm.banco[901]["quantidade_liquida"] = D(3)
        sincronizar._marcar(cm, COMPL, "c2", False)
        self.assertEqual(cm.banco[901]["quantidade_liquida"], D(5))
        self.assertIn(901, cm._parcelas_novas[COMPL])  # a linha reativada, ao seguir, consulta o controle

    def test_ultima_parcela_apagada_volta_a_nulo(self):
        cm = _cenario(liq_excl=("c2",))
        cm.banco[901]["quantidade_liquida"] = D(3)
        sincronizar._marcar(cm, COMPL, "c1", True)
        self.assertIsNone(cm.banco[901]["quantidade_liquida"])  # sem parcela não há quantidade líquida

    def test_pai_e_complemento_apagados_juntos_sem_cair_no_check(self):
        cm = _cenario()
        cm.vistas = {PAI: {"p1"}, COMPL: {"c1"}}  # p2 e c2 sumiram da origem; o plano tem o pai antes
        sincronizar.excluir_apagadas(cm)
        self.assertEqual((cm.banco[901]["quantidade"], cm.banco[901]["quantidade_liquida"]), (D(3), D(3)))
        self.assertEqual(cm.sinc_res["excluidas"], 2)


if __name__ == "__main__":
    unittest.main()
