"""Rodada K (decisão do orquestrador, 30/11): migrações 02_ADM/99zw_k (preferência de setor com login em branco: nível
usuário sem usuário, só no migrado) e 12_FAT/99zw_k (incidência do eSocial e integração contábil com evento inexistente
na origem: evento nulo, só no migrado). No banco de teste: aplicadas duas vezes (idempotentes), o migrado entra e o
registro novo continua recusado (4025). Sem dado real."""
import os
import unittest

from sante_conector import mapa

NO_CONTAINER = os.path.isdir("/app/sante_conector")


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigradoSemDono(unittest.TestCase):
    BANCO = "k3_migrado_sem_dono_teste"

    def _tabela(self, c, ddl, t, conferencia):
        c.execute(conferencia._sem_fk(ddl[t]["create"]))
        for _ in range(2):  # idempotente
            for a in ddl[t]["alter"]:
                if "FOREIGN KEY" not in a:
                    c.execute(a)

    def test_migrado_entra_e_o_novo_recusa(self):
        import pymysql
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                for t in ("parametro_valor", "evento_repasse_incidencia", "evento_repasse_contabil"):
                    self._tabela(c, ddl, t, conferencia)
                pv = ("INSERT INTO parametro_valor (parametro_definicao_id, nivel, usuario_id, valor, vigencia_inicio,"
                      " origem, criado_em) VALUES (%s, 'usuario', NULL, '{}', '2020-01-01', %s, UTC_TIMESTAMP(3))")
                c.execute(pv, (1, "migracao"))
                with self.assertRaises(pymysql.err.OperationalError) as e:
                    c.execute(pv, (2, "sistema"))
                self.assertEqual(e.exception.args[0], 4025)
                for t, extra in (("evento_repasse_incidencia", ", natureza_rubrica_id"), ("evento_repasse_contabil", ", natureza_financeira_id")):
                    ins = ("INSERT INTO %s (evento_repasse_id%s, vigencia_inicio, origem, criado_em) VALUES (NULL%s,"
                           " '2020-01-01', %%s, UTC_TIMESTAMP(3))" % (t, extra, ", 1" if extra else ""))
                    c.execute(ins, ("migracao",))
                    with self.assertRaises(pymysql.err.OperationalError) as e:
                        c.execute(ins, ("sistema",))
                    self.assertEqual(e.exception.args[0], 4025, t)
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
