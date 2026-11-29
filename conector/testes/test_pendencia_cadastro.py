"""Decisão 77: a carga publica as pendências de cadastro (cns_invalido, cpf_invalido) no banco do cliente, em
`pendencia_cadastro_migracao`, com o id do destino pelo de-para. Só dados falsos (chaves sintéticas, sem documentos)."""
import inspect
import pathlib
import unittest

from sante_conector import controle, mapa, pendencia_cadastro as pc


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001
        return False


TEM_BANCO = _mariadb()
RAIZ = pathlib.Path("/app") if pathlib.Path("/app/db/migracoes").exists() else mapa.RAIZ


class SemBanco(unittest.TestCase):
    def test_lista_configuravel(self):
        self.assertEqual(pc.regras({}), ("cns_invalido", "cpf_invalido"))
        self.assertEqual(pc.regras({"CONECTOR_REGRAS_PENDENCIA_CADASTRO": "cpf_invalido, x_y"}), ("cpf_invalido", "x_y"))
        with self.assertRaises(ValueError):
            pc.regras({"CONECTOR_REGRAS_PENDENCIA_CADASTRO": "a;DROP"})

    def test_nunca_apaga_nem_grava_coluna_gerada(self):
        src = inspect.getsource(pc).upper()
        self.assertNotIn("DELETE", src)
        self.assertNotIn("PACIENTE_ID", src)


