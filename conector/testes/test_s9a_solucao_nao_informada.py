"""S9-A (10/12/2026): quantidade a dispensar, velocidade e volume da solução prescrita que a origem grava 0 por "não
informado" entram nulos com o aviso verdadeiro de dado ausente (nunca 0 como fato clínico, nunca calculados); negativo
vira nulo com valor_fora_do_dominio e a linha é gravada (o CHECK nunca recusa o registro assistencial).

Medido na cópia da ProntoCardio: PRITENSESQ.QTDE 0 em 131.461 de 166.974; PRVELOCINFUSAO.VELOCIDADE 0 em 90.180 e
VOLUME 0 em 6.940 (negativo em 18) de 107.502. Teste pelo motor (carga_mapa._valores e _senao_destino, plano real)."""
import decimal
import unittest

from sante_conector import carga_mapa, mapa, sentinela
from testes.test_l1_prescricao import _T, _Falso

D = decimal.Decimal
R = "decimal_zero_nulo_sem_negativo"


class SolucaoNaoInformada(unittest.TestCase):
    """O falso não resolve chave da origem (unidade, profissional): os avisos delas são iguais em todas as linhas e a
    comparação é contra a linha de base (o mesmo registro com o valor informado)."""

    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(_T))}

    def _linha(self, tab, **extra):
        p = self.plano[tab]
        linha = {c["coluna"]: None for cs in p["colunas"].values() for c in cs if c.get("coluna")}
        linha.update(extra)
        vals, campos, pend, recusa, _adiadas = _Falso(p)._valores(p, linha, "1")
        if vals is not None and recusa is None:
            carga_mapa.CargaMapa._senao_destino(p, p["destinos"], vals, campos, pend, recusa)
        return vals, [r for r, _ in pend], recusa

    def test_regra(self):
        a = sentinela.aplicar
        self.assertEqual([a(R, v) for v in (None, D(0), D("0.000"), 0)], [(None, None)] * 4)
        self.assertEqual(a(R, D("2.500")), (D("2.500"), None))
        self.assertEqual(a(R, 3), (D(3), None))
        self.assertEqual(a(R, D("-1")), (None, "valor_fora_do_dominio"))

    def test_quantidade_a_dispensar_zero_e_nao_informada(self):
        dt = "prescricao_item_solucao_etapa"
        for zero in (D(0), None):
            vals, pend, recusa = self._linha("PRITENSESQ", QTDE=zero, QTDE_DOSE=D(500))
            self.assertIsNone(recusa)
            (_, v), = vals[dt]
            self.assertIsNone(v["quantidade"])
            self.assertEqual(v["dose"], D(500))  # a dose segue: nada se calcula da dose
            self.assertEqual(pend.count("quantidade_nao_informada_na_origem"), 1, pend)
            self.assertNotIn("valor_fora_do_dominio", pend)
        vals, pend, _ = self._linha("PRITENSESQ", QTDE=D(2), QTDE_DOSE=D(2))
        self.assertEqual(vals[dt][0][1]["quantidade"], D(2))
        self.assertNotIn("quantidade_nao_informada_na_origem", pend)
        vals, pend, recusa = self._linha("PRITENSESQ", QTDE=D(-1), QTDE_DOSE=D(2))
        self.assertIsNone(recusa)
        self.assertIsNone(vals[dt][0][1]["quantidade"])
        self.assertIn("valor_fora_do_dominio", pend)

    def test_velocidade_zero_e_nao_informada_e_a_unidade_fica(self):
        dt = "prescricao_item_velocidade"
        vals, pend, recusa = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(0), ID_PRUNIDINFUSAO=1, VOLUME=D(500), ETAPA=1)
        self.assertIsNone(recusa)
        (_, v), = vals[dt]
        self.assertIsNone(v["velocidade"])  # nunca 0 (infusão parada) nem volume/tempo
        self.assertEqual(v["volume_ml"], D(500))
        self.assertEqual(v["origem"], "migracao")
        self.assertEqual(pend.count("velocidade_nao_informada_na_origem"), 1, pend)
        self.assertNotIn("volume_nao_informado_na_origem", pend)
        vals, pend, _ = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(21), ID_PRUNIDINFUSAO=1, VOLUME=D(500), ETAPA=1)
        self.assertEqual(vals[dt][0][1]["velocidade"], D(21))
        self.assertNotIn("velocidade_nao_informada_na_origem", pend)

    def test_volume_zero_e_nao_informado_e_negativo_nao_recusa(self):
        dt = "prescricao_item_velocidade"
        _, base, _ = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(21), ID_PRUNIDINFUSAO=1, VOLUME=D(500), ETAPA=1)
        fora = base.count("valor_fora_do_dominio")
        self.assertNotIn("volume_nao_informado_na_origem", base)
        vals, pend, recusa = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(21), ID_PRUNIDINFUSAO=1, VOLUME=D(0), ETAPA=1)
        self.assertIsNone(recusa)
        self.assertIsNone(vals[dt][0][1]["volume_ml"])
        self.assertEqual(pend.count("volume_nao_informado_na_origem"), 1, pend)
        self.assertEqual(pend.count("valor_fora_do_dominio"), fora, pend)  # antes: +1 (zero não é fora do domínio)
        vals, pend, recusa = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(21), ID_PRUNIDINFUSAO=1, VOLUME=D(-3), ETAPA=1)
        self.assertIsNone(recusa)
        self.assertIsNone(vals[dt][0][1]["volume_ml"])
        self.assertEqual(pend.count("valor_fora_do_dominio"), fora + 1, pend)

    def test_mapa_declara_a_regra_nos_dois_destinos(self):
        for tab, dests in (("PRITENSESQ", {"prescricao_item_solucao_etapa": ["quantidade"],
                                           "protocolo_prescricao_item_componente": ["quantidade"]}),
                           ("PRVELOCINFUSAO", {"prescricao_item_velocidade": ["velocidade", "volume_ml"],
                                               "protocolo_prescricao_item_velocidade": ["velocidade", "volume_ml"]})):
            for dt, cols in dests.items():
                for dc in cols:
                    cs = [c for c in self.plano[tab]["colunas"][dt] if c["destino"] == dc]
                    self.assertEqual({c.get("regra") for c in cs}, {R}, (tab, dt, dc))
                    self.assertTrue(all(c.get("pendencia_se_nulo") for c in cs), (tab, dt, dc))


if __name__ == "__main__":
    unittest.main()
