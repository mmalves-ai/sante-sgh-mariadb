"""Rodada L (L4, 30/11/2026): financeiro e repasse. Dados falsos.
- MFLANGSI: o rateio com o centro de custo 0 liga ao centro de chave 0 que existe na origem (`zero_e_chave`, precedente
  das decisões 79 e 86); sem a chave 0 no pai, o 0 continua "sem pai" (nunca um centro presumido)."""
import unittest

from sante_conector import carga_mapa, mapa

_PLANOS = {}


def _plano(tab):
    if tab not in _PLANOS:
        _PLANOS[tab] = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {tab})}[tab]
    return _PLANOS[tab]


def _col_centro():
    cols = [x for x in _plano("MFLANGSI")["colunas"]["rateio_lancamento"] if x["destino"] == "centro_custo_id"]
    assert len(cols) == 1, cols
    return cols[0]


class CentroDeCustoZeroDoRateio(unittest.TestCase):
    def _ref(self, pais, raw):
        col = _col_centro()
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c._ler_pai = lambda tab, cols, pais=pais: pais
        c._referencia_chave = lambda t, ch, co, ref, k: (77, None, None) if k == "0" else \
            ((5, None, None) if k == "3" else (None, "pai_inexistente", "media"))
        return c._referencia("MFLANGSI", "1", "CDC", "TBCENCUS", raw, zero=bool(col.get("zero_e_chave")))

    def test_mapa_declara_zero_e_chave(self):
        self.assertTrue(_col_centro().get("zero_e_chave"))

    def test_centro_zero_liga_ao_centro_de_chave_zero(self):
        self.assertEqual(self._ref([("0", ()), ("3", ())], 0), (77, None, None))

    def test_sem_chave_zero_no_pai_fica_sem_centro(self):
        self.assertEqual(self._ref([("3", ())], 0), (None, None, None))

    def test_centro_informado_continua_pela_chave(self):
        self.assertEqual(self._ref([("0", ()), ("3", ())], 3), (5, None, None))


if __name__ == "__main__":
    unittest.main()
