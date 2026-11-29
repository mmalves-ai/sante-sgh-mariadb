"""Revisão M3 (achado 1): o UPDATE do Sincronizar (`sincronizar.atualizar`) descarta o cabeçalho relido em cache
(`_lido_cab`) da linha atualizada, para a linha seguinte do bloco não julgar a mescla com o valor velho."""
import unittest

from sante_conector import sincronizar


class _Cm:
    def __init__(self):
        self._lido_cab = {("fonte_referencia_matmed", 7): ("velho",), ("fonte_referencia_matmed", 8): ("outro",)}

    def _info(self, dt):
        raise RuntimeError("parar depois da limpeza")


class CacheLimpoNoAtualizar(unittest.TestCase):
    def test_atualizar_descarta_o_cabecalho_da_linha(self):
        cm = _Cm()
        with self.assertRaises(RuntimeError):
            sincronizar.atualizar(cm, "fonte_referencia_matmed", 7, {"nome": "novo"})
        self.assertNotIn(("fonte_referencia_matmed", 7), cm._lido_cab)
        self.assertIn(("fonte_referencia_matmed", 8), cm._lido_cab)  # só a linha atualizada sai


if __name__ == "__main__":
    unittest.main()
