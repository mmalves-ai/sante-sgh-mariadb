"""recusas-e2 R1: a trava do espelho recusa a edição sem cache ou com 0 linhas, em vez de registrá-la como carregada."""
import importlib.util
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _carregar():
    esp = importlib.util.spec_from_file_location("carregar_trava_teste", RAIZ / "catalogos/carregar.py")
    mod = importlib.util.module_from_spec(esp)
    esp.loader.exec_module(mod)
    return mod


class TravaEdicao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _carregar()

    def test_cache_ausente_recusa_antes_da_carga(self):
        self.assertIn("não existe", self.m.conferir_edicao("cid10", None, None, True))
        self.assertIsNone(self.m.conferir_edicao("cid10", "2026-01", None, True))
        self.assertIsNone(self.m.conferir_edicao("ddd", None, None, False))  # fonte sem cache: sem versão vale

    def test_zero_linhas_recusa(self):
        self.assertIn("0 linhas", self.m.conferir_edicao("cid10", "2026-01", {"cid10_categoria": 0}, True))
        self.assertIn("0 linhas", self.m.conferir_edicao("cid10", "2026-01", {}, True))
        self.assertIsNone(self.m.conferir_edicao("cid10", "2026-01", {"cid10_categoria": 3, "x": 0}, True))

    def test_cache_declarado_explicitamente(self):
        self.assertTrue(self.m.usa_cache("cid10"))
        self.assertFalse(self.m.usa_cache("ddd"))
        self.assertTrue(self.m.usa_cache(RAIZ / "catalogos/carregadores/cid10.py"))
        with self.assertRaises(SystemExit):  # fonte sem declaração: recusada, nunca decidida pelo texto
            self.m.usa_cache("fonte_nova")
        self.assertFalse(self.m.COM_CACHE & self.m.SEM_CACHE)
        self.assertEqual(self.m.COM_CACHE | self.m.SEM_CACHE, set(self.m.ORDEM))

    def test_declaracao_bate_com_o_caminho_do_cache_no_carregador(self):
        import re
        for f in self.m.ORDEM:  # o caminho catalogos/cache em código (não em comentário/docstring) do carregador
            txt = (RAIZ / "catalogos/carregadores" / f"{f}.py").read_text(encoding="utf-8")
            codigo = [ln for ln in txt.splitlines() if re.match(r"^[A-Z_]+\s*=.*catalogos/cache", ln)]
            self.assertEqual(bool(codigo), f in self.m.COM_CACHE, f)


if __name__ == "__main__":
    unittest.main()
