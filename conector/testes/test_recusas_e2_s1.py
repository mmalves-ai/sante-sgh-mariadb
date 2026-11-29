"""recusas-e2 S1 (revisão R4 da trava "regra explícita desliga a referência"): o ler_ddl via só as FKs do CREATE (125
colunas) e perdia as dos NN_chaves.sql (lidos antes do NN_tabelas.sql na ordem do nome) e as `FOREIGN KEY IF NOT
EXISTS (`. Agora todos os CREATE e depois os ALTER: as 14.424 colunas FK das migrações são vistas (14.428 declaradas,
menos as 4 derrubadas por DROP FOREIGN KEY, recusas-e2 T1)."""
import re
import tempfile
import unittest
from pathlib import Path

from sante_conector import carga_mapa, conferencia, mapa, paralelo
from sante_conector.carga import ErroCarga

CHAVES = """-- chaves (aplicadas depois de todos os tabelas.sql)
ALTER TABLE filho
  ADD CONSTRAINT fk_filho_pai FOREIGN KEY (pai_id) REFERENCES pai (id) ON DELETE RESTRICT;
ALTER TABLE filho ADD CONSTRAINT fk_filho_outro FOREIGN KEY IF NOT EXISTS (outro_id) REFERENCES pai (id);
"""
TABELAS = """CREATE TABLE pai (
  id bigint NOT NULL
);
CREATE TABLE filho (
  id bigint NOT NULL,
  pai_id bigint,
  outro_id bigint,
  codigo int
);
"""


class LerDdlChaves(unittest.TestCase):
    def test_chaves_lidas_antes_das_tabelas_na_ordem_real(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "db/migracoes/03_CAD")
            p.mkdir(parents=True)
            (p / "01_chaves.sql").write_text(CHAVES, encoding="utf-8")
            (p / "01_tabelas.sql").write_text(TABELAS, encoding="utf-8")
            self.assertEqual([x.name for x in mapa._arquivos_ddl(d)], ["01_chaves.sql", "01_tabelas.sql"])
            ddl = mapa.ler_ddl(Path(d))
        self.assertEqual(len(ddl["filho"]["fks"]), 2)
        self.assertTrue(mapa._fk_destino(ddl, "filho.pai_id"))
        self.assertTrue(mapa._fk_destino(ddl, "filho.outro_id"))  # FOREIGN KEY IF NOT EXISTS (
        self.assertFalse(mapa._fk_destino(ddl, "filho.codigo"))
        self.assertEqual(mapa.fks_ddl(ddl), {("filho", "pai_id"), ("filho", "outro_id")})

    def test_fks_vistas_igual_as_das_migracoes(self):
        raiz = Path(conferencia.RAIZ_APP)
        if not (raiz / "db/migracoes").is_dir():
            self.skipTest("sem migrações")
        pares = set()
        for arq in mapa._arquivos_ddl(raiz):
            txt = re.sub(r"--[^\n]*", "", arq.read_text(encoding="utf-8"))
            for st in re.finditer(r"^(?:CREATE TABLE (?:IF NOT EXISTS )?|ALTER TABLE )`?(\w+)`?(.*?);\s*$", txt, re.M | re.S):
                for m in re.finditer(mapa._RX_FK, st.group(2)):
                    pares.update((st.group(1), x.strip(" `")) for x in m.group(1).split(","))
        vistas = mapa.fks_ddl(mapa.ler_ddl(raiz))
        self.assertGreater(len(pares), 10000)
        # recusas-e2 T1 (b1): o fks_ddl aplica o DROP FOREIGN KEY e o DROP TABLE; aqui só as ADD/CREATE contam, então
        # as vistas são as daqui menos as derrubadas (conta exata em test_recusas_e2_ddl_fk.py)
        self.assertTrue(vistas <= pares, sorted(vistas - pares)[:5])
        # recusas-e2 U1: a diferença exata medida em 29/11 (14.428 pares das ADD/CREATE, 14.424 vistos: 4 derrubadas)
        self.assertEqual(len(pares - vistas), 4, sorted(pares - vistas))


class _Cursor:
    def __init__(self, linhas):
        self.linhas, self.sql = linhas, None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, *a):
        self.sql = sql

    def fetchall(self):
        return self.linhas


class _Conexao:
    def __init__(self, linhas):
        self.cur = _Cursor(linhas)

    def cursor(self):
        return self.cur


def _mapa_ref_gerada(destino, **extra):
    decl = {"tabela": "FILHO", "coluna": "PAI", "destino": destino, "regra": "inteiro", "depara": "", "via": ""}
    decl.update(extra)
    m = {"tabelas": [{"tabela": "FILHO", "tabelas_destino": "filho", "ordem": "2", "chave": "ID"},
                     {"tabela": "PAI", "tabelas_destino": "pai", "ordem": "1", "chave": "ID"}],
         "colunas": [{"tabela": "FILHO", "coluna": "PAI", "referencia": "PAI", "regra": "chave_origem", "depara": ""}],
         "colunas_decl": [{"tabela": "FILHO", "coluna": "ID", "destino": "filho.codigo", "regra": "inteiro",
                           "depara": "", "via": ""}, decl], "deps": [], "valores": []}
    return m


