"""Rodada J (J1, 30/11/2026): recusas residuais do ensaio 8 em laboratório, prontuário e suprimentos. Dados falsos.
- SITBGRAN: grandeza sem o exame no ato, com a gêmea no ato verdadeiro (pelo mnemônico), fecha REDUNDANTE; sem a
  gêmea segue visível (o presumido pelo mnemônico saiu: batia na chave única e recusava a gêmea que as fórmulas usam);
- TBHORARIODOSE: posição acima do número de doses do pai não grava (`COL<=[OUTRA>T>X]`, pendência baixa);
- PRSAE_LIKERT: ponto fora de 1..5 não grava (pendência baixa ponto_fora_da_escala);
- SIPAROUT/SIPAREND: login em branco entra no nível usuário sem usuário, só no migrado (rodada K, sem escopo presumido);
- SITPEQV: apoio com nome e sem código recebe o código derivado da interface; GESUBGRU: grupo 0 é chave;
- GEITENS_TBPRINC: a ligação repetida pelo princípio de mesmo nome ADOTA a primeira;
- TBUNIDMEDIDA_PRINC_VALID: a unidade pela unidade de medida que a unidade de prescrição gravou (adota ou cria)."""
import unittest

from sante_conector import carga, carga_mapa, mapa

_PLANOS = {}


def _plano(tab):
    if tab not in _PLANOS:
        _PLANOS[tab] = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {tab})}[tab]
    return _PLANOS[tab]


def _cm(pais=None, alternativas=None):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    pais = pais or {}
    c._coluna_pai = lambda t, col: pais.get((t, col), {})
    c._chave_alternativa = lambda t, arg: (alternativas or {}).get((t, arg), {})
    return c


def _col(p, dt, destino, coluna=None):
    return [c for c in p["colunas"][dt] if c["destino"] == destino and (coluna is None or c["coluna"] == coluna)]


def _regra_fora(p, c, linha):
    f = next((f for f in p["filtros"] if not c._cond(linha, f, [])), None)
    return f and f["regra"]


class GrandezaSemExameNoAto(unittest.TestCase):
    def setUp(self):
        self.p = _plano("SITBGRAN")
        self.col = _col(self.p, "grandeza_laudo", "exame_id", "ATO")[0]
        # SITBGRAN chave COD|EXAME|ATO: a gêmea no ato 9 (onde o exame GLI existe); a órfã no ato 3
        self.c = _cm(pais={("SITBGRAN", "NOME"): {"1|GLI|9": "Glicose"}, ("SITBGRAN", "SIGLA"): {"1|GLI|9": None}},
                     alternativas={("SITABPRO", "CODALF"): {"GLI": "9|GLI"}})
        self.c.__dict__["_sitabpro_ato"] = None
        pais = {("SITABPRO", "ATO"): {"9|GLI": 9}}
        orig = self.c._coluna_pai
        self.c._coluna_pai = lambda t, col: pais.get((t, col)) or orig(t, col)

    def test_sem_presumido_pelo_mnemonico(self):
        # rodada K (K1): o presumido pelo mnemônico só vale com nome ou sigla diferente da gêmea (test_k1_residuais)
        outras = [x for x in _col(self.p, "grandeza_laudo", "exame_id") if x is not self.col]
        self.assertTrue(outras and all(x.get("se") for x in outras))

    def test_orfa_com_gemea_fecha_redundante(self):
        self.assertTrue(self.col.get("pai_inexistente_redundante"))
        linha = {"COD": 1, "EXAME": "GLI", "ATO": 3, "NOME": "Glicose"}
        self.assertEqual(self.c._fecho_l("SITBGRAN", "1|GLI|3", linha, self.col), carga.DESCARTADA_REDUNDANTE)

    def test_orfa_sem_gemea_segue_visivel(self):
        linha = {"COD": 2, "EXAME": "GLI", "ATO": 3, "NOME": "Outra"}
        self.assertIsNone(self.c._fecho_l("SITBGRAN", "2|GLI|3", linha, self.col))
        linha = {"COD": 1, "EXAME": "XYZ", "ATO": 3, "NOME": "Sem exame"}  # mnemônico sem exame: nunca fecha
        self.assertIsNone(self.c._fecho_l("SITBGRAN", "1|XYZ|3", linha, self.col))


