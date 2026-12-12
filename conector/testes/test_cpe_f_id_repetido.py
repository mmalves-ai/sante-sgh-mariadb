"""CPE-F (ensaio_pc14, Sincronizar exec 80 parado na trava CPE-A): 24 ids de prescricao_item_material (1..24) com duas
chaves de PRITENSGERAL cada. Causa medida: os 24 materiais de item de PROTOCOLO (recusados `pai_pendente` na carga de
03/12, antes da J-2b) foram gravados depois no componente do item de protocolo (ids 1..24 dele), e o registro antigo
(ON DUPLICATE KEY sem trocar a entidade, corrigido na CPE-A) os deixou como prescricao_item_material, no id de um
material real; o Sincronizar seguinte regravou o material real com os valores do de protocolo.
Reparo pelo motor, no início da tabela (`_reparo_no_inicio`), com linhas SINTÉTICAS (valores inventados) e o controle
emulado em memória (sem banco).
"""
import re
import unittest

from sante_conector import carga, carga_mapa, mapa

COMP = "protocolo_prescricao_item_componente"
MAT = "prescricao_item_material"


class _Controle:
    """conector_origem em memória: {(tabela, chave): [id do controle, entidade, id_destino, hash]}."""

    def __init__(self, linhas):
        self.l = {(t, k): list(v) for (t, k), v in linhas.items()}

    def todas(self, sql, a=()):
        a = list(a)
        if sql.startswith("SELECT chave_original, id_destino FROM"):
            t, ent, ks = a[0], a[1], set(a[2:])
            return [(k, v[2]) for (tt, k), v in self.l.items() if tt == t and v[1] == ent and v[2] is not None
                    and k in ks]
        if sql.startswith("SELECT chave_original FROM"):
            ent, t, ids = a[0], a[1], set(a[2:])
            return [(k,) for (tt, k), v in self.l.items() if tt == t and v[1] == ent and v[2] in ids]
        if sql.startswith("SELECT id_destino FROM") and "HAVING" in sql:
            rep = self._repetidos(a[0])
            return [(i,) for i in a[1:] if i in rep]
        if sql.startswith("SELECT id_destino FROM"):
            return [(v[2],) for v in self.l.values() if v[1] == a[0] and v[2] in a[1:]]
        if sql.startswith("SELECT COUNT(*) FROM (SELECT id_destino"):
            return [(len(self._repetidos(a[0])),)]
        if sql.startswith("SELECT o.id, o.chave_original, o.id_destino"):
            rep, t = self._repetidos(a[0]), a[2]
            return [(v[0], k, v[2]) for (tt, k), v in self.l.items() if tt == t and v[1] == a[0] and v[2] in rep]
        m = re.match(r"SELECT id FROM `(\w+)` WHERE id IN", sql)
        if m:
            return [(i,) for i in a if i in self.no_destino.get(m.group(1), ())]
        return []

    def _repetidos(self, ent):
        n = {}
        for v in self.l.values():
            if v[1] == ent and v[2] is not None:
                n[v[2]] = n.get(v[2], 0) + 1
        return {i for i, c in n.items() if c > 1}

    def executar(self, sql, a):
        a = list(a)
        if "SET entidade_destino=" in sql:
            alt, t, ent, ks = a[0], a[1], a[2], set(a[3:])
            for (tt, k), v in self.l.items():
                if tt == t and v[1] == ent and k in ks:
                    v[1] = alt
        elif "hash_linha=" in sql:
            h, t, ks = a[0], a[1], set(a[2:])
            for (tt, k), v in self.l.items():
                if tt == t and k in ks:
                    v[3] = h
                    if "id_destino=NULL" in sql:
                        v[2] = None


class _Cur:
    def __init__(self, ctl):
        self.ctl = ctl

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, a=()):
        self.ctl.executar(sql, a)


class _Leitor:
    def __init__(self, tabelas):
        self.tabelas = tabelas

    def ler_tudo(self, t, colunas=None):
        self.inteiras = getattr(self, "inteiras", []) + [t]
        return colunas, iter([tuple(x.get(c) for c in colunas) for x in self.tabelas.get(t, [])])

    def ler_por_valores(self, t, col, vals, colunas=None, lote=1000):  # CPE-F2: a filha filtrada pela referência
        return colunas, iter([tuple(x.get(c) for c in colunas) for x in self.tabelas.get(t, []) if x.get(col) in vals])


