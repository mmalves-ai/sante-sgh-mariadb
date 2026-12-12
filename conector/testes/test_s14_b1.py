"""S14-B1 (12/12/2026): reserva de sala cirúrgica SEM paciente (CCAGENDA sem prontuário e sem o nome informado, com a
situação de reserva/bloqueio HR, Q ou P; 1 linha na cópia, situação HR, com sala, cirurgião e 60 minutos) não é
cirurgia: grava SÓ em bloqueio_sala_cirurgica (o `senao_destino` da coluna do paciente, com o `destino_se` do
alternativo como prova), nunca em agendamento_cirurgico (CHECK do paciente, 4025) e nunca descartada.
Pelo plano REAL do mapa e pelo `_valores` real, com os TIPOS REAIS do leitor (VARCHAR em bytes crus, OCTETS; PRONT e
SALA inteiros; DATA_HORA e DURACAO TIMESTAMP). Só dados falsos."""
import datetime
import unittest

from sante_conector import carga_mapa

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4

ALT, PRINC = "bloqueio_sala_cirurgica", "agendamento_cirurgico"


class ReservaDeSalaSemPaciente(unittest.TestCase):
    def setUp(self):
        self.p = C4._plano("CCAGENDA")
        dados = {"CCSALAS": (["COD"], [(2,)]), "RICADPAC": (["PRONT"], [(4,)])}
        self.cm = C4._mk(dados, {"CCSALAS": {"2": C4.gravada(71)}, "RICADPAC": {"4": C4.gravada(81)}})

    def _lin(self, pront, paciente, sit, duracao=datetime.datetime(1899, 12, 30, 1, 0)):
        return C4._linha(self.p, ID=1, PRONT=pront, PACIENTE=paciente, SALA=2, HORA_BLOQUEADA=b"F",
                         ID_TBSITAGE=sit, ATEND=b"I", OBS=b"obs falsa",
                         DATA_HORA=datetime.datetime(2024, 5, 3, 8, 0), DURACAO=duracao)

    def _decidir(self, lin):
        """`_valores` real e depois o `_senao_destino` real (o passo do `_tabela` que escolhe o destino da linha)."""
        cm, p = self.cm, self.p
        cm.info = {dt: {c["destino"]: (False, C4._tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
                   for dt in p["destinos"]}
        vals, campos, pend, rec, _ = cm._valores(dict(p, duas_fases=set()), lin, "1")
        sd = carga_mapa.CargaMapa._senao_destino(p, p["destinos"], vals, campos, pend, rec)
        return sd, {dt: (dict(v[0][1]) if v else None) for dt, v in vals.items()}, [x[0] for x in pend]

    def test_plano(self):
        ops = self.p["opcoes"]
        self.assertEqual(ops[PRINC]["senao_destino"], {"destino": ALT, "coluna": "paciente_id"})
        self.assertTrue(ops[ALT]["se"])
        self.assertIn(ALT, self.p["destinos"])

    def test_reserva_sem_paciente_grava_so_no_bloqueio(self):
        for pront, nome in ((0, b""), (None, None), (0, b"   ")):
            sd, v, pend = self._decidir(self._lin(pront, nome, b"HR"))
            self.assertEqual(sd, (PRINC, ALT), (pront, nome))
            self.assertIsNone(v[PRINC])
            b = v[ALT]
            self.assertEqual((b["sala_cirurgica_id"], b["natureza"], b["origem"]), (71, "reserva_equipe", "migracao"))
            self.assertEqual(b["inicio_em"], datetime.datetime(2024, 5, 3, 8, 0))
            self.assertEqual(b["fim_em"], datetime.datetime(2024, 5, 3, 9, 0))
            m = v["motivo_bloqueio_sala_cirurgica"]
            self.assertEqual((m["codigo"], m["categoria"]), ("reserva_horario", "outro"))
            self.assertIn("destino_alternativo", pend)
            self.assertNotIn("paciente_sem_cadastro_na_origem", pend)  # saiu com o principal (nunca gravado)

    def test_manutencao_e_feriado(self):
        for sit, nat, mot in ((b"P", "manutencao", "manutencao"), (b"Q", "outro", "feriado")):
            sd, v, _ = self._decidir(self._lin(0, b"", sit))
            self.assertEqual(sd, (PRINC, ALT))
            self.assertEqual((v[ALT]["natureza"], v["motivo_bloqueio_sala_cirurgica"]["codigo"]), (nat, mot))

    def test_com_paciente_ou_nome_ou_outra_situacao_segue_agendamento(self):
        casos = ((4, None, b"HR"),          # paciente cadastrado: cirurgia marcada (agendado)
                 (0, b"Nome Falso", b"HR"),  # nome informado sem cadastro: o CHECK do migrado aceita
                 (0, b"", b"C"))             # sem paciente e situação de cirurgia: segue visível (4025), sem desvio
        for pront, nome, sit in casos:
            sd, v, pend = self._decidir(self._lin(pront, nome, sit))
            self.assertIsNone(sd, (pront, nome, sit))
            self.assertIsNotNone(v[PRINC])
            self.assertIsNone(v[ALT])
            self.assertIsNone(v["motivo_bloqueio_sala_cirurgica"])
            self.assertNotIn("destino_alternativo", pend)

    def test_sem_duracao_fim_nulo_visivel(self):
        sd, v, pend = self._decidir(self._lin(0, b"", b"HR", duracao=None))
        self.assertEqual(sd, (PRINC, ALT))
        self.assertIsNone(v[ALT]["fim_em"])
        self.assertIn("duracao_ausente", pend)


if __name__ == "__main__":
    unittest.main()
