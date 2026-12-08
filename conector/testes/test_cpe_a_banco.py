"""CPE-A2: o SQL do reparo das desviadas e da trava `id_destino_repetido` contra o MariaDB (só no container do
conector, com o MariaDB da rede interna; esquema temporário próprio, linhas SINTÉTICAS). Escrito, não rodado no host.
Pendente (CPE-A2, item 5): provar que os filhos leem o desvio reparado na faixa paralela (coordenador e gravadores com
`_desvio[PRLANGERAL]` carregado antes do commit do reparo); hoje só o processo que reparou descarta o cache."""
import unittest

from sante_conector import carga_mapa, mapa

from testes.test_carga_mapa_r4 import _mariadb
from testes.test_cpe_a_id_emprestado import PROT, _Leitor

BANCO = "cpe_a_teste"


@unittest.skipUnless(_mariadb(), "só no container do conector, com o MariaDB da rede interna")
class ReparoNoBanco(unittest.TestCase):
    def setUp(self):
        from sante_conector import banco
        self.cn = banco.conectar(None)
        with self.cn.cursor() as c:
            c.execute("DROP DATABASE IF EXISTS %s" % BANCO)
            c.execute("CREATE DATABASE %s" % BANCO)
            c.execute("CREATE TABLE %s.conector_origem (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, tabela_origem"
                      " VARCHAR(63) NOT NULL, chave_original VARCHAR(500) NOT NULL, entidade_destino VARCHAR(64) NOT"
                      " NULL, id_destino BIGINT UNSIGNED NULL, alterado_em DATETIME(3) NULL, versao INT NOT NULL"
                      " DEFAULT 1, UNIQUE KEY uq (tabela_origem, chave_original), KEY ix (entidade_destino,"
                      " id_destino))" % BANCO)
            c.execute("CREATE TABLE %s.%s (id BIGINT UNSIGNED PRIMARY KEY)" % (BANCO, PROT))
            c.execute("INSERT INTO %s.%s VALUES (1), (2)" % (BANCO, PROT))
            c.executemany("INSERT INTO %s.conector_origem (tabela_origem, chave_original, entidade_destino,"
                          " id_destino) VALUES ('PRLANGERAL', %%s, 'prescricao_item', %%s)" % BANCO,
                          [("84", 1), ("1", 1), ("294", 2), ("2", 2)])
            c.execute("USE %s" % BANCO)
        p = {x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"PRLANGERAL"})}
        self.p = p["PRLANGERAL"]

    def tearDown(self):
        with self.cn.cursor() as c:
            c.execute("DROP DATABASE IF EXISTS %s" % BANCO)
        self.cn.close()

    def _motor(self):
        m = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        m.cr, m.ctl, m.cont, m.ent, m.usadas, m._fila, m._esvaziando = self.cn, BANCO, {}, {}, set(), [], False
        m.lt = _Leitor([{"ID": 84, "ID_PRPRESC": None, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": 7},
                        {"ID": 294, "ID_PRPRESC": None, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": 7},
                        {"ID": 1, "ID_PRPRESC": 50, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": None},
                        {"ID": 2, "ID_PRPRESC": 50, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": None}])
        return m

    def test_trava_acusa_repara_e_deixa_de_acusar(self):
        m = self._motor()
        self.assertEqual(m._ids_repetidos(self.p), {"prescricao_item": 2})
        self.assertEqual(m._reparar_desviadas(self.p, "prescricao_item"), 2)
        with self.cn.cursor() as c:
            c.execute("SELECT chave_original, entidade_destino FROM %s.conector_origem ORDER BY 1" % BANCO)
            self.assertEqual(dict(c.fetchall()), {"1": "prescricao_item", "2": "prescricao_item", "84": PROT,
                                                  "294": PROT})
        self.assertEqual(m._ids_repetidos(self.p), {})


if __name__ == "__main__":
    unittest.main()
