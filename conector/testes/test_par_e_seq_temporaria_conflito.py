"""PAR-E (08/12/2026): conflito falso da numeração temporária (I-3).

Na exec 84 do ensaio, GECTRVMM teve 51.302 `conflito_origem_venceu`, todos só em `sequencia` e todos com o valor do
destino na faixa temporária (65523 a 65535): o resumo atual do destino (`estado_destino`) era lido DEPOIS de
`_seq_temporaria`, então toda linha renumerada parecia editada no destino. Agora o resumo é lido antes, e a coluna
`#seq:` na faixa temporária desta execução não conta como edição; a edição real de outra coluna continua conflito."""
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


if __name__ == "__main__":
    unittest.main()
