"""Rodada L'' (L''4, 30/11/2026): restos declarados da L', pelo motor sobre linha falsa. Dados falsos.
- Rateio do adiantamento (MFLANGSI TP_LAN 4): a referência `ref:MFADIFOR.(EMPRESA,COD,DOC)=(...)/adiantamento`
  procurava o id do destino SECUNDÁRIO `adiantamento` do pai (`<chave>/adiantamento`), mas o adiantamento é o destino
  PRINCIPAL do MFADIFOR, registrado pela chave pura (carga_mapa._seq_gravado/_seguir). Resultado no ensaio 8: 4.349
  rateios pai_inexistente com só 8 órfãos na origem (4.350 linhas de TP_LAN 4, 4.342 com adiantamento). Corrigido
  no mapa (sem o sufixo); a invariante vale para o mapa inteiro: `/destino` nunca nomeia o destino principal do pai.
- Valor estruturado do exame lançado (PRLANCEXAMEESTRUTURADO) sem resultado: 36 de 36 na origem, sem resultado, sem
  unidade e sem faixa (só o rótulo do elemento); sem resultado o valor nunca entra (ck_exame_lancado_valor_preenchido)
  e fecha como lixo provado (`so_se:RESULTADO!descartada_lixo`)."""
import unittest

from sante_conector import carga, carga_mapa, mapa


class _Falso(carga_mapa.CargaMapa):
    def __init__(self):  # noqa: D401 - sem banco: só a condição da linha e a referência
        self._alt = {}


def _plano(tabs):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(tabs))}


class RestosL4c(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano({"MFLANGSI", "MFADIFOR", "MFCONPAG", "PRLANCEXAMEESTRUTURADO"})

    def _col(self, tab, dest, coluna):
        cs = [c for c in self.plano[tab]["colunas"][dest] if c["destino"] == coluna]
        self.assertEqual(len(cs), 1, (tab, dest, coluna))
        return cs[0]

    def test_rateio_do_adiantamento_liga_pela_chave_principal_do_pai(self):
        col = self._col("MFLANGSI", "rateio_lancamento", "adiantamento_id")
        self.assertEqual(self.plano["MFADIFOR"]["destinos"][0], "adiantamento")
        g = _Falso()
        g._chave_alternativa = lambda tab, cols: {"1|7|99": "55"} if tab == "MFADIFOR" else {}
        linha = {"TP_LAN": 4, "EMPRESA": 1, "FORN": 7, "DOC": 99}
        _v, atual, rec = g._seguir(linha, col["coluna"], col["passos"], [])
        self.assertIsNone(rec)
        # a chave pura é a do destino principal (carga_mapa._seq_gravado: `ch if dt == destinos[0]`)
        self.assertEqual(atual, ("MFADIFOR", "55"))
        _v, atual, rec = g._seguir({"TP_LAN": 4, "EMPRESA": 1, "FORN": 8, "DOC": 99}, col["coluna"], col["passos"], [])
        self.assertEqual(rec, "pai_inexistente")  # órfão de verdade (8 na origem) continua visível

    def test_rateio_do_titulo_a_pagar_segue_pelo_destino_secundario(self):
        col = self._col("MFLANGSI", "rateio_lancamento", "titulo_pagar_id")
        self.assertNotEqual(self.plano["MFCONPAG"]["destinos"][0], "titulo_pagar")
        g = _Falso()
        g._chave_alternativa = lambda tab, cols: {"1|7|99|N|1": "5"} if tab == "MFCONPAG" else {}
        linha = {"TP_LAN": 0, "EMPRESA": 1, "FORN": 7, "DOC": 99, "TIPO": "N", "SERIE": "1"}
        _v, atual, rec = g._seguir(linha, col["coluna"], col["passos"], [])
        self.assertIsNone(rec)
        self.assertEqual(atual, ("MFCONPAG", "5/titulo_pagar"))

    def test_nenhuma_referencia_aponta_o_destino_principal_como_secundario(self):
        m = mapa.carregar_execucao()
        todos = {p["tabela"]: p for p in carga_mapa.planejar(m, {r["tabela"] for r in m["tabelas"]})}
        erros = []
        for t, p in todos.items():
            for dt, cs in p["colunas"].items():
                for c in cs:
                    ps = c.get("passos") or ()
                    if ps and ps[-1].get("destino") and ps[-1].get("tabela") in todos and \
                            ps[-1]["destino"] == todos[ps[-1]["tabela"]]["destinos"][0]:
                        erros.append("%s.%s -> %s/%s" % (t, c["coluna"], ps[-1]["tabela"], ps[-1]["destino"]))
        self.assertEqual(erros, [])

    def test_valor_estruturado_sem_resultado_fecha_como_lixo(self):
        (f,) = self.plano["PRLANCEXAMEESTRUTURADO"]["filtros"]
        self.assertEqual(f["regra"], carga.DESCARTADA_LIXO)
        g = _Falso()
        self.assertFalse(g._cond({"RESULTADO": None, "ELEMENTO": "Hb"}, f))
        self.assertFalse(g._cond({"RESULTADO": "  ", "ELEMENTO": "Hb"}, f))
        self.assertTrue(g._cond({"RESULTADO": "13,2", "ELEMENTO": "Hb"}, f))


if __name__ == "__main__":
    unittest.main()
