"""CPE-D5 (08/12/2026): código repetido na mesma edição do espelho cuja linha informa UM preço igual a um dos preços da
linha mantida (lista de referência do hospital com o valor = preço de fábrica da tabela importada na mesma data) é
redundante (coberta), não `codigo_repetido_preco_divergente`; preço realmente diferente continua recusado. Pela
função de validação da edição (semente_espelho._validar) e pela conferência da edição já semeada."""
import unittest

from sante_conector import semente_espelho as se


class PrecoRepetido(unittest.TestCase):
    def _validar(self, linhas):
        class Lic:
            class LinhaInvalida(Exception):
                pass
            NORMALIZAR = {"t_d5": lambda r: dict(r, _chave=r["codigo"])}
        return se._validar(Lic, "t_d5", linhas)

    def test_valor_unico_igual_ao_de_fabrica_e_redundante(self):
        _, rec, donos, por_linha, _ = self._validar([
            ("TBVLRMEM", "1", {"codigo": "X", "preco_fabrica": "10.5", "preco_maximo_consumidor": None}),
            ("FCREFUND", "2", {"codigo": "X", "preco_fabrica": None, "preco_maximo_consumidor": "10.50"})])
        self.assertEqual(por_linha, [])
        self.assertEqual(rec.get("codigo_repetido"), 1)
        self.assertEqual(donos["X"], [("TBVLRMEM", "1"), ("FCREFUND", "2")])

    def test_preco_diferente_continua_divergente(self):
        _, rec, _, por_linha, _ = self._validar([
            ("TBVLRMEM", "1", {"codigo": "X", "preco_fabrica": "10.5", "preco_maximo_consumidor": None}),
            ("FCREFUND", "2", {"codigo": "X", "preco_fabrica": None, "preco_maximo_consumidor": "11"})])
        self.assertEqual(por_linha, [("FCREFUND", "2", se.REPETIDO_DIVERGENTE)])

    def test_dois_precos_trocados_nao_sao_redundantes(self):
        self.assertFalse(se._contido((1.0, 2.0), (2.0, 1.0)))
        self.assertTrue(se._contido((None, 2.0), (2.0, 3.0)))
        self.assertTrue(se._contido((2.0, None), (2.0, 3.0)))


if __name__ == "__main__":
    unittest.main()
