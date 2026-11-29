"""recusas-e2 T1 (b1): as chaves estrangeiras do DDL (mapa.fks_ddl) aplicam o DROP FOREIGN KEY e a tabela derrubada
(DROP TABLE). Conferido em 29/11 contra o information_schema do cliente_ensaio_pc3: 14.424 pares (tabela, coluna), o
mesmo conjunto. O teste refaz a conta sobre as migrações com um leitor próprio (expressões independentes das do
mapa.py), mais casos sintéticos."""
import re
import unittest
from pathlib import Path

from sante_conector import conferencia, mapa


def _referencia(raiz):
    """Leitor independente: comandos separados por ';' (comentários fora), CREATE primeiro, depois ALTER/DROP na
    ordem dos arquivos; FK nomeada pelo CONSTRAINT ou, sem nome, `<tabela>_ibfk_<n>`."""
    cmds = []
    for arq in sorted(Path(raiz, "db/migracoes").glob("*/*.sql")):
        txt = "\n".join(x.split("--")[0] for x in arq.read_text(encoding="utf-8").splitlines())
        cmds += [" ".join(c.split()) for c in re.split(r";(?=(?:[^']*'[^']*')*[^']*$)", txt) if c.strip()]
    vivas, auto = {}, {}

    def fk(tab, trecho):
        for nome, cols in re.findall(r"(?i)(?:constraint (?:if not exists )?`?([a-z0-9_]+)`? )?foreign key "
                                     r"(?:if not exists )?\(([^)]*)\)", trecho):
            if not nome:
                auto[tab] = auto.get(tab, 0) + 1
                nome = "%s_ibfk_%d" % (tab, auto[tab])
            vivas.setdefault(tab, {})[nome] = {c.strip(" `") for c in cols.split(",")}

    for c in cmds:
        m = re.match(r"(?i)create table (?:if not exists )?`?([a-z0-9_]+)`? \(", c)
        if m:
            vivas[m.group(1)], auto[m.group(1)] = {}, 0
            fk(m.group(1), c)
    for c in cmds:
        m = re.match(r"(?i)alter table `?([a-z0-9_]+)`? (.*)", c)
        if m and m.group(1) in vivas:
            for parte in re.split(r",\s*(?=(?:add|drop|modify|change|alter|rename)\b)", m.group(2), flags=re.I):
                d = re.match(r"(?i)drop foreign key (?:if exists )?`?([a-z0-9_]+)`?", parte.strip())
                if d:
                    vivas[m.group(1)].pop(d.group(1), None)
                else:
                    fk(m.group(1), parte)
        m = re.match(r"(?i)drop table (?:if exists )?`?([a-z0-9_]+)`?$", c)
        if m:
            vivas.pop(m.group(1), None)
    return {(t, col) for t, fks in vivas.items() for cols in fks.values() for col in cols}


class FksDoDdl(unittest.TestCase):
    def test_migracoes_iguais_ao_leitor_independente(self):
        raiz = conferencia.RAIZ_APP
        if not Path(raiz, "db/migracoes").is_dir():
            self.skipTest("migrações fora do alcance")
        obtido = mapa.fks_ddl(mapa.ler_ddl(raiz))
        esperado = _referencia(raiz)
        self.assertEqual(len(obtido - esperado), 0, sorted(obtido - esperado)[:5])
        self.assertEqual(len(esperado - obtido), 0, sorted(esperado - obtido)[:5])
        self.assertGreater(len(obtido), 10000)

    def ddl(self, *alters, drop_table=False):
        create = ("CREATE TABLE x (\n  id INT,\n  a INT,\n  b INT,\n  CONSTRAINT fk_x_a FOREIGN KEY (a) REFERENCES y (id),"
                  "\n  FOREIGN KEY (b) REFERENCES y (id)\n);")
        t = {"colunas": ["id", "a", "b", "c"], "arquivo": "01/x.sql", "create": create, "alter": [], "fks": list(alters)}
        if drop_table:
            t["removida"] = True
        return {"x": t}

    def test_drop_nomeada_e_automatica(self):
        self.assertEqual(mapa.fks_ddl(self.ddl()), {("x", "a"), ("x", "b")})
        d = self.ddl("ALTER TABLE x DROP FOREIGN KEY fk_x_a;", "ALTER TABLE x DROP FOREIGN KEY IF EXISTS `x_ibfk_1`;")
        self.assertEqual(mapa.fks_ddl(d), set())
        self.assertFalse(mapa._fk_destino(d, "x.a"))

    def test_drop_e_readicao_na_ordem(self):
        d = self.ddl("ALTER TABLE x DROP FOREIGN KEY fk_x_a, ADD CONSTRAINT fk_x_a FOREIGN KEY (c) REFERENCES y (id);")
        self.assertEqual(mapa.fks_ddl(d), {("x", "b"), ("x", "c")})
        self.assertTrue(mapa._fk_destino(d, "x.c"))
        self.assertFalse(mapa._fk_destino(d, "x.a"))
        # drop de FK inexistente não tira outra
        self.assertEqual(mapa.fks_ddl(self.ddl("ALTER TABLE x DROP FOREIGN KEY IF EXISTS fk_outra;")),
                         {("x", "a"), ("x", "b")})

    def test_tabela_derrubada(self):
        self.assertEqual(mapa.fks_ddl(self.ddl(drop_table=True)), set())
        self.assertFalse(mapa._fk_destino(self.ddl(drop_table=True), "x.a"))


if __name__ == "__main__":
    unittest.main()
