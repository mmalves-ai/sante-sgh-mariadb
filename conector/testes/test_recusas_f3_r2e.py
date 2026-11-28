"""Recusas fase 3, rodada 2, lote R2e: equivalência de mat/med com a TUSS cujo código é 0 (convenção da origem para
"sem termo") fecha como descartada_lixo; código TUSS de verdade segue para a terminologia 19 ou 20. Sem banco; só a
linha do mapa e o filtro do motor, com dados falsos."""
import os
import unittest

from sante_conector import carga, carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa")


class EquivalenciaTussSemTermo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = mapa.ler_colunas_declaradas(DECL)

    def linha(self):
        (c,) = [c for c in self.cols if c["tabela"] == "TBREFMEMTUSS" and c["coluna"] == "COD_TUSS"
                and c["destino"] == "equivalencia_matmed_tuss.termo_terminologia_id"]
        return c

    def test_linha_do_mapa(self):
        c = self.linha()
        self.assertEqual(c["regra"], "inteiro_zero_nulo")
        self.assertIn("so_se:COD_TUSS!descartada_lixo", c["via"].split(";"))
        cd = mapa.condicao("COD_TUSS!descartada_lixo")
        self.assertEqual((cd["coluna"], cd["valores"], cd["regra"]), ("COD_TUSS", None, carga.DESCARTADA_LIXO))
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA[carga.DESCARTADA_LIXO], "baixa")

    def test_zero_fica_fora_e_codigo_real_dentro(self):
        # o filtro sai do PLANO da carga (planejar), como na importação: prova que o so_se da própria coluna herda a
        # regra inteiro_zero_nulo; se a ligação regredir, o 0 conta como "tem valor" e este teste falha
        plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"TBREFMEMTUSS"})}
        (cd,) = [f for f in plano["TBREFMEMTUSS"]["filtros"] if f["coluna"] == "COD_TUSS"]
        self.assertEqual(cd.get("regra_coluna"), "inteiro_zero_nulo")
        self.assertEqual(cd["regra"], carga.DESCARTADA_LIXO)
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c._cod = {}
        self.assertFalse(c._cond({"COD_TUSS": 0}, cd))          # 0 = sem termo: fecha como lixo
        self.assertFalse(c._cond({"COD_TUSS": None}, cd))
        self.assertTrue(c._cond({"COD_TUSS": 70000001}, cd))    # código falso de 8 dígitos: segue para o de-para


class LigacaoTerminologiaEdicaoAnterior(unittest.TestCase):
    """Correção R2e (decisão 66): a ligação tipo de lançamento x terminologia TISS de edição anterior entra no migrado
    com a terminologia nula, o número guardado e a pendência; o catálogo oficial nunca é gravado (regra 7)."""

    @classmethod
    def setUpClass(cls):
        cls.cols = [c for c in mapa.ler_colunas_declaradas(DECL) if c["tabela"] == "TBTISSTERMO_TBTPLANC"]

    def por_destino(self, d):
        (c,) = [c for c in self.cols if c["destino"] == d]
        return c

    def test_mapa(self):
        t = self.por_destino("terminologia_tipo_lancamento.terminologia_id")
        self.assertEqual((t["coluna"], t["depara"]), ("ID_TBTISSTERMO", "terminologia"))
        self.assertIn("pendencia_se_nulo:terminologia_tiss_edicao_anterior", t["via"].split(";"))
        n = self.por_destino("terminologia_tipo_lancamento.numero_tabela_tiss_origem")
        self.assertEqual((n["coluna"], n["regra"]), ("ID_TBTISSTERMO", "inteiro"))
        self.assertEqual(self.por_destino("terminologia_tipo_lancamento.origem")["coluna"], "=migracao")
        self.assertFalse([c for c in self.cols if c["destino"].startswith("terminologia.")])  # regra 7

    def test_plano_leva_pendencia_e_numero(self):
        plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"TBTISSTERMO_TBTPLANC"})}
        cols = plano["TBTISSTERMO_TBTPLANC"]["colunas"]["terminologia_tipo_lancamento"]
        por = {c["destino"]: c for c in cols}
        self.assertEqual(por["terminologia_id"].get("pendencia_se_nulo"), "terminologia_tiss_edicao_anterior")
        self.assertIn("numero_tabela_tiss_origem", por)

    def test_migracao_relaxa_so_no_migrado(self):
        rel = ("db", "migracoes", "12_FAT", "99zw_terminologia_tipo_lancamento_migrada_tabelas.sql")
        ddl = next((x for x in (os.path.join(os.path.dirname(__file__), "..", *rel),        # contêiner: /app/db
                                os.path.join(os.path.dirname(__file__), "..", "..", *rel))  # árvore: ../db
                    if os.path.exists(x)), "")
        if not ddl:
            self.skipTest("DDL não montado")
        s = open(ddl, encoding="utf-8").read()
        self.assertIn("CHECK (terminologia_id IS NOT NULL OR (origem = 'migracao' AND numero_tabela_tiss_origem IS NOT NULL))", s)
        self.assertIn("ADD COLUMN IF NOT EXISTS numero_tabela_tiss_origem", s)

if __name__ == "__main__":
    unittest.main()
