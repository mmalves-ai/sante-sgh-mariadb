"""Rodada K (K1, 30/11/2026): achados da revisão J3 no laboratório. Dados falsos.
- SITBGRAN: a grandeza sem o exame no ato fecha REDUNDANTE só quando a gêmea do ato verdadeiro (mesmo código) tem o
  MESMO nome e a MESMA sigla (duplicata exata, `COL==[OUTRA>T>X]`); com nome ou sigla diferente ENTRA no exame pelo
  mnemônico (valor_presumido) com o código derivado do código e do ato (o da origem é da gêmea), sem perder nome nem
  sigla. A gêmea grava com o código da origem, e a fórmula (SIFORMUL) e as variáveis (SIVARFORMULA) a acham.
- O comparador de texto pela encadeada: nulo e vazio iguais; pai que não acha fica FORA nos dois sentidos, sem
  pendência (a guarda é avaliada em toda linha)."""
import unittest

from sante_conector import carga, carga_mapa, mapa

_PLANOS = {}
_G = "COD>SITBGRAN(COD,EXAME,EXAME>SITABPRO.CODALF>ATO)"


def _plano(tab):
    if tab not in _PLANOS:
        _PLANOS[tab] = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {tab})}[tab]
    return _PLANOS[tab]


def _cm():
    """A gêmea 1|GLI|9 (Glicose, sigla GL) no ato 9, onde o exame GLI existe; 2|GLI|9 sem sigla."""
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    pais = {("SITBGRAN", "NOME"): {"1|GLI|9": "Glicose", "2|GLI|9": "Ureia"},
            ("SITBGRAN", "SIGLA"): {"1|GLI|9": "GL  ", "2|GLI|9": None},
            ("SITABPRO", "ATO"): {"9|GLI": 9}}
    alt = {("SITABPRO", "CODALF"): {"GLI": "9|GLI"}}
    c._coluna_pai = lambda t, col: pais.get((t, col), {})
    c._chave_alternativa = lambda t, arg: alt.get((t, arg), {})
    c.__dict__["_sitabpro_ato"] = None
    return c


def _cols(dest, coluna=None):
    return [c for c in _plano("SITBGRAN")["colunas"]["grandeza_laudo"]
            if c["destino"] == dest and (coluna is None or c["coluna"] == coluna)]


def _vale(c, col, linha):
    return all(c._cond(linha, x) for x in (col.get("se"),) if x) if col.get("se") else True


class ComparadorDeTextoPelaEncadeada(unittest.TestCase):
    def test_igual_e_diferente(self):
        c = _cm()
        ig, dif = mapa.condicao("NOME==[%s>NOME]" % _G), mapa.condicao("NOME<>[%s>NOME]" % _G)
        linha = {"COD": 1, "EXAME": "GLI", "ATO": 3, "NOME": " Glicose "}
        self.assertTrue(c._cond(linha, ig))
        self.assertFalse(c._cond(linha, dif))
        linha["NOME"] = "Glicemia"
        self.assertFalse(c._cond(linha, ig))
        self.assertTrue(c._cond(linha, dif))
        sig = mapa.condicao("SIGLA==[%s>SIGLA]" % _G)  # nulo e vazio iguais entre si
        self.assertTrue(c._cond({"COD": 2, "EXAME": "GLI", "ATO": 3, "SIGLA": "  "}, sig))
        pend = []  # sem a gêmea: fora nos dois sentidos; a guarda não gera pendência (a da referência é a visível)
        sem = {"COD": 7, "EXAME": "GLI", "ATO": 3, "NOME": "X"}
        self.assertFalse(c._cond(sem, ig, pend))
        self.assertFalse(c._cond(sem, dif, pend))
        self.assertEqual(pend, [])


