"""S9-D (10/12/2026): cauda de recusas, pelo COMPORTAMENTO do motor de colunas (`_valores` e a gravação `_tabela`
sobre o plano real do mapa) e com os TIPOS REAIS da origem (CCCADCIR.SALA e CCSALAS.COD são SMALLINT). Só dados falsos.
- sala 0 do ato cirúrgico (9 dos 4.301 atos da ProntoCardio): sala NÃO informada; entra nula com o aviso
  sala_nao_informada_na_origem (08_CC/99zz_s9d: nulo só no migrado), sem criar sala "0" e sem recusa;
- sala de outro número ausente do cadastro: segue criada inativa e presumida (CPE-C4)."""
import datetime
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4


class SalaNaoInformadaDoAto(unittest.TestCase):
    def setUp(self):
        self.p = C4._plano("CCCADCIR")
        dados = {"CCCADCIR": (["ID", "REG", "HORA_IA", "HORA_T"], [(1, 6, 0, 900)]), "CCSALAS": (["COD"], [(2,)]),
                 "RECADATE": (["REG", "PRONT"], [(6, 4)]), "RICADPAC": (["PRONT"], [(4,)])}
        self.cm = C4._mk(dados, {"CCSALAS": {"2": C4.gravada(71)}, "RECADATE": {"6": C4.gravada(61)},
                                 "RICADPAC": {"4": C4.gravada(81)}})

    def _lin(self, sala):
        return C4._linha(self.p, ID=1, REG=6, ATEND="A", SALA=sala, DATA=datetime.date(2024, 5, 3), HORA_I=800,
                         HORA_T=900, HORA_IA=0, HORA_TA=0)

    def test_sala_zero_ou_vazia_entra_nula_com_o_aviso_sem_recusa(self):
        for sala in (0, None):
            v, pend, rec = C4._rodar(self.cm, self.p, self._lin(sala))
            self.assertIsNone(rec, sala)
            self.assertIsNone(v["sala_cirurgica"], sala)  # nenhuma sala "0" inventada
            self.assertIsNone(v["ato_cirurgico"]["sala_cirurgica_id"], sala)
            self.assertIn("sala_nao_informada_na_origem", pend)
            self.assertNotIn("sala_inexistente_na_origem", pend)
            g = C4._PelaGravacao(self.cm, self.p, self._lin(sala))
            self.assertEqual([dt for dt, _ in g.gravado], ["ato_cirurgico"])
            self.assertIsNone(g.gravado[0][1]["sala_cirurgica_id"])
            self.assertIn("sala_nao_informada_na_origem", g.pend_)

    def test_sala_de_outro_numero_ausente_segue_criada(self):
        v, pend, rec = C4._rodar(self.cm, self.p, self._lin(9))
        self.assertIsNone(rec)
        self.assertEqual(v["sala_cirurgica"]["codigo"], "9")
        g = C4._PelaGravacao(self.cm, self.p, self._lin(9))
        self.assertEqual([dt for dt, _ in g.gravado], ["sala_cirurgica", "ato_cirurgico"])
        self.assertNotIn("sala_nao_informada_na_origem", g.pend_)

    def test_sala_existente_so_liga(self):
        v, pend, rec = C4._rodar(self.cm, self.p, self._lin(2))
        self.assertEqual((v["ato_cirurgico"]["sala_cirurgica_id"], rec), (71, None))
        self.assertNotIn("sala_nao_informada_na_origem", pend)


class HorarioBloqueadoComPacienteRealizado(unittest.TestCase):
    """S9-D2: CCAGENDA.HORA_BLOQUEADA é CHAR com T/F na origem (1 T em 2.250 preenchidas, com prontuário e situação S).
    O bloqueio da grade só vale sem paciente; com paciente, a situação da origem (S = realizado) e sem recusa."""
    def setUp(self):
        self.p = C4._plano("CCAGENDA")
        dados = {"CCSALAS": (["COD"], [(2,)]), "RICADPAC": (["PRONT"], [(4,)])}
        self.cm = C4._mk(dados, {"CCSALAS": {"2": C4.gravada(71)}, "RICADPAC": {"4": C4.gravada(81)}})

    def _lin(self, pront, bloq, sit):
        return C4._linha(self.p, ID=1, PRONT=pront, SALA=2, HORA_BLOQUEADA=bloq, ID_TBSITAGE=sit, ATEND="I",
                         DATA_HORA=datetime.datetime(2024, 5, 3, 8, 0), DURACAO=datetime.datetime(1899, 12, 30, 1, 30))

    def test_bloqueado_com_paciente_e_realizado_entra_realizado(self):
        v, pend, rec = C4._rodar(self.cm, self.p, self._lin(4, "T", "S"))
        self.assertIsNone(rec)
        self.assertEqual(v["agendamento_cirurgico"]["situacao"], "realizado")

    def test_bloqueado_sem_paciente_segue_horario_bloqueado(self):
        v, pend, rec = C4._rodar(self.cm, self.p, self._lin(None, "T", None))
        self.assertEqual(v["agendamento_cirurgico"]["situacao"], "horario_bloqueado")

    def test_livre_com_paciente_segue_a_situacao(self):
        v, pend, rec = C4._rodar(self.cm, self.p, self._lin(4, "F", "C"))
        self.assertEqual(v["agendamento_cirurgico"]["situacao"], "confirmado")


if __name__ == "__main__":
    unittest.main()
