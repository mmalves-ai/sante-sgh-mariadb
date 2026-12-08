"""ESC-B (Sincronizar exec 82, PRITENSGERAL): protocolo_prescricao_item_componente 8.549 x 8.573 não conferia. Medido:
as 24 desviadas do reparo CPE-F conferem (dalt = ndesv, ddiv = 0); quem falhava era `igual` e a soma: os 24 materiais
reais (ids 1..24, hash zerado pelo reparo) têm de carga anterior a linha do componente registrada como secundário
(`<chave>/<alt>`); regravados só no principal, a origem do alternativo ficava sem eles e o destino com eles. A linha
pulada já os leva pelo resumo registrado; a regravada agora também, com pendência visível. Sem banco, dados sintéticos."""
import unittest
from unittest import mock

from sante_conector import carga_mapa
from testes.test_recusas_f3_r3a import _Grava, _plano_grava, _valores_com_conta, _valores_desviada

HD = b"\x11" * 32


def _sinc(valores, sec=True):
    g = _Grava(valores, sit=("alterada", (55, b"x", b"y", None, None)), ent_ant="etapa", sinc=True)
    if sec:  # a linha do alternativo gravada junto com o principal numa carga anterior
        g.existente["T"]["1/trilha"] = (77, b"x", HD, None, None)
    with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
            mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
            mock.patch.object(carga_mapa.sincronizar_mod, "alvo", return_value=55), \
            mock.patch.object(carga_mapa.sincronizar_mod, "conflito", return_value=False), \
            mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", return_value=55):
        g._tabela(_plano_grava())
    return g


class AlternativoAnterior(unittest.TestCase):
    def test_regravada_so_no_principal_leva_o_alternativo_anterior_a_soma(self):
        g = _sinc(_valores_com_conta)
        self.assertNotIn("trilha", g.ins)  # o alternativo não é regravado nem apagado
        self.assertEqual(g.origem["trilha"]["1"], HD.hex())  # o mesmo resumo que a linha pulada daria
        self.assertIn("1", g.origem["etapa"])
        self.assertIn("destino_alternativo_anterior_mantido", g.pend_)

    def test_sem_alternativo_anterior_nada_muda(self):
        g = _sinc(_valores_com_conta, sec=False)
        self.assertNotIn("trilha", g.origem)
        self.assertNotIn("destino_alternativo_anterior_mantido", g.pend_)

    def test_desviada_continua_pelo_resumo_dela(self):
        """I-2 intocada: a linha que vai ao alternativo leva o resumo do que gravou nele, nunca o registrado antes."""
        g = _Grava(_valores_desviada, sit=("alterada", (55, b"x", b"y", None, None)), ent_ant="trilha", sinc=True)
        g.existente["T"]["1/trilha"] = (77, b"x", HD, None, None)
        with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
                mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
                mock.patch.object(carga_mapa.sincronizar_mod, "conflito", return_value=False), \
                mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", return_value=55):
            g._tabela(_plano_grava())
        self.assertNotEqual(g.origem["trilha"]["1"], HD.hex())
        self.assertNotIn("destino_alternativo_anterior_mantido", g.pend_)


if __name__ == "__main__":
    unittest.main()
