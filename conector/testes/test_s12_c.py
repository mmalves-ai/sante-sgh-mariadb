"""S12-C (11/12/2026): cauda de pessoal, pelo COMPORTAMENTO do motor (`_valores` sobre o plano real do mapa) e com os
TIPOS REAIS da cópia (RDB$FIELDS: FPCAUSA_AFASTAMENTO.COD_AFA VARCHAR(3) NOT NULL, gravado em branco;
FPPARAMVIG.DATA_HORA_VIGENCIA TIMESTAMP, ano 1). Só dados falsos.
- opção da lista legal com o código em branco: valor fixo `sem_codigo_na_origem` com aviso (antes: 1048 no valor);
- versão do cadastro do empregador com o instante sentinela: data mais antiga com evidência (antes: 1048)."""
import datetime
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4


class OpcaoSemCodigoNaOrigem(unittest.TestCase):
    def _rodar(self, cod):
        p = C4._plano("FPCAUSA_AFASTAMENTO")
        cm = C4._mk({}, {})
        cm._leit = {"#grupo_seq@*": ({"1": ("g", 7, None)}, {}, {})}  # a ordem do código no grupo (leitura prévia)
        return C4._rodar(cm, p, C4._linha(p, COD_AFA=cod, DESCRICAO="Causa falsa"))

    def test_codigo_em_branco_vira_valor_fixo_com_aviso(self):
        for branco in ("", "   "):
            v, pend, rec = self._rodar(branco)
            self.assertIsNone(rec, branco)
            self.assertEqual(v["parametro_opcao"]["valor"], "sem_codigo_na_origem", branco)
            self.assertIn("opcao_sem_codigo_na_origem", pend, branco)

    def test_codigo_preenchido_segue_o_codigo_sem_aviso(self):
        v, pend, _rec = self._rodar("I1")
        self.assertEqual(v["parametro_opcao"]["valor"], "I1")
        self.assertNotIn("opcao_sem_codigo_na_origem", pend)


class VersaoDoEmpregadorComInstanteSentinela(unittest.TestCase):
    def _rodar(self, instante):
        p = C4._plano("FPPARAMVIG")
        cm = C4._mk({"FPPARAMVIG": (["COD_EMP", "DATA_HORA_VIGENCIA"], [(1, instante)])}, {})
        cm.lt.colunas = lambda t: [{"nome": "COD_EMP", "codigo_tipo": 8}, {"nome": "DATA_HORA_VIGENCIA", "codigo_tipo": 35}]
        cm._evidencia = lambda t, cols: ({}, datetime.date(2015, 3, 2))  # a mais antiga com evidência na tabela
        return C4._rodar(cm, p, C4._linha(p, COD_EMP=1, DATA_HORA_VIGENCIA=instante))

    def test_ano_1_usa_a_vigencia_com_evidencia(self):
        v, pend, rec = self._rodar(datetime.datetime(1, 1, 1, 0, 0))
        self.assertNotEqual(rec, "restricao_destino_1048")
        self.assertEqual(str(v["trilha_auditoria"]["ocorrido_em"])[:10], "2015-03-02")
        self.assertIn("vigencia_sem_fonte", pend)

    def test_instante_real_segue_o_da_origem(self):
        v, pend, _rec = self._rodar(datetime.datetime(2020, 6, 1, 8, 30))
        self.assertEqual(str(v["trilha_auditoria"]["ocorrido_em"])[:10], "2020-06-01")
        self.assertNotIn("vigencia_sem_fonte", pend)


if __name__ == "__main__":
    unittest.main()
