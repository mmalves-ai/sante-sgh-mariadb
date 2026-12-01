"""Rodada L' (L'1b, 30/11/2026): recusas da prescrição não analisadas na L1, pelo motor sobre linha falsa.
- Horário prescrito (P) ou omisso (O) não tem evento (o de-para deixa o evento vazio) e só tinha o momento pela gravação
  (4.298.651 de 6.284.430 horários na origem): o evento do horário só grava nas situações A, N e S (destino_se), sem
  linha com evento nulo e sem aviso; A, N e S seguem gravando o evento.
- Aplicação de protocolo cujo protocolo nunca existiu na origem (2.047 de 8.215; a tabela só tem a prescrição e a chave
  do protocolo): a ligação fecha como lixo provado (pai_inexistente_lixo), e a prescrição migra com os itens."""
import datetime
import unittest

from sante_conector import carga, carga_mapa, mapa
from testes.test_l1_prescricao import _Falso

_RETRATO = ("ID", "DATA_HORA_GRAVACAO", "DATA_HORA_INCLUSAO", "OBSERVACAO_ENFERMAGEM", "MEDICAMENTO_URGENTE")


class _Motor(_Falso):
    _estab = 1


class _Linha(dict):
    """Linha falsa da origem: coluna não dada (ex.: as do retrato) é vazia."""

    def __missing__(self, k):
        return None


class PrescricaoL1b(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(),
                                                                 {"PRCHKGERAL", "PRPRESC_PRPROTGERAL"})}

    def _evento(self, sit):
        p = self.plano["PRCHKGERAL"]
        linha = _Linha({x: None for x in _RETRATO})
        quando = datetime.datetime(2024, 1, 1, 9)
        linha.update(SITUACAO_CHECAGEM=sit, DATA_HORA_GRAVACAO=quando - datetime.timedelta(hours=1),
                     DATA_HORA_SITUACAO_CHECAGEM=None if sit in "PO" else quando)
        vals, _campos, pend, recusa, _adiadas = _Motor(p)._valores(p, linha, "1")
        return vals, [r for r, _ in pend], recusa

    def test_horario_prescrito_ou_omisso_nao_grava_evento(self):
        for sit in "PO":
            vals, pend, recusa = self._evento(sit)
            self.assertIsNone(recusa, sit)
            self.assertEqual(len(vals["horario_administracao"]), 1, sit)  # o horário entra
            self.assertEqual(vals["horario_administracao_evento"], [], sit)  # sem evento nulo
            self.assertNotIn("secundario_sem_pai", pend, sit)  # nada a avisar: não há evento na origem

    def test_horario_com_situacao_grava_evento(self):
        for sit in "ANS":
            vals, _pend, recusa = self._evento(sit)
            self.assertIsNone(recusa, sit)
            self.assertEqual(len(vals["horario_administracao_evento"]), 1, sit)

    def test_protocolo_inexistente_fecha_como_lixo(self):
        cs = [c for c in self.plano["PRPRESC_PRPROTGERAL"]["colunas"]["prescricao_protocolo_aplicado"]
              if c["destino"] == "protocolo_prescricao_id"]
        self.assertEqual(len(cs), 1)
        self.assertEqual(cs[0]["referencia"], "PRPROTGERAL")
        self.assertEqual(carga_mapa._fecho(cs[0]), carga.DESCARTADA_LIXO)


if __name__ == "__main__":
    unittest.main()
