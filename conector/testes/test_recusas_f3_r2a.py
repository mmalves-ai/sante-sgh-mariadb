"""Recusas da carga, fase 3, rodada 2 (lote R2a, 28/11/2026): mecanismos do motor, com dados falsos e sem banco.
- `complementa_ou_cria`: sem o pai na origem, a linha é criada (colunas `so_criacao` só nesse caso), com a pendência
  baixa `pai_inexistente_criado`; pai ambíguo continua recusado;
- concorrente do `id` depois de um `complementa` sem pai: a declaração seguinte é tentada antes de recusar;
- secundário `opcional;complementa` sem o pai: não grava e não recusa a linha;
- coluna com `se:` fora num complemento: fica fora do UPDATE;
- `periodo_invertido`: fim antes do início vira NULL com pendência (coluna anulável);
- linhas do mapa que dependem disso (L6-15, L7-07, L8-06) válidas no leitor."""
import datetime
import os
import unittest

from sante_conector import carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa")
N = (True, "int", None, False, None)      # coluna anulável
NN = (False, "bigint", None, False, None)  # coluna NOT NULL sem padrão
TX = (True, "varchar", None, False, None)  # texto anulável


def _cm(info, conv, cond=None):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c._info = lambda dt: info
    c._converter = conv
    c._cond = cond or (lambda linha, cd, pend=None: bool(linha.get(cd["coluna"])))
    c._estabelecimento = lambda: 1
    return c


def _conv(pais):
    """Conversor falso: `pais` = {coluna da origem: valor do pai (None: pai inexistente; 'amb': ambíguo)}."""
    def conv(t, ch, p, linha, col, raw, pend, **k):
        x = pais.get(col["coluna"], raw)
        if x is None and raw is not None:
            pend.append(("pai_inexistente", "media"))
        if x == "amb":
            pend.append(("pai_ambiguo", "media"))
            x = None
        return x, None, None
    return conv


class ComplementaOuCria(unittest.TestCase):
    P = {"tabela": "T", "destinos": ["quarto"], "opcoes": {"quarto": {"complementa": True, "cria": True}},
         "colunas": {"quarto": [{"coluna": "PAI", "destino": "id"},
                                {"coluna": "TIPO", "destino": "tipo"},
                                {"coluna": "NOME", "destino": "nome", "so_criacao": True},
                                {"coluna": "@estabelecimento", "destino": "estabelecimento_id", "so_criacao": True}]}}
    INFO = {"id": NN, "tipo": N, "nome": TX, "estabelecimento_id": NN, "origem": N}

    def test_com_pai_completa_sem_as_colunas_da_criacao(self):
        vistos = []

        def conv(t, ch, p, l, col, raw, pend, **k):
            vistos.append(col["coluna"])
            return {"PAI": 10, "TIPO": 3}.get(col["coluna"], raw), None, None
        vals, _, pend, recusa, _ = _cm(self.INFO, conv)._valores(self.P, {"PAI": 1, "TIPO": 3, "NOME": "x"}, "1")
        self.assertIsNone(recusa)
        self.assertEqual(vals["quarto"], [("", {"id": 10, "tipo": 3})])
        self.assertEqual(pend, [])
        self.assertNotIn("NOME", vistos)

    def test_sem_pai_cria_a_linha(self):
        vals, _, pend, recusa, _ = _cm(self.INFO, _conv({"PAI": None}))._valores(
            self.P, {"PAI": 1, "TIPO": 3, "NOME": "Quarto"}, "1")
        self.assertIsNone(recusa)
        self.assertEqual(vals["quarto"], [("", {"tipo": 3, "nome": "Quarto", "estabelecimento_id": 1,
                                                "origem": "migracao"})])
        self.assertEqual(pend, [("pai_inexistente_criado", "baixa")])

    def test_pai_ambiguo_nunca_cria(self):
        r = _cm(self.INFO, _conv({"PAI": "amb"}))._valores(self.P, {"PAI": 1, "TIPO": 3, "NOME": "Q"}, "1")
        self.assertEqual(r[3], ("pai_ambiguo", "media"))  # CPE-D2: o pai existe (vários), a regra é a ambígua

    def test_complementa_sem_cria_continua_recusando(self):
        p = dict(self.P, opcoes={"quarto": {"complementa": True}},
                 colunas={"quarto": self.P["colunas"]["quarto"][:2]})
        r = _cm(self.INFO, _conv({"PAI": None}))._valores(p, {"PAI": 1, "TIPO": 3}, "1")
        self.assertEqual(r[3], ("pai_inexistente", "media"))