@unittest.skipUnless(TEM_BANCO, "precisa do MariaDB da rede interna")
class Publicacao(unittest.TestCase):
    COD = "pq_pendcad"

    def setUp(self):
        from sante_conector import banco
        self.root = banco.conectar(None, multi=True)
        self.cli, self.ctl = "cliente_" + self.COD, controle.nome_ctl(self.COD)
        with self.root.cursor() as c:
            for b in (self.cli, self.ctl):
                c.execute("DROP DATABASE IF EXISTS `%s`" % b)
            c.execute("CREATE DATABASE `%s`" % self.cli)
        controle.preparar(self.root, self.COD, self.cli)
        ddl = (RAIZ / "db/migracoes/03_CAD").glob("99zx_pendencia_cadastro_migracao_tabelas.sql")
        self.cn = banco.conectar(self.cli, autocommit=False, multi=True)
        with self.cn.cursor() as c:
            c.execute(next(ddl).read_text(encoding="utf-8"))
            while c.nextset():
                pass
            # revisão W4R (2): o paciente do destino (só o id); 104 não existe no destino (recusado depois do de-para)
            c.execute("CREATE TABLE paciente (id BIGINT PRIMARY KEY)")
            c.executemany("INSERT INTO paciente (id) VALUES (%s)", [(101,), (102,), (103,)])
            # de-para: P1..P4 pacientes 101..104; U1 é usuário (fora da entidade); P5 sem destino (recusada)
            c.executemany("INSERT INTO `%s`.conector_origem (tabela_origem, chave_original, entidade_destino,"
                          " id_destino, hash_linha, imagem_id, criado_em) VALUES (%%s,%%s,%%s,%%s,"
                          " UNHEX(REPEAT('00',16)), 1, UTC_TIMESTAMP(3))" % self.ctl,
                          [("PACS", "P1", "paciente", 101), ("PACS", "P2", "paciente", 102),
                           ("PACS", "P3", "paciente", 103), ("PACS", "P4", "paciente", 104),
                           ("USRS", "U1", "usuario", 901), ("PACS", "P5", "paciente", None)])
        self.cn.commit()

    def tearDown(self):
        self.cn.close()
        with self.root.cursor() as c:
            for b in (self.cli, self.ctl):
                c.execute("DROP DATABASE IF EXISTS `%s`" % b)
        self.root.close()

    def _pend(self, eid, linhas, situacao="aberta", quando="UTC_TIMESTAMP(3)"):
        with self.cn.cursor() as c:
            c.executemany("INSERT INTO `%s`.pendencia (execucao_id, tabela_origem, chave_original, regra, gravidade,"
                          " situacao, criado_em) VALUES (%s,%%s,%%s,%%s,%%s,'%s',%s)" % (self.ctl, eid, situacao,
                                                                                        quando), linhas)
        self.cn.commit()

    def _pub(self, tabelas=None, lista=None):
        r = pc.publicar(self.cn, self.cli, self.ctl, tabelas, lista)
        self.cn.commit()
        return r

    def _linhas(self):
        with self.cn.cursor() as c:
            c.execute("SELECT regra, entidade, id_destino, paciente_id, gravidade, tabela_origem, chave_original,"
                      " situacao, motivo, resolvido_em IS NOT NULL, resolvido_por, versao"
                      " FROM pendencia_cadastro_migracao ORDER BY regra, id_destino")
            return c.fetchall()

    def _base(self):
        self._pend(1, [("PACS", "P1", "cns_invalido", "baixa"), ("PACS", "P2", "cpf_invalido", "media"),
                       ("PACS", "P2", "cns_invalido", "baixa"), ("PACS", "P3", "data_sentinela", "baixa"),
                       ("USRS", "U1", "cpf_invalido", "media"), ("PACS", "P5", "cpf_invalido", "media")])

    def test_insercao_so_regras_da_lista_e_so_paciente(self):
        self._base()
        r = self._pub()
        self.assertEqual(r["inseridas_ou_atualizadas"], 3)
        self.assertEqual([x[:8] for x in self._linhas()], [
            ("cns_invalido", "paciente", 101, 101, "baixa", "PACS", "P1", "aberta"),
            ("cns_invalido", "paciente", 102, 102, "baixa", "PACS", "P2", "aberta"),
            ("cpf_invalido", "paciente", 102, 102, "media", "PACS", "P2", "aberta")])
        # lista reduzida: só as regras dela
        with self.cn.cursor() as c:
            c.execute("TRUNCATE pendencia_cadastro_migracao")
        self.cn.commit()
        self._pub(lista=["cpf_invalido"])
        self.assertEqual([x[0] for x in self._linhas()], ["cpf_invalido"])

    def test_repeticao_idempotente_e_filtro_por_tabela(self):
        self._base()
        self.assertEqual(self._pub(tabelas=["OUTRA"])["inseridas_ou_atualizadas"], 0)
        self._pub(tabelas=["PACS"])
        antes = self._linhas()
        self._pend(2, [("PACS", "P1", "cns_invalido", "baixa")])  # mesma pendência reemitida noutra execução
        r = self._pub()
        self.assertEqual((r["inseridas_ou_atualizadas"], r["resolvidas"]), (0, 0))
        self.assertEqual(self._linhas(), antes)
        self.assertTrue(all(x[11] == 1 for x in antes))

    def test_nao_se_aplica_preservado(self):
        self._base()
        self._pub()
        with self.cn.cursor() as c:
            c.execute("UPDATE pendencia_cadastro_migracao SET situacao='nao_se_aplica', motivo='paciente sem CNS',"
                      " resolvido_em=UTC_TIMESTAMP(3), resolvido_por=7 WHERE regra='cns_invalido' AND id_destino=101")
        self.cn.commit()
        self._pend(2, [("PACS", "P1", "cns_invalido", "media")], quando="UTC_TIMESTAMP(3) + INTERVAL 1 MINUTE")
        self._pub()
        l = [x for x in self._linhas() if x[2] == 101][0]
        # revisão W4R (nit 5): a linha nao_se_aplica é do hospital: a carga não muda gravidade, rastreio nem versão
        self.assertEqual((l[4], l[7], l[8], l[9], l[10]), ("baixa", "nao_se_aplica", "paciente sem CNS", 1, 7))
        # nem a resolução pela carga a toca
        with self.cn.cursor() as c:
            c.execute("UPDATE `%s`.pendencia SET situacao='resolvida' WHERE chave_original='P1'" % self.ctl)
        self.cn.commit()
        self._pub()
        l = [x for x in self._linhas() if x[2] == 101][0]
        self.assertEqual((l[7], l[8], l[10]), ("nao_se_aplica", "paciente sem CNS", 7))

    def test_resolvida_pela_carga_e_nao_reaberta_sem_motivo(self):
        self._base()
        self._pub()
        # a execução 2 não repetiu a de P2/cpf: a cadeia a resolve (linha resolvida posterior)
        self._pend(2, [("PACS", "P2", "cpf_invalido", "media")], situacao="resolvida",
                   quando="UTC_TIMESTAMP(3) - INTERVAL 1 MINUTE")
        r = self._pub()
        self.assertEqual(r["resolvidas"], 1)
        l = [x for x in self._linhas() if x[0] == "cpf_invalido"][0]
        self.assertEqual((l[7], l[9], l[10]), ("resolvida", 1, None))
        # a mesma evidência antiga aberta de novo noutra execução anterior à resolução: não reabre
        self._pend(1, [("PACS", "P2", "cpf_invalido", "media")], quando="UTC_TIMESTAMP(3) - INTERVAL 1 HOUR")
        self._pend(3, [("PACS", "P2", "cpf_invalido", "media")], quando="UTC_TIMESTAMP(3) - INTERVAL 1 HOUR")
        self._pub()
        l = [x for x in self._linhas() if x[0] == "cpf_invalido"][0]
        self.assertEqual(l[7], "resolvida")
        # a origem voltou a trazer o problema depois da resolução: reabre
        self._pend(4, [("PACS", "P2", "cpf_invalido", "alta")], quando="UTC_TIMESTAMP(3) + INTERVAL 1 MINUTE")
        self._pub()
        l = [x for x in self._linhas() if x[0] == "cpf_invalido"][0]
        self.assertEqual((l[4], l[7], l[9], l[10]), ("alta", "aberta", 0, None))

    def test_paciente_ausente_no_destino_nao_derruba_as_outras(self):
        self._pend(1, [("PACS", "P4", "cns_invalido", "baixa"), ("PACS", "P1", "cns_invalido", "baixa")])
        r = self._pub()
        self.assertEqual(r["inseridas_ou_atualizadas"], 1)
        self.assertEqual([x[2] for x in self._linhas()], [101])

    def test_sem_tabela_no_cliente(self):
        with self.cn.cursor() as c:
            c.execute("DROP TABLE pendencia_cadastro_migracao")
        self.cn.commit()
        self.assertEqual(pc.publicar(self.cn, self.cli, self.ctl), {"ausente": True})


if __name__ == "__main__":
    unittest.main()