class GrandezaDuplicataExata(unittest.TestCase):
    def setUp(self):
        self.c = _cm()
        self.ato = _cols("exame_id", "ATO")[0]

    def test_duplicata_exata_fecha_redundante(self):
        linha = {"COD": 1, "EXAME": "GLI", "ATO": 3, "NOME": "Glicose", "SIGLA": "GL"}
        self.assertEqual(self.c._fecho_l("SITBGRAN", "1|GLI|3", linha, self.ato), carga.DESCARTADA_REDUNDANTE)
        # e nenhuma via de entrada vale para ela (não grava duas vezes)
        for col in _cols("exame_id", "EXAME") + _cols("codigo"):
            if col["coluna"] != "COD":
                self.assertFalse(_vale(self.c, col, linha), col["coluna"])

    def test_nome_ou_sigla_diferente_entra(self):
        for linha in ({"COD": 1, "EXAME": "GLI", "ATO": 3, "NOME": "Glicemia", "SIGLA": "GL"},
                      {"COD": 1, "EXAME": "GLI", "ATO": 3, "NOME": "Glicose", "SIGLA": "GX"}):
            self.assertIsNone(self.c._fecho_l("SITBGRAN", "1|GLI|3", linha, self.ato), linha)
            ex = [x for x in _cols("exame_id", "EXAME") if _vale(self.c, x, linha)]
            self.assertEqual(len(ex), 1, linha)
            self.assertTrue(ex[0].get("presumida"), ex[0])  # aviso: valor_presumido
            # o exame pelo mnemônico é o do ato verdadeiro
            self.assertEqual(ex[0]["passos"][-1]["tabela"], "SITABPRO")
            cod = [x for x in _cols("codigo") if _vale(self.c, x, linha)]
            self.assertEqual(cod[0]["coluna"], "#codigo_derivado:COD+ATO:30", linha)  # antes do COD da origem
            self.assertTrue(cod[0].get("presumida"))
            self.assertEqual(carga_mapa.codigo_derivado("1_3", 30)[0], "1_3")  # nunca o "1" da gêmea
        # nome e sigla seguem da própria linha
        self.assertEqual([x["coluna"] for x in _cols("descricao")], ["NOME"])
        self.assertEqual([x["coluna"] for x in _cols("sigla")], ["SIGLA"])

    def test_gemea_grava_com_o_codigo_da_origem(self):
        linha = {"COD": 1, "EXAME": "GLI", "ATO": 9, "NOME": "Glicose", "SIGLA": "GL"}
        cod = [x for x in _cols("codigo") if _vale(self.c, x, linha)]
        self.assertEqual(cod[0]["coluna"], "COD")  # a gêmea (sem o par da órfã): o código da origem, a fórmula acha

    def test_formula_e_variavel_pela_gemea(self):
        f = [c for c in _plano("SIFORMUL")["colunas"]["formula_calculo"] if c["destino"] == "grandeza_laudo_id"]
        self.assertEqual(f[0]["passos"][-1]["tabela"], "SITBGRAN")
        v = [c for c in _plano("SIVARFORMULA")["colunas"]["variavel_formula"] if c["destino"] == "formula_calculo_id"]
        self.assertEqual(v[0]["passos"][-1]["tabela"], "SIFORMUL")


class ComportamentoDasLigacoes(unittest.TestCase):
    """Revisão J3 (6): o comportamento, não só o texto do mapa."""

    def test_grupo_zero_liga_ao_grupo_de_chave_zero(self):
        col = [x for x in _plano("GESUBGRU")["colunas"]["subgrupo_insumo"] if x["destino"] == "grupo_insumo_id"][0]
        zero = bool(col.get("zero_e_chave"))
        for pais, esperado in (([("0", ()), ("1", ())], (5, None, None)), ([("1", ())], (None, None, None))):
            c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
            c._ler_pai = lambda tab, cols, pais=pais: pais
            c._referencia_chave = lambda t, ch, co, ref, k: (5, None, None) if k == "0" else (None, "x", "media")
            self.assertEqual(c._referencia("GESUBGRU", "9", "GRU", "GEGRUPOS", 0, zero=zero), esperado)

    def _adota(self, dt, v, adotar):
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        sql = []
        c._todas = lambda q, a=(): sql.append((q, a)) or [(42,)]
        c._mesclar = lambda *a: None
        return c._gravar_ou_adotar(dt, v, adotar), sql

    def test_ligacao_repetida_do_principio_adota_a_primeira(self):
        op = _plano("GEITENS_TBPRINC")["opcoes"]["insumo_principio_ativo"]
        (rid, adotado), sql = self._adota("insumo_principio_ativo", {"insumo_id": 7, "principio_ativo_cliente_id": 3},
                                          op["adotar"])
        self.assertEqual((rid, adotado), (42, True))
        self.assertIn("insumo_id", sql[0][0])

    def test_unidade_de_prescricao_adota_a_unidade_de_medida_pelo_codigo(self):
        op = _plano("TBUNIDADEMEDIDA")["opcoes"]["unidade_medida"]
        (rid, adotado), sql = self._adota("unidade_medida", {"codigo": "MG", "sigla": "mg", "uso_dose": 1},
                                          op["adotar"])
        self.assertEqual((rid, adotado), (42, True))
        self.assertEqual(sql[0][1], ("MG",))


if __name__ == "__main__":
    unittest.main()
