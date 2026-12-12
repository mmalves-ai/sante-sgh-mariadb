"""S14-A2 (12/12/2026): três recusas da cauda pelo COMPORTAMENTO do motor (`_valores` e `_gravar_ou_adotar` sobre o
plano real do mapa), com os TIPOS REAIS da cópia. Só dados falsos.
- regra de repasse (TBREPGER) com percentual E valor fixo (PERC NUMERIC(6,4), VALOR NUMERIC(10,2); 1 de 105.430 na
  cópia; antes: 4025 no CHECK ck_regra_repasse_item_valor): vale o percentual, como no cálculo do produto, e o valor
  fixo fica zero com o aviso médio valor_fixo_com_percentual;
- lote da dispensação (GECTRVMM) cujo documento de saída não tem cabeçalho na origem (GECADSAI ausente: 3 linhas na
  cópia, 1 com lote; ANO/MES SMALLINT, DOC/ITEM INTEGER, LOTE VARCHAR(30) em bytes do leitor): o lote é achado pelo
  insumo e lote, presumido e visível; antes: lote_insumo_id NULL e 1048;
- equivalência TUSS (TBREFMEMTUSS) que resolve o mesmo item, termo e início de outra linha da origem: adotada
  (redundante), em vez de 1062 em uq_equivalencia_matmed_tuss_par."""
import datetime
import decimal
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4

D = decimal.Decimal


def _valores(cm, p, lin, chave="1"):
    cm.info = {dt: {x["destino"]: (False, C4._tipo(x["destino"]), None, False, None) for x in p["colunas"][dt]}
               for dt in p["destinos"]}
    vals, _, pend, _, _ = cm._valores(dict(p, duas_fases=set()), lin, chave)
    return vals, {x[0]: x[1] for x in pend}


def _repasse(perc, valor):
    p = C4._plano("TBREPGER")
    cm = C4._mk({"TBREPGER": (["ID"], [])}, {}, chaves={"TBREPGER": ["ID"]})
    lin = C4._linha(p, ID=1, PERC=perc, VALOR=valor, DATA=datetime.date(2022, 1, 1), MED_PRS=b"P", TIPO_CTA=b"E",
                    CONV=0, ESP=0, UNID=0, CDC=0, TIPO_LAN=0, ATO=0, LOCAL=0, COOP=0)
    vals, pend = _valores(cm, p, lin)
    return dict(vals["regra_repasse_item"][0][1]), pend


class RepassePercentualEValorFixo(unittest.TestCase):
    def test_os_dois_vale_o_percentual_com_aviso_medio(self):
        item, pend = _repasse(D("50.0000"), D("125.00"))
        self.assertEqual(D(str(item["percentual"])), D("50"))
        self.assertEqual(D(str(item["valor_fixo"])), 0)  # o CHECK (percentual > 0) <> (valor_fixo > 0) passa
        self.assertEqual(pend.get("valor_fixo_com_percentual"), "media")

    def test_so_valor_fixo_segue_o_valor(self):
        item, pend = _repasse(D("0.0000"), D("125.00"))
        self.assertEqual(D(str(item["valor_fixo"])), D("125"))
        self.assertNotIn("valor_fixo_com_percentual", pend)

    def test_so_percentual_segue_sem_aviso(self):
        item, pend = _repasse(D("50.0000"), D("0.00"))
        self.assertEqual(D(str(item["percentual"])), D("50"))
        self.assertEqual(D(str(item["valor_fixo"])), 0)
        self.assertNotIn("valor_fixo_com_percentual", pend)

    def test_nenhum_segue_o_presumido_zero_da_regra_migrada(self):
        item, pend = _repasse(None, None)
        self.assertNotIn("valor_fixo_com_percentual", pend)
        self.assertIn("valor_presumido", pend)


VALMEM = ["ID", "ITEM", "LOTE", "LOCAL", "DATA"]


