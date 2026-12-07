"""Dono, 07/12/2026: o usuário migrado entra com a senha da origem (embrulhada em argon2id) e troca na entrada.

Dados SINTÉTICOS (senhas e sais inventados aqui). A parte pura (`decidir`, formatos) roda em qualquer lugar; a parte
com banco roda no container do conector (MariaDB da rede interna, argon2-cffi), num cliente descartável com o DDL do
modelo (db/migracoes, com os CHECKs da 99zx) e a base de controle real, e prova: a credencial entra embrulhada (nada
de SHA-1 solto), o embrulho confere o hex da origem, a segunda execução não repete nada, a troca na origem reembrulha,
a senha escolhida no sistema e a credencial excluída pelo cliente vencem, a origem sem senha (ou com senha que não vira
credencial) tira a linha da etapa, a troca sem data que decida é achada pelo resumo, a corrida com a senha provisória do
administrador não derruba a etapa e o histórico (do mapa) não é tocado."""
import datetime
import hashlib
import os
import unittest
import uuid

from sante_conector import senha_migrada as sm

CONTA = 99
D1 = datetime.datetime(2026, 5, 4, 10, 11, 12, 345678)
D2 = datetime.datetime(2026, 6, 1, 8, 0, 0)


def hexo(senha, sal):
    return hashlib.sha1((sal + senha).encode("cp1252")).hexdigest()


def cred(**k):
    base = dict(id=7, algoritmo=sm.ALGORITMO, senha_alterada_em=sm.ms(D1), excluido_em=None, alterado_por=None,
                versao=1, resumo_senha="$argon2id$guardado")
    base.update(k)
    return base


class Puro(unittest.TestCase):
    def test_formatos(self):
        h = "AB" * 20
        self.assertEqual(sm.hex_da_origem(h.encode() + b"  "), "ab" * 20)
        self.assertEqual(sm.hex_da_origem(b""), "")
        self.assertEqual(sm.hex_da_origem(None), "")
        self.assertIsNone(sm.hex_da_origem(b"xyz"))
        self.assertIsNone(sm.hex_da_origem("\xe9".encode("latin1") * 40))
        self.assertEqual(sm.sal_da_origem(b"Ab12\xe9\x00"), "Ab12é")
        self.assertEqual(sm.sal_da_origem(None), "")
        self.assertEqual(sm.ms(D1), datetime.datetime(2026, 5, 4, 10, 11, 12, 345000))
        self.assertEqual(sm.ms(datetime.date(2026, 5, 4)), datetime.datetime(2026, 5, 4))

    def test_decidir(self):
        h = hexo("x", "S")
        usuarios = {"ANA": 1, "BIA": 2, "CAIO": 3, "DUDA": 4, "EVA": 5, "FABI": 6, "GIL": 7, "HUGO": 8, "IVO": 9,
                    "JOAO": 10, "KIKO": 11, "LUIZ": 12, "MARI": 13, "NINA": 14, "OTO": 15}
        origem = {
            "ANA": (h.upper().encode(), b"S", True, D1),          # nova: grava
            "BIA": (h.encode(), b"S", True, D1),                   # da etapa, igual: nada
            "CAIO": (h.encode(), b"S", True, D2),                  # da etapa, origem mais nova: atualiza
            "DUDA": (None, None, True, D1),                        # da etapa, origem sem senha: remove
            "EVA": (h.encode(), b"S", True, D2),                   # do sistema: mantém
            "FABI": (h.encode(), b"S", True, D2),                  # excluída pelo cliente: mantém
            "GIL": (b"texto", None, False, D1),                    # legível na origem: pendência
            "HUGO": (b"curto", b"S", True, D1),                    # formato inválido: pendência
            "IVO": (None, None, False, None),                      # sem senha e sem credencial
            "JOAO": (h.encode(), b"S", True, D2),                  # alterada por outra conta: mantém
            "LUIZ": (b"texto", None, False, D2),                   # da etapa, origem passou a legível: pend. e remove
            "MARI": (h.encode(), b"S", True, datetime.date(2026, 5, 4)),  # só o dia, o mesmo da credencial: confere
            "NINA": (h.encode(), b"S", True, None),                # da etapa, sem data: confere
            "OTO": (h.encode(), b"S", True, datetime.date(2026, 6, 1)),   # só o dia, dia posterior: atualiza
            # KIKO fora da origem: sem senha
        }
        creds = {2: cred(id=12), 3: cred(id=13), 4: cred(id=14), 5: cred(id=15, algoritmo="argon2id"),
                 6: cred(id=16, excluido_em=D2), 10: cred(id=20, alterado_por=5), 12: cred(id=22),
                 13: cred(id=23), 14: cred(id=24), 15: cred(id=25)}
        ins, atu, rem, conf, pend, cont = sm.decidir(usuarios, origem, creds, CONTA)
        self.assertEqual(ins, [(1, h, "S", sm.ms(D1))])
        self.assertEqual(atu, [(13, 1, h, "S", D2), (25, 1, h, "S", datetime.datetime(2026, 6, 1))])
        self.assertEqual(rem, [(14, 1), (22, 1)])
        self.assertEqual(conf, [(23, 1, h, "S", datetime.datetime(2026, 5, 4), "$argon2id$guardado"),
                                (24, 1, h, "S", None, "$argon2id$guardado")])
        self.assertEqual(sorted(pend), [("GIL", "senha_legivel_na_origem", "media"),
                                        ("HUGO", "senha_hash_invalido", "media"),
                                        ("LUIZ", "senha_legivel_na_origem", "media")])
        self.assertEqual(cont, {"senha_gravada": 1, "senha_inalterada": 1, "senha_atualizada": 2, "senha_removida": 2,
                                "senha_do_sistema_mantida": 2, "senha_excluida_pelo_cliente": 1,
                                "sem_senha_origem": 2})

    def test_alterada_pela_conta_de_migracao_continua_da_etapa(self):
        self.assertTrue(sm.da_etapa(cred(alterado_por=CONTA), CONTA))
        self.assertFalse(sm.da_etapa(cred(alterado_por=CONTA + 1), CONTA))
        self.assertFalse(sm.da_etapa(cred(algoritmo="argon2id"), CONTA))


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001
        return False


