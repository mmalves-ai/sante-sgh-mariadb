"""ESC-B2 (revisão, achado 2): a chave que volta à origem não ressuscita o principal retirado pela condição.

O caso (a) do registro duplo deixa o principal antigo como `<chave>/<principal>` com `excluido_em` (linha do destino
excluída logicamente). Quando a chave some da origem e depois volta, a reativação (`sincronizar._marcar(..., False)`)
reativa a linha da chave e as secundárias dela, mas nunca esse principal retirado.
"""
import contextlib
import unittest

from sante_conector import sincronizar


class _Cur:
    def __init__(self, log):
        self.log = log

    def execute(self, sql, args=None):
        self.log.append((sql, args))


class _CM:
    ctl = "ctl"

    def __init__(self, linhas):
        self.plano = [{"tabela": "T", "destinos": ["principal", "alternativo"], "opcoes": {}}]
        self.linhas, self.log, self.sinc_res = linhas, [], {}

    def _nome_ent(self, t, dt):
        return dt

    def _todas(self, sql, args=None):
        return self.linhas

    def _info(self, dt):
        return {"id": 1, "excluido_em": 1}

    @contextlib.contextmanager
    def _c(self):
        yield _Cur(self.log)


class Reativar(unittest.TestCase):
    def setUp(self):
        self._esp = sincronizar.ligado_ao_espelho
        sincronizar.ligado_ao_espelho = lambda *a: False

    def tearDown(self):
        sincronizar.ligado_ao_espelho = self._esp

    def _ids_tocados(self, cm):
        return sorted(a[0] for s, a in cm.log if "conector_origem" not in s)

    def test_reativar_pula_o_principal_retirado(self):
        cm = _CM([(1, "alternativo", 77, "K"), (2, "principal", 55, "K/principal")])
        sincronizar._marcar(cm, "T", "K", False)
        self.assertEqual(self._ids_tocados(cm), [77])  # o 55 (principal retirado) fica excluído

    def test_excluir_marca_todos(self):
        cm = _CM([(1, "alternativo", 77, "K"), (2, "principal", 55, "K/principal")])
        sincronizar._marcar(cm, "T", "K", True)
        self.assertEqual(self._ids_tocados(cm), [55, 77])

    def test_reativar_comum_inalterado(self):
        cm = _CM([(1, "principal", 10, "K"), (2, "alternativo", 11, "K/alternativo")])
        sincronizar._marcar(cm, "T", "K", False)
        self.assertEqual(self._ids_tocados(cm), [10, 11])


if __name__ == "__main__":
    unittest.main()
