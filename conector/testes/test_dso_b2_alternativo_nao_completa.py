"""DSO-B2 (exec 86, ensaio_pc14): o destino alternativo de `senao_destino` (componente do item de PROTOCOLO) nunca é
secundário "declarado depois da carga" a completar na linha já carregada no principal (material do item de PACIENTE).
Antes, como a linha do alternativo fica registrada pela chave simples (sem `<chave>/<alt>`), o motor o completava em
toda linha igual do principal, com o id do item do paciente no lugar do item de protocolo, e esses impostores ocupavam
a sequência e a característica dos componentes verdadeiros (1062). Sintético, dados 100% falsos, sem banco."""
import unittest

from sante_conector import carga_mapa

P = {"tabela": "EXMAT", "destinos": ["material_item", "componente_protocolo", "extra"],
     "opcoes": {"material_item": {"senao_destino": {"destino": "componente_protocolo", "coluna": "item_id"}}},
     "colunas": {"material_item": [], "componente_protocolo": [], "extra": []}}


def _carga(existente):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.cont, c.existente = {}, {"EXMAT": dict(existente)}
    return c


class AlternativoNaoCompleta(unittest.TestCase):
    def test_linha_do_principal_nao_ganha_o_alternativo(self):
        # "1" no principal (item de paciente), "2" no alternativo (registrada pela chave simples): nenhuma tem
        # `<chave>/componente_protocolo`, e mesmo assim o alternativo não é secundário novo
        c = _carga({"1": (11, b"h", b"d", None, None), "2": (21, b"h", b"d", None, None)})
        c._preparar_completar(P)
        self.assertEqual(c._secundarias_a_completar(P, "1"), ["extra"])
        self.assertEqual(c._secundarias_a_completar(P, "2"), ["extra"])

    def test_secundario_comum_declarado_depois_continua_completado(self):
        c = _carga({"1": (11, b"h", b"d", None, None), "1/extra": (31, b"h", b"d", None, None)})
        c._preparar_completar(P)
        self.assertEqual(c._secundarias_a_completar(P, "1"), [])

    def test_sem_senao_destino_o_mesmo_destino_volta_a_ser_completado(self):
        q = dict(P, opcoes={})
        c = _carga({"1": (11, b"h", b"d", None, None)})
        c._preparar_completar(q)
        self.assertEqual(c._secundarias_a_completar(q, "1"), ["componente_protocolo", "extra"])


if __name__ == "__main__":
    unittest.main()
