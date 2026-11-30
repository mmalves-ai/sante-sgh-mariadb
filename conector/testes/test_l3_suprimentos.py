"""Rodada L (L3), recusas da cauda de suprimentos e faturamento, pelo comportamento e com dados falsos:
- dispensação: o REG é o da internação (atendimento pela internação, o cadastro de atendimentos como concorrente) e o
  paciente sem chave vem da internação ou do atendimento do REG;
- solicitação de limpeza sem tipo, conta externa sem convênio, sem baixa ou sem competência e auditoria sem data
  entram nulas só no migrado, com o aviso (migrações 09_HOT/99zv_l3 e 12_FAT/99zv_l3, aplicadas duas vezes); o
  registro novo continua recusado (4025)."""
import os
import unittest

from sante_conector import carga_mapa, mapa

NO_CONTAINER = os.path.isdir("/app/sante_conector")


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
                ("FCCTAEXT", "conta_hospitalar", "fonte_pagadora_id", "fonte_pagadora_nao_informada"),
                ("FCCTAEXT", "conta_hospitalar", "inicio_em", "inicio_conta_nao_informado"),
                ("FCCTAEXT", "conta_hospitalar", "competencia", "competencia_nao_informada"),
                ("FCCTAAUD", "auditoria_conta", "iniciada_em", "data_auditoria_nao_informada"),
                ("FCCTAAUD", "auditoria_conta_versao", "ocorrido_em", "data_auditoria_nao_informada")):
            cs = self.col(t, dt, dc)
            self.assertEqual(cs[-1].get("pendencia_se_nulo"), regra, (t, dc))
        fp = self.col("FCCTAEXT", "conta_hospitalar", "fonte_pagadora_id")
        self.assertEqual([c["coluna"] for c in fp], ["CON", "REG_ATE"])  # o convênio do atendimento, 2ª fonte


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigradoSemDado(unittest.TestCase):
    BANCO = "l3_suprimentos_teste"
    CASOS = (("solicitacao_limpeza", ("modalidade_limpeza_id",), "ck_solicitacao_limpeza_modalidade_migrada"),
             ("conta_hospitalar", ("fonte_pagadora_id", "competencia", "inicio_em"), "ck_conta_hospitalar_dado_migrado"),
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
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                for t, nulas, ck in self.CASOS:
                    c.execute(conferencia._sem_fk(ddl[t]["create"]))
                    for _ in range(2):  # idempotente
                        for a in ddl[t]["alter"]:
                            if "FOREIGN KEY" not in a:
                                c.execute(a)
                    # só a trava da L3 e a da origem ficam: as outras CHECK não interessam ao dado falso
                    c.execute("SELECT CONSTRAINT_NAME FROM information_schema.CHECK_CONSTRAINTS WHERE"
                              " CONSTRAINT_SCHEMA=%s AND TABLE_NAME=%s", (self.BANCO, t))
                    for (n,) in c.fetchall():
                        if n not in (ck, "ck_%s_origem" % t):
                            c.execute("ALTER TABLE `%s` DROP CONSTRAINT `%s`" % (t, n))
                    c.execute("SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE FROM information_schema.COLUMNS WHERE"
                              " TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_DEFAULT IS NULL AND EXTRA NOT LIKE"
                              " '%%auto_increment%%' AND EXTRA NOT LIKE '%%GENERATED%%'", (self.BANCO, t))
                    info = c.fetchall()
                    for n in nulas:
                        self.assertIn((n, "YES"), [(x[0], x[2]) for x in info], (t, n))
                    obrig = [(x[0], self._falso(x[1])) for x in info if x[2] == "NO"]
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
