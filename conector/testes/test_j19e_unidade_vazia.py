"""Rodada J (J-19e, decisão 147): item de dispensação migrado com a unidade de estoque vazia na origem entra com a
unidade nula e sem código informado (só no migrado); o registro novo continua exigindo a unidade; o motor não presume
unidade (teste de comportamento da J-19a, `test_unidade_vazia_sem_codigo_informado`)."""
import os
import unittest
from pathlib import Path

MIG = "db/migracoes/11_SUP/99zy_j19e_dispensacao_unidade_vazia_migrada_tabelas.sql"
NO_CONTAINER = os.path.exists("/.dockerenv")


class MigracaoTexto(unittest.TestCase):
    def test_check_so_no_migrado(self):
        arq = next(p for p in (Path(__file__).resolve().parents[2] / MIG, Path("/app") / MIG) if p.is_file())
        sql = arq.read_text(encoding="utf-8")
        self.assertIn("CHECK (unidade_medida_id IS NOT NULL OR origem = 'migracao')", sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_dispensacao_item_unidade_migrada", sql)

    def test_ordem_depois_da_j19a(self):
        self.assertGreater(Path(MIG).name, "99zw_j19a_dispensacao_migrada_sem_vinculo_tabelas.sql")


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoJ19e(unittest.TestCase):
    BANCO = "j19e_unidade_vazia_teste"

    def test_unidade_vazia_so_no_migrado_e_aplicada_duas_vezes(self):
        import pymysql
        from sante_conector import banco
        try:
            from testes import apoio_migracao
        except ImportError:
            import apoio_migracao
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                apoio_migracao.montar(c, self.BANCO, ["dispensacao_item"], alvo=(MIG,))

                def item(seq, um, inf, origem):
                    c.execute("INSERT INTO dispensacao_item (dispensacao_id, sequencia, prescricao_item_id, insumo_id,"
                              " unidade_medida_id, unidade_medida_informada, quantidade, origem, criado_em)"
                              " VALUES (1, %s, 1, 1, %s, %s, 1, %s, UTC_TIMESTAMP(3))", (seq, um, inf, origem))
                item(1, None, None, "migracao")  # unidade vazia na origem
                item(2, None, "ZZ9", "migracao")  # código inexistente (J-19a)
                item(3, 5, None, "sistema")
                for f in (lambda: item(4, None, None, "sistema"), lambda: item(5, 5, "ZZ9", "sistema")):
                    with self.assertRaises(pymysql.err.OperationalError) as e:
                        f()
                    self.assertEqual(e.exception.args[0], 4025)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
