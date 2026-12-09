"""PAR-E (08/12/2026): conflito falso da numeração temporária (I-3).

Na exec 84 do ensaio, GECTRVMM teve 51.302 `conflito_origem_venceu`, todos só em `sequencia` e todos com o valor do
destino na faixa temporária (65523 a 65535): o resumo atual do destino (`estado_destino`) era lido DEPOIS de
`_seq_temporaria`, então toda linha renumerada parecia editada no destino. Agora o resumo é lido antes, e a coluna
`#seq:` na faixa temporária desta execução não conta como edição; a edição real de outra coluna continua conflito."""
import hashlib
import unittest

from sante_conector import carga_mapa, sincronizar


class _Para(Exception):
    pass


class _CmConflito:
    def __init__(self, antes, cols_temp=(("GECTRVMM", "movimento_lote", "sequencia", "", "e", 65000),)):
        self.existente = {"GECTRVMM": {"k": (5, None, b"guardado")}}
        self._estado = {("movimento_lote", "k"): b"atual"}
        self.antes = antes
        self.pend = []
        self.gravados = []
        self.ctl, self.eid = "ctl", 84
        self.sinc_res = {"conflitos": 0, "conflitos_itens": []}
        self.__dict__["_seq_temp_fim"] = list(cols_temp)

    def _todas(self, sql, args):
        return [self.antes]

    def _c(self):
        cm = self

        class _C:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args):
                cm.gravados.append(args)
        return _C()

    def _pendencia(self, *a):
        self.pend.append(a)


class ConflitoDaNumeracaoTemporaria(unittest.TestCase):
    V = {"sequencia": 3, "quantidade": 10, "lote": "L"}

    def test_so_a_sequencia_temporaria_nao_e_conflito(self):
        cm = _CmConflito((65533, 10, "L"))
        self.assertFalse(sincronizar.conflito(cm, "GECTRVMM", "k", "movimento_lote", 5, None, dict(self.V)))
        self.assertEqual((cm.pend, cm.gravados), ([], []))

    def test_edicao_real_de_outra_coluna_continua_conflito_sem_a_sequencia(self):
        cm = _CmConflito((65533, 7, "L"))
        self.assertTrue(sincronizar.conflito(cm, "GECTRVMM", "k", "movimento_lote", 5, None, dict(self.V)))
        self.assertEqual([p[2] for p in cm.pend], ["conflito_origem_venceu"])
        args = cm.gravados[0]
        self.assertEqual(args[5], '["quantidade"]')
        self.assertNotIn("sequencia", args[6])  # o temporário não vai como "edição antes"

    def test_sequencia_fora_da_faixa_temporaria_continua_conflito(self):
        cm = _CmConflito((9, 10, "L"))  # editada no destino, não é o temporário desta execução
        self.assertTrue(sincronizar.conflito(cm, "GECTRVMM", "k", "movimento_lote", 5, None, dict(self.V)))
        self.assertEqual(cm.gravados[0][5], '["sequencia"]')

    def test_sem_renumeracao_nesta_execucao_a_sequencia_conta(self):
        cm = _CmConflito((65533, 10, "L"), cols_temp=())
        self.assertTrue(sincronizar.conflito(cm, "GECTRVMM", "k", "movimento_lote", 5, None, dict(self.V)))


class _Motor(carga_mapa.CargaMapa):
    """Só o começo de `_tabela`: registra a ordem do resumo do destino e da numeração temporária."""

    def __init__(self):
        self.ordem = []
        self.existente = {"GECTRVMM": {}}
        self.sinc = True
        self.cont = {}
        self.__dict__["_regravar"] = {"GECTRVMM"}

    def _nome_ent(self, t, dt):
        return dt

    def _reparo_no_inicio(self, *a):
        pass

    _preparar = _montar_grupos = _montar_leituras = _preparar_completar = _reparo_no_inicio

    def _colisoes(self, p):
        return {}

    def _colisoes_maiusculo(self, p):
        return {}

    def _preparar_seq_livre(self, p):
        return {}

    def _seq_temporaria(self, p, dts, ents):
        self.ordem.append("temporaria")

    def _adiavel(self, p, adotar=True):
        raise _Para()


class OrdemNoMotor(unittest.TestCase):
    def test_resumo_do_destino_e_lido_antes_da_numeracao_temporaria(self):
        m = _Motor()
        orig = sincronizar.estado_destino
        sincronizar.estado_destino = lambda cm, p, ents: cm.ordem.append("resumo")
        try:
            p = {"tabela": "GECTRVMM", "destinos": ["movimento_lote"],
                 "colunas": {"movimento_lote": [{"coluna": "#seq:LOTE", "destino": "sequencia"}]}}
            with self.assertRaises(_Para):
                m._tabela(p)
        finally:
            sincronizar.estado_destino = orig
        self.assertEqual(m.ordem, ["resumo", "temporaria"])