class ConcorrenteDoComplemento(unittest.TestCase):
    P = {"tabela": "T", "destinos": ["seg", "conta"], "opcoes": {"conta": {"complementa": True}},
         "colunas": {"seg": [{"coluna": "C", "destino": "numero"}],
                     "conta": [{"coluna": "A", "destino": "id"}, {"coluna": "B", "destino": "id"},
                               {"coluna": "OBS", "destino": "observacao"}]}}
    INFO = {"numero": N, "id": NN, "observacao": TX}

    def test_a_segunda_declaracao_acha_o_pai(self):
        vals, _, pend, recusa, _ = _cm(self.INFO, _conv({"A": None, "B": 77}))._valores(
            self.P, {"A": 1, "B": 2, "C": 5, "OBS": "d"}, "1")
        self.assertIsNone(recusa)
        self.assertEqual(vals["conta"], [("", {"id": 77, "observacao": "d"})])
        self.assertEqual(pend, [])

    def test_nenhuma_acha_recusa(self):
        r = _cm(self.INFO, _conv({"A": None, "B": None}))._valores(self.P, {"A": 1, "B": 2, "C": 5, "OBS": "d"}, "1")
        self.assertEqual(r[3], ("pai_inexistente", "media"))


class SecundarioOpcionalComplementa(unittest.TestCase):
    P = {"tabela": "T", "destinos": ["proc", "item"], "opcoes": {"item": {"complementa": True, "opcional": True}},
         "colunas": {"proc": [{"coluna": "REG", "destino": "atendimento_id"}],
                     "item": [{"coluna": "LIG", "destino": "id"}, {"coluna": "TEC", "destino": "tecnica"}]}}
    INFO = {"atendimento_id": NN, "id": NN, "tecnica": N}

    def test_sem_ligacao_nao_grava_e_nao_avisa(self):
        vals, _, pend, recusa, _ = _cm(self.INFO, _conv({}))._valores(
            self.P, {"REG": 4, "LIG": None, "TEC": 9}, "1")
        self.assertIsNone(recusa)
        self.assertEqual((vals["proc"], vals["item"]), ([("", {"atendimento_id": 4})], []))
        self.assertEqual(pend, [])

    def test_ligacao_sem_par_avisa(self):
        vals, _, pend, recusa, _ = _cm(self.INFO, _conv({"LIG": None}))._valores(
            self.P, {"REG": 4, "LIG": 8, "TEC": 9}, "1")
        self.assertIsNone(recusa)
        self.assertEqual(vals["item"], [])
        self.assertEqual(pend, [("secundario_sem_pai", "media")])  # a gravidade de GRAVIDADE_REGRA

    def test_com_ligacao_completa(self):
        vals, _, _, recusa, _ = _cm(self.INFO, _conv({"LIG": 30}))._valores(
            self.P, {"REG": 4, "LIG": 8, "TEC": 9}, "1")
        self.assertEqual(vals["item"], [("", {"id": 30, "tecnica": 9})])


class CondicaoNoComplemento(unittest.TestCase):
    def test_coluna_com_condicao_fora_fica_fora_do_update(self):
        p = {"tabela": "T", "destinos": ["item"], "opcoes": {"item": {"complementa": True}},
             "colunas": {"item": [{"coluna": "IT", "destino": "id"},
                                  {"coluna": "SALDO", "destino": "saldo_atual", "se": {"coluna": "SEM_LOTE"}}]}}
        info = {"id": NN, "saldo_atual": NN}
        cm = _cm(info, _conv({"IT": 5}))
        vals = cm._valores(p, {"IT": 1, "SALDO": 3, "SEM_LOTE": 0}, "1")[0]
        self.assertEqual(vals["item"], [("", {"id": 5})])
        vals = cm._valores(p, {"IT": 1, "SALDO": 3, "SEM_LOTE": 1}, "1")[0]
        self.assertEqual(vals["item"], [("", {"id": 5, "saldo_atual": 3})])