class _Motor(carga_mapa.CargaMapa):
    def __init__(self, ctl, origem, desvio, plano):  # noqa: D401
        self.ctl, self.cont, self.existente, self._faixa_lim = "ctl", {}, {}, None
        self.controle, self.lt, self._desvio, self.plano = ctl, _Leitor(origem), desvio, plano
        self.commits = 0

    def _todas(self, sql, a=()):
        return self.controle.todas(sql, a)

    def _c(self):
        return _Cur(self.controle)

    def _commit(self):
        self.commits += 1


H = b"h" * 16


class ReparoDoIdRepetido(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pl = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"PRITENSGERAL", "PRCHKGERAL"})}
        cls.p, cls.filho = pl["PRITENSGERAL"], pl["PRCHKGERAL"]

    def _motor(self, linhas, no_comp=()):
        ctl = _Controle(linhas)
        ctl.no_destino = {COMP: set(no_comp)}
        origem = {"PRITENSGERAL": [{"ID": 10, "ID_PRLANGERAL": 500},    # material de item de prescrição real
                                   {"ID": 20, "ID_PRLANGERAL": 900},    # material de item de PROTOCOLO
                                   {"ID": 30, "ID_PRLANGERAL": 501},
                                   {"ID": 31, "ID_PRLANGERAL": 502}],
                  "PRCHKGERAL": [{"ID": 7, "ID_PRITENSGERAL": 20},      # horário do material de protocolo
                                 {"ID": 8, "ID_PRITENSGERAL": 10},      # horário do material real
                                 {"ID": 9, "ID_PRITENSGERAL": 31}]}
        m = _Motor(ctl, origem, {"PRLANGERAL": {"900": "protocolo_prescricao_item"}}, [self.p, self.filho])
        m.existente = {"PRITENSGERAL": {k: (v[2], H, None, None, None) for (t, k), v in ctl.l.items()
                                        if t == "PRITENSGERAL"}}
        return m

    def test_material_de_protocolo_vai_ao_componente_e_o_real_e_regravado(self):
        m = self._motor({("PRITENSGERAL", "10"): [1, MAT, 1, H], ("PRITENSGERAL", "20"): [2, MAT, 1, H],
                         ("PRCHKGERAL", "7"): [3, "horario_administracao", 40, H],
                         ("PRCHKGERAL", "8"): [4, "horario_administracao", 41, H]}, no_comp={1})
        self.assertEqual(m._ids_repetidos(self.p, MAT), {MAT: 1})            # a trava da conciliação vê o par
        m._reparo_no_inicio(self.p, MAT)
        c = m.controle.l
        self.assertEqual(c[("PRITENSGERAL", "20")][1:3], [COMP, 1])         # movida com o id do componente
        self.assertEqual(c[("PRITENSGERAL", "10")][1:3], [MAT, 1])          # dono do id fica
        self.assertEqual({c[("PRITENSGERAL", k)][3] for k in ("10", "20")}, {carga.HASH_ZERO})  # os dois regravados
        self.assertEqual(c[("PRCHKGERAL", "7")][3], carga.HASH_ZERO)       # filho da movida repontado
        self.assertEqual(c[("PRCHKGERAL", "8")][3], H)                     # filho do real intocado
        self.assertEqual(m.existente["PRITENSGERAL"]["10"][:2], (1, carga.HASH_ZERO))  # memória igual ao controle
        self.assertEqual(m._ids_repetidos(self.p, MAT), {})
        self.assertEqual((m.cont["desviadas_reparadas"], m.cont["filhos_repontados"], m.commits), (1, 1, 1))

    def test_par_sem_prova_de_desvio_primeiro_registrado_fica_o_outro_e_reinserido(self):
        m = self._motor({("PRITENSGERAL", "30"): [100, MAT, 5, H], ("PRITENSGERAL", "31"): [200, MAT, 5, H],
                         ("PRCHKGERAL", "9"): [300, "horario_administracao", 42, H]})
        m._reparo_no_inicio(self.p, MAT)
        c = m.controle.l
        self.assertEqual(c[("PRITENSGERAL", "30")][2:], [5, carga.HASH_ZERO])     # dono: o registrado primeiro
        self.assertEqual(c[("PRITENSGERAL", "31")][2:], [None, carga.HASH_ZERO])  # solta: inserida como nova
        self.assertEqual(m.existente["PRITENSGERAL"]["31"][:2], (None, carga.HASH_ZERO))
        self.assertEqual(c[("PRCHKGERAL", "9")][3], carga.HASH_ZERO)
        self.assertEqual(m.cont["ids_repetidos_reparados"], 1)
        self.assertEqual(m._ids_repetidos(self.p, MAT), {})

    def test_pai_desviado_com_id_do_alternativo_de_outra_chave_nao_move(self):
        m = self._motor({("PRITENSGERAL", "10"): [1, MAT, 1, H], ("PRITENSGERAL", "20"): [2, MAT, 1, H],
                         ("PRITENSGERAL", "99"): [3, COMP, 1, H]}, no_comp={1})   # o id 1 do componente já tem dono
        m._reparar_desviadas(self.p, MAT)
        self.assertEqual(m.controle.l[("PRITENSGERAL", "20")][1], MAT)            # não movida pelo pai desviado
        self.assertNotIn("desviadas_reparadas", m.cont)

    def test_pai_desviado_sem_id_repetido_nao_move(self):
        m = self._motor({("PRITENSGERAL", "20"): [2, MAT, 1, H]}, no_comp={1})
        m._reparar_desviadas(self.p, MAT)
        self.assertEqual(m.controle.l[("PRITENSGERAL", "20")][1], MAT)

    def test_filhos_pelo_mapa_sem_a_filha_no_plano_e_lidos_filtrados(self):
        m = self._motor({("PRITENSGERAL", "31"): [200, MAT, 5, H], ("PRCHKGERAL", "9"): [300, "h", 42, H],
                         ("PRCHKGERAL", "8"): [301, "h", 43, H]})
        m.plano = [self.p]                                                    # CONECTOR_SO sem a PRCHKGERAL
        m.mapa_exec = {"tabelas": [{"tabela": "PRCHKGERAL", "chave": "ID"}],
                       "colunas": [{"tabela": "PRCHKGERAL", "coluna": "ID_PRITENSGERAL", "referencia": "PRITENSGERAL"}],
                       "colunas_decl": [{"tabela": "PRCHKGERAL", "coluna": "ID_PRITENSGERAL",
                                         "destino": "horario_administracao.prescricao_item_material_id"}]}
        self.assertEqual(m._zerar_filhos("PRITENSGERAL", ["31"]), 1)
        self.assertEqual((m.controle.l[("PRCHKGERAL", "9")][3], m.controle.l[("PRCHKGERAL", "8")][3]),
                         (carga.HASH_ZERO, H))
        self.assertNotIn("PRCHKGERAL", getattr(m.lt, "inteiras", []))         # nunca a filha inteira

    def test_pai_sem_id_e_sem_recusa_responde_pai_pendente(self):
        m = self._motor({})
        m.existente = {"PRITENSGERAL": {"31": (None, carga.HASH_ZERO, None, None, None)}}
        self.assertEqual(m._referencia_chave("PRCHKGERAL", "9", "ID_PRITENSGERAL", "PRITENSGERAL", "31"),
                         (None, "pai_pendente", "media"))

    def test_sem_id_repetido_nada_muda(self):
        m = self._motor({("PRITENSGERAL", "10"): [1, MAT, 1, H], ("PRITENSGERAL", "30"): [2, MAT, 2, H]}, no_comp={1})
        m._reparo_no_inicio(self.p, MAT)
        self.assertEqual({v[3] for v in m.controle.l.values()}, {H})
        self.assertEqual(m.commits, 0)

    def test_hash_zerado_leva_a_linha_a_regravar_ou_inserir(self):
        m = self._motor({})
        m._excluidas, m._retentar, m.sinc, m.vistas = {}, (lambda t, a, c=None: False), True, {}  # Sincronizar
        m.existente = {"PRITENSGERAL": {"10": (1, carga.HASH_ZERO, None, None, None),
                                        "31": (None, carga.HASH_ZERO, None, None, None)}}
        self.assertEqual(m._situacao("PRITENSGERAL", "31", H)[0], "nova")
        self.assertNotEqual(m._situacao("PRITENSGERAL", "10", H)[0], "igual")


class CausaRegistroDoAlternativo(unittest.TestCase):
    """A causa: o material recusado no principal e gravado depois no componente fica registrado no componente (a
    CPE-A trocou o ON DUPLICATE KEY do registro); antes ficava no principal com o id do componente."""

    def test_material_recusado_e_depois_gravado_no_componente_fica_no_componente(self):
        from testes.test_cpe_a_id_emprestado import _Motor as _M
        m = _M()
        m._registrar("PRITENSGERAL", "20", MAT, None, b"h", recusa=("pai_pendente", "critica"))
        m._registrar("PRITENSGERAL", "20", COMP, 1, b"h", b"d")
        self.assertEqual((m.controle[("PRITENSGERAL", "20")]["entidade_destino"],
                          m.controle[("PRITENSGERAL", "20")]["id_destino"]), (COMP, 1))


if __name__ == "__main__":
    unittest.main()
