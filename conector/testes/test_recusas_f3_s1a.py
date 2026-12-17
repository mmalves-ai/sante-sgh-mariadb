"""Recusas da carga, fase 3 (lote S1a, 28/11/2026): mecanismos do motor, com dados falsos e sem banco.
- `descartada_lixo`: regra de fechamento da linha provada lixo (baixa, agregada pela decisão 65); o filho de pai lixo
  fecha também; `pai_inexistente_lixo` na referência; usuário sem login, nome nem documento; telefone só de zeros.
- condição de linha: `~` (o pai NÃO existe), `?pai_ausente=dentro`, encadeada com chave alternativa composta, e o
  `so_se:` da coluna `inteiro_zero_nulo` (o zero é sem valor).
- `#data_hora_mais:D,H,=<minutos>` (duração literal), `@unico:` com `pendencia_se_nulo`, `sem_vazios_iguais`.
- apelidos do conselho profissional (OUT, OUTRO, CRB -> OUTROS)."""
import datetime
import unittest

from sante_conector import carga, carga_mapa, depara, mapa

LIXO = carga.DESCARTADA_LIXO


def _cm(pai=None):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c._origem_pai = {("TBPAI", "MARCA"): pai or {}}
    return c


class Condicao(unittest.TestCase):
    def test_negacao_e_composta_analisam(self):
        cd = mapa.condicao("~NOME>REAGENDA.(NOME,CRM)=(NOME,CRM)>NOME")
        self.assertIsNotNone(cd)
        self.assertTrue(cd["negar"])
        self.assertEqual(cd["coluna"], "NOME")
        self.assertIsNotNone(cd["passos"])
        self.assertIsNone(cd["valores"])

    def test_formas_antigas_inalteradas(self):
        cd = mapa.condicao("TAB>TBCTRMEM>REF_BRA=N,F,!licenca_nao_comprovada")
        self.assertEqual(cd, {"coluna": "TAB", "passos": cd["passos"], "valores": ["N", "F", ""],
                              "regra": "licenca_nao_comprovada", "cod": None})
        cd = mapa.condicao("LOTE!movimento_sem_lote")
        self.assertEqual((cd["coluna"], cd["passos"], cd["valores"], cd["regra"]),
                         ("LOTE", None, None, "movimento_sem_lote"))

    def test_pai_ausente_dentro_analisa(self):
        cd = mapa.condicao("TAB>TBCTRMEM>REF_BRA=N,F,?pai_ausente=dentro!licenca_nao_comprovada")
        self.assertTrue(cd["pai_ausente_dentro"])
        self.assertEqual((cd["valores"], cd["regra"]), (["N", "F", ""], "licenca_nao_comprovada"))

    def test_negacao_pelo_pai(self):
        cd, pend = mapa.condicao("~TAB>TBPAI>MARCA"), []
        c = _cm({"1": "X"})
        self.assertTrue(c._cond({"TAB": 9}, cd, pend))   # pai inexistente: verdadeira, sem pendência
        self.assertEqual(pend, [])
        self.assertFalse(c._cond({"TAB": 1}, cd, pend))  # pai achado: falsa
        self.assertEqual(pend, [])

    def test_pai_ausente_dentro(self):
        cd, pend = mapa.condicao("TAB>TBPAI>MARCA=N,F,?pai_ausente=dentro!licenca_nao_comprovada"), []
        c = _cm({"1": "F", "3": "T"})
        self.assertTrue(c._cond({"TAB": 1}, cd, pend))
        self.assertFalse(c._cond({"TAB": 3}, cd, pend))
        self.assertEqual(pend, [])
        self.assertTrue(c._cond({"TAB": 9}, cd, pend))   # sem pai: dentro, com o aviso baixo
        self.assertEqual(pend, [("pai_inexistente", "baixa")])
        sem, pend = mapa.condicao("TAB>TBPAI>MARCA=N,F,!licenca_nao_comprovada"), []
        self.assertFalse(c._cond({"TAB": 9}, sem, pend))  # sem a marca: continua fora (regra anterior)
        self.assertEqual(pend, [("pai_inexistente", "media")])

    def test_so_se_zero_nulo(self):
        cd = mapa.condicao("CTA!sem_conteudo_util")
        c = _cm()
        self.assertTrue(c._cond({"CTA": 0}, cd))         # sem a regra da coluna: 0 é valor
        cd["regra_coluna"] = "inteiro_zero_nulo"
        self.assertFalse(c._cond({"CTA": 0}, cd))
        self.assertFalse(c._cond({"CTA": None}, cd))
        self.assertTrue(c._cond({"CTA": 1234}, cd))

    def test_negacao_sem_encadeada(self):
        cd = mapa.condicao("~COL")
        self.assertTrue(_cm()._cond({"COL": None}, cd))
        self.assertFalse(_cm()._cond({"COL": "x"}, cd))


