"""Rodada L (L3), recusas da cauda de suprimentos e faturamento, pelo comportamento e com dados falsos:
- dispensação: o REG é o da internação (atendimento pela internação, o cadastro de atendimentos como concorrente) e o
  paciente sem chave vem da internação ou do atendimento do REG;
- solicitação de limpeza sem tipo, conta externa sem convênio, sem baixa ou sem competência e auditoria sem data
  entram nulas só no migrado, com o aviso (migrações 09_HOT/99zv_l3 e 12_FAT/99zv_l3, aplicadas duas vezes); o
  registro novo continua recusado (4025)."""
import os
import unittest

from sante_conector import carga_mapa, mapa
from testes import apoio_migracao

NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG_L3 = ("db/migracoes/09_HOT/99zv_l3_limpeza_modalidade_migrada_tabelas.sql",
          "db/migracoes/12_FAT/99zv_l3_conta_auditoria_sem_dado_migrada_tabelas.sql",
          "db/migracoes/12_FAT/99zv_l3b_conta_fonte_pagadora_obrigatoria_tabelas.sql")


def _plano(tabs):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(tabs))}


class Mapa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano({"GECADDISPENSACAO", "CHSOLICITLIMP", "FCCTAEXT", "FCCTAAUD", "RICADINT", "RECADATE",
                            "RICADPAC", "ATCABECATEND", "TBCONVEN", "CHTPLIMPEZA"})

    def col(self, t, dt, dc):
        return [c for c in self.plano[t]["colunas"][dt] if c["destino"] == dc]

    def test_dispensacao_pela_internacao(self):
        cs = self.col("GECADDISPENSACAO", "dispensacao", "atendimento_id")
        self.assertEqual(len(cs), 2)
        self.assertFalse(cs[0].get("concorrente"))
        self.assertIn("RICADINT", repr(cs[0]))
        self.assertTrue(cs[1].get("concorrente"))
        ps = self.col("GECADDISPENSACAO", "dispensacao", "paciente_id")
        self.assertEqual([c["coluna"] for c in ps], ["ID_RICADPAC", "REG", "REG"])
        self.assertIn("RICADINT", repr(ps[1]))
        self.assertIn("RECADATE", repr(ps[2]))

    def test_nulo_so_no_migrado_deixa_o_aviso(self):
        for t, dt, dc, regra in (
                ("CHSOLICITLIMP", "solicitacao_limpeza", "modalidade_limpeza_id", "modalidade_limpeza_nao_informada"),
                ("FCCTAEXT", "conta_hospitalar", "inicio_em", "inicio_conta_nao_informado"),
                ("FCCTAEXT", "conta_hospitalar", "competencia", "competencia_nao_informada"),
                ("FCCTAAUD", "auditoria_conta", "iniciada_em", "data_auditoria_nao_informada"),
                ("FCCTAAUD", "auditoria_conta_versao", "ocorrido_em", "data_auditoria_nao_informada")):
            cs = self.col(t, dt, dc)
            self.assertEqual(cs[-1].get("pendencia_se_nulo"), regra, (t, dc))
        fp = self.col("FCCTAEXT", "conta_hospitalar", "fonte_pagadora_id")
        # L'3 (G1): CON=0 é o convênio de chave 0 (zero_e_chave); a fonte não fica nula (test_l3b_conta_convenio_zero)
        self.assertEqual([c["coluna"] for c in fp], ["CON"])
        self.assertTrue(fp[0].get("zero_e_chave"))


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class Reaplicacao(unittest.TestCase):
    """R''-8 (L'''1): o que o teste com banco não reaplica (FK, ALTER de tabela fora do teste, instrução que não é
    ALTER) é conferido pelo texto em apoio_migracao.montar; aqui, o próprio conferidor."""

    def test_todas_as_migracoes_da_cauda_reaplicaveis(self):
        r = apoio_migracao.raiz()
        arqs = sorted(str(p.relative_to(r)) for p in (r / "db" / "migracoes").glob("*/99z*_tabelas.sql"))
        self.assertGreater(len(arqs), 50)
        self.assertEqual([x for a in arqs for x in apoio_migracao.nao_reaplicaveis(a)], [])

    def test_o_conferidor_acusa_o_que_nao_reaplica(self):
        ruins = ("ALTER TABLE t ADD CONSTRAINT fk_t_p FOREIGN KEY (p_id) REFERENCES p (id);",
                 "ALTER TABLE t ADD COLUMN x INT NULL;",
                 "ALTER TABLE t ADD CONSTRAINT ck_t CHECK (x > 0);",
                 "INSERT INTO t (codigo) VALUES ('a');",
                 "CREATE TABLE t (id INT);")
        for sql in ruins:
            self.assertEqual(len(apoio_migracao.nao_reaplicaveis("x.sql", sql)), 1, sql)
        bons = ("ALTER TABLE t DROP FOREIGN KEY IF EXISTS fk_t_p;\n"
                "ALTER TABLE t ADD CONSTRAINT fk_t_p FOREIGN KEY (p_id) REFERENCES p (id) ON DELETE RESTRICT;\n"
                "ALTER TABLE t ADD COLUMN IF NOT EXISTS x INT NULL, MODIFY COLUMN y INT NULL COMMENT 'a;b',\n"
                "  DROP CONSTRAINT IF EXISTS ck_t;\nALTER TABLE t ADD CONSTRAINT ck_t CHECK (x > 0);\n"
                "-- comentário; com ponto e vírgula\n"
                "INSERT INTO t (codigo) SELECT 'a' WHERE NOT EXISTS (SELECT 1 FROM t WHERE codigo = 'a');\n"
                "INSERT INTO t (codigo) VALUES ('b') ON DUPLICATE KEY UPDATE codigo = codigo;\n"
                "CREATE TABLE IF NOT EXISTS u (id INT);\nUPDATE t SET x = 1 WHERE x IS NULL;")
        self.assertEqual(apoio_migracao.nao_reaplicaveis("x.sql", bons), [])


