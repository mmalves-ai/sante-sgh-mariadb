"""S10-R2 (10/12/2026): cauda de recusas por classe, pelo COMPORTAMENTO do motor de colunas (`_valores` sobre o plano
real do mapa) e com os TIPOS REAIS da origem (MFLANGSI.VALOR NUMERIC -> Decimal; TBTIPOACOMOD.ID e
FCORCPAD.ID_TBTIPOACOMOD inteiros; SHBOLSA.HEMOCOMPONENTE VARCHAR). Só dados falsos.
- rateio de valor zero: lixo provado (descartada_lixo), o positivo segue;
- modelo de orçamento com a acomodação 0: o zero é chave (a categoria 0 existe e é carregada);
- bolsa de hemocomponente sem par no cadastro: entra com o hemocomponente nulo e o aviso (10_SADT/99zz_s10r2)."""
import datetime
import decimal
import os
import unittest


def _regra(rec):
    return rec[0] if isinstance(rec, tuple) else rec

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4


class RateioDeValorZero(unittest.TestCase):
    """A condição `so_se` declarada no mapa real (L8-10, MFLANGSI.VALOR), avaliada pelo `_cond` do motor com o tipo
    real (NUMERIC da origem chega como Decimal): fora (descartada_lixo) só o zero; o positivo segue para o rateio.
    O rateio inteiro pelo `_valores` depende do título pai gravado (pai_inexistente_lixo), que o falso não monta."""

    def setUp(self):
        from sante_conector import mapa
        caminho = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "mapa", "declarado", "colunas.d", "L8-10.tsv")
        via = [ln.split("\t")[5] for ln in open(caminho, encoding="utf-8")
               if ln.startswith("MFLANGSI\tVALOR\trateio_lancamento.valor\t")][0]
        spec = [x[6:] for x in via.split(";") if x.startswith("so_se:")][0]
        self.cond = mapa.condicao(spec)
        self.assertEqual(self.cond["regra"], "descartada_lixo")
        self.cm = C4._mk({"MFLANGSI": (["EMPRESA"], [(1,)])}, {})

    def test_valor_zero_em_qualquer_tipo_fica_fora(self):
        for valor in (decimal.Decimal("0.00"), decimal.Decimal("0"), 0, 0.0):
            self.assertFalse(self.cm._cond({"VALOR": valor}, self.cond), valor)

    def test_valor_positivo_segue(self):
        for valor in (decimal.Decimal("0.01"), decimal.Decimal("150.00"), 3):
            self.assertTrue(self.cm._cond({"VALOR": valor}, self.cond), valor)


class ModeloOrcamentoAcomodacaoZero(unittest.TestCase):
    def test_categoria_zero_liga_pela_chave(self):
        p = C4._plano("FCORCPAD")
        cm = C4._mk({"TBTIPOACOMOD": (["ID"], [(0,), (2,)]), "TBCONVEN": (["COD", "THM"], []),
                     "TBPROCTO": (["ID_TBCTRTHM", "COD_PROCEDIMENTO"], [])},
                    {"TBTIPOACOMOD": {"0": C4.gravada(31), "2": C4.gravada(32)}})
        for chave, esperado in ((0, 31), (2, 32)):
            lin = C4._linha(p, CONV=1, PROCTO=10101012, TIPO=1, SUBTIPO=1, ID_TBTIPOACOMOD=chave, NOME="Modelo",
                            QTDE=decimal.Decimal("1"), VALOR=decimal.Decimal("10.00"))
            v, _pend, _rec = C4._rodar(cm, p, lin)
            self.assertEqual(v["modelo_orcamento"]["categoria_acomodacao_id"], esperado, chave)


class BolsaSemHemocomponenteNoCadastro(unittest.TestCase):
    def test_entra_com_o_hemocomponente_nulo_e_o_aviso(self):
        p = C4._plano("SHBOLSA")
        cm = C4._mk({"PRHEMOTLAN": (["CODALF"], [])}, {})
        lin = C4._linha(p, ID_BOLSA=0, HEMOCOMPONENTE="XXXX", BOLSA="1", DATA=datetime.date(2024, 5, 3))
        v, pend, rec = C4._rodar(cm, p, lin)
        self.assertNotEqual(_regra(rec), "restricao_destino_1048")
        self.assertNotIn(_regra(rec), ("descartada_lixo", "descartada_redundante"))  # registro assistencial
        self.assertIsNone(v["bolsa_hemocomponente"]["hemocomponente_id"])
        self.assertIn("pai_inexistente", pend)


if __name__ == "__main__":
    unittest.main()