class PeriodoInvertido(unittest.TestCase):
    def test_fim_antes_do_inicio_vira_nulo(self):
        i, f = datetime.datetime(2026, 5, 2, 10), datetime.datetime(2026, 5, 1, 8)
        v, nomes = {"inicio_em": i, "fim_em": f}, ["inicio_em", "fim_em"]
        cs, pend = [i, f], []
        carga_mapa.CargaMapa._periodo_invertido({"fim_em": (True, "datetime", 0, False, None)}, v, nomes, cs, pend,
                                                 {"fim_em"})
        self.assertEqual((v["fim_em"], cs[1], pend), (None, None, [("periodo_invertido", "media")]))

    def test_fim_depois_ou_nao_anulavel_fica(self):
        i, f = datetime.date(2026, 5, 1), datetime.datetime(2026, 5, 1, 8)
        v, pend = {"inicio_em": i, "fim_em": f}, []
        carga_mapa.CargaMapa._periodo_invertido({"fim_em": (True,)}, v, ["inicio_em", "fim_em"], [i, f], pend, {"fim_em"})
        self.assertEqual((v["fim_em"], pend), (f, []))
        v = {"inicio_em": f, "fim_em": i}
        carga_mapa.CargaMapa._periodo_invertido({"fim_em": (False,)}, v, [], [], pend, {"fim_em"})
        self.assertEqual((v["fim_em"], pend), (i, []))

    def test_sem_a_opcao_o_destino_fica_como_estava(self):
        """Correção: destino que não declara `periodo_invertido` (ex.: velocidade de infusão vigente) não é anulado."""
        i, f = datetime.datetime(2026, 5, 2, 10), datetime.datetime(2026, 5, 1, 8)
        v, pend = {"inicio_em": i, "fim_em": f}, []
        carga_mapa.CargaMapa._periodo_invertido({"fim_em": (True,)}, v, ["inicio_em", "fim_em"], [i, f], pend, set())
        self.assertEqual((v["fim_em"], pend), (f, []))

    def test_escopo_pelo_valores(self):
        """Pelo _valores: só o destino com a coluna declarada `periodo_invertido` anula o fim invertido."""
        i, f = datetime.datetime(2026, 5, 2, 10), datetime.datetime(2026, 5, 1, 8)
        info = {"inicio_em": (True, "datetime", None, False, None), "fim_em": (True, "datetime", None, False, None)}
        for decl, esperado, pe in ((False, f, []), (True, None, [("periodo_invertido", "media")])):
            p = {"tabela": "T", "destinos": ["periodo"], "opcoes": {},
                 "colunas": {"periodo": [{"coluna": "INI", "destino": "inicio_em"},
                                         dict({"coluna": "FIM", "destino": "fim_em"},
                                              **({"periodo_invertido": True} if decl else {}))]}}
            vals, _, pend, recusa, _ = _cm(info, _conv({}))._valores(p, {"INI": i, "FIM": f}, "1")
            self.assertIsNone(recusa)
            self.assertEqual((vals["periodo"][0][1]["fim_em"], pend), (esperado, pe))
        erros = mapa.erros_especiais_e_opcoes(
            [{"tabela": "T", "coluna": "FIM", "destino": "periodo.inicio_em", "via": "periodo_invertido"}], [], {})
        self.assertTrue(any("periodo_invertido fora" in e for e in erros))