class MigradoSemDado(unittest.TestCase):
    BANCO = "l3_suprimentos_teste"
    CASOS = (("solicitacao_limpeza", ("modalidade_limpeza_id",), "ck_solicitacao_limpeza_modalidade_migrada"),
             ("conta_hospitalar", ("competencia", "inicio_em"), "ck_conta_hospitalar_dado_migrado"),
             ("auditoria_conta", ("iniciada_em",), "ck_auditoria_conta_inicio_migrado"),
             ("auditoria_conta_versao", ("ocorrido_em",), "ck_auditoria_conta_versao_momento_migrado"))

    @staticmethod
    def _falso(tipo):
        t = tipo.lower()
        if t.startswith(("datetime", "timestamp")):
            return "2020-01-01 00:00:00"
        if t.startswith("date"):
            return "2020-01-01"
        if t.startswith("time"):
            return "00:00:00"
        if any(t.startswith(x) for x in ("int", "bigint", "smallint", "tinyint", "mediumint", "decimal", "double", "float")):
            return 1
        if t.startswith("json") or "longtext" in t:
            return "{}"
        return "x"

    def test_migrado_entra_e_o_novo_recusa(self):
        import pymysql
        from sante_conector import banco
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                # na ordem do instalador; as migrações da L3 reaplicadas (idempotentes)
                apoio_migracao.montar(c, self.BANCO, [t for t, _, _ in self.CASOS], alvo=MIG_L3)
                for t, nulas, ck in self.CASOS:
                    # só a trava da L3 e a da origem ficam: as outras CHECK não interessam ao dado falso
                    for n in apoio_migracao.travas_de_tabela(c, self.BANCO, t):
                        if n not in (ck, "ck_%s_origem" % t):
                            c.execute("ALTER TABLE `%s` DROP CONSTRAINT `%s`" % (t, n))
                    # a coluna que passa a aceitar nulo tem COLUMN_DEFAULT 'NULL' (texto) no MariaDB: a conferência
                    # da nulidade olha todas as colunas, e o dado falso só as obrigatórias sem valor padrão
                    c.execute("SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT FROM information_schema.COLUMNS"
                              " WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND EXTRA NOT LIKE '%%auto_increment%%'"
                              " AND EXTRA NOT LIKE '%%GENERATED%%'", (self.BANCO, t))
                    info = c.fetchall()
                    for n in nulas:
                        self.assertIn((n, "YES"), [(x[0], x[2]) for x in info], (t, n))
                    if t == "conta_hospitalar":  # L'''1 (Rq1-7): a 99zv_l3b devolve a fonte a obrigatória
                        self.assertIn(("fonte_pagadora_id", "NO"), [(x[0], x[2]) for x in info])
                    obrig = [(x[0], self._falso(x[1])) for x in info if x[2] == "NO" and x[3] is None]
                    for n in nulas:  # uma coluna nula por vez, e todas juntas
                        cols = [k for k, _ in obrig] + ["origem"]
                        ins = "INSERT INTO `%s` (%s) VALUES (%s)" % (t, ", ".join("`%s`" % k for k in cols),
                                                                    ", ".join(["%s"] * len(cols)))
                        c.execute(ins, [v for _, v in obrig] + ["migracao"])
                        c.execute("DELETE FROM `%s`" % t)
                        with self.assertRaises(pymysql.err.OperationalError) as e:
                            c.execute(ins, [v for _, v in obrig] + ["sistema"])
                        self.assertEqual(e.exception.args[0], 4025, (t, n))
                        # preenchida, o registro novo entra
                        cols2 = cols[:-1] + list(nulas)
                        ins2 = "INSERT INTO `%s` (%s) VALUES (%s)" % (t, ", ".join("`%s`" % k for k in cols2),
                                                                     ", ".join(["%s"] * len(cols2)))
                        c.execute("SELECT COLUMN_NAME, COLUMN_TYPE FROM information_schema.COLUMNS WHERE"
                                  " TABLE_SCHEMA=%s AND TABLE_NAME=%s", (self.BANCO, t))
                        tipos = dict(c.fetchall())
                        c.execute(ins2, [v for _, v in obrig] + [self._falso(tipos[k]) for k in nulas])
                        c.execute("DELETE FROM `%s`" % t)
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
