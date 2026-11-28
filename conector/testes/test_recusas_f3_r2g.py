"""Recusas fase 3, rodada 2, lote R2g (acabamento): `juntar_nao_vazios` no `#codigo_derivado:A+B:n` (sem '_' solto
quando uma coluna está vazia), `pendencia_se_nulo` só onde o `se:` da coluna vale, e as linhas do mapa que usam os
dois (saída a paciente sem atendimento; título a receber de devedor não identificado). Sem banco, só dados falsos."""
import os
import unittest

from sante_conector import mapa
try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa")
ESPECIAL = "#codigo_derivado:COD+OBS:2000:Prefixo falso "


def _col(coluna, destino, **kw):
    return dict({"coluna": coluna, "destino": destino, "regra": "texto", "depara": "", "referencia": "",
                 "valores": None}, **kw)


class JuntarNaoVazios(unittest.TestCase):
    def _texto(self, linha, **kw):
        cm = motor()
        return cm._texto_fonte(dict({"coluna": ESPECIAL, "regra": ""}, **kw), linha)

    def test_so_as_colunas_com_valor(self):
        self.assertEqual(self._texto({"COD": "12", "OBS": None}, juntar_nao_vazios=True), "12")
        self.assertEqual(self._texto({"COD": "12", "OBS": "   "}, juntar_nao_vazios=True), "12")
        self.assertEqual(self._texto({"COD": "12", "OBS": "nota falsa"}, juntar_nao_vazios=True), "12_nota falsa")
        self.assertEqual(self._texto({"COD": None, "OBS": "nota falsa"}, juntar_nao_vazios=True), "nota falsa")
        self.assertIsNone(self._texto({"COD": None, "OBS": None}, juntar_nao_vazios=True))

    def test_sem_a_opcao_continua_como_antes(self):
        self.assertEqual(self._texto({"COD": "12", "OBS": None}), "12_")
        self.assertIsNone(self._texto({"COD": None, "OBS": None}))

    def test_validador_so_aceita_no_codigo_derivado_com_varias_colunas(self):
        self.assertIn("juntar_nao_vazios", mapa.OPCOES_COLUNA)
        tabs = [{"tabela": "T", "tabelas_destino": "d"}]
        ok = [{"tabela": "T", "coluna": ESPECIAL, "destino": "d.a", "via": "juntar_nao_vazios"}]
        ruim = [{"tabela": "T", "coluna": "#codigo_derivado:COD:20", "destino": "d.a", "via": "juntar_nao_vazios"},
                {"tabela": "T", "coluna": "OBS", "destino": "d.b", "via": "juntar_nao_vazios"}]
        self.assertFalse([e for e in mapa.erros_especiais_e_opcoes(ok, tabs, {}) if "juntar_nao_vazios" in e])
        self.assertEqual(len([e for e in mapa.erros_especiais_e_opcoes(ruim, tabs, {})
                              if "juntar_nao_vazios" in e]), 2)


class PendenciaSeNuloComCondicao(unittest.TestCase):
    def _pend(self, linha):
        cm = motor()
        cm.info = {"d": {c: (True, "varchar", None, False, None) for c in ("a", "b")}}
        cols = [_col("A", "a"), _col("B", "a", se=mapa.condicao("K=1,3"), pendencia_se_nulo="regra_falsa")]
        p = {"tabela": "T", "destinos": ["d"], "opcoes": {"d": {}}, "colunas": {"d": cols}, "duas_fases": {"T"}}
        vals, _, pend, recusa, _ = cm._valores(p, linha, "1")
        return vals["d"][0][1]["a"], pend

    def test_so_onde_a_condicao_vale(self):
        self.assertEqual(self._pend({"A": None, "B": None, "K": 1}), (None, [("regra_falsa", "media")]))
        self.assertEqual(self._pend({"A": None, "B": None, "K": 3}), (None, [("regra_falsa", "media")]))
        self.assertEqual(self._pend({"A": None, "B": None, "K": 2}), (None, []))   # fora do `se:`: sem pendência
        self.assertEqual(self._pend({"A": "x", "B": None, "K": 1}), ("x", []))     # a 1ª deu o valor
        self.assertEqual(self._pend({"A": None, "B": "y", "K": 1}), ("y", []))


