"""Rodada L (L5), cadastros e trilha de auditoria pela pré-conferência L0, pelo comportamento e com dados falsos:
a versão do histórico do procedimento com a data sentinela (única do procedimento, com o nome atual) fecha como
redundante e as demais entram na trilha; a rota vazia do ponto de integração (só chaves) fecha como lixo; o histórico
de checagem não administrado sem justificativa entra com o motivo verdadeiro "sem motivo registrado na origem"."""
import datetime
import unittest

from sante_conector import carga, carga_mapa, mapa


class _Falso(carga_mapa.CargaMapa):
    def __init__(self):  # noqa: D401 - sem banco: só a condição da linha
        self.existente = {}
        self.subtipo = {}
        self._codigos = {}


def _plano(tabs):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(tabs))}


class Comportamento(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano({"HTPROCTO", "TBPROCTO", "TBENDPOINTURI", "TBIDENTIFICACAOENDPOINT", "HTCHKGERAL",
                            "PRCHKGERAL"})

    def test_historico_do_procedimento_com_data_sentinela_fecha_como_redundante(self):
        (f,) = self.plano["HTPROCTO"]["filtros"]
        self.assertEqual(f["regra"], "descartada_redundante")
        self.assertEqual(carga.DESCARTADA_REDUNDANTE, "descartada_redundante")
        g = _Falso()
        for d in (datetime.datetime(1899, 12, 30), datetime.datetime(1900, 1, 1), datetime.datetime(1500, 1, 1)):
            self.assertFalse(g._cond({"DATA_HORA_HISTORICO": d}, f))  # sentinela: fora, redundante
        self.assertTrue(g._cond({"DATA_HORA_HISTORICO": datetime.datetime(2019, 5, 3, 10, 0)}, f))  # entra

    def test_rota_vazia_do_ponto_de_integracao_fecha_como_lixo(self):
        (f,) = self.plano["TBENDPOINTURI"]["filtros"]
        self.assertEqual(f["regra"], carga.DESCARTADA_LIXO)
        g = _Falso()
        self.assertFalse(g._cond({"URI": "  "}, f))
        self.assertFalse(g._cond({"URI": None}, f))
        self.assertTrue(g._cond({"URI": "/api/v1/pacientes"}, f))

    def test_nao_administrado_sem_justificativa_tem_o_motivo_verdadeiro(self):
        cs = [c for c in self.plano["HTCHKGERAL"]["colunas"]["horario_administracao_evento"]
              if c["destino"] == "motivo"]
        self.assertEqual([c["coluna"] for c in cs],
                         ["JUSTIFICATIVA_SITUACAO_CHECAGEM", "=sem motivo registrado na origem"])
        self.assertFalse(self.plano["HTCHKGERAL"].get("filtros"))  # nenhuma linha do histórico fica de fora


if __name__ == "__main__":
    unittest.main()
