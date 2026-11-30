"""Recusas fase 3, rodada F (C1, suprimentos), com dados 100% falsos.

- pedido de compra migrado sem homologação (a origem só traz a data sentinela) e sem fornecedor: decisão 72, a coluna
  nula só no registro migrado (`99zx_pedido_compra_migrado_tabelas.sql`); o pedido novo continua com a regra;
- unidade do item do pedido, da nota de entrada e do movimento de estoque: a unidade de estoque que o insumo GRAVOU no
  destino (`ref:GEITENS@estoque_unidade_medida_id`), não a UNI_ARM crua (sem par exato no cadastro de unidades);
- grupo 0 do insumo: o grupo de chave 0 existe na origem e é carregado (`zero_e_chave`)."""
import os
import unittest

from sante_conector import carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa")
REL = ("db", "migracoes", "11_SUP", "99zx_pedido_compra_migrado_tabelas.sql")
UNIDADES = {("GELANPED", "pedido_compra_item.unidade_medida_id"), ("GELANPAC", "movimento_estoque.unidade_medida_id"),
            ("GELANNFS", "nota_entrada_item.unidade_medida_id"), ("GELANNFS", "movimento_estoque.unidade_medida_id")}


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


NO_CONTAINER = os.path.exists("/opt/firebird/bin/isql") and _mariadb()


class Mapa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = mapa.ler_colunas_declaradas(DECL)

    def test_unidade_e_a_do_insumo_gravado(self):
        achadas = {(c["tabela"], c["destino"]): c for c in self.cols if (c["tabela"], c["destino"]) in UNIDADES}
        self.assertEqual(set(achadas), UNIDADES)
        for c in achadas.values():
            self.assertEqual(c["coluna"], "ITEM")
            self.assertIn("ref:GEITENS@estoque_unidade_medida_id", c["via"].split(";"))
            self.assertNotIn("UNI_ARM", c["via"])

    def test_plano_copia_a_coluna_do_destino(self):
        plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"GELANPAC", "GELANNFS"})}
        for t, d in (("GELANPAC", "movimento_estoque"), ("GELANNFS", "nota_entrada_item"), ("GELANNFS", "movimento_estoque")):
            (c,) = [c for c in plano[t]["colunas"][d] if c["destino"] == "unidade_medida_id"]
            self.assertEqual(c["passos"][-1].get("coluna_destino"), "estoque_unidade_medida_id", (t, d))
            self.assertEqual(c["passos"][0]["tabela"], "GEITENS")

    def test_grupo_zero_liga_ao_grupo_zero(self):
        (c,) = [c for c in self.cols if c["tabela"] == "GEITENS" and c["destino"] == "insumo.grupo_insumo_id"]
        self.assertEqual(set(c["via"].split(";")), {"ref:GEGRUPOS", "zero_e_chave"})


class Migracao(unittest.TestCase):
    def sql(self):
        arq = next((x for x in (os.path.join(os.path.dirname(__file__), "..", *REL),
                                os.path.join(os.path.dirname(__file__), "..", "..", *REL)) if os.path.exists(x)), "")
        if not arq:
            self.skipTest("DDL não montado")
        return open(arq, encoding="utf-8").read()

    def test_relaxa_so_no_migrado(self):
        s = self.sql()
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_pedido_compra_aprovacao", s)
        self.assertIn("OR aprovado_em IS NOT NULL OR origem = 'migracao')", s)
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_pedido_compra_fornecedor", s)
        self.assertIn("situacao IN ('rascunho','em_cotacao','cancelado') OR origem = 'migracao')", s)


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class PedidoMigradoEntra(unittest.TestCase):
    BANCO = "f_c1_pedido_migrado_teste"

    def test_encerrado_sem_homologacao_nem_fornecedor_so_no_migrado(self):
        import pymysql
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                c.execute(conferencia._sem_fk(ddl["pedido_compra"]["create"]))
                for a in ddl["pedido_compra"]["alter"]:
                    if "FOREIGN KEY" not in a:
                        c.execute(a)
                for a in ddl["pedido_compra"]["alter"]:  # idempotente: a migração aplicada de novo
                    if "DROP CONSTRAINT IF EXISTS ck_pedido_compra_" in a or "OR origem = 'migracao')" in a:
                        c.execute(a)
                ins = ("INSERT INTO pedido_compra (estabelecimento_id, ano, numero, empresa_fornecedora_id, centro_custo_id,"
                       " data_pedido, situacao, aprovado_em, origem, criado_em) VALUES (1, 2024, %s, NULL, 1,"
                       " '2024-03-01', %s, NULL, %s, UTC_TIMESTAMP(3))")
                for n, sit in enumerate(("encerrado", "parcialmente_recebido", "aguardando_aprovacao"), 1):
                    c.execute(ins, (n, sit, "migracao"))
                for n, sit in enumerate(("encerrado", "aguardando_aprovacao"), 10):
                    with self.assertRaises(pymysql.err.OperationalError) as e:
                        c.execute(ins, (n, sit, "sistema"))
                    self.assertEqual(e.exception.args[0], 4025)
                c.execute("SELECT COUNT(*) FROM pedido_compra WHERE origem='migracao'")
                self.assertEqual(c.fetchone()[0], 3)
                # rodada G (G1-6, decisão 83): item sem produto nem serviço só no migrado
                c.execute(conferencia._sem_fk(ddl["pedido_compra_item"]["create"]))
                for _ in range(2):  # idempotente
                    for a in ddl["pedido_compra_item"]["alter"]:
                        if "FOREIGN KEY" not in a:
                            c.execute(a)
                it = ("INSERT INTO pedido_compra_item (pedido_compra_id, sequencia, insumo_id, servico_contratavel_id,"
                      " quantidade, valor_unitario, origem, criado_em) VALUES (1, %s, NULL, NULL, 1, 0, %s,"
                      " UTC_TIMESTAMP(3))")
                c.execute(it, (1, "migracao"))
                with self.assertRaises(pymysql.err.OperationalError) as e:
                    c.execute(it, (2, "sistema"))
                self.assertEqual(e.exception.args[0], 4025)
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
