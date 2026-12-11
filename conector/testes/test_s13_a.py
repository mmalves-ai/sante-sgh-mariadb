"""S13-A (11/12/2026): formulário do órgão de internação (FCDIAINT) pelo COMPORTAMENTO do motor de colunas (`_valores`
sobre o plano real do mapa) com os TIPOS REAIS da cópia (FCDIAINT.ANOPRO e MESPRO SMALLINT, COD INTEGER; RICONTAS e
FCCTAEXT idem, FCCTAEXT.TIPO_CTA VARCHAR(1)). Só dados falsos.
- a conta com outra competência que a do formulário, única com o código, é achada pelo código (presumida, visível ao
  cliente); antes: pai_inexistente e a linha recusada (11 na cópia);
- a conta que tem também o formulário externo (FCDIAEXT) da mesma chave guarda os dois segurados: o de internação é o
  número 2 (antes: 1062 em uq_conta_hospitalar_segurado_conta_sequencia, 3 na cópia)."""
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4

COLS = ["ANOPRO", "MESPRO", "COD", "DIAG", "VAL_CAR", "CARGO", "PADRAO", "CLASSE", "UND_ADM", "AFINIDADE", "N_ORDEM"]


def _rodar(ricontas=(), fcctaext=(), fcdiaext=(), gravadas=None, linha=(2021, 3, 100), gravidade=False):
    dados = {"FCDIAINT": (COLS, []),
             "RICONTAS": (["ANOPRO", "MESPRO", "COD", "MATRIC"], list(ricontas)),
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
    vals, _, pend, _, _ = cm._valores(dict(p, duas_fases=set()), lin, "%s|%s|%s" % linha)
    if vals is None:  # descartada (lixo provado)
        return None, [x[0] for x in pend]
    seg = dict(vals["conta_hospitalar_segurado"][0][1]) if vals.get("conta_hospitalar_segurado") else {}
    if gravidade:  # S13-AC: regra -> gravidade
        return seg, {x[0]: x[1] for x in pend}
    return seg, [x[0] for x in pend]


class ContaDeOutraCompetencia(unittest.TestCase):
    def test_conta_da_internacao_em_outra_competencia_pelo_codigo(self):
        seg, pend = _rodar(ricontas=[(2020, 2, 100, "M1")], gravadas={"RICONTAS": {"2020|2|100": C4.gravada(70)}})
        self.assertEqual(seg.get("conta_hospitalar_id"), 70)
        self.assertIn("valor_presumido", pend)

    def test_conta_de_outra_competencia_deixa_aviso_medio(self):
        # S13-AC (revisão S13-RA, MÉDIA): sem paciente nem atendimento no formulário para confirmar a conta, a ligação
        # pelo código só nunca fica só na pendência baixa: o aviso MÉDIO conta_de_outra_competencia é visível
        for kw in ({"ricontas": [(2020, 2, 100, "M1")], "gravadas": {"RICONTAS": {"2020|2|100": C4.gravada(70)}}},
                   {"fcctaext": [(9, 2019, 5, "I", 100)], "gravadas": {"FCCTAEXT": {"9": C4.gravada(80)}}},
                   {"fcctaext": [(9, 2024, 1, "E", 100)], "gravadas": {"FCCTAEXT": {"9": C4.gravada(81)}}}):
            seg, grav = _rodar(gravidade=True, **kw)
            self.assertIsNotNone(seg.get("conta_hospitalar_id"))
            self.assertEqual(grav.get("conta_de_outra_competencia"), "media")
            self.assertEqual(grav.get("valor_presumido"), "baixa")

    def test_conta_externa_em_outra_competencia_pelo_codigo(self):
        seg, pend = _rodar(fcctaext=[(9, 2024, 1, "E", 100)], gravadas={"FCCTAEXT": {"9": C4.gravada(81)}})
        self.assertEqual(seg.get("conta_hospitalar_id"), 81)
        self.assertIn("valor_presumido", pend)

    def test_mesma_competencia_segue_sem_presumir(self):
        seg, pend = _rodar(ricontas=[(2021, 3, 100, "M1"), (2020, 2, 7, "M2")],
                           gravadas={"RICONTAS": {"2021|3|100": C4.gravada(70)}})
        self.assertEqual(seg.get("conta_hospitalar_id"), 70)
        self.assertNotIn("valor_presumido", pend)
        self.assertNotIn("conta_de_outra_competencia", pend)

    def test_codigo_ausente_em_tudo_segue_lixo(self):
        seg, _ = _rodar(ricontas=[(2020, 2, 7, "M1")], gravadas={"RICONTAS": {"2020|2|7": C4.gravada(70)}})
        self.assertIsNone(seg)  # descartada: o código não existe em nenhuma competência


class DoisFormulariosNaMesmaConta(unittest.TestCase):
    def test_com_o_formulario_externo_da_mesma_chave_e_o_segundo(self):
        seg, _ = _rodar(fcctaext=[(9, 2021, 3, "E", 100)], fcdiaext=[(2021, 3, 100)],
                        gravadas={"FCCTAEXT": {"9": C4.gravada(81)}})
        self.assertEqual(seg.get("conta_hospitalar_id"), 81)
        self.assertEqual(int(seg.get("sequencia")), 2)

    def test_sem_o_formulario_externo_e_o_primeiro(self):
        seg, pend = _rodar(fcctaext=[(9, 2021, 3, "E", 100)], fcdiaext=[(2021, 4, 100)],
                           gravadas={"FCCTAEXT": {"9": C4.gravada(81)}})
        self.assertEqual(int(seg.get("sequencia")), 1)
        self.assertNotIn("valor_presumido", pend)


if __name__ == "__main__":
    unittest.main()
