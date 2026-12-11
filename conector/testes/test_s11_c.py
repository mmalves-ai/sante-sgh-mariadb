"""S11-C (11/12/2026): cauda de financeiro e operadora, pelo COMPORTAMENTO do motor (`_valores` sobre o plano real do
mapa) e com os TIPOS REAIS da origem (MFCONPAG.VALOR e PAGO NUMERIC -> Decimal; PSBENEFI.CNS VARCHAR). Só dados falsos.
- parcela a pagar de VALOR zero com pagamento real: valor = PAGO, presumido e com aviso (antes: CHECK 4025);
- CNS que já é de OUTRA pessoa (`nulo_na_colisao`): NULL com aviso, a linha grava (antes: 1062); o mesmo CNS da
  pessoa adotada pela chave de adoção (CPF) e o próprio registro reaplicado não são colisão."""
import decimal
import os
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
    from testes._motor_recusas_falso import motor
except ImportError:
    import test_cpe_c4_resultado as C4
    from _motor_recusas_falso import motor

D = decimal.Decimal


def _regra(rec):
    return rec[0] if isinstance(rec, tuple) else rec


def _pends(pend):
    return [x[0] if isinstance(x, tuple) else x for x in pend]


class ParcelaValorZeroComPagamento(unittest.TestCase):
    def _rodar(self, valor, pago):
        p = C4._plano("MFCONPAG")
        cm = C4._mk({"MFLANGSI": (["EMPRESA", "FORN", "DOC", "TIPO", "SERIE", "TP_LAN", "VALOR", "GRUPO", "SUBGRUPO",
                                   "ITEM"], []),
                      "TBITEDES": (["GRUPO", "SUBGRUPO", "ITEM"], []), "TBCTABAN": (["ID"], [])}, {})
        cm._grp = ("g", 1)  # o título agrupado do documento (só os agregados do grupo; o valor é da parcela)
        cm._grupos = (None, None, {"g": [{"#grupo_somar:VALOR": D("100.00"), "#grupo_min:ID": 1, "#grupo_contar": 3}]})
        cm._cab = {}
        lin = C4._linha(p, ID=1, EMPRESA=1, FORN=1, DOC="1", TIPO="NF", PARC=2, VALOR=valor, PAGO=pago,
                        DESCONTO=D("0"), ACRESCIMO=D("0"))
        return C4._rodar(cm, p, lin)

    def test_valor_zero_com_pago_vira_o_pago_presumido(self):
        for zero in (D("0.00"), D("0"), 0, 0.0):
            v, pend, rec = self._rodar(zero, D("37.50"))
            self.assertNotEqual(_regra(rec), "restricao_destino_4025", zero)
            self.assertEqual(D(str(v["parcela_pagar"]["valor"])), D("37.50"), zero)
            self.assertIn("valor_parcela_pelo_pago", _pends(pend), zero)

    def test_valor_positivo_segue_o_valor_sem_aviso(self):
        v, pend, _rec = self._rodar(D("100.00"), D("100.00"))
        self.assertEqual(D(str(v["parcela_pagar"]["valor"])), D("100.00"))
        self.assertNotIn("valor_parcela_pelo_pago", _pends(pend))

    def test_zero_sem_pagamento_fica_nulo_e_a_check_recusa_visivel(self):
        v, pend, _rec = self._rodar(D("0.00"), D("0.00"))
        self.assertIsNone(v["parcela_pagar"].get("valor"))  # NOT NULL: a recusa 1048 fica visível
        self.assertNotIn("valor_parcela_pelo_pago", _pends(pend))


class CnsDeOutraPessoa(unittest.TestCase):
    """Destino falso de pessoa_fisica: {id: (cns, cpf)}; a chave única é (cns)."""

    def _cm(self, gravados, atualizar=None):
        def um(sql, a):
            a = list(a)
            cns = a.pop(0)
            cpf = a.pop(0) if "<=>" in sql else None
            ex = a.pop(0) if "id<>" in sql else None
            return sum(1 for i, (c, f) in gravados.items()
                       if c == cns and i != ex and ("<=>" not in sql or f != cpf))
        cm = motor(um=um)
        cm._unicos_dc = {("pessoa_fisica", "cns"): [["cns"]]}
        cm._atualizar = atualizar
        cm._principal = lambda t: "beneficiario_plano"
        return cm

    def test_cns_de_outra_pessoa_colide(self):
        cm = self._cm({7: ("700000000000001", "11111111111")})
        self.assertTrue(cm._colide_outro("pessoa_fisica", "cns",
                                         {"cns": "700000000000001", "cpf": "22222222222"}, ("cpf",), "PSBENEFI"))

    def test_mesma_pessoa_pela_chave_de_adocao_nao_colide(self):
        cm = self._cm({7: ("700000000000001", "11111111111")})
        self.assertFalse(cm._colide_outro("pessoa_fisica", "cns",
                                          {"cns": "700000000000001", "cpf": "11111111111"}, ("cpf",), "PSBENEFI"))

    def test_sem_cpf_compara_com_todos(self):
        cm = self._cm({7: ("700000000000001", None)})
        self.assertTrue(cm._colide_outro("pessoa_fisica", "cns",
                                         {"cns": "700000000000001", "cpf": None}, ("cpf",), "PSBENEFI"))

    def test_cns_livre_nao_colide_e_repetido_na_execucao_colide(self):
        cm = self._cm({})
        self.assertFalse(cm._colide_outro("pessoa_fisica", "cns",
                                          {"cns": "700000000000009", "cpf": "33333333333"}, ("cpf",), "PSBENEFI"))
        self.assertFalse(cm._colide_outro("pessoa_fisica", "cns",  # a mesma pessoa de novo na execução
                                          {"cns": "700000000000009", "cpf": "33333333333"}, ("cpf",), "PSBENEFI"))
        self.assertTrue(cm._colide_outro("pessoa_fisica", "cns",  # outra pessoa com o mesmo CNS na execução
                                         {"cns": "700000000000009", "cpf": "44444444444"}, ("cpf",), "PSBENEFI"))

    def test_registro_reaplicado_do_principal_nao_colide_consigo(self):
        cm = self._cm({7: ("700000000000001", None)}, atualizar=(7, None))
        cm._principal = lambda t: "pessoa_fisica"
        self.assertFalse(cm._colide_outro("pessoa_fisica", "cns",
                                          {"cns": "700000000000001", "cpf": None}, ("cpf",), "PSBENEFI"))


class MapaDeclaraONuloNaColisao(unittest.TestCase):
    def test_cns_do_beneficiario_declara_e_o_motor_le(self):
        p = C4._plano("PSBENEFI")
        cols = [c for c in p["colunas"]["pessoa_fisica"] if c.get("destino") == "cns"]
        self.assertTrue(any(c.get("nulo_na_colisao") for c in cols))


if __name__ == "__main__":
    unittest.main()
