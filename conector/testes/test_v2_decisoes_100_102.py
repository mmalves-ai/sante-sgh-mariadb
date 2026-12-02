"""Rodada V (V-2, 01/12/2026): decisões do dono 100 a 102 pelo motor sobre linha falsa.
- 100: FCDIAEXT sem a conta FCCTAEXT na origem fecha como descartada_lixo (lixo_se confere a ausência); com a conta,
  nunca lixo.
- 101: o comparador do `se:` decodifica bytes (o leitor entrega CAST OCTETS); IA=TA='0000' é anestesia não
  informada (nunca meia-noite); entrada = menor momento conhecido, saída nunca antes da incisão.
- 102: MFCONPAG com vencimento sentinela: vencimento vazio com o aviso, nunca a previsão de pagamento."""
import datetime
import unittest

from sante_conector import carga, carga_mapa, mapa
from testes.test_l3c_cauda import _Linha
from testes.test_u_e1_cauda import _Leitor, _MotorOrigem
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor


class DecisoesV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(
            mapa.carregar_execucao(), {"CCCADCIR", "FCDIAEXT", "MFCONPAG"})}

    def _cols(self, tab, dt, dc):
        return [c for c in self.plano[tab]["colunas"][dt] if c["destino"] == dc]

    def test_comparador_decodifica_bytes(self):
        self.assertTrue(carga_mapa._comparar(b"0930", "<=", "1000"))
        self.assertFalse(carga_mapa._comparar(b"0000", ">", "0"))
        self.assertTrue(carga_mapa._comparar(bytearray(b"1130"), ">", "0"))

    def _ato(self, ia, i, ta, t):
        p = self.plano["CCCADCIR"]
        linha = _Linha({c["coluna"]: None for x in p["colunas"].values() for c in x if c.get("coluna")})
        linha.update(ID=7, DATA=datetime.date(2024, 1, 2), HORA_IA=ia, HORA_I=i, HORA_TA=ta, HORA_T=t)
        m = _MotorOrigem(p)
        m.chaves, m.lt, m._origem_pai, m._alt, m._alt_lista = {"CCCADCIR": ["ID"]}, _Leitor([dict(linha)]), {}, {}, {}
        vals, _c, pend, recusa, _a = m._valores(p, linha, "7")
        self.assertIsNone(recusa)
        return vals["ato_cirurgico"][0][1], [r for r, _g in pend]

    def test_horarios_do_ato(self):
        d = lambda h, mi=0, dia=2: datetime.datetime(2024, 1, dia, h, mi)  # noqa: E731
        casos = [  # (IA, I, TA, T) -> entrada, saída, início e fim da anestesia
            ((b"0800", b"0930", b"1030", b"1000"), (d(8), d(10, 30), d(8), d(10, 30))),
            ((b"0800", b"0930", b"0900", b"1100"), (d(8), d(11), d(8), d(9))),  # anestesia termina antes da incisão
            ((b"0000", b"0930", b"0000", b"1100"), (d(9, 30), d(11), None, None)),  # não informada: nunca meia-noite
            ((b"1000", b"0930", b"1130", b"1100"), (d(9, 30), d(11, 30), d(10), d(11, 30))),
            # revisão R-V: '0000' é sempre não informado (nunca meia-noite presumida, decisão 47)
            ((b"0000", b"0010", b"0130", b"0100"), (d(0, 10), d(1, 30), None, d(1, 30))),
            ((b"2200", b"2230", b"0000", b"2350"), (d(22), d(23, 50), d(22), None)),
            ((None, b"0930", None, b"1100"), (d(9, 30), d(11), None, None)),
        ]
        for (ia, i, ta, t), (ent, sai, ini_a, fim_a) in casos:
            a, pend = self._ato(ia, i, ta, t)
            got = (a.get("entrada_sala_em"), a.get("saida_sala_em"), a.get("inicio_anestesia_em"),
                   a.get("fim_anestesia_em"))
            self.assertEqual(got, (ent, sai, ini_a, fim_a), (ia, i, ta, t))
            self.assertGreaterEqual(a["saida_sala_em"], a["entrada_sala_em"])
            self.assertLessEqual(a["entrada_sala_em"], a["inicio_cirurgia_em"])
            self.assertEqual("anestesia_nao_informada" in pend, ini_a is None or fim_a is None, (ia, ta, pend))

    def test_conta_externa_orfa_e_lixo_e_a_existente_nao(self):
        (c,) = self._cols("FCDIAEXT", "conta_hospitalar_segurado", "conta_hospitalar_id")
        self.assertTrue(c.get("pai_inexistente_lixo"))
        self.assertTrue(c.get("lixo_se"))
        linha = {"ANOPRO": 2020, "MESPRO": 5, "COD": 30}
        for contas, lixo in (([], True), ([(1, 2020, 5, 30)], False)):
            cm = motor({"FCCTAEXT": (["ID", "ANOPRO", "MESPRO", "COD"], contas)})
            pend = []
            v, rec, _ = cm._converter("FCDIAEXT", "1", self.plano["FCDIAEXT"], linha, c, linha["ANOPRO"], pend)
            self.assertEqual(rec == (carga.DESCARTADA_LIXO, "baixa"), lixo, (contas, rec))
            self.assertIsNone(v) if lixo else None

    def test_vencimento_sentinela_vazio_com_aviso(self):
        for dc in ("vencimento", "vencimento_original"):
            (c,) = self._cols("MFCONPAG", "parcela_pagar", dc)
            self.assertEqual((c["coluna"], c.get("pendencia_se_nulo")), ("VENC", "vencimento_nao_informado"), dc)
            cm, pend = motor({}), []
            v, rec, _ = cm._converter("MFCONPAG", "1", self.plano["MFCONPAG"], {"VENC": datetime.date(1899, 12, 30)},
                                      c, datetime.date(1899, 12, 30), pend)
            self.assertIsNone(v, dc)
            self.assertIsNone(rec, dc)


if __name__ == "__main__":
    unittest.main()