def _lote(gevalmem, gecadsai=(), gravadas=None):
    p = C4._plano("GECTRVMM")
    dados = {"GECTRVMM": (["ANO", "MES", "DOC", "ITEM", "LOTE", "DATA"], []),
             "GEVALMEM": (VALMEM, list(gevalmem)),
             "GECADSAI": (["ID", "ANO", "MES", "DOC", "ARM"], list(gecadsai)),
             "GELANSAI": (["ID_GELANSAI", "ANO", "MES", "DOC", "ITEM", "SEQ"], [(5, 2020, 1, 1979, 777, 1)])}
    g = {"GELANSAI": {"5": C4.gravada(40)}}
    g.update(gravadas or {})
    cm = C4._mk(dados, g, chaves={"GEVALMEM": ["ID"], "GECADSAI": ["ID"], "GELANSAI": ["ID_GELANSAI"],
                                  "GECTRVMM": ["ANO", "MES", "DOC", "ITEM", "DATA", "LOTE"]})
    cm.seq = {"DOC": 1}
    lin = C4._linha(p, ANO=2020, MES=1, DOC=1979, ITEM=777, LOTE=b"G828", QTDE=D("1.000"),
                    DATA=datetime.date(2024, 12, 28))
    vals, pend = _valores(cm, p, lin, "2020|1|1979|777|2024-12-28|G828")
    ml = dict(vals["movimento_lote"][0][1]) if vals and vals.get("movimento_lote") else {}
    return ml, pend


class LoteSemCabecalhoDoDocumento(unittest.TestCase):
    def test_lote_unico_achado_pelo_insumo_presumido_visivel(self):
        ml, pend = _lote([(1, 777, b"G828", 10, datetime.date(2025, 1, 1)), (2, 777, b"X1", 10, None)],
                         gravadas={"GEVALMEM": {"1": C4.gravada(61), "2": C4.gravada(62)}})
        self.assertEqual(ml.get("lote_insumo_id"), 61)
        self.assertEqual(pend.get("lote_sem_local_do_documento"), "media")
        self.assertEqual(pend.get("valor_presumido"), "baixa")

    def test_lote_em_dois_locais_com_linhas_diferentes_nao_escolhe(self):
        ml, pend = _lote([(1, 777, b"G828", 10, None), (2, 777, b"G828", 11, None)],
                         gravadas={"GEVALMEM": {"1": C4.gravada(61), "2": C4.gravada(62)}})
        self.assertIsNone(ml.get("lote_insumo_id"))
        self.assertIn("pai_ambiguo", pend)

    def test_com_cabecalho_segue_o_lote_do_local_sem_presumir(self):
        ml, pend = _lote([(1, 777, b"G828", 10, None), (2, 777, b"G828", 11, None)],
                         gecadsai=[(9, 2020, 1, 1979, 11)],
                         gravadas={"GEVALMEM": {"1": C4.gravada(61), "2": C4.gravada(62)},
                                   "GECADSAI": {"9": C4.gravada(90)}})
        self.assertEqual(ml.get("lote_insumo_id"), 62)
        self.assertNotIn("lote_sem_local_do_documento", pend)

    def test_lote_ausente_segue_visivel(self):
        ml, pend = _lote([(2, 777, b"X1", 10, None)], gravadas={"GEVALMEM": {"2": C4.gravada(62)}})
        self.assertIsNone(ml.get("lote_insumo_id"))
        self.assertNotIn("lote_sem_local_do_documento", pend)


class EquivalenciaTussRepetida(unittest.TestCase):
    def setUp(self):
        self.p = C4._plano("TBREFMEMTUSS")
        self.cm = C4._mk({}, {})
        self.sql = []

    def _gravar(self, achados):
        cm = self.cm
        cm._todas = lambda sql, args=(): (self.sql.append((sql, args)), achados)[1]
        cm._mesclar = lambda *a, **k: None
        cm._inserir = lambda dt, v: 900
        v = {"item_referencia_matmed_id": 7, "termo_terminologia_id": 8, "vigencia_inicio": datetime.date(2020, 1, 1),
             "vigencia_fim": None, "codigo_tuss_origem": 123, "origem": "migracao"}
        return cm._gravar_ou_adotar("equivalencia_matmed_tuss", v,
                                    self.p["opcoes"]["equivalencia_matmed_tuss"]["adotar"])

    def test_a_chave_de_adocao_e_a_chave_unica_do_destino(self):
        self.assertEqual(self.p["opcoes"]["equivalencia_matmed_tuss"]["adotar"],
                         ["item_referencia_matmed_id", "termo_terminologia_id", "vigencia_inicio"])

    def test_par_ja_gravado_e_adotado(self):
        self.assertEqual(self._gravar([(53,)]), (53, True))
        self.assertIn("`item_referencia_matmed_id`=%s", self.sql[0][0])
        self.assertIn("`vigencia_inicio`=%s", self.sql[0][0])

    def test_par_novo_grava(self):
        self.assertEqual(self._gravar([]), (900, False))


if __name__ == "__main__":
    unittest.main()
