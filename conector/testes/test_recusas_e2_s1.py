"""recusas-e2 S1 (revisão R4 da trava "regra explícita desliga a referência"): o ler_ddl via só as FKs do CREATE (125
colunas) e perdia as dos NN_chaves.sql (lidos antes do NN_tabelas.sql na ordem do nome) e as `FOREIGN KEY IF NOT
EXISTS (`. Agora todos os CREATE e depois os ALTER: as 14.428 colunas FK das migrações são vistas."""
import re
import tempfile
import unittest
from pathlib import Path

from sante_conector import conferencia, mapa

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
        self.assertEqual(vistas, pares)


if __name__ == "__main__":
    unittest.main()
