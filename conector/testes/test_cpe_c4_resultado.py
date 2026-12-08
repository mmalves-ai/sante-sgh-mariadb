"""CPE-C4 (08/12/2026): variável de fórmula (SIRESVAR) de exame pedido sem linha de resultado na origem cria o
resultado (setor pelo exame pedido, momento presumido visível), pelo COMPORTAMENTO do motor de colunas (`_valores`
sobre o plano real do mapa). O exame que já tem resultado na origem não cria nada nem deixa pendência. Só dados falsos."""
import datetime
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor, gravada
except ImportError:
    from _motor_recusas_falso import motor, gravada


def _plano(t):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {t})}[t]


def _tipo(d):
    return "bigint" if d.endswith("_id") else ("datetime" if d.endswith("_em") else "varchar")


def _rodar(cm, p, linha):
    cm.info = {dt: {c["destino"]: (False, _tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
               for dt in p["destinos"]}
    vals, _, pend, rec, _ = cm._valores(dict(p, duas_fases=set()), linha, "1")
    return {dt: (dict(v[0][1]) if v else None) for dt, v in (vals or {}).items()}, [x[0] for x in pend], rec


class VariavelSemResultado(unittest.TestCase):
    def setUp(self):
        d = datetime.date(2024, 5, 3)
        dados = {"SILANEXA": (["ID", "ID_SICADATE", "ATO", "DATA", "DTEMIRES"], [(10, 7, 3, d, None), (11, 7, 3, d, None)]),
                 "SIRES01": (["ID", "ID_SILANEXA"], [(500, 11)]), "SICADATE": (["ID", "ID_ATCABECATEND"], [(7, 8)]),
                 "ATCABECATEND": (["ID", "ID_RICADPAC"], [(8, 9)]), "RICADPAC": (["ID"], [(9,)]),
                 "SIMODULO": (["ATO"], [(3,)]), "SIVARFORMULA": (["ID"], [(4,)])}
        self.cm = motor(dados=dados, existente={"SILANEXA": {"10": gravada(21), "11": gravada(22)},
                                                "RICADPAC": {"9": gravada(31)}, "SIMODULO": {"3": gravada(41)},
                                                "SIVARFORMULA": {"4": gravada(51)}},
                        todas=lambda sql, *a: [(77,)] if "resultado_exame" in sql and "22" in repr(a) else [])
        self.cm._cod, self.cm.seq = {}, {"ID_SILANEXA": 1}
        self.p = _plano("SIRESVAR")

    def test_sem_resultado_cria_presumido_visivel(self):
        v, pend, rec = _rodar(self.cm, self.p, {"ID": 1, "ID_SILANEXA": 10, "CODIGOVARFORMULA": 4, "VALOR": 2.5})
        self.assertIsNone(rec)
        r = v["resultado_exame"]
        self.assertEqual((r["exame_item_id"], r["paciente_id"], r["setor_diagnostico_id"]), (21, 31, 41))
        self.assertEqual(r["resultado_em"], datetime.datetime(2024, 5, 3))
        self.assertIn("valor_presumido", pend)
        self.assertEqual(v["resultado_variavel_formula"]["valor_numerico"], "2.5")

    def test_com_resultado_na_origem_so_liga(self):
        v, pend, rec = _rodar(self.cm, self.p, {"ID": 2, "ID_SILANEXA": 11, "CODIGOVARFORMULA": 4, "VALOR": 2.5})
        self.assertIsNone(rec)
        self.assertIsNone(v["resultado_exame"])
        self.assertEqual(v["resultado_variavel_formula"]["resultado_exame_id"], 77)
        self.assertEqual(pend, [])


if __name__ == "__main__":
    unittest.main()
