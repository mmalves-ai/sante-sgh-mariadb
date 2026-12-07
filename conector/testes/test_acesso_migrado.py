"""Dono, 07/12/2026: o usuário migrado entra vinculado ao estabelecimento e com o perfil do grupo da origem.

Dados SINTÉTICOS. A parte pura (`decidir`) roda em qualquer lugar; a parte com banco roda no container do conector
(MariaDB da rede interna), num cliente descartável com o DDL do modelo (db/migracoes, com os CHECKs) e a base de
controle real (`controle.preparar`), e prova: vínculo e perfil criados para todo migrado; a segunda execução não
repete nada; o grupo trocado na origem encerra a atribuição da etapa e abre a nova; a decisão do cliente (vínculo
encerrado, perfil atribuído na tela) vence; sem grupo e grupo não carregado viram pendência; a tela (mesmo filtro de
`fonte-propria.ts`) passa a listar os migrados."""
import os
import unittest
import uuid

from sante_conector import acesso_migrado as am

CONTA = 99


class Puro(unittest.TestCase):
    def test_principal_menor_chave(self):
        self.assertEqual(am.estab_principal([("10", 5), ("2", 7), ("1", None)]), 7)
        self.assertIsNone(am.estab_principal([]))

    def test_vincula_e_atribui_o_novo(self):
        a = am.decidir({"ANA": 1, "BIA": 2}, {"ANA": "MEDICOS", "BIA": ""}, {"MEDICOS": (40, True)}, {}, {}, CONTA)
        self.assertEqual(a["vincular"], [(1, True), (2, True)])
        self.assertEqual(a["atribuir"], [(1, 40)])
        self.assertEqual(a["pendencias"], [("BIA", "usuario_sem_grupo", "media")])

    def test_padrao_so_sem_outro_padrao(self):
        a = am.decidir({"ANA": 1}, {"ANA": ""}, {}, {1: [(None, True)]}, {}, CONTA)
        self.assertEqual(a["vincular"], [(1, False)])

    def test_vinculo_encerrado_pelo_cliente_nao_volta(self):
        a = am.decidir({"ANA": 1}, {"ANA": ""}, {}, {1: [(False, False)]}, {}, CONTA)
        self.assertEqual((a["vincular"], a["cont"]["vinculo_encerrado_pelo_cliente"]), ([], 1))

    def test_grupo_trocado_na_origem(self):
        a = am.decidir({"ANA": 1}, {"ANA": "ENF"}, {"MEDICOS": (40, True), "ENF": (41, True)}, {1: [(True, True)]},
                       {1: [(500, 40, True, CONTA, None, None)]}, CONTA)
        self.assertEqual((a["encerrar"], a["atribuir"], a["cont"]["perfil_trocado"]), ([500], [(1, 41)], 1))

    def test_perfil_do_cliente_vence(self):
        g = {"ENF": (41, True)}
        a = am.decidir({"ANA": 1}, {"ANA": "ENF"}, g, {1: [(True, True)]}, {1: [(500, 40, True, 7, None, None)]},
                       CONTA)
        self.assertEqual((a["encerrar"], a["atribuir"], a["cont"]["perfil_do_cliente_mantido"]), ([], [], 1))
        # encerrado ou excluído pelo cliente também não volta
        for x in ((500, 41, False, CONTA, 7, None), (500, 41, False, CONTA, None, 7)):
            a = am.decidir({"ANA": 1}, {"ANA": "ENF"}, g, {}, {1: [x]}, CONTA)
            self.assertEqual((a["atribuir"], a["cont"]["perfil_do_cliente_mantido"]), ([], 1))

    def test_correcao_no_lugar_pelo_cliente_vence(self):
        # revisão (alta): o modo `corrigir` do produto troca o perfil na mesma linha e mantém criado_por
        a = am.decidir({"ANA": 1}, {"ANA": "MEDICOS"}, {"MEDICOS": (40, True), "ENF": (41, True)},
                       {1: [(True, True)]}, {1: [(500, 41, True, CONTA, 7, None)]}, CONTA)
        self.assertEqual((a["encerrar"], a["atribuir"], a["cont"]["perfil_do_cliente_mantido"]), ([], [], 1))

    def test_grupo_volta_na_origem(self):
        # revisão (alta): a atribuição que a própria etapa encerrou não é decisão do cliente
        g = {"MEDICOS": (40, True)}
        for x in ((500, 40, False, CONTA, CONTA, None), (500, 40, False, CONTA, None, CONTA)):
            a = am.decidir({"ANA": 1}, {"ANA": "MEDICOS"}, g, {1: [(True, True)]}, {1: [x]}, CONTA)
            self.assertEqual((a["atribuir"], a["cont"]["perfil_reatribuido"]), ([(1, 40)], 1))

    def test_novo_ja_posto_pelo_cliente_encerra_o_antigo_da_etapa(self):
        a = am.decidir({"ANA": 1}, {"ANA": "ENF"}, {"MEDICOS": (40, True), "ENF": (41, True)}, {1: [(True, True)]},
                       {1: [(500, 40, True, CONTA, None, None), (501, 41, True, 7, None, None)]}, CONTA)
        self.assertEqual((a["encerrar"], a["atribuir"]), ([500], []))

    def test_sem_grupo_encerra_o_da_etapa(self):
        a = am.decidir({"ANA": 1}, {"ANA": ""}, {}, {1: [(True, True)]}, {1: [(500, 40, True, CONTA, None, None)]},
                       CONTA)
        self.assertEqual((a["encerrar"], a["pendencias"]), ([500], [("ANA", "usuario_sem_grupo", "media")]))

    def test_sem_grupo_com_perfil_do_cliente_sem_pendencia(self):
        # revisão (baixa): o cliente já atribuiu na tela; a pendência não se repete a cada Sincronizar
        a = am.decidir({"ANA": 1}, {"ANA": ""}, {}, {1: [(True, True)]}, {1: [(500, 40, True, 7, None, None)]},
                       CONTA)
        self.assertEqual((a["encerrar"], a["pendencias"]), ([], []))

    def test_grupo_nao_carregado_encerra_o_antigo_e_fora_da_origem(self):
        a = am.decidir({"ANA": 1, "BIA": 2}, {"ANA": "SUMIU"}, {}, {},
                       {1: [(500, 40, True, CONTA, None, None)]}, CONTA)
        self.assertEqual(a["pendencias"], [("ANA", "grupo_nao_carregado", "media")])
        self.assertEqual((a["encerrar"], a["atribuir"], a["cont"]["fora_da_origem"]), ([500], [], 1))

    def test_grupo_inativo_nao_atribui(self):
        # revisão (média): o produto recusa atribuir grupo inativo e o login o ignora
        a = am.decidir({"ANA": 1}, {"ANA": "VELHO"}, {"VELHO": (42, False)}, {}, {}, CONTA)
        self.assertEqual((a["atribuir"], a["pendencias"]), ([], [("ANA", "grupo_inativo", "media")]))

    def test_origem_sem_coluna_so_vincula(self):
        a = am.decidir({"ANA": 1}, None, {}, {}, {}, CONTA)
        self.assertEqual((a["vincular"], a["atribuir"], a["pendencias"]), ([(1, True)], [], []))


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001
        return False


