"""S14-A1 (12/12/2026): o número do segurado do formulário do órgão de internação (FCDIAINT) segue a conta LIGADA,
pelo COMPORTAMENTO do motor de colunas (`_valores` sobre o plano real do mapa) com os TIPOS REAIS da cópia
(FCDIAINT, FCDIAEXT, RICONTAS e FCCTAEXT: ANOPRO e MESPRO SMALLINT, COD INTEGER; FCCTAEXT.TIPO_CTA VARCHAR(1)).
Só dados falsos.
- formulário sem conta da própria competência, ligado pelo código só à conta de outra competência que já tem o
  formulário externo (FCDIAEXT) da competência DELA: é o segurado 2 (antes: 1 e 1062 em
  uq_conta_hospitalar_segurado_conta_sequencia, 4 na cópia);
- a conta da própria competência continua mandando: o externo de outra competência com o mesmo código não muda o
  número;
- o código repetido em várias competências nunca liga a primeira conta: pai_ambiguo, visível;
- o complemento da conta pelo código só é presumido (valor_presumido)."""
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
    from testes import test_s13_a as A
except ImportError:
    import test_cpe_c4_resultado as C4
    import test_s13_a as A


def _rodar_tudo(fcctaext=(), fcdiaext=(), gravadas=None, linha=(2020, 7, 100)):
    dados = {"FCDIAINT": (A.COLS, []), "RICONTAS": (["ANOPRO", "MESPRO", "COD", "MATRIC"], []),
             "FCCTAEXT": (["ID", "ANOPRO", "MESPRO", "TIPO_CTA", "COD"], list(fcctaext)),
             "FCDIAEXT": (["ANOPRO", "MESPRO", "COD"], list(fcdiaext))}
    cm = C4._mk(dados, gravadas or {}, chaves={"FCDIAINT": ["ANOPRO", "MESPRO", "COD"],
                                               "RICONTAS": ["ANOPRO", "MESPRO", "COD"], "FCCTAEXT": ["ID"],
                                               "FCDIAEXT": ["ANOPRO", "MESPRO", "COD"]})
    p = C4._plano("FCDIAINT")
    cm.seq = {"COD": 1}
    a, m, c = linha
    lin = C4._linha(p, ANOPRO=a, MESPRO=m, COD=c, CARGO="X", N_ORDEM="1")
    cm.info = {dt: {x["destino"]: (False, C4._tipo(x["destino"]), None, False, None) for x in p["colunas"][dt]}
               for dt in p["destinos"]}
    vals, _, pend, recusa, _ = cm._valores(dict(p, duas_fases=set()), lin, "%s|%s|%s" % linha)
    return vals, pend, recusa


class NumeroSegueAContaLigada(unittest.TestCase):
    def test_conta_de_outra_competencia_com_o_externo_dela_e_o_segundo(self):
        seg, pend = A._rodar(fcctaext=[(9, 2023, 5, "E", 100)], fcdiaext=[(2023, 5, 100)],
                             gravadas={"FCCTAEXT": {"9": C4.gravada(81)}}, linha=(2020, 7, 100))
        self.assertEqual(seg.get("conta_hospitalar_id"), 81)
        self.assertEqual(int(seg.get("sequencia")), 2)
        self.assertIn("conta_de_outra_competencia", pend)

    def test_conta_interna_de_outra_competencia_com_o_externo_dela_e_o_segundo(self):
        seg, _ = A._rodar(fcctaext=[(9, 2023, 5, "I", 100)], fcdiaext=[(2023, 5, 100)],
                          gravadas={"FCCTAEXT": {"9": C4.gravada(80)}}, linha=(2020, 7, 100))
        self.assertEqual(seg.get("conta_hospitalar_id"), 80)
        self.assertEqual(int(seg.get("sequencia")), 2)

    def test_conta_de_outra_competencia_sem_o_externo_dela_e_o_primeiro(self):
        seg, _ = A._rodar(fcctaext=[(9, 2023, 5, "E", 100)], fcdiaext=[(2023, 6, 100), (2020, 8, 100)],
                          gravadas={"FCCTAEXT": {"9": C4.gravada(81)}}, linha=(2020, 7, 100))
        self.assertEqual(seg.get("conta_hospitalar_id"), 81)
        self.assertEqual(int(seg.get("sequencia")), 1)

    def test_conta_da_propria_competencia_manda_no_numero(self):
        # 6 na cópia: a conta da competência do formulário existe e o código tem, em outra competência, a conta com o
        # externo; o número segue a conta da própria competência (sem o externo dela: 1), como antes
        seg, pend = A._rodar(fcctaext=[(8, 2020, 7, "I", 100), (9, 2023, 5, "E", 100)], fcdiaext=[(2023, 5, 100)],
                             gravadas={"FCCTAEXT": {"8": C4.gravada(80), "9": C4.gravada(81)}},
                             linha=(2020, 7, 100))
        self.assertEqual(seg.get("conta_hospitalar_id"), 80)
        self.assertEqual(int(seg.get("sequencia")), 1)
        self.assertNotIn("valor_presumido", pend)

    def test_mesma_competencia_com_o_externo_segue_o_segundo(self):
        seg, _ = A._rodar(fcctaext=[(9, 2020, 7, "E", 100)], fcdiaext=[(2020, 7, 100)],
                          gravadas={"FCCTAEXT": {"9": C4.gravada(81)}}, linha=(2020, 7, 100))
        self.assertEqual(int(seg.get("sequencia")), 2)


class CodigoRepetidoEComplemento(unittest.TestCase):
    def test_codigo_repetido_em_varias_competencias_nunca_liga_a_primeira(self):
        vals, pend, recusa = _rodar_tudo(fcctaext=[(8, 2019, 5, "I", 100), (9, 2023, 5, "I", 100)],
                                         gravadas={"FCCTAEXT": {"8": C4.gravada(80), "9": C4.gravada(81)}})
        regras = [x[0] for x in pend]
        seg = dict(vals["conta_hospitalar_segurado"][0][1]) if vals and vals.get("conta_hospitalar_segurado") else {}
        self.assertNotIn(seg.get("conta_hospitalar_id"), (80, 81))
        self.assertTrue(recusa == "pai_ambiguo" or "pai_ambiguo" in regras, (recusa, regras))

    def test_complemento_da_conta_pelo_codigo_so_e_presumido(self):
        vals, pend, recusa = _rodar_tudo(fcctaext=[(9, 2023, 5, "E", 100)], fcdiaext=[(2023, 5, 100)],
                                         gravadas={"FCCTAEXT": {"9": C4.gravada(81)}})
        self.assertIsNone(recusa)
        presumidas = [x for x in pend if x[0] == "valor_presumido"]
        # uma do segurado e uma do complemento da conta (antes da S14-A1: só a do segurado)
        self.assertEqual(len(presumidas), 2, presumidas)


if __name__ == "__main__":
    unittest.main()