class Mapa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = mapa.ler_colunas_declaradas(DECL)
        cls.tabs = mapa.ler_tsv(os.path.join(DECL, "tabelas.tsv"))

    def linhas(self, t):
        return [c for c in self.cols if c["tabela"] == t]

    def test_opcao_complementa_ou_cria_e_so_criacao(self):
        o = mapa.opcoes_destino([{"destino": "q.id", "via": "ref:X;complementa_ou_cria"}])["q"]
        self.assertTrue(o["complementa"] and o["cria"])
        self.assertIn("so_criacao", mapa.OPCOES_COLUNA)
        cols = [{"tabela": "T", "coluna": "A", "destino": "q.id", "via": "ref:X;complementa"},
                {"tabela": "T", "coluna": "B", "destino": "q.nome", "via": "so_criacao"}]
        tabs = [{"tabela": "T", "tabelas_destino": "q"}]
        self.assertTrue(any("so_criacao só em destino complementa_ou_cria" in e
                            for e in mapa.erros_especiais_e_opcoes(cols, tabs, {})))

    def test_correcoes_l8_06(self):
        """Correção R2a: o fim da conta declara `periodo_invertido` (opção válida no mapa inteiro) e o complemento do
        diagnóstico tem a concorrente da conta externa (tipo E)."""
        (f,) = [c for c in self.linhas("RICONTAS") if c["destino"] == "conta_hospitalar.fim_em"]
        self.assertIn("periodo_invertido", f["via"].split(";"))
        ids = [c for c in self.linhas("FCDIAINT") if c["destino"] == "conta_hospitalar.id"]
        self.assertEqual([c["coluna"] for c in ids], ["MESPRO", "COD", "ANOPRO", "COD", "COD", "COD"])  # S13-A
        self.assertIn("=E,COD", ids[2]["via"])
        com = [c for c in self.cols if "periodo_invertido" in (c.get("via") or "").split(";")]
        self.assertFalse([e for e in mapa.erros_especiais_e_opcoes(com, self.tabs, {}) if "periodo_invertido" in e])

    def test_leito_pela_chave_composta_encadeada(self):
        (c,) = [c for c in self.linhas("TBLEITO") if c["destino"] == "leito_hospitalar.id"]
        ps = mapa.passos_ref(mapa.referencia_declarada(c))
        self.assertEqual((ps[0]["tabela"], ps[0]["modo"], ps[0]["arg"]), ("RILEITOS", "alt_composta",
                                                                          ["BLOCO", "ACOMOD", "LEITO"]))
        self.assertEqual(sorted(ps[0]["cadeias"]), [0, 1])
        self.assertIn("complementa_ou_cria", c["via"].split(";"))

    def test_linhas_novas_sem_erro_no_leitor(self):
        alvo = ("TBACOMODLEITO", "TBLEITO", "GESALDOKITRAS", "RICONTAS", "FCDIAINT", "REPROEXT", "RIPROEXT")
        cols = [c for c in self.cols if c["tabela"] in alvo]
        tabs = [r for r in self.tabs if r["tabela"] in alvo]
        self.assertEqual(mapa.erros_especiais_e_opcoes(cols, tabs, {}), [])
        self.assertEqual(mapa.conflitos_declarados(cols), [])
        por = {r["tabela"]: r for r in tabs}
        for t, princ in (("GESALDOKITRAS", "kit_rastreavel_item"), ("REPROEXT", "atendimento_procedimento"),
                         ("RIPROEXT", "atendimento_procedimento"), ("TBACOMODLEITO", "acomodacao")):
            self.assertEqual(mapa.principal_e_destinos(por[t]["tabelas_destino"], self.linhas(t))[0], princ)

    def test_etapa_da_conta_refeita_pela_competencia(self):
        cs = [c for c in self.linhas("RECONTAS") if c["destino"] == "conta_hospitalar_etapa.conta_hospitalar_id"]
        self.assertEqual([c["coluna"] for c in cs], ["CONTA", "ANOPRO", "MESPRO"])
        ps = mapa.passos_ref(mapa.referencia_declarada(cs[2]))
        self.assertEqual((ps[0]["modo"], ps[0]["cols"]), ("alt_composta", ["ANOPRO", "MESPRO", "=E", "CONTA"]))
        self.assertIn("presumida", cs[2]["via"].split(";"))
        tabs = [r for r in self.tabs if r["tabela"] == "RECONTAS"]
        self.assertEqual(mapa.erros_especiais_e_opcoes(self.linhas("RECONTAS"), tabs, {}), [])

    def test_saldo_do_item_so_sem_lote(self):
        (s,) = [c for c in self.linhas("GESALDOKITRAS") if c["destino"] == "kit_rastreavel_item.saldo_atual"]
        cd = mapa.condicao(s["via"][3:])
        self.assertEqual((cd["coluna"], cd["valores"]), ("ID_GEITEMKITRAS", [""]))
        self.assertEqual(cd["passos"][-1], {"coluna": "ID_GEVALMEM"})


if __name__ == "__main__":
    unittest.main()
