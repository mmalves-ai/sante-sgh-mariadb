"""Rodada L' (L'3, 30/11/2026): conta externa com convênio 0. Dados falsos.
- FCCTAEXT.CON=0 (4.684 contas na ProntoCardio) liga ao convênio de chave 0, que existe na origem (TBCONVEN COD=0) e é
  migrado (G1 `zero_e_chave`, precedentes L2 SIPACAGD.CONV, decisões 79 e 86); sem a chave 0 no pai, o 0 continua sem
  fonte (recusa visível, nunca uma fonte presumida). A fonte da conta NÃO relaxa para nulo (12_FAT/99zv_l3)."""
import unittest

from sante_conector import carga_mapa, mapa
from testes import apoio_migracao

_PLANO = {}
RAIZ = apoio_migracao.raiz()  # /app no contêiner, a raiz do repositório no host


def _col_fonte():
    if not _PLANO:
        _PLANO.update({p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"FCCTAEXT"})})
    cols = [x for x in _PLANO["FCCTAEXT"]["colunas"]["conta_hospitalar"] if x["destino"] == "fonte_pagadora_id"]
    assert len(cols) == 1, cols
    return cols[0]


class ConvenioZeroDaConta(unittest.TestCase):
    def _ref(self, pais, raw):
        col = _col_fonte()
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c._ler_pai = lambda tab, cols, pais=pais: pais
        c._referencia_chave = lambda t, ch, co, ref, k: (41, None, None) if k == "0" else \
            ((8, None, None) if k == "12" else (None, "pai_inexistente", "media"))
        return c._referencia("FCCTAEXT", "1", "CON", "TBCONVEN", raw, zero=bool(col.get("zero_e_chave")))

    def test_mapa_declara_zero_e_chave_sem_segunda_fonte(self):
        col = _col_fonte()
        self.assertTrue(col.get("zero_e_chave"))
        self.assertFalse(col.get("pendencia_se_nulo"))

    def test_convenio_zero_liga_ao_convenio_de_chave_zero(self):
        self.assertEqual(self._ref([("0", ()), ("12", ())], 0), (41, None, None))

    def test_sem_chave_zero_no_pai_fica_sem_fonte(self):
        self.assertEqual(self._ref([("12", ())], 0), (None, None, None))

    def test_convenio_informado_continua_pela_chave(self):
        self.assertEqual(self._ref([("0", ()), ("12", ())], 12), (8, None, None))

    def test_migracao_nao_relaxa_a_fonte(self):
        # L'''1 (Rq1-7): a 99zv_l3 aplicada fica como foi commitada; a 99zv_l3b, depois dela na ordem do instalador,
        # devolve a fonte a NOT NULL e recria a trava sem ela (o efeito no banco: test_l3_suprimentos.MigradoSemDado)
        base = "db/migracoes/12_FAT/99zv_l3%s_tabelas.sql"
        l3 = base % "_conta_auditoria_sem_dado_migrada"
        l3b = base % "b_conta_fonte_pagadora_obrigatoria"
        self.assertLess(l3, l3b)
        sql = (RAIZ / l3b).read_text("utf-8")
        self.assertIn("MODIFY COLUMN fonte_pagadora_id BIGINT UNSIGNED NOT NULL", sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_conta_hospitalar_dado_migrado", sql)
        self.assertNotIn("fonte_pagadora_id IS NOT NULL", sql)



class ConvenioZeroDaGuia(unittest.TestCase):
    """L'''1 (Rq1-6): FCGUIAS.CON=0 (10 guias, as 10 recusas 1048 do ensaio 8) pelo motor, como a conta."""

    @classmethod
    def setUpClass(cls):
        p = {x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"FCGUIAS"})}["FCGUIAS"]
        (cls.col,) = [x for x in p["colunas"]["guia_fonte_pagadora"] if x["destino"] == "fonte_pagadora_id"]

    def _ref(self, pais, raw):
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c._ler_pai = lambda tab, cols, pais=pais: pais
        c._referencia_chave = lambda t, ch, co, ref, k: (41, None, None) if k == "0" else \
            ((8, None, None) if k == "12" else (None, "pai_inexistente", "media"))
        return c._referencia("FCGUIAS", "1", "CON", "TBCONVEN", raw, zero=bool(self.col.get("zero_e_chave")))

    def test_mapa_declara_zero_e_chave(self):
        self.assertEqual(self.col["coluna"], "CON")
        self.assertTrue(self.col.get("zero_e_chave"))
        self.assertFalse(self.col.get("pendencia_se_nulo"))

    def test_convenio_zero_liga_ao_convenio_de_chave_zero(self):
        self.assertEqual(self._ref([("0", ()), ("12", ())], 0), (41, None, None))

    def test_sem_chave_zero_no_pai_fica_sem_fonte(self):
        self.assertEqual(self._ref([("12", ())], 0), (None, None, None))

    def test_sem_zero_e_chave_o_zero_seria_ausente(self):  # o que a opção muda: sem ela, o 0 não liga
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c._ler_pai = lambda tab, cols: [("0", ())]
        c._referencia_chave = lambda t, ch, co, ref, k: (41, None, None)
        self.assertNotEqual(c._referencia("FCGUIAS", "1", "CON", "TBCONVEN", 0, zero=False), (41, None, None))


if __name__ == "__main__":
    unittest.main()
