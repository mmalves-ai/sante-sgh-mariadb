"""Recusas fase 3, rodada 2, lote R2d: linhas do mapa (L5-05, L6-05, L8-05, L8-09), gravidades novas e as
migrações 99zw que relaxam só no migrado. Sem banco; só nomes, opções do mapa e texto do DDL."""
import glob
import os
import unittest

from sante_conector import carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa")
DB = os.path.join(os.path.dirname(__file__), "..", "..", "db", "migracoes")
if not os.path.isdir(DB):
    DB = "/app/db/migracoes"


class MapaR2d(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = mapa.ler_colunas_declaradas(DECL)

    def linhas(self, t, dt):
        return [c for c in self.cols if c["tabela"] == t and c["destino"] == dt]

    def test_via_sem_codigo_adota_a_ativa_pela_descricao(self):
        (d,) = self.linhas("GETABVIA", "via_de_uso.descricao")
        self.assertIn("adotar_ativo:descricao", d["via"].split(";"))
        o = mapa.opcoes_destino([c for c in self.cols if c["tabela"] == "GETABVIA"])["via_de_uso"]
        self.assertEqual((o["adotar"], o["adotar_ativo"]), (["codigo"], ["descricao"]))

    def test_filtros_de_linha_sem_conteudo(self):
        for t, dt, f in (("PRFORMULA", "formula_calculo_dose.expressao", "so_se:FORMULA!formula_sem_expressao"),
                         ("DMCADLEIAUTE", "parametro_opcao.valor",
                          "so_se:COD_IDENT_ESTRUTURA_LEIAUTE!sem_conteudo_util")):
            (c,) = self.linhas(t, dt)
            self.assertIn(f, c["via"].split(";"))
            cd = mapa.condicao(f[6:])
            self.assertIsNotNone(cd)
            self.assertEqual(cd["regra"], f.split("!")[1])
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["formula_sem_expressao"], "baixa")
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["sem_conteudo_util"], "baixa")

    def test_relaxados_so_no_migrado_com_pendencia(self):
        for t, dt, pend, org in (
                ("TBTIPPLCONV", "diaria_por_plano_local.preco_diaria_taxa_id", "diaria_nao_informada",
                 "diaria_por_plano_local.origem"),
                ("TBCBOPRO_TBUNIDAD", "lotacao_profissional.ocupacao_cbo_id", "ocupacao_nao_informada",
                 "lotacao_profissional.origem")):
            (c,) = self.linhas(t, dt)
            self.assertIn("pendencia_se_nulo:" + pend, c["via"].split(";"))
            self.assertIn(pend, carga_mapa.GRAVIDADE_REGRA)
            (o,) = self.linhas(t, org)
            self.assertEqual(o["coluna"], "=migracao")


class MigracoesR2d(unittest.TestCase):
    def test_check_so_no_migrado_e_comentario(self):
        for mod, nome, col in (("12_FAT", "99zw_diaria_por_plano_local_migrada_sem_diaria_tabelas.sql",
                                "preco_diaria_taxa_id"),
                               ("03_CAD", "99zw_lotacao_profissional_migrada_sem_ocupacao_tabelas.sql",
                                "ocupacao_cbo_id")):
            with open(os.path.join(DB, mod, nome), encoding="utf-8") as f:
                s = f.read()
            self.assertIn("CHECK (%s IS NOT NULL OR origem = 'migracao')" % col, s)
            self.assertIn("ADD COLUMN IF NOT EXISTS origem", s)
            self.assertIn("DROP CONSTRAINT IF EXISTS", s)
            self.assertRegex(s, r"MODIFY COLUMN %s BIGINT UNSIGNED NULL COMMENT '" % col)

    def test_migracoes_99zw_tem_sufixo_aplicavel(self):
        sem = [os.path.basename(p) for p in glob.glob(os.path.join(DB, "*", "99zw_*.sql"))
               if not p.endswith(("_tabelas.sql", "_chaves.sql"))]
        self.assertEqual(sem, [])


if __name__ == "__main__":
    unittest.main()
