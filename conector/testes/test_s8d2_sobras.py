"""S8-D2 (09/12/2026): sobras da frente D. Pelo COMPORTAMENTO do motor de colunas (`_valores` sobre o plano real do
mapa): peso fora da faixa vira NULL com pendência e o ato entra; início da geração de grade na data sentinela vira NULL
(aceito só no migrado, pela migração 99zx_s8d2)."""
import datetime
import pathlib
import re
import unittest

try:
    from testes.test_cpe_c4_resultado import _plano, _rodar, _linha, _mk
except ImportError:
    from test_cpe_c4_resultado import _plano, _rodar, _linha, _mk

MIG = pathlib.Path(__file__).resolve().parents[2] / "db/migracoes/05_AGE/99zx_s8d2_geracao_grade_inicio_migrado_tabelas.sql"


def _peso(p, cm, peso):
    lin = _linha(p, ID=1, PESO=peso, DATA=datetime.date(2024, 5, 3))
    v, pend, _ = _rodar(cm, p, lin)
    return v.get("ato_cirurgico", {}).get("peso_kg"), pend


class PesoForaDaFaixa(unittest.TestCase):
    def setUp(self):
        self.p = _plano("CCCADCIR")
        self.cm = _mk({"CCCADCIR": (["ID", "PESO", "DATA", "HORA_I", "HORA_T", "HORA_IA", "HORA_TA", "REG", "ATEND", "SALA"], [(1, 0, None, "", "", "", "", 1, "E", 1)])}, {})

    def test_peso_impossivel_vira_nulo_com_pendencia(self):
        val, pend = _peso(self.p, self.cm, 1600)
        self.assertIsNone(val)
        self.assertIn("peso_fora_da_faixa", pend)

    def test_peso_normal_entra_sem_pendencia(self):
        val, pend = _peso(self.p, self.cm, 72.5)
        self.assertEqual(float(val), 72.5)
        self.assertNotIn("peso_fora_da_faixa", pend)

    def test_peso_zero_nulo_sem_pendencia(self):
        val, pend = _peso(self.p, self.cm, 0)
        self.assertIsNone(val)
        self.assertNotIn("peso_fora_da_faixa", pend)


class GeracaoSemInicio(unittest.TestCase):
    def test_inicio_sentinela_vira_nulo_com_data_sentinela(self):
        p = _plano("SIAGECRI")
        cm = _mk({"SIAGECRI": (["NOME"], [("A",)]), "SIAGENDA": (["NOME", "CRM", "EXAME"], [])}, {})
        lin = _linha(p, NOME="A", PERINI=datetime.date(1899, 12, 30), PERFIN=datetime.date(2025, 8, 13), STATUS="C")
        v, pend, _ = _rodar(cm, p, lin)
        self.assertIsNone(v.get("geracao_grade", {}).get("periodo_inicio"))
        self.assertEqual(v["geracao_grade"]["periodo_fim"], datetime.date(2025, 8, 13))
        self.assertIn("data_sentinela", pend)

    def test_migracao_relaxa_so_o_migrado_e_e_idempotente(self):
        s = MIG.read_text(encoding="utf-8")
        self.assertIn("MODIFY periodo_inicio DATE NULL", s)
        self.assertRegex(s, r"ck_geracao_grade_inicio CHECK \(periodo_inicio IS NOT NULL OR origem = 'migracao'\)")
        self.assertEqual(len(re.findall(r"ADD CONSTRAINT ck_", s)), len(re.findall(r"DROP CONSTRAINT IF EXISTS ck_", s)))


if __name__ == "__main__":
    unittest.main()
