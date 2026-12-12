"""S14-B2: literal de TIME além de 23:59:59 (`=24:00:00` da RECTRAGE) e a linha de preenchimento da SHBOLSA.

RECTRAGE: a faixa 10h30 até a meia-noite (HOR_FIN '0000', em bytes como o leitor entrega) grava hora_fim 24:00:00 pelo
literal; na coluna TIME, `tipar` usava `datetime.time`, que não vai além de 23:59:59, e o literal virava NULL (1048).
SHBOLSA: a única linha da origem (chave 0, validade e recebimento em 1899) fecha como lixo pelo `so_se:` das três
condições juntas; uma bolsa real com chave e datas reais continua passando pelo filtro.
"""
import datetime
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:  # pragma: no cover - rodado de dentro de testes/
    import test_cpe_c4_resultado as C4
from sante_conector.carga_mapa import NAO_NUMERICO, tipar

D = datetime.date


class LiteralDeTimeAlemDoDia(unittest.TestCase):
    def test_tipar(self):
        self.assertEqual(tipar("24:00:00", "time"), datetime.timedelta(hours=24))
        self.assertEqual(tipar("23:59:59", "time"), datetime.time(23, 59, 59))
        self.assertIs(tipar("24:61:00", "time"), NAO_NUMERICO)

    def test_faixa_ate_a_meia_noite_pelo_motor(self):
        p = C4._plano("RECTRAGE")
        cm = C4._mk({"RECTRAGE": (["AGENDA"], []), "REAGENDA": (["NOME", "CRM"], [])}, {},
                    chaves={"REAGENDA": ["NOME", "CRM"]})
        cm.deparas = {}
        cm._vigencia = lambda *a: None
        cm.info = {dt: {c["destino"]: (False, "time" if c["destino"].startswith("hora_") else C4._tipo(c["destino"]),
                                       None, False, None) for c in p["colunas"][dt]} for dt in p["destinos"]}
        for fin, esperado in ((b"0000", datetime.timedelta(hours=24)), (b"1230", datetime.time(12, 30))):
            lin = C4._linha(p, AGENDA=b"X", CRM=0, SEMANA=b"3", DURACAO=b"0020", HOR_INC=b"1030", HOR_FIN=fin,
                            INTER_INC=b"0000", INTER_FIN=b"0000")
            vals, _, pend, _, _ = cm._valores(p, lin, "k1")
            self.assertEqual(dict(vals["agenda_escala"][0][1])["hora_fim"], esperado)
            self.assertNotIn("valor_fora_do_dominio", [x[0] for x in pend])


class BolsaDePreenchimento(unittest.TestCase):
    def test_filtro_das_tres_condicoes(self):
        p = C4._plano("SHBOLSA")
        f = [x for x in p.get("filtros") or [] if x.get("regra") == "descartada_lixo"]
        self.assertEqual(len(f), 1)
        cm = C4._mk({"SHBOLSA": (["ID_BOLSA"], [])}, {})
        s, real = D(1899, 12, 30), D(2021, 6, 1)
        self.assertFalse(cm._cond({"ID_BOLSA": 0, "VENCIMENTO": s, "RECEBIMENTO": s}, f[0], []))
        for lin in ({"ID_BOLSA": 7, "VENCIMENTO": s, "RECEBIMENTO": s},
                    {"ID_BOLSA": 0, "VENCIMENTO": real, "RECEBIMENTO": s},
                    {"ID_BOLSA": 0, "VENCIMENTO": None, "RECEBIMENTO": s}):
            self.assertTrue(cm._cond(lin, f[0], []), lin)


if __name__ == "__main__":
    unittest.main()
