"""Pré-conferência (L0): DDL despido, valor ausente e classificação (funções puras, dados falsos)."""
import datetime
import unittest

from sante_conector import pre_conferencia as pc

DDL = """CREATE TABLE `exame` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `codigo` varchar(20) NOT NULL,
  `dados` longtext DEFAULT NULL CHECK (json_valid(`dados`)),
  `pai_id` bigint(20) unsigned NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_exame_codigo` (`codigo`),
  KEY `ix_exame_pai` (`pai_id`),
  CONSTRAINT `fk_exame_pai` FOREIGN KEY (`pai_id`) REFERENCES `pai` (`id`),
  CONSTRAINT `ck_exame_codigo` CHECK (`codigo` <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""


class Despir(unittest.TestCase):
    def test_sem_restricoes(self):
        d = pc.despir_ddl(DDL, "exame")
        for x in ("NOT NULL", "CONSTRAINT", "FOREIGN KEY", "CHECK", "UNIQUE"):
            self.assertNotIn(x, d)
        self.assertIn("KEY `uq_exame_codigo` (`codigo`)", d)
        self.assertIn("PRIMARY KEY (`id`)", d)
        self.assertIn("KEY `ix_exame_pai` (`pai_id`)\n) ENGINE", d)  # sem vírgula sobrando


class Ausente(unittest.TestCase):
    def test_valores(self):
        for v in (None, "", "  ", b"", b" \x00", datetime.date(1899, 12, 30), datetime.datetime(1700, 1, 1)):
            self.assertTrue(pc.ausente(v), v)
        for v in ("x", 0, b"a", datetime.date(2020, 1, 1)):
            self.assertFalse(pc.ausente(v), v)


class Classe(unittest.TestCase):
    def test_a_so_com_prova_completa(self):
        self.assertEqual(pc.classificar("not_null:x", 5, 5, False, None, False)[0], "a")
        self.assertEqual(pc.classificar("not_null:x", 5, 4, False, None, False)[0], "c")
        self.assertEqual(pc.classificar("not_null:x", 5, 0, True, None, False)[0], "c")
        self.assertEqual(pc.classificar("motor:obrigatorio_ausente", 3, 3, False, None, False)[0], "a")

    def test_cascata(self):
        self.assertEqual(pc.classificar("motor:pai_pendente", 9, 0, False, "PAI (c)", False)[0], "b")
        self.assertEqual(pc.classificar("motor:pai_pendente", 9, 0, False, None, False)[0], "b_sem_raiz")
        self.assertEqual(pc.classificar("fk:fk_x", 9, 0, True, None, True)[0], "nao_avaliavel")

    def test_resto(self):
        for r in ("check:ck_x", "unique:uq_x", "fk:fk_x", "motor:1062"):
            self.assertEqual(pc.classificar(r, 2, 0, True, None, False)[0], "c")


if __name__ == "__main__":
    unittest.main()