TABS = ("estabelecimento", "usuario", "usuario_estabelecimento", "perfil_acesso", "usuario_perfil")

# o filtro da tela Usuários (apps/api/src/modulos/administracao/fonte-propria.ts, SQL_VINCULO)
TELA = ("SELECT COUNT(*) FROM usuario u WHERE u.excluido_em IS NULL AND EXISTS (SELECT 1 FROM usuario_estabelecimento"
        " ue WHERE ue.usuario_id = u.id AND ue.estabelecimento_id = %s AND ue.excluido_em IS NULL AND"
        " ue.vigencia_inicio <= CURRENT_DATE AND (ue.vigencia_fim IS NULL OR ue.vigencia_fim >= CURRENT_DATE))")


class _Origem:
    def __init__(self, linhas):
        self.linhas = linhas

    def consultar(self, sql):
        assert "FROM TBUSERS" in sql
        return [(n.encode("cp1252") + b"   ", None if g is None else g.encode("cp1252") + b"  ")
                for n, g in self.linhas]


@unittest.skipUnless(os.path.exists("/opt/firebird/bin/isql") and _mariadb(),
                     "só no container do conector, com o MariaDB da rede interna")
class Banco(unittest.TestCase):
    def setUp(self):
        from sante_conector import banco, conferencia, controle, mapa
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        self.cod = "acm" + uuid.uuid4().hex[:8]
        self.cli = "cliente_" + self.cod
        self.root = banco.conectar(None, multi=True)
        with self.root.cursor() as c:
            c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.cli)
        self.ctl = controle.preparar(self.root, self.cod, self.cli)
        self.root.select_db(self.cli)
        banco.aplicar_script(self.root, ";\n".join(
            [conferencia._sem_fk(ddl[t]["create"]).rstrip().rstrip(";") for t in TABS]
            + [a.rstrip().rstrip(";") for t in TABS for a in ddl[t]["alter"] if "FOREIGN KEY" not in a]) + ";")
        self.cc = banco.conectar(self.cli, autocommit=False)
        q = self.q
        q("INSERT INTO estabelecimento (id, codigo, nome_fantasia, razao_social, origem, criado_em)"
          " VALUES (3,'h1','HOSPITAL SINTETICO','HOSPITAL SINTETICO LTDA','migracao',NOW(3))")
        for i, cod, at in ((40, "MEDICOS", 1), (41, "ENFERMAGEM", 1), (42, "ANTIGO", 0)):
            q("INSERT INTO perfil_acesso (id, codigo, nome, ativo, origem, criado_em) VALUES (%s,%s,%s,%s,'migracao',"
              "NOW(3))", (i, cod, cod, at))
        for i, login in ((1, "ana.sint"), (2, "bia.sint"), (3, "caio.sint"), (4, "duda.sint")):
            q("INSERT INTO usuario (id, login, nome, dispensa_cpf, situacao, origem, criado_em)"
              " VALUES (%s,%s,%s,1,%s,'migracao',NOW(3))", (i, login, login.upper(), "inativo" if i == 4 else "ativo"))
        # usuário criado no produto (não migrado): a etapa não mexe nele
        q("INSERT INTO usuario (id, login, nome, dispensa_cpf, origem, criado_em) VALUES (9,'local','LOCAL',1,"
          "'sistema',NOW(3))")
        ori = [("TBHOSPIT", "1", "estabelecimento", 3), ("TBGRUUSU", "MEDICOS", "perfil_acesso", 40),
               ("TBGRUUSU", "ENFERMAGEM", "perfil_acesso", 41), ("TBGRUUSU", "ANTIGO", "perfil_acesso", 42),
               ("TBUSERS", "ANA", "usuario", 1),
               ("TBUSERS", "BIA", "usuario", 2), ("TBUSERS", "CAIO", "usuario", 3), ("TBUSERS", "DUDA", "usuario", 4),
               ("TBUSERS", "LIXO", "usuario", None)]
        for t, k, e, i in ori:
            q("INSERT INTO `%s`.conector_origem (tabela_origem, chave_original, entidade_destino, id_destino,"
              " hash_linha, imagem_id, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,1,NOW(3))" % self.ctl,
              (t, k, e, i, b"\0" * 16))
        self.cc.commit()

    def tearDown(self):
        self.cc.close()
        with self.root.cursor() as c:
            for b in (self.cli, self.ctl):
                c.execute("DROP DATABASE IF EXISTS `%s`" % b)
        self.root.close()

    def q(self, sql, args=()):
        with self.cc.cursor() as c:
            c.execute(sql, args)
            return c.fetchall()

    def pend(self, eid):
        return sorted((k, r, g) for k, r, g in self.q(
            "SELECT chave_original, regra, gravidade FROM `%s`.pendencia WHERE execucao_id=%%s" % self.ctl, (eid,)))

    def test_vincula_atribui_e_respeita_o_cliente(self):
        origem = am.ler_origem(_Origem([("ANA", "MEDICOS"), ("BIA", "ENFERMAGEM"), ("CAIO", ""),
                                        ("DUDA", "SUMIU")]))
        self.assertEqual(origem, {"ANA": "MEDICOS", "BIA": "ENFERMAGEM", "CAIO": "", "DUDA": "SUMIU"})
        self.assertEqual(self.q(TELA, (3,))[0][0], 0)  # o achado: ninguém na tela

        r1 = am.executar(self.cc, self.ctl, origem=origem, execucao_id=1)
        self.assertEqual((r1["usuarios_migrados"], r1["vinculos_criados"], r1["perfis_atribuidos"], r1["sem_grupo"],
                          r1["grupo_nao_carregado"], r1["sem_vinculo_vigente"], r1["sem_vinculo_falha"]),
                         (4, 4, 2, 1, 1, 0, 0), r1)
        self.assertEqual(self.q(TELA, (3,))[0][0], 4)  # os 4 migrados na tela; o usuário do produto não muda
        self.assertEqual(self.q("SELECT COUNT(*) FROM usuario_estabelecimento WHERE usuario_id=9")[0][0], 0)
        self.assertEqual(sorted(self.q("SELECT usuario_id, perfil_acesso_id, estabelecimento_id FROM usuario_perfil")),
                         [(1, 40, 3), (2, 41, 3)])
        self.assertEqual(self.q("SELECT COUNT(*) FROM usuario_estabelecimento WHERE padrao AND criado_por IS NOT NULL")
                         [0][0], 4)
        self.assertEqual(self.pend(1), [("CAIO", "usuario_sem_grupo", "media"), ("DUDA", "grupo_nao_carregado",
                                                                                  "media")])
        self.assertEqual(r1["pendencias"], {"usuario:usuario_sem_grupo:media": 1,
                                            "usuario:grupo_nao_carregado:media": 1})

        # segunda execução: nada novo
        r2 = am.executar(self.cc, self.ctl, origem=origem, execucao_id=2)
        self.assertEqual((r2["vinculos_criados"], r2["perfis_atribuidos"], r2["perfis_encerrados"],
                          r2["vinculo_existente"], r2["perfil_ja_atribuido"]), (0, 0, 0, 4, 2), r2)
        self.assertEqual(self.q("SELECT COUNT(*) FROM usuario_perfil")[0][0], 2)

        # o cliente encerra o vínculo de CAIO e põe BIA em MEDICOS pela tela; a origem troca ANA para ENFERMAGEM
        self.q("UPDATE usuario_estabelecimento SET vigencia_inicio = CURRENT_DATE - INTERVAL 10 DAY, vigencia_fim ="
               " CURRENT_DATE - INTERVAL 1 DAY WHERE usuario_id=3")
        self.q("UPDATE usuario_perfil SET vigencia_inicio = CURRENT_DATE - INTERVAL 10 DAY")
        self.q("UPDATE usuario_perfil SET vigencia_fim = CURRENT_DATE - INTERVAL 1 DAY WHERE usuario_id=2")
        self.q("INSERT INTO usuario_perfil (usuario_id, perfil_acesso_id, estabelecimento_id, vigencia_inicio,"
               " criado_em, criado_por) VALUES (2,40,3,CURRENT_DATE - INTERVAL 1 DAY,NOW(3),9)")
        self.cc.commit()
        origem["ANA"] = "ENFERMAGEM"
        r3 = am.executar(self.cc, self.ctl, origem=origem, execucao_id=3)
        self.assertEqual((r3["vinculos_criados"], r3["vinculo_encerrado_pelo_cliente"], r3["perfil_trocado"],
                          r3["perfil_do_cliente_mantido"], r3["sem_vinculo_vigente"], r3["sem_vinculo_falha"]),
                         (0, 1, 1, 1, 1, 0), r3)
        vig = ("excluido_em IS NULL AND vigencia_inicio <= CURRENT_DATE AND (vigencia_fim IS NULL OR vigencia_fim >="
               " CURRENT_DATE)")
        self.assertEqual(sorted(self.q("SELECT usuario_id, perfil_acesso_id FROM usuario_perfil WHERE " + vig)),
                         [(1, 41), (2, 40)])
        # a atribuição antiga de ANA ficou como histórico (encerrada ontem), não apagada
        self.assertEqual(self.q("SELECT COUNT(*) FROM usuario_perfil WHERE usuario_id=1 AND perfil_acesso_id=40 AND"
                                " vigencia_fim = CURRENT_DATE - INTERVAL 1 DAY AND excluido_em IS NULL")[0][0], 1)
        self.assertEqual(self.q(TELA, (3,))[0][0], 3)  # CAIO saiu por decisão do cliente
        self.assertNotIn("usuario:usuario_sem_vinculo:alta", r3["pendencias"])

        # a origem volta ANA para MEDICOS no mesmo dia em que a etapa a trocou: a linha de hoje sai, a antiga não volta
        origem["ANA"] = "MEDICOS"
        am.executar(self.cc, self.ctl, origem=origem, execucao_id=4)
        self.assertEqual(sorted(self.q("SELECT usuario_id, perfil_acesso_id FROM usuario_perfil WHERE " + vig)),
                         [(1, 40), (2, 40)])
        origem["ANA"] = "ENFERMAGEM"  # e de novo: a linha de hoje excluída é reativada (chave única com o início)
        am.executar(self.cc, self.ctl, origem=origem, execucao_id=5)
        self.assertEqual(sorted(self.q("SELECT usuario_id, perfil_acesso_id FROM usuario_perfil WHERE " + vig)),
                         [(1, 41), (2, 40)])

        # o cliente corrige no lugar (modo corrigir do produto: mesma linha, criado_por mantido) ANA para MEDICOS
        self.q("UPDATE usuario_perfil SET perfil_acesso_id = 40, alterado_por = 9 WHERE usuario_id = 1 AND"
               " perfil_acesso_id = 41 AND " + vig)
        self.cc.commit()
        r6 = am.executar(self.cc, self.ctl, origem=origem, execucao_id=6)
        self.assertEqual((r6["perfis_atribuidos"], r6["perfis_encerrados"]), (0, 0), r6)
        self.assertEqual(sorted(self.q("SELECT usuario_id, perfil_acesso_id FROM usuario_perfil WHERE " + vig)),
                         [(1, 40), (2, 40)])

        # grupo inativo na origem: nada atribuído, pendência
        origem["DUDA"] = "ANTIGO"
        r7 = am.executar(self.cc, self.ctl, origem=origem, execucao_id=7)
        self.assertEqual(r7["grupo_inativo"], 1)
        self.assertIn(("DUDA", "grupo_inativo", "media"), self.pend(7))
        self.assertEqual(self.q("SELECT COUNT(*) FROM usuario_perfil WHERE usuario_id = 4")[0][0], 0)

    def test_sem_origem_so_vincula_e_sem_estabelecimento_pendencia(self):
        r = am.executar(self.cc, self.ctl, origem=None, execucao_id=1)
        self.assertEqual((r["vinculos_criados"], r["perfis_atribuidos"], r["origem_ausente"]),
                         (4, 0, ["TBUSERS.GRUPO"]), r)
        self.q("UPDATE `%s`.conector_origem SET excluido_em = NOW(3) WHERE tabela_origem='TBHOSPIT'" % self.ctl)
        self.cc.commit()
        r = am.executar(self.cc, self.ctl, origem=None, execucao_id=2)
        self.assertTrue(r["sem_estabelecimento"])
        self.q("UPDATE `%s`.conector_origem SET excluido_em = NULL WHERE tabela_origem='TBHOSPIT'" % self.ctl)
        self.cc.commit()
        r = am.executar(self.cc, self.ctl, origem=None, execucao_id=3, origem_falhou=True)
        self.assertEqual(self.pend(3), [(None, "grupo_origem_ilegivel", "alta")])
        self.assertEqual(self.pend(2), [(None, "estabelecimento_indefinido", "critica")])