class DuracaoLiteral(unittest.TestCase):
    def test_minutos_literais(self):
        c = _cm()
        c.subtipo = {}
        pend = []
        fim = c._data_hora_mais("T", "1", {"DATA": datetime.date(2020, 1, 2), "HORA": datetime.time(8, 30)},
                                {"coluna": "#data_hora_mais:DATA,HORA,=15"}, pend)
        self.assertEqual(fim, datetime.datetime(2020, 1, 2, 8, 45))
        self.assertEqual(pend, [])
        fim = c._data_hora_mais("T", "1", {"DATA": datetime.date(2020, 1, 2), "HORA": datetime.time(23, 50)},
                                {"coluna": "#data_hora_mais:DATA,HORA,=15"}, pend)
        self.assertEqual(pend, [("virada_de_dia", "baixa")])

    def test_mapa_aceita_literal(self):
        self.assertTrue(mapa._ESPECIAIS.fullmatch("#data_hora_mais:DATA,HORA,=15"))
        self.assertIsNone(mapa._ESPECIAIS.fullmatch("#data_hora_mais:DATA,HORA,=x"))


class Lixo(unittest.TestCase):
    def test_filho_de_pai_lixo_fecha_como_lixo(self):
        c = _cm()
        c.existente = {"TBUSERS": {"": (None, b"h", None, LIXO, "baixa"), "ok": (7, b"h", None, None, None)}}
        self.assertEqual(c._referencia_chave("TBCTRPRTUSU", "1", "USUARIO", "TBUSERS", ""), (None, LIXO, "baixa"))
        self.assertEqual(c._referencia_chave("TBCTRPRTUSU", "2", "USUARIO", "TBUSERS", "ok"), (7, None, None))

    def test_pai_inexistente_lixo_na_referencia(self):
        c = _cm()
        c.existente = {"TBPRESER": {}}
        c.subtipo = {}
        col = {"coluna": "ATO", "regra": "chave_origem", "referencia": "TBPRESER", "depara": None,
               "pai_inexistente_lixo": True}
        p = {"duas_fases": set()}
        x, recusa, _ = c._converter("DIPERMPS", "1", p, {"ATO": 5}, col, 5, [])
        self.assertEqual((x, recusa), (None, (LIXO, "baixa")))
        col.pop("pai_inexistente_lixo")
        pend = []
        x, recusa, _ = c._converter("DIPERMPS", "1", p, {"ATO": 5}, col, 5, pend)
        self.assertEqual((x, recusa, pend), (None, None, [("pai_inexistente", "media")]))

    def test_lixo_agrega_e_gravidade(self):
        self.assertTrue(carga.agregavel(LIXO, "baixa"))
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA[LIXO], "baixa")
        self.assertIn("pai_inexistente_lixo", mapa.OPCOES_COLUNA)

    def test_recusa_lixo_vai_para_a_agregada(self):
        c = carga.Carga.__new__(carga.Carga)
        c._reemitidas, c._buf, c.pend = {}, [], []
        c._nova_atual, c._vista_atual = ("TBUSERS", "k"), None
        c._pendencia("TBUSERS", "k", LIXO, "baixa", recusa=True)
        self.assertEqual(c.pend, [])
        self.assertIsInstance(c._buf[0], carga.Agregada)
        c._pendencia("TBUSERS", "k", "login_ausente", "alta", recusa=True)  # recusa comum: linha a linha
        self.assertEqual(len(c.pend), 1)

    def test_telefone_so_de_zeros_nao_existe(self):
        self.assertFalse(carga.Carga._presente("FONE", "(00) 0000-0000"))
        self.assertFalse(carga.Carga._presente("CELULAR", "000000000"))
        self.assertFalse(carga.Carga._presente("CELULAR", "(  )     -    "))
        self.assertTrue(carga.Carga._presente("FONE", "(51) 3333-0000"))

    def test_lixo_nao_e_retentado(self):
        c = carga.Carga.__new__(carga.Carga)
        c.reprocessar, c.cont = True, {}
        self.assertFalse(c._retentar("TBUSERS", (None, b"h", None, LIXO, "baixa")))
        self.assertTrue(c._retentar("TBUSERS", (None, b"h", None, "login_ausente", "alta")))


