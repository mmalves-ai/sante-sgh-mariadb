"""Ensaio 6 (30/11, execução 38): o gravador caiu na sincronização (K2) com AttributeError em `_juntar` (tabela
MFCABECLANC, 1,57% da carga). O diário só leva as operações por chave; o atributo que o coordenador ganhou depois do
nascimento do gravador (criado por ele mesmo, que nunca vira "set" no diário, e alterado por chave por um gravador
nascido depois) não existia no gravador antigo. Correção: a sincronização manda inteiro o atributo que o gravador ainda
não conhece (`_Agenda._novos_para`), e o gravador ignora as operações dele. Sem dado real."""
import os
import pickle
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sante_conector import paralelo  # noqa: E402
from testes.test_d8_trava_agenda import _agenda  # noqa: E402


def _est(ops, novos=None):
    e = {"somar": set(), "ops": [pickle.dumps(ops)], "divididas": {}, "livres": [], "existente": []}
    if novos is not None:
        e["novos"] = {n: pickle.dumps(v) for n, v in novos.items()}
    return e


def _cm():
    return types.SimpleNamespace(divididas={}, existente={}, _carregar_existente=lambda t: {}, _prox_id={},
                                 cont={"a": 1})


class SincronizarNovos(unittest.TestCase):
    OPS = [("", "cache_novo", "put", "k", 1), ("", "cont", "add", "a", 2)]

    def test_sem_novos_quebrava(self):
        # o defeito da execução 38: operação por chave de atributo que o gravador não tem
        with self.assertRaises(AttributeError):
            paralelo._sincronizar(_cm(), _est(self.OPS), set())

    def test_novo_chega_inteiro_e_as_operacoes_dele_nao_reaplicam(self):
        cm = _cm()
        paralelo._sincronizar(cm, _est(self.OPS, {"cache_novo": {"k": 1, "j": 7}}), set())
        self.assertEqual(cm.cache_novo, {"k": 1, "j": 7})  # o valor do coordenador, não só a chave do diário
        self.assertEqual(cm.cont, {"a": 3})  # os outros atributos seguem pelas operações

    def test_agenda_manda_so_o_que_o_gravador_nao_conhece(self):
        ag, (g1, g2, _g3) = _agenda([10, 10, 10], {})
        ag.nomes[g1] = frozenset(vars(ag.cm))
        ag.cm.cache_novo = {"k": 1}
        ag.cm._tab_atual = "T0"  # fora do estado (_FORA): não vai
        est = pickle.loads(ag.sincronizar(g1))
        self.assertEqual(set(est["novos"]), {"cache_novo"})
        self.assertEqual(pickle.loads(est["novos"]["cache_novo"]), {"k": 1})
        self.assertIn("cache_novo", ag.nomes[g1])  # a próxima sincronização não manda de novo
        self.assertEqual(pickle.loads(ag.sincronizar(g1))["novos"], {})
        # gravador sem registro de nomes (montado sem o nascimento): nada inteiro, como antes
        self.assertEqual(pickle.loads(ag.sincronizar(g2))["novos"], {})

    def test_esquecer_ao_terminar(self):
        ag, (g1, _g2, _g3) = _agenda([10, 10, 10], {})
        ag.nomes[g1] = frozenset()
        ag._esquecer(g1)
        self.assertNotIn(g1, ag.nomes)


if __name__ == "__main__":
    unittest.main()