def _argon2():
    try:
        import argon2  # noqa: F401
        return True
    except ImportError:
        return False


TABS = ("usuario", "credencial_usuario", "historico_senha")  # o histórico só para provar que não é tocado


class _Origem:
    def __init__(self, usuarios, historico):
        self.usuarios, self.historico = usuarios, historico

    def consultar(self, sql):
        if "FROM TBHISTSENHA" in sql:
            return [(u.encode("cp1252"), d) for u, d in self.historico]
        assert "FROM TBUSERS" in sql
        return [(n.encode("cp1252") + b"  ", None if s is None else s.encode("ascii"),
                 None if sal is None else sal.encode("cp1252"), cif, d) for n, s, sal, cif, d in self.usuarios]


@unittest.skipUnless(os.path.exists("/opt/firebird/bin/isql") and _mariadb() and _argon2(),
                     "só no container do conector, com o MariaDB da rede interna e o argon2")
class Banco(unittest.TestCase):
    def setUp(self):
        from sante_conector import banco, conferencia, controle, mapa
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        self.cod = "sm" + uuid.uuid4().hex[:8]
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
        for i, login in ((1, "ana.sint"), (2, "bia.sint"), (3, "caio.sint")):
            self.q("INSERT INTO usuario (id, login, nome, dispensa_cpf, situacao, origem, criado_em)"
                   " VALUES (%s,%s,%s,1,'ativo','migracao',NOW(3))", (i, login, login.upper()))
        for k, i in (("ANA", 1), ("BIA", 2), ("CAIO", 3)):
            self.q("INSERT INTO `%s`.conector_origem (tabela_origem, chave_original, entidade_destino, id_destino,"
                   " hash_linha, imagem_id, criado_em) VALUES ('TBUSERS',%%s,'usuario',%%s,%%s,1,NOW(3))" % self.ctl,
                   (k, i, b"\0" * 16))
        # o histórico migrado como o mapa grava hoje: o SHA-1 da origem solto
        self.q("INSERT INTO historico_senha (usuario_id, operacao, hash_senha, algoritmo, forma_troca, ocorrido_em,"
               " criado_em) VALUES (1,'alteracao',%s,'sha1_sal_externo','migracao',%s,NOW(3))",
               (hexo("velha", "SALANA"), D1))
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

    def test_embrulha_atualiza_e_respeita_o_sistema(self):
        from argon2 import PasswordHasher
        ph = PasswordHasher()
        origem = sm.ler_origem(_Origem(
            [("ANA", hexo("Senha#1", "SALANA").upper(), "SALANA", "T", datetime.date(2026, 5, 4)),
             ("BIA", hexo("Outra#2", "SALBIA"), "SALBIA", "T", None),
             ("CAIO", None, None, "F", None)],
            [("ANA", D1)]))
        self.assertEqual(origem["ANA"][3], sm.ms(D1))  # o histórico (com hora) vence a data da senha

        r1 = sm.executar(self.cc, self.ctl, origem=origem, execucao_id=1)
        self.assertEqual((r1["senha_gravada"], r1["sem_senha_origem"], r1["embrulhadas"]), (2, 1, 2), r1)
        linhas = self.q("SELECT usuario_id, algoritmo, resumo_senha, sal_origem, troca_obrigatoria, regravar_no_login,"
                        " origem FROM credencial_usuario ORDER BY usuario_id")
        self.assertEqual([(u, a, s, t, rg, o) for u, a, _, s, t, rg, o in linhas],
                         [(1, sm.ALGORITMO, "SALANA", 1, 1, "migracao"), (2, sm.ALGORITMO, "SALBIA", 1, 1, "migracao")])
        phc_ana = linhas[0][2]
        self.assertTrue(phc_ana.startswith("$argon2id$v=19$m=65536,t=3,p=1$"))
        self.assertTrue(ph.verify(phc_ana, hexo("Senha#1", "SALANA")))  # o embrulho do hex minúsculo
        # nenhum SHA-1 solto na credencial; o histórico é do mapa e fica como o mapa gravou (sem versão nova)
        self.assertEqual(self.q("SELECT COUNT(*) FROM credencial_usuario WHERE resumo_senha NOT LIKE '$argon2id$%%'")
                         [0][0], 0)
        self.assertEqual(self.q("SELECT algoritmo, versao, alterado_em FROM historico_senha"),
                         (("sha1_sal_externo", 1, None),))

        # idempotente: a BIA (sem data na origem) é conferida pelo resumo e fica igual
        r2 = sm.executar(self.cc, self.ctl, origem=origem, execucao_id=2)
        self.assertEqual((r2.get("senha_gravada"), r2["senha_inalterada"], r2["senha_conferida"],
                          r2.get("senha_atualizada")), (None, 2, 1, None), r2)

        # a BIA troca na origem sem data nem histórico: a data não decide, o resumo acha a troca
        origem_b = dict(origem, BIA=(hexo("Troca#9", "SALBIA").encode(), b"SALBIA", True, None))
        rb = sm.executar(self.cc, self.ctl, origem=origem_b, execucao_id=6)
        self.assertEqual((rb["senha_conferida"], rb["senha_atualizada"]), (1, 1), rb)
        bia = self.q("SELECT resumo_senha FROM credencial_usuario WHERE usuario_id=2")[0][0]
        self.assertTrue(ph.verify(bia, hexo("Troca#9", "SALBIA")))

        # a senha da ANA muda na origem (histórico novo); a BIA troca a senha no sistema
        self.q("UPDATE credencial_usuario SET algoritmo='argon2id', resumo_senha='$argon2id$x', regravar_no_login=0,"
               " sal_origem=NULL, origem='sistema', alterado_por=2, versao=versao+1 WHERE usuario_id=2")
        self.cc.commit()
        origem2 = sm.ler_origem(_Origem(
            [("ANA", hexo("Nova#3", "SALANA"), "SALANA", "T", datetime.date(2026, 6, 1)),
             ("BIA", hexo("Outra#2", "SALBIA"), "SALBIA", "T", D2), ("CAIO", None, None, "F", None)],
            [("ANA", D2)]))
        r3 = sm.executar(self.cc, self.ctl, origem=origem2, execucao_id=3)
        self.assertEqual((r3["senha_atualizada"], r3["senha_do_sistema_mantida"]), (1, 1), r3)
        ana = self.q("SELECT resumo_senha, versao, senha_alterada_em FROM credencial_usuario WHERE usuario_id=1")[0]
        self.assertTrue(ph.verify(ana[0], hexo("Nova#3", "SALANA")))
        self.assertEqual((ana[1], ana[2]), (2, D2))
        self.assertEqual(self.q("SELECT algoritmo FROM credencial_usuario WHERE usuario_id=2")[0][0], "argon2id")

        # a origem redefine a ANA (sem senha): a linha da etapa sai; a do sistema (BIA) fica
        origem3 = dict(origem2, ANA=(None, None, True, D2))
        r4 = sm.executar(self.cc, self.ctl, origem=origem3, execucao_id=4)
        self.assertEqual(r4["senha_removida"], 1, r4)
        self.assertEqual(self.q("SELECT usuario_id FROM credencial_usuario"), ((2,),))

    def test_origem_que_passa_a_legivel_tira_a_senha_antiga(self):
        h = hexo("Senha#1", "SALANA")
        o1 = {"ANA": (h.encode(), b"SALANA", True, D1)}
        sm.executar(self.cc, self.ctl, origem=o1, execucao_id=7)
        self.assertEqual(self.q("SELECT COUNT(*) FROM credencial_usuario")[0][0], 1)
        r = sm.executar(self.cc, self.ctl, origem={"ANA": (b"legivel", None, False, D2)}, execucao_id=8)
        self.assertEqual((r["senha_removida"], r["pendencias"]), (1, {"usuario:senha_legivel_na_origem:media": 1}), r)
        self.assertEqual(self.q("SELECT COUNT(*) FROM credencial_usuario")[0][0], 0)

    def test_corrida_com_a_senha_provisoria_do_administrador_nao_derruba_a_etapa(self):
        original = sm._embrulhar_todos

        def com_corrida(hexes):  # o administrador grava a senha provisória entre a leitura e o INSERT
            self.q("INSERT INTO credencial_usuario (usuario_id, algoritmo, resumo_senha, senha_alterada_em,"
                   " troca_obrigatoria, origem, criado_em) VALUES (1,'argon2id','$argon2id$prov',NOW(3),1,'sistema',"
                   "NOW(3))")
            return original(hexes)
        sm._embrulhar_todos = com_corrida
        try:
            r = sm.executar(self.cc, self.ctl, origem={"ANA": (hexo("S#1", "SALANA").encode(), b"SALANA", True, D1),
                                                       "BIA": (hexo("S#2", "SALBIA").encode(), b"SALBIA", True, D1)},
                            execucao_id=9)
        finally:
            sm._embrulhar_todos = original
        self.assertEqual((r["corrida_com_login"], r["embrulhadas"]), (1, 1), r)
        self.assertEqual(self.q("SELECT usuario_id, algoritmo FROM credencial_usuario ORDER BY usuario_id"),
                         ((1, "argon2id"), (2, sm.ALGORITMO)))

    def test_check_recusa_embrulhada_sem_troca_e_sal_em_outro_algoritmo(self):
        import pymysql
        with self.assertRaises(pymysql.err.OperationalError):
            self.q("INSERT INTO credencial_usuario (usuario_id, algoritmo, resumo_senha, senha_alterada_em,"
                   " troca_obrigatoria, regravar_no_login, criado_em) VALUES (1,%s,'$argon2id$x',NOW(3),0,1,NOW(3))",
                   (sm.ALGORITMO,))
        self.cc.rollback()
        with self.assertRaises(pymysql.err.OperationalError):
            self.q("INSERT INTO credencial_usuario (usuario_id, algoritmo, resumo_senha, sal_origem, senha_alterada_em,"
                   " criado_em) VALUES (1,'argon2id','$argon2id$x','S',NOW(3),NOW(3))")
        self.cc.rollback()

    def test_origem_ilegivel_vira_pendencia(self):
        r = sm.executar(self.cc, self.ctl, origem=None, execucao_id=5, origem_falhou=True)
        self.assertEqual(r["pendencias"], {"usuario:senha_origem_ilegivel:alta": 1})
        self.assertEqual(self.q("SELECT COUNT(*) FROM credencial_usuario")[0][0], 0)


if __name__ == "__main__":
    unittest.main()