class Opcoes(unittest.TestCase):
    def test_sem_vazios_iguais(self):
        o = mapa.opcoes_destino([{"destino": "horario.dia", "via": "desdobrar:SEG_I+SEG_F/seg;sem_vazios_iguais"}])
        self.assertTrue(o["horario"]["sem_vazios_iguais"])

    def test_conselho_apelidos(self):
        self.assertEqual(depara.norm_conselho("OUT"), "OUTROS")
        self.assertEqual(depara.norm_conselho("CRB"), "OUTROS")
        self.assertEqual(depara.norm_conselho("CRFA"), "CREFONO")   # X-provas: fonoaudiologia na origem
        self.assertEqual(depara.norm_conselho("crm"), "CRM")
        self.assertIsNone(depara.norm_conselho(""))


if __name__ == "__main__":
    unittest.main()


class CorrecoesRevisao(unittest.TestCase):
    """Correções da revisão do lote S1a: a duração literal não é coluna lida; negação com lista na mesma linha."""

    def test_duracao_literal_fora_das_fontes(self):
        self.assertEqual(carga_mapa.fontes_especial("#data_hora_mais:DATA,HORA,=15"), ["DATA", "HORA"])
        self.assertEqual(carga_mapa.fontes_especial("#data_hora_mais:DATA,HORA,MIN"), ["DATA", "HORA", "MIN"])

    def test_plano_da_agenda_sem_literal_nas_lidas(self):
        m = mapa.carregar_execucao()
        tabs = {"SIPACAGI", "SIPACAGD", "REPACAGD"}
        plano = {p["tabela"]: p for p in carga_mapa.planejar(m, tabs)}
        for t in tabs & set(plano):
            self.assertFalse([x for x in plano[t].get("lidas") or [] if str(x).startswith("=")], t)

    def test_negacao_com_lista_sem_encadeada(self):
        cd = mapa.condicao("~QTDE=0!lote_quantidade_zero")
        self.assertEqual(cd["regra"], "lote_quantidade_zero")
        c = _cm()
        self.assertFalse(c._cond({"QTDE": 0}, cd))
        self.assertFalse(c._cond({"QTDE": 0.0}, cd))
        self.assertTrue(c._cond({"QTDE": 2.5}, cd))
        cd = mapa.condicao("~COD=,0!" + LIXO)
        self.assertFalse(c._cond({"COD": None}, cd))
        self.assertFalse(c._cond({"COD": 0}, cd))
        self.assertTrue(c._cond({"COD": 17}, cd))
