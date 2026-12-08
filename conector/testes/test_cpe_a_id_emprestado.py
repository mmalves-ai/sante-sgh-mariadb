"""CPE-A (ensaio_pc14): 8.496 itens de PROTOCOLO de PRLANGERAL (sem prescrição nem planejamento) ficaram no
controle na entidade prescricao_item com o id do protocolo_prescricao_item em que foram gravados (ids 1..8.496), cada um com o MESMO
id de um item de prescrição real. Causa: a linha registrada antes da J-2 (recusada como prescricao_item) foi gravada
depois no alternativo, e o ON DUPLICATE KEY do registro trocava o id mas NUNCA a entidade. Os filhos (procedimento,
medicamento, material, horário) liam o id como item de prescrição e colidiam no item real (1062).
Linhas SINTÉTICAS (valores inventados, nenhum dado real); sem banco: o controle é emulado em memória.
"""
import re
import unittest

from sante_conector import carga_mapa, mapa

PROT = "protocolo_prescricao_item"


class _Cursor:
    """Emula o INSERT ... ON DUPLICATE KEY UPDATE do controle (chave única: tabela_origem, chave_original)."""

    def __init__(self, ctl):
        self.ctl = ctl

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        m = re.search(r"INSERT INTO \S+ \(([^)]*)\)", sql)
        if not m:
            return
        cols = [c.strip() for c in m.group(1).split(",")]
        upd = re.findall(r"(\w+)=VALUES\(\1\)", sql.split("ON DUPLICATE KEY UPDATE")[1])
        n = len(cols) - 1  # criado_em vem do SQL
        for i in range(0, len(args), n):
            v = dict(zip(cols, args[i:i + n]))
            k = (v["tabela_origem"], v["chave_original"])
            if k in self.ctl:
                self.ctl[k].update({c: v[c] for c in upd})
            else:
                self.ctl[k] = v


class _Motor(carga_mapa.CargaMapa):
    def __init__(self):  # noqa: D401
        self.ctl, self.existente, self._diario, self._adiando, self.img = {}, {}, [], False, 1
        self.controle, self.cont = {}, {}

    def _c(self):
        return _Cursor(self.controle)


class RegistroTrocaAEntidade(unittest.TestCase):
    def test_recusada_no_principal_gravada_no_alternativo_fica_no_alternativo(self):
        m = _Motor()
        m._registrar("PRLANGERAL", "84", "prescricao_item", None, b"h", recusa=("restricao_destino_1048", "critica"))
        m._registrar("PRLANGERAL", "84", PROT, 1, b"h", b"d")        # depois da J-2: gravada no protocolo, id 1
        self.assertEqual(m.controle[("PRLANGERAL", "84")]["entidade_destino"], PROT)
        self.assertEqual(m.controle[("PRLANGERAL", "84")]["id_destino"], 1)

    def test_registro_em_bloco_tambem(self):
        m = _Motor()
        cab, tupla, fim = m._sql_reg()
        with m._c() as c:
            c.execute(cab + tupla + fim, ("PRLANGERAL", "84", "prescricao_item", None, b"h", None, "x", "alta", 1))
            c.execute(cab + tupla + fim, ("PRLANGERAL", "84", PROT, 1, b"h", b"d", None, None, 1))
        self.assertEqual(m.controle[("PRLANGERAL", "84")]["entidade_destino"], PROT)


class _Leitor:
    def __init__(self, linhas):
        self.linhas = linhas

    def ler_tudo(self, t, colunas=None):
        return colunas, iter([tuple(x.get(c) for c in colunas) for x in self.linhas])


