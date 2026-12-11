"""S13-C (11/12/2026): cauda da operadora, pelo COMPORTAMENTO do motor (`_valores` sobre o plano real do mapa) e com os
TIPOS REAIS da cópia (RDB$FIELDS: PSBENEFI.EMP INTEGER, PLANO SMALLINT, ADESAO DATE). Só dados falsos.
- o beneficiário de preenchimento (sem contrato, sem plano, adesão 1899-12-31, o dia 1 da data zero) fecha como lixo
  (antes: contrato NULL e 1048); com adesão real, nada fecha;
- a venda dele (PSVENDAS) fecha como lixo pela encadeada que para no 0, com a prova `lixo_se:` na linha (antes: plano
  NULL e 1048); a venda de beneficiário com plano que não existe segue visível, nunca lixo."""
import datetime
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4

LIXO = ("descartada_lixo", "baixa")
VAZIOS = {"PSEMPBEN": (["ID"], []), "PSPLANOS": (["ID"], [])}


class BeneficiarioDePreenchimento(unittest.TestCase):
    def _rodar(self, adesao, plano=0):
        p = C4._plano("PSBENEFI")
        lin = C4._linha(p, ID=1, EMP=0, PLANO=plano, ADESAO=adesao, APARTIR=adesao, STATUS="A", DEP=0,
                        NOME="Pessoa Falsa", CPF=12345678909)
        return C4._rodar(C4._mk(dict(VAZIOS), {}), p, lin)

    def test_adesao_no_dia_1_da_data_zero_fecha_como_lixo(self):
        for d in (datetime.date(1899, 12, 31), datetime.date(1899, 12, 30)):
            _v, _pend, rec = self._rodar(d)
            self.assertEqual(rec, LIXO, d)

    def test_adesao_real_nao_fecha(self):
        v, _pend, rec = self._rodar(datetime.date(2015, 3, 2))
        self.assertNotEqual(rec, LIXO)
        self.assertIsNone(v["beneficiario_plano"]["contrato_plano_id"])

    def test_com_plano_nao_fecha(self):
        _v, _pend, rec = self._rodar(datetime.date(1899, 12, 31), plano=7)
        self.assertNotEqual(rec, LIXO)


class VendaDoBeneficiarioDePreenchimento(unittest.TestCase):
    def _rodar(self, emp, plano, id_ben=1, adesao=datetime.date(1899, 12, 31)):
        p = C4._plano("PSVENDAS")
        ben = (["ID", "EMP", "PLANO", "ADESAO", "DATA_HORA_INCLUSAO"],
               [(1, emp, plano, adesao, datetime.datetime(2010, 1, 1, 8, 0))])
        cm = C4._mk(dict(VAZIOS, PSBENEFI=ben), {})
        return C4._rodar(cm, p, C4._linha(p, ID_PSBENEFI=id_ben, DATA_VENDA=datetime.date(2010, 1, 1), PROPOSTA="P1"))

    def test_beneficiario_sem_plano_e_sem_contrato_fecha_como_lixo(self):
        _v, _pend, rec = self._rodar(0, 0)
        self.assertEqual(rec, LIXO)

    def test_plano_que_nao_existe_segue_visivel(self):
        v, pend, rec = self._rodar(0, 7)
        self.assertNotEqual(rec, LIXO)
        self.assertTrue(rec is not None or "pai_inexistente" in pend, (rec, pend))

    def test_sentinela_da_adesao_tambem_fecha(self):
        _v, _pend, rec = self._rodar(0, 0, adesao=datetime.date(1899, 12, 30))
        self.assertEqual(rec, LIXO)

    def test_beneficiario_sem_plano_e_sem_contrato_com_adesao_real_nao_fecha(self):
        # S13-CC: o beneficiário 0/0 com adesão real segue recusa visível; a venda dele acompanha, nunca lixo
        v, _pend, rec = self._rodar(0, 0, adesao=datetime.date(2015, 3, 2))
        self.assertNotEqual(rec, LIXO)
        self.assertIsNone(v["proposta_adesao"]["plano_comercializado_id"])

    def test_contrato_informado_nao_fecha(self):
        _v, _pend, rec = self._rodar(3, 0)
        self.assertNotEqual(rec, LIXO)


if __name__ == "__main__":
    unittest.main()
