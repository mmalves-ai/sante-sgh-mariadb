"""Revisão V8 da rodada 5 de velocidade (29/11): (1) as aberturas do V6B no lote valem só nas tabelas com equivalência
provada (CONECTOR_V6B_TABELAS, padrão TBMATMED); (5) no L1+, a coluna da chave estrangeira com valor cru cita o pai mesmo
sem terminar em `_id`, quando as colunas da chave vêm do banco (`_Fks.colunas`)."""
import unittest

from sante_conector import paralelo


class CitaDestinoPelaColunaDaChave(unittest.TestCase):
    def test_coluna_da_chave_sem_sufixo_id_cita(self):
        c = {"destino": "encerrado_por", "coluna": "USUARIO"}
        self.assertFalse(paralelo._cita_destino(c, "usuario_x", {}, {}))  # sem as colunas da chave: regra do nome
        self.assertTrue(paralelo._cita_destino(c, "usuario_x", {}, {}, {"encerrado_por"}))

    def test_coluna_que_nao_e_chave_nao_cita(self):
        c = {"destino": "observacao", "coluna": "OBS"}
        self.assertFalse(paralelo._cita_destino(c, "usuario_x", {}, {}, {"encerrado_por"}))

    def test_fks_do_banco_guarda_as_colunas(self):
        f = paralelo._Fks()
        f.setdefault("filho", set()).add("pai")
        f.colunas.setdefault(("filho", "pai"), set()).add("lido_por")
        self.assertEqual(f["filho"], {"pai"})
        self.assertEqual(f.colunas[("filho", "pai")], {"lido_por"})


if __name__ == "__main__":
    unittest.main()