class ReparoDoControle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"PRLANGERAL"})}["PRLANGERAL"]

    def _motor(self, registrados, no_alt):
        """registrados: {chave: id na entidade principal}; no_alt: ids presentes em protocolo_prescricao_item."""
        m = _Motor()
        m.ctl, m.sql, m.lidas = "ctl", [], []

        def todas(sql, a=()):
            m.lidas.append(sql)
            if "FROM ctl.conector_origem" in sql:
                return [(k, registrados[k]) for k in a[2:] if k in registrados]
            if "FROM `%s`" % PROT in sql:
                return [(i,) for i in a if i in no_alt]
            return []
        m._todas, m._c = todas, (lambda: _Grava(m.sql))
        m.lt = _Leitor([{"ID": 84, "ID_PRPRESC": None, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": 7},   # protocolo
                        {"ID": 294, "ID_PRPRESC": None, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": 7},  # protocolo
                        {"ID": 1, "ID_PRPRESC": 50, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": None},   # item real
                        {"ID": 2, "ID_PRPRESC": 50, "ID_PRPLANPRESC": None, "ID_PRPROTGERAL": None}])
        return m

    def test_so_o_item_de_protocolo_vai_ao_alternativo(self):
        m = self._motor({"84": 1, "1": 1, "294": 2, "2": 2}, {1, 2})
        self.assertEqual(m._reparar_desviadas(self.p, "prescricao_item"), 2)
        sql, args = m.sql[0]
        self.assertIn("SET entidade_destino=", sql)
        self.assertEqual(args[:3], [PROT, "PRLANGERAL", "prescricao_item"])
        self.assertEqual(sorted(args[3:]), ["294", "84"])                    # o item real (1, 2) fica onde está
        self.assertEqual(m.cont["desviadas_reparadas"], 2)

    def test_sem_id_coincidente_tambem_repara(self):  # CPE-A2: o id não precisa repetir o de uma linha real
        m = self._motor({"84": 9000, "1": 1}, {9000})
        self.assertEqual(m._reparar_desviadas(self.p, "prescricao_item"), 1)
        self.assertEqual(m.sql[0][1][3:], ["84"])

    def test_id_ausente_no_alternativo_nao_muda(self):
        m = self._motor({"84": 9000}, set())
        self.assertEqual(m._reparar_desviadas(self.p, "prescricao_item"), 0)
        self.assertEqual(m.sql, [])

    def test_principal_com_registro_compartilhado_nao_repara(self):
        p = dict(self.p, opcoes=dict(self.p["opcoes"], prescricao_item=dict(
            self.p["opcoes"]["prescricao_item"], adotar=("codigo",))))
        m = self._motor({"84": 1}, {1})
        self.assertEqual(m._reparar_desviadas(p, "prescricao_item"), 0)
        self.assertEqual(m.lidas, [])

    def test_so_a_primeira_parte_da_faixa_repara_e_faz_commit(self):
        for lim, espera in ((None, 1), ((None, 500), 1), ((500, 900), 0)):
            m = self._motor({"84": 1}, {1})
            m._faixa_lim, feitos = lim, []
            m._commit = lambda f=feitos: f.append(1)
            m._reparo_no_inicio(self.p, "prescricao_item")
            ent = [x for x in m.sql if "SET entidade_destino=" in x[0]]  # CPE-F: e o hash zerado depois
            self.assertEqual((len(ent), len(feitos)), (espera, espera), lim)

    def test_reaplicar_mantem_a_entidade_registrada(self):
        m = self._motor({}, set())
        m._ent_registrada = lambda t, k: PROT
        self.assertEqual(m._ent_do_id_antigo(self.p, "PRLANGERAL", "84", 1, "prescricao_item"), PROT)
        self.assertEqual(m._ent_do_id_antigo(self.p, "PRLANGERAL", "84", None, "prescricao_item"),
                         "prescricao_item")                                  # sem id antigo: o principal


class _Grava:
    def __init__(self, sql):
        self.sql = sql

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.sql.append((sql, list(args)))


class ConciliacaoAcusaIdRepetido(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pl = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"PRLANGERAL", "TBMATMED"})}

    def _m(self, n):
        m = _Motor()
        m.ctl, m.ent, m.usadas, m.lidas = "ctl", {}, set(), []
        m._todas = lambda sql, a=(): m.lidas.append((sql, a)) or [(n,)]
        return m

    def test_principal_com_desvio_acusa_pelo_indice(self):
        m = self._m(8496)
        self.assertEqual(m._ids_repetidos(self.pl["PRLANGERAL"]), {"prescricao_item": 8496})
        sql, a = m.lidas[0]
        self.assertIn("WHERE entidade_destino=%s AND id_destino IS NOT NULL GROUP BY id_destino", sql)
        self.assertNotIn("tabela_origem", sql)                               # só o índice da entidade
        self.assertEqual(a, ("prescricao_item",))
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["id_destino_repetido"], "alta")

    def test_espelho_e_tabela_sem_alternativo_nao_consultam(self):
        p = self.pl["TBMATMED"]
        self.assertTrue(p.get("ligacoes"))                                   # ligação ao espelho (ADR 0006/0011)
        m = self._m(1370)
        self.assertEqual(m._ids_repetidos(p), {})
        self.assertEqual(m._ids_repetidos(dict(p, ligacoes=None)), {})       # sem senao_destino também fora
        self.assertEqual(m.lidas, [])


if __name__ == "__main__":
    unittest.main()
