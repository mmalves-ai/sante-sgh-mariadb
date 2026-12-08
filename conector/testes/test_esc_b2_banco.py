"""ESC-B2: o SQL do reparo do registro duplo e da retirada (exclusão lógica + controle) contra o MariaDB (só no
container do conector, com o MariaDB da rede interna; esquema temporário próprio, linhas SINTÉTICAS). Escrito, não
rodado no host."""
import unittest

from sante_conector import carga, carga_mapa

from testes.test_carga_mapa_r4 import _mariadb

BANCO, PRI, ALT = "esc_b2_teste", "prescricao_item_material", "protocolo_prescricao_item_componente"
P = {"tabela": "PRITENSGERAL", "destinos": [PRI, ALT], "chave": ["ID"],
     "opcoes": {PRI: {"senao_destino": {"destino": ALT, "coluna": "prescricao_item_id"}}}}


@unittest.skipUnless(_mariadb(), "só no container do conector, com o MariaDB da rede interna")
class RegistroDuploNoBanco(unittest.TestCase):
    def setUp(self):
        from sante_conector import banco
        self.cn = banco.conectar(None)
        with self.cn.cursor() as c:
            c.execute("DROP DATABASE IF EXISTS %s" % BANCO)
            c.execute("CREATE DATABASE %s" % BANCO)
            c.execute("USE %s" % BANCO)
            c.execute("CREATE TABLE conector_origem (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, tabela_origem"
                      " VARCHAR(63) NOT NULL, chave_original VARCHAR(500) NOT NULL, entidade_destino VARCHAR(64) NOT"
                      " NULL, id_destino BIGINT UNSIGNED NULL, hash_linha VARBINARY(32) NULL, excluido_em DATETIME(3)"
                      " NULL, alterado_em DATETIME(3) NULL, versao INT NOT NULL DEFAULT 1, UNIQUE KEY uq"
                      " (tabela_origem, chave_original), KEY ix (entidade_destino, id_destino))")
            for dt in (PRI, ALT):
                c.execute("CREATE TABLE `%s` (id BIGINT UNSIGNED PRIMARY KEY, excluido_em DATETIME(3) NULL,"
                          " alterado_em DATETIME(3) NULL, versao INT NOT NULL DEFAULT 1)" % dt)
                c.execute("INSERT INTO `%s` (id) VALUES (55), (56), (77), (78)" % dt)
            c.executemany("INSERT INTO conector_origem (tabela_origem, chave_original, entidade_destino, id_destino,"
                          " hash_linha) VALUES ('PRITENSGERAL', %s, %s, %s, 'h')",
                          [("1", PRI, 55), ("1/" + ALT, ALT, 77), ("2", PRI, 56), ("2/" + ALT, ALT, 78),
                           ("3", PRI, 57)])

    def tearDown(self):
        with self.cn.cursor() as c:
            c.execute("DROP DATABASE IF EXISTS %s" % BANCO)
        self.cn.close()

    def _motor(self):
        m = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        m.cr, m.ctl, m.cont, m.ent, m.usadas, m._fila, m._esvaziando = self.cn, BANCO, {}, {}, set(), [], False
        m.existente, m.info, m._excluidas, m._adiando, m.pend_ = {}, {}, {}, False, []
        m._zerar_filhos = lambda t, ks: 0
        m._pendencia = lambda t, k, r, g, *a, **kw: m.pend_.append(r)
        return m

    def _q(self, sql):
        with self.cn.cursor() as c:
            c.execute(sql)
            return c.fetchall()

    def test_reparo_idempotente(self):
        m = self._motor()
        self.assertEqual(m._reparar_registro_duplo(P, PRI), 2)
        self.assertEqual(self._q("SELECT chave_original FROM conector_origem WHERE hash_linha=%s ORDER BY 1"
                                 % self.cn.literal(carga.HASH_ZERO)), (("1",), ("2",)))
        self.assertEqual(m._reparar_registro_duplo(P, PRI), 0)

    def test_retiradas_caso_a_e_caso_b(self):
        m = self._motor()
        self.assertTrue(m._retirar_anterior("PRITENSGERAL", "1", ALT, PRI, 55, PRI))  # (a): sai o principal
        self.assertTrue(m._retirar_anterior("PRITENSGERAL", "2", ALT, ALT, 78, ALT))  # (b): sai o alternativo
        self.assertEqual(self._q("SELECT id, versao FROM `%s` WHERE excluido_em IS NOT NULL" % PRI), ((55, 2),))
        self.assertEqual(self._q("SELECT id, versao FROM `%s` WHERE excluido_em IS NOT NULL" % ALT), ((78, 2),))
        self.assertEqual(self._q("SELECT COUNT(*) FROM `%s`" % PRI)[0][0], 4)  # nunca DELETE do destino
        reg = self._q("SELECT chave_original, entidade_destino, id_destino, excluido_em IS NOT NULL FROM"
                      " conector_origem ORDER BY 1")
        self.assertEqual([r for r in reg if r[0].startswith(("1", "2"))],
                         [("1", PRI, 55, 0), ("1/" + PRI, PRI, 55, 1), ("2", PRI, 56, 0)])
        self.assertEqual(m.pend_, ["destino_retirado_pela_condicao"] * 2)


if __name__ == "__main__":
    unittest.main()