class _CmPontaAPonta:
    """DSO-C (2): `estado_destino` (resumo real do destino, lido pelo `_destino_linhas`) + numeração temporária I-3 +
    `conflito`, sobre um destino falso em memória (id -> {sequencia, quantidade})."""

    def __init__(self, destino, guardado_de):
        self.dest = {rid: dict(v) for rid, v in destino.items()}
        txt = lambda v: "%s|%s" % (carga_mapa.canon(v["sequencia"]), carga_mapa.canon(v["quantidade"]))
        self._txt = txt
        # o resumo guardado na última execução: o do destino como a carga o deixou
        self.existente = {"GECTRVMM": {"k%d" % rid: (rid, None, hashlib.sha256(txt(v).encode()).digest())
                                       for rid, v in guardado_de.items()}}
        self.pend, self.gravados = [], []
        self.ctl, self.eid = "ctl", 86
        self.sinc_res = {"conflitos": 0, "conflitos_itens": []}

    def _desdobrado(self, p, dt):
        return False

    def _destino_linhas(self, p, dt, ent, principal, paginado=False):
        for rid in sorted(self.dest):
            yield "k%d" % rid, self._txt(self.dest[rid]), True, "k%d" % rid

    def _todas(self, sql, args):
        cols = [c.strip(" `") for c in sql.split("SELECT ", 1)[1].split(" FROM ")[0].split(",")]
        ids = args if "IN (" in sql else (args[0],)
        com_id = cols[0] == "id"
        return [tuple(([rid] if com_id else []) + [self.dest[rid][c] for c in cols[1 if com_id else 0:]])
                for rid in ids if rid in self.dest]

    def _c(self):
        cm = self

        class _C:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args):
                cm.gravados.append(args)
        return _C()

    def _pendencia(self, *a):
        self.pend.append(a)

    def temporaria(self, piso=65000):
        """I-3 (b), primeira etapa: toda linha ligada recebe o temporário (do teto para baixo)."""
        for j, rid in enumerate(sorted(self.dest)):
            self.dest[rid]["sequencia"] = 65535 - j
        self.__dict__["_seq_temp_fim"] = [("GECTRVMM", "movimento_lote", "sequencia", "", "e", piso)]


class PontaAPonta(unittest.TestCase):
    P = {"tabela": "GECTRVMM", "destinos": ["movimento_lote"],
         "colunas": {"movimento_lote": [{"coluna": "#seq:LOTE", "destino": "sequencia"},
                                        {"coluna": "QTDE", "destino": "quantidade"}]}}

    def rodar(self, destino, guardado_de, origem):
        cm = _CmPontaAPonta(destino, guardado_de)
        sincronizar.estado_destino(cm, self.P, ["movimento_lote"])  # antes da numeração temporária (PAR-E)
        cm.temporaria()
        res = {rid: sincronizar.conflito(cm, "GECTRVMM", "k%d" % rid, "movimento_lote", rid, None, dict(v))
               for rid, v in origem.items()}
        return cm, res

    def test_resumo_real_e_temporario_sem_conflito(self):
        d = {1: {"sequencia": 1, "quantidade": 5}, 2: {"sequencia": 2, "quantidade": 7}}
        cm, res = self.rodar(d, d, {1: {"sequencia": 1, "quantidade": 5}, 2: {"sequencia": 2, "quantidade": 7}})
        self.assertEqual(res, {1: False, 2: False})
        self.assertEqual((cm.pend, cm.gravados, cm.sinc_res["conflitos"]), ([], [], 0))

    def test_edicao_so_na_sequencia_e_conflito_registrado(self):
        guard = {1: {"sequencia": 1, "quantidade": 5}, 2: {"sequencia": 2, "quantidade": 7}}
        d = {1: {"sequencia": 1, "quantidade": 5}, 2: {"sequencia": 9, "quantidade": 7}}  # o usuário mudou a 2
        cm, res = self.rodar(d, guard, guard)
        self.assertEqual(res, {1: False, 2: True})
        self.assertEqual([p[2] for p in cm.pend], ["conflito_origem_venceu"])
        args = cm.gravados[0]
        self.assertEqual((args[2], args[4], args[5]), ("k2", 2, '["sequencia"]'))
        self.assertIn('"sequencia": "9"', args[6])  # a edição guardada é o valor do usuário, não o temporário

    def test_edicao_de_outra_coluna_sem_a_sequencia(self):
        guard = {1: {"sequencia": 1, "quantidade": 5}}
        cm, res = self.rodar({1: {"sequencia": 1, "quantidade": 8}}, guard, guard)
        self.assertTrue(res[1])
        self.assertEqual(cm.gravados[0][5], '["quantidade"]')

    def test_temporario_de_execucao_pausada_nao_e_edicao(self):
        """J-12: a linha que ficou no temporário de uma execução pausada (resumo diferente do guardado) não é edição
        da `#seq`."""
        guard = {1: {"sequencia": 1, "quantidade": 5}}
        cm, res = self.rodar({1: {"sequencia": 65535, "quantidade": 5}}, guard, guard)
        self.assertFalse(res[1])


if __name__ == "__main__":
    unittest.main()