class PendenciaSeSoDaPendencia(unittest.TestCase):
    """R2g, correção: `pendencia_se:` limita a pendência, nunca o valor da coluna."""
    def _pend(self, linha):
        cm = motor()
        cm.info = {"d": {c: (True, "varchar", None, False, None) for c in ("a", "b")}}
        cols = [_col("A", "a"), _col("B", "a", pendencia_se=mapa.condicao("K=1,3"), pendencia_se_nulo="regra_falsa")]
        p = {"tabela": "T", "destinos": ["d"], "opcoes": {"d": {}}, "colunas": {"d": cols}, "duas_fases": {"T"}}
        vals, _, pend, recusa, _ = cm._valores(p, linha, "1")
        return vals["d"][0][1]["a"], pend

    def test_valor_em_qualquer_destino_pendencia_so_na_condicao(self):
        self.assertEqual(self._pend({"A": None, "B": None, "K": 1}), (None, [("regra_falsa", "media")]))
        self.assertEqual(self._pend({"A": None, "B": None, "K": 2}), (None, []))
        self.assertEqual(self._pend({"A": None, "B": "y", "K": 2}), ("y", []))   # fora da condição: o valor fica
        self.assertEqual(self._pend({"A": None, "B": "y", "K": 3}), ("y", []))

    def test_validador_recusa_condicao_mal_formada(self):
        tabs = [{"tabela": "T", "tabelas_destino": "d"}]
        ruim = [{"tabela": "T", "coluna": "B", "destino": "d.a", "via": "pendencia_se:"}]
        ok = [{"tabela": "T", "coluna": "B", "destino": "d.a", "via": "pendencia_se:K=1,3"}]
        self.assertTrue([e for e in mapa.erros_especiais_e_opcoes(ruim, tabs, {}) if "pendencia_se:" in e])
        self.assertFalse([e for e in mapa.erros_especiais_e_opcoes(ok, tabs, {}) if "pendencia_se:" in e])


class LinhasDoMapa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = mapa.ler_colunas_declaradas(DECL)

    def _via(self, tab, col, dest):
        (c,) = [c for c in self.cols if c["tabela"] == tab and c["coluna"] == col and c["destino"] == dest]
        return c["via"].split(";")

    def test_saida_a_paciente_sem_atendimento_deixa_pendencia(self):
        via = self._via("GECADSAI", "ID", "documento_estoque.atendimento_id")
        self.assertNotIn("se:DEST=1,3", via)          # o valor da 3ª fonte não é limitado ao destino
        self.assertIn("pendencia_se:DEST=1,3", via)   # só a pendência é
        self.assertIn("pendencia_se_nulo:saida_paciente_sem_atendimento", via)

    def test_titulo_de_devedor_nao_identificado_junta_so_os_com_valor(self):
        (c,) = [c for c in self.cols if c["tabela"] == "MFCTAREC" and c["coluna"].startswith("#codigo_derivado:COD+OBS")
                and c["destino"] == "titulo_receber.observacao"]
        self.assertIn("juntar_nao_vazios", c["via"].split(";"))

    def test_origem_do_lancamento_tres_concorrentes_em_ordem(self):
        mod = [c for c in self.cols if c["tabela"] == "COTP_ORIGEM_LANCAMENTO"
               and c["destino"] == "origem_lancamento_contabil.modulo"]
        self.assertEqual([c["coluna"] for c in mod], ["DESCRICAO", "ID", "=~contabil"])
        self.assertEqual(["senao" in c["via"].split(";") for c in mod], [False, True, True])


if __name__ == "__main__":
    unittest.main()
