"""S8-D (09/12/2026): a etiqueta devolvida pelo laboratório de apoio (SIWSLANCETQTA) entra sem a amostra biológica,
que a origem não registra (o ID_SIWSETIQUETA é o leiaute, modelo de etiqueta, não a amostra). Antes o mapa ligava a
amostra pela etiqueta do leiaute, que nunca existe: as 128 etiquetas eram recusadas (1048). Pelo COMPORTAMENTO do
motor de colunas (`_valores` sobre o plano real do mapa) e pela migração que relaxa só o registro migrado."""
import datetime
import pathlib
import re
import unittest

try:
    from testes.test_cpe_c4_resultado import _plano, _rodar, _linha, _mk
    from testes._motor_recusas_falso import gravada
except ImportError:
    from test_cpe_c4_resultado import _plano, _rodar, _linha, _mk
    from _motor_recusas_falso import gravada

MIG = pathlib.Path(__file__).resolve().parents[2] / "db/migracoes/17_INTG/99zv_s8d_etiqueta_apoio_migrada_tabelas.sql"


class EtiquetaSemAmostra(unittest.TestCase):
    def setUp(self):
        self.p = _plano("SIWSLANCETQTA")
        dados = {"SIWSLANCETQTA": (["ID", "ID_SILANEXA", "ID_SIWSETIQUETA"], [(1, 10, 3)]),
                 "SILANEXA": (["ID", "ID_SITPEQV"], [(10, 4)]), "SITPEQV": (["ID"], [(4,)]),
                 "SIWSETIQUETA": (["ID"], [(3,)])}
        self.cm = _mk(dados, {"SILANEXA": {"10": gravada(21)}, "SITPEQV": {"4/laboratorio_apoio": gravada(41), "4": gravada(7)},
                              "SIWSETIQUETA": {"3": gravada(31)}})

    def test_entra_com_exame_e_laboratorio_sem_amostra(self):
        lin = _linha(self.p, ID=1, ID_SILANEXA=10, ID_SIWSETIQUETA=3, IDENT_LIS="A1",
                     DATA_HORA_RETORNO=datetime.datetime(2024, 5, 3, 8, 0))
        v, pend, rec = _rodar(self.cm, self.p, lin)
        self.assertIsNone(rec)
        e = v["etiqueta_amostra_apoio"]
        self.assertIsNone(e.get("amostra_biologica_id"))
        self.assertEqual(e["origem"], "migracao")
        self.assertEqual(e["exame_item_id"], 21)
        self.assertEqual(e["laboratorio_apoio_id"], 41)
        self.assertNotIn("pai_inexistente", pend)
        self.assertNotIn("pai_pendente", pend)

    def test_mapa_nao_liga_amostra_pelo_leiaute(self):
        dests = [c["destino"] for c in self.p["colunas"]["etiqueta_amostra_apoio"]]
        self.assertNotIn("amostra_biologica_id", dests)


class MigracaoSoNoMigrado(unittest.TestCase):
    def test_checks_relaxam_so_para_migracao_e_sao_idempotentes(self):
        s = MIG.read_text(encoding="utf-8")
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_etiqueta_amostra_apoio_conteudo", s)
        self.assertRegex(s, r"ck_etiqueta_amostra_apoio_amostra CHECK \(amostra_biologica_id IS NOT NULL OR origem = 'migracao'\)")
        self.assertRegex(s, r"ck_etiqueta_amostra_apoio_conteudo CHECK \(comando_impressao IS NOT NULL OR arquivo_id IS NOT NULL OR origem = 'migracao'\)")
        self.assertEqual(len(re.findall(r"ADD CONSTRAINT ck_", s)), len(re.findall(r"DROP CONSTRAINT IF EXISTS ck_", s)))


if __name__ == "__main__":
    unittest.main()