class MotorPelasFksDoBanco(unittest.TestCase):
    """S1.2: o motor não tem DDL (carregar_execucao); a trava da referência gerada usa as FKs do banco de destino."""

    def test_fk_colunas_banco(self):
        cr = _Conexao([("filho", "pai_id"), ("filho", "outro_id")])
        self.assertEqual(paralelo.fk_colunas_banco(cr), {("filho", "pai_id"), ("filho", "outro_id")})
        self.assertIn("KEY_COLUMN_USAGE", cr.cur.sql)

    def test_planejar_recusa_referencia_gerada_em_fk_do_banco(self):
        fks = paralelo.fk_colunas_banco(_Conexao([("filho", "pai_id")]))
        m = _mapa_ref_gerada("filho.pai_id")
        self.assertTrue(carga_mapa.planejar(m, {"FILHO", "PAI"}, frozenset()))  # sem FKs conhecidas: passa (antes)
        m["fks_colunas"] = fks
        with self.assertRaises(ErroCarga) as e:
            carga_mapa.planejar(m, {"FILHO", "PAI"}, frozenset())
        self.assertIn("FILHO.PAI -> filho.pai_id", str(e.exception))
        cod = _mapa_ref_gerada("filho.codigo")  # coluna que não é FK: o código da origem por decisão
        cod["fks_colunas"] = fks
        self.assertTrue(carga_mapa.planejar(cod, {"FILHO", "PAI"}, frozenset()))

    def test_executar_preenche_fks_do_banco_antes_do_plano(self):
        vistos = {}

        class Parar(Exception):
            pass

        def planejar_falso(mapa_exec, presentes, *a):
            vistos["fks"] = mapa_exec.get("fks_colunas")
            raise Parar()

        cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        cm.mapa_exec, cm.cr = _mapa_ref_gerada("filho.pai_id"), _Conexao([("filho", "pai_id")])
        orig = carga_mapa.planejar
        carga_mapa.planejar = planejar_falso
        try:
            self.assertRaises(Parar, cm.executar, {"FILHO", "PAI"}, {})
        finally:
            carga_mapa.planejar = orig
        self.assertEqual(vistos["fks"], {("filho", "pai_id")})


class CaminhosQueResolvemOId(unittest.TestCase):
    """S1.3: com de-para conhecido ou via `cod:`/`espelho:` o motor resolve o id: a regra explícita não é recusada."""

    def test_ref_declarada_ou_gerada_com_caminho_proprio_passa(self):
        fks = {("filho", "pai_id")}
        for extra in ({"via": "cod:PAI.COD"}, {"via": "espelho:simpro"}, {"via": "ref:PAI;espelho:simpro"},
                      {"via": "ref:PAI;cod:PAI.COD"}, {"depara": "valores"}):
            m = _mapa_ref_gerada("filho.pai_id", **extra)
            self.assertEqual(mapa.erros_regra_desliga_referencia(m["colunas_decl"], m["colunas"], fks), [], extra)
        g = _mapa_ref_gerada("filho.pai_id")
        g["colunas"][0]["depara"] = "valores"  # de-para da coluna gerada
        self.assertEqual(mapa.erros_regra_desliga_referencia(g["colunas_decl"], g["colunas"], fks), [])
        for extra in ({}, {"via": "ref:PAI"}, {"depara": "inexistente_x"}):  # sem caminho próprio: segue recusada
            m = _mapa_ref_gerada("filho.pai_id", **extra)
            self.assertEqual(len(mapa.erros_regra_desliga_referencia(m["colunas_decl"], m["colunas"], fks)), 1, extra)

    def test_ref_declarada_com_depara_valores_so_recusa_em_fk(self):
        """recusas-e2 U1: o de-para `valores` grava o CÓDIGO traduzido, não o id: num `ref:T` declarado em coluna que é
        chave estrangeira no destino a regra explícita segue recusada; fora de FK passa como antes."""
        m = _mapa_ref_gerada("filho.pai_id", via="ref:PAI", depara="valores")
        self.assertEqual(len(mapa.erros_regra_desliga_referencia(m["colunas_decl"], m["colunas"], {("filho", "pai_id")})),
                         1)
        self.assertEqual(mapa.erros_regra_desliga_referencia(m["colunas_decl"], m["colunas"], set()), [])
        self.assertEqual(mapa.erros_regra_desliga_referencia(m["colunas_decl"], m["colunas"], {("filho", "outra_id")}),
                         [])


if __name__ == "__main__":
    unittest.main()
