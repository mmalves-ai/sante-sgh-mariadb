"""J-19c (decisões 137 e 140 do dono): dois fechamentos com prova, pelo comportamento do motor sobre linhas SINTÉTICAS
(valores inventados, nenhum dado real).
- 137: o horário checado de item de PROTOCOLO (o item sem prescrição nem planejamento e com protocolo, o mesmo critério
  do destino_se do protocolo_prescricao_item) não tem paciente: filtrada com prova checagem_item_protocolo_sem_paciente,
  fora das recusas; o horário de item de prescrição ou de planejamento, de item sem protocolo, de item inexistente ou
  sem item segue como antes (entra, ou recusa visível pela referência).
- 140: a assinatura de exame excluído na origem (ID_SILANEXA preenchido sem a linha do exame) fecha filtrada com prova
  assinatura_exame_excluido_origem; com o exame, ou sem exame informado, nada muda.
- Não regressão: as colunas lidas e o destino principal das duas tabelas não mudam.
"""
import unittest

from sante_conector import carga, carga_mapa, mapa

TABS = {"PRCHKGERAL", "PREXAMEASSINATURA"}
R137, R140 = "checagem_item_protocolo_sem_paciente", "assinatura_exame_excluido_origem"


def _plano():
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(TABS))}


class _Motor(carga_mapa.CargaMapa):
    """Sem banco: a encadeada da ORIGEM responde pelo dicionário `pais` {(tabela, valor, coluna do pai): resultado};
    ausente = pai inexistente."""

    def __init__(self, pais):  # noqa: D401
        self.pais = pais
        self._cod = {}

    def _seguir(self, linha, nome, passos, pend=None, *a, **k):
        chave = (passos[0]["tabela"], linha.get(nome), passos[-1].get("coluna"))
        if chave not in self.pais:
            return None, None, "pai_inexistente"
        r = self.pais[chave]
        return (None, None, r) if r == "pai_ambiguo" else (r, None, None)


def _item(i, presc=None, plan=None, prot=None):
    """O item PRLANGERAL `i` existe na origem com estas ligações."""
    return {("PRLANGERAL", i, "ID_PRPRESC"): presc, ("PRLANGERAL", i, "ID_PRPLANPRESC"): plan,
            ("PRLANGERAL", i, "ID_PRPROTGERAL"): prot, ("PRLANGERAL", i, "ID"): i}


class _Base(unittest.TestCase):
    TAB = REGRA = None

    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()
        fs = [f for f in cls.plano[cls.TAB]["filtros"] if f.get("regra") == cls.REGRA]
        assert len(fs) == 1, fs
        cls.f = fs[0]

    def _fora(self, linha, pais):
        pend = []
        return (not _Motor(pais)._cond(linha, self.f, pend)), pend


class D137HorarioDeItemDeProtocolo(_Base):
    TAB, REGRA = "PRCHKGERAL", R137

    def test_item_de_protocolo_fecha_filtrada_com_prova(self):
        fora, pend = self._fora({"ID_PRLANGERAL": 10}, _item(10, prot=7))
        self.assertTrue(fora)
        self.assertEqual(pend, [])                                  # a ausência é a prova, sem pendência a mais
        self.assertIn(R137, carga.FILTROS_COM_PROVA)
        self.assertTrue(carga.filtrada((None, 0, "", R137, carga.GRAVIDADE_FILTRO)))

    def test_demais_horarios_nao_mudam(self):
        self.assertFalse(self._fora({"ID_PRLANGERAL": 1}, _item(1, presc=5, prot=7))[0])   # item da prescrição
        self.assertFalse(self._fora({"ID_PRLANGERAL": 2}, _item(2, plan=6, prot=7))[0])    # item do planejamento
        self.assertFalse(self._fora({"ID_PRLANGERAL": 3}, _item(3))[0])                    # sem nenhuma ligação
        self.assertFalse(self._fora({"ID_PRLANGERAL": 4}, {})[0])        # item inexistente: a referência recusa
        self.assertFalse(self._fora({"ID_PRLANGERAL": None}, {})[0])     # sem item: segue como antes

    def test_ambiguo_segue_visivel(self):
        pais = dict(_item(9, prot=7))
        pais[("PRLANGERAL", 9, "ID_PRPRESC")] = "pai_ambiguo"
        pais[("PRLANGERAL", 9, "ID_PRPLANPRESC")] = "pai_ambiguo"
        pais[("PRLANGERAL", 9, "ID")] = "pai_ambiguo"
        fora, pend = self._fora({"ID_PRLANGERAL": 9}, pais)
        self.assertTrue(fora)
        self.assertIn(("pai_ambiguo", "media"), pend)


class D140AssinaturaDeExameExcluido(_Base):
    TAB, REGRA = "PREXAMEASSINATURA", R140

    def test_exame_excluido_fecha_filtrada_com_prova(self):
        fora, pend = self._fora({"ID_SILANEXA": 55}, {})
        self.assertTrue(fora)
        self.assertEqual(pend, [])
        self.assertIn(R140, carga.FILTROS_COM_PROVA)
        self.assertTrue(carga.filtrada((None, 0, "", R140, carga.GRAVIDADE_FILTRO)))

    def test_com_exame_ou_sem_exame_informado_nao_muda(self):
        self.assertFalse(self._fora({"ID_SILANEXA": 56}, {("SILANEXA", 56, "ID"): 56})[0])
        self.assertFalse(self._fora({"ID_SILANEXA": None}, {})[0])


class NaoRegressao(unittest.TestCase):
    """As colunas lidas (o hash da linha) e o destino principal não mudam: conferido no host contra a base 50bc7be99
    (planejar das duas tabelas, destinos e lidas idênticos)."""

    def test_principal_e_lidas(self):
        plano = _plano()
        self.assertEqual(plano["PRCHKGERAL"]["destinos"][0], "horario_administracao")
        self.assertEqual(plano["PREXAMEASSINATURA"]["destinos"][0], "exame_item_assinatura")
        self.assertEqual((len(plano["PRCHKGERAL"]["lidas"]), len(plano["PREXAMEASSINATURA"]["lidas"])), (34, 3))
        self.assertIn("ID_PRLANGERAL", plano["PRCHKGERAL"]["lidas"])
        self.assertIn("ID_SILANEXA", plano["PREXAMEASSINATURA"]["lidas"])


if __name__ == "__main__":
    unittest.main()
