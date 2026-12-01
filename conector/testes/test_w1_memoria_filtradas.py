"""W-1: memória das linhas recusadas pelo `so_se:` (ensaio 10, exec 43: o gravador da GECTRVMM a 10,85 GB privados com
2.076.926 linhas lidas, 2.025.592 fora do filtro `so_se:LOTE!movimento_sem_lote`).

Medida (tracemalloc, o caminho real `_recusar` + `_prop_recusa` + `_commit` com cursor falso): 914 B por linha recusada
retidos, 660 deles no propagador (`prop._pend`, uma raiz por linha, para sempre no gravador e, pela diferença, no
coordenador); depois da correção, 253 B (a chave e o de-para da tabela em curso, que a V-1 solta no fim da tabela, e a
lista de pendências, com teto `PEND_MEMORIA`). Prova: o privado (Anonymous + Pss_Shmem) com 1 M e 3 M linhas
filtradas, fora o de-para da tabela em curso, não cresce com N. Também: a gravidade do `pai_pendente` da filha é a
mesma (o de-para da raiz responde) e o prefetch por bloco não pede os pais da linha fora do filtro. Sem banco."""
import os
import unittest

from sante_conector import carga, carga_mapa, memoria
from sante_conector.pendencia import Propagador
from testes.test_m6_memoria_pendencias import _carga

N = int(os.environ.get("W1_LINHAS", "1000000"))
T, ENT = "GECTRVMM", "GECTRVMM>movimento_lote"


def _cm():
    cg = _carga()
    cm = object.__new__(carga_mapa.CargaMapa)
    cm.__dict__.update(cg.__dict__)
    cm.existente, cm.prop, cm._adiando, cm.img = {}, Propagador(), False, 1
    cm._fila, cm._esvaziando = [], False
    cm._c = lambda: cm.cr.cursor()
    cm._commit = lambda: carga.Carga._commit(cm)
    return cm


def _filtrar(cm, ini, fim):
    """A linha fora do `so_se:` como o laço da tabela a trata: recusa (pendência baixa) e propagador."""
    for i in range(ini, fim):
        ch = "2025|5|%d|%d|2025-05-02|" % (100000 + i // 3, 20000 + i)
        cm._recusar(T, ch, ENT, bytes(16), "movimento_sem_lote", "baixa")
        cm._prop_recusa(T, ch, "movimento_sem_lote", "baixa")
        if i % 1000 == 999:
            cm._commit()
    cm._commit()


def _privado_fora_da_tabela(cm):
    """Privado depois de soltar o de-para da tabela em curso (o que a V-1 faz no fim da tabela)."""
    ex = cm.existente.pop(T, None)
    del ex
    memoria.liberar()
    return memoria.medir()["privado_mb"]


class W1Filtradas(unittest.TestCase):
    def test_privado_nao_cresce_com_n(self):
        cm = _cm()
        _filtrar(cm, 0, N)
        p1 = _privado_fora_da_tabela(cm)
        _filtrar(cm, N, 3 * N)
        p3 = _privado_fora_da_tabela(cm)
        print("\nW-1 privado fora da tabela (MB): %d M filtradas %d; %d M %d (propagador %d raízes, lista %d)"
              % (N // 10 ** 6, p1, 3 * N // 10 ** 6, p3, len(cm.prop._pend), len(cm.pend)))
        self.assertEqual(len(cm.prop._pend), 0)  # nenhuma raiz redundante no propagador
        self.assertLessEqual(len(cm.pend), carga.pend_memoria())
        self.assertEqual(cm._pend_total(), 3 * N)  # nada se perde: toda linha deixou a pendência
        # medido no contêiner (01/12): 86 -> 142 MB para 2 M linhas a mais (~28 B/linha de arena do Python e da lista
        # com teto); antes da W-1, ~914 B por linha filtrada. O teto é por linha: no máximo 40 B por linha filtrada.
        por_linha = (p3 - p1) * 2 ** 20 / (2 * N)
        self.assertLess(por_linha, 40, "o privado cresceu %.0f B por linha filtrada: %d -> %d MB" % (por_linha, p1, p3))

    def test_gravidade_do_pai_pendente_igual(self):
        cm = _cm()
        cm._recusar("PAI", "1", "PAI>d", bytes(16), "movimento_sem_lote", "baixa")
        cm._prop_recusa("PAI", "1", "movimento_sem_lote", "baixa")
        self.assertFalse(cm.prop.pendente("PAI", "1"))
        self.assertEqual(cm._referencia_chave("F", "9", "c", "PAI", "1"), (None, "pai_pendente", "baixa"))
        # outra recusa mais grave da mesma raiz (não é a do de-para): entra no propagador e vale o máximo
        cm._prop_recusa("PAI", "1", "restricao_destino_1048", "critica")
        self.assertEqual(cm._referencia_chave("F", "9", "c", "PAI", "1")[2], "critica")
        # a raiz cuja recusa o de-para não guarda (ex.: a crítica do fim da tabela) continua no propagador
        cm._recusar("PAI", "2", "PAI>d", bytes(16), "x", "media")
        cm.prop.registrar("PAI", "2", "x", "critica")
        cm._prop_recusa("PAI", "2", "x", "media")
        self.assertEqual(cm._referencia_chave("F", "8", "c", "PAI", "2")[2], "critica")
        p = Propagador()
        self.assertEqual(p.gravidade_pai("P", "1", "media"), "media")
        p.registrar("P", "1", "r", "baixa")
        self.assertEqual(p.gravidade_pai("P", "1", "alta"), "alta")
        self.assertEqual(p.gravidade_pai("P", "1", None), "alta")
        p.registrar("P", "1", "r2", "critica")
        self.assertEqual(p.gravidade_pai("P", "1", "media"), "critica")

    def test_prefetch_sem_os_pais_da_linha_filtrada(self):
        from sante_conector import mapa
        cm = _cm()
        cm._d7_filtros = [mapa.condicao("LOTE!movimento_sem_lote")]
        pedidas = []
        cm.prefetch_depara = lambda r, ks: pedidas.extend(ks)
        nomes = ["ITEM", "LOTE"]
        buf = [(1, "L1"), (2, None), (3, "  "), (4, "L4")]
        cm._prefetch_bloco([("GELANSAI", [0])], buf, nomes)
        self.assertEqual(pedidas, ["1", "4"])
        cm._d7_filtros = None  # sem filtro: o bloco inteiro, como antes
        pedidas.clear()
        cm._prefetch_bloco([("GELANSAI", [0])], buf, nomes)
        self.assertEqual(pedidas, ["1", "2", "3", "4"])


if __name__ == "__main__":
    unittest.main()