class DoseAlemDoNumeroDeDoses(unittest.TestCase):
    def test_filtro(self):
        p = _plano("TBHORARIODOSE")
        c = _cm(pais={("TBNUMDOSE", "NUM_DOSE"): {"10": 1, "20": 4}})
        self.assertIsNone(_regra_fora(p, c, {"ID_TBNUMDOSE": 10, "ORDEM": 1, "HORARIO": "0800"}))
        self.assertIsNone(_regra_fora(p, c, {"ID_TBNUMDOSE": 20, "ORDEM": 4, "HORARIO": "2200"}))
        self.assertEqual(_regra_fora(p, c, {"ID_TBNUMDOSE": 10, "ORDEM": 2, "HORARIO": "0800"}),
                         "dose_alem_do_numero_de_doses")
        pend = []  # sem o pai: fora, com a pendência visível
        f = next(f for f in p["filtros"] if f["regra"] == "dose_alem_do_numero_de_doses")
        self.assertFalse(c._cond({"ID_TBNUMDOSE": 99, "ORDEM": 1}, f, pend))
        self.assertTrue(pend)

    def test_condicao_mal_formada(self):
        self.assertIsNone(mapa.condicao("ORDEM<=[ID_TBNUMDOSE>TBNUMDOSE]"))


class PontoForaDaEscala(unittest.TestCase):
    def test_filtro(self):
        p, c = _plano("PRSAE_LIKERT"), _cm()
        for v in ("1", " 3", "5"):
            self.assertIsNone(_regra_fora(p, c, {"ID": 1, "PONTO_LIKERT": v}))
        for v in ("NA", "0", "6", None):
            self.assertEqual(_regra_fora(p, c, {"ID": 1, "PONTO_LIKERT": v}), "ponto_fora_da_escala")


class PreferenciaPadraoDoSetor(unittest.TestCase):
    def test_nivel_pelo_login(self):
        for tab in ("SIPAROUT", "SIPAREND"):
            cols = _col(_plano(tab), "parametro_valor", "nivel")
            c = _cm()
            vale = lambda linha: [x["coluna"] for x in cols if c._cond(linha, x["se"])]  # noqa: E731
            self.assertEqual([x["coluna"] for x in cols], ["=usuario"], tab)  # rodada K: sem o =~rede presumido
            self.assertFalse(cols[0].get("se"), tab)  # vale com e sem login
            u = _col(_plano(tab), "parametro_valor", "usuario_id")
            self.assertEqual(u[0].get("pendencia_se_nulo"), "preferencia_sem_usuario_na_origem", tab)


class CodigosEReferencias(unittest.TestCase):
    def test_apoio_com_nome_sem_codigo(self):
        cols = _col(_plano("SITPEQV"), "laboratorio_apoio", "codigo")
        d = [x for x in cols if x["coluna"].startswith("#codigo_derivado:CODIGO")]
        self.assertEqual(len(d), 1)
        c = _cm()
        self.assertTrue(c._cond({"NOME_LABORATORIO": "Apoio X"}, d[0]["se"]))
        self.assertFalse(c._cond({"NOME_LABORATORIO": None}, d[0]["se"]))

    def test_grupo_zero_e_chave(self):
        self.assertTrue(_col(_plano("GESUBGRU"), "subgrupo_insumo", "grupo_insumo_id")[0].get("zero_e_chave"))

    def test_ligacao_principio_adota(self):
        op = _plano("GEITENS_TBPRINC")["opcoes"]["insumo_principio_ativo"]
        self.assertEqual(sorted(op.get("adotar") or ()), ["insumo_id", "principio_ativo_cliente_id"])

    def test_unidade_pela_unidade_de_medida_da_prescricao(self):
        p = _plano("TBUNIDADEMEDIDA")
        self.assertIn("unidade_medida", p["destinos"])
        op = p["opcoes"]["unidade_medida"]
        self.assertTrue(op.get("antes") and op.get("opcional"), op)
        self.assertEqual(op.get("adotar"), ["codigo"])
        ps = _col(_plano("TBUNIDMEDIDA_PRINC_VALID"), "tipo_validacao_dose_unidade", "unidade_medida_id")[0]["passos"]
        self.assertEqual((ps[-1]["tabela"], ps[-1].get("destino")), ("TBUNIDADEMEDIDA", "unidade_medida"))


if __name__ == "__main__":
    unittest.main()
