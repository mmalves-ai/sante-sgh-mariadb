"""recusas-e2 (Y1): ligações `ligar_espelho:` tentadas na ORDEM DECLARADA, e o catálogo público `tuss`.

- A que não acha o código passa à próxima de condição verdadeira (Brasíndice e depois Simpro, tabela de duas marcas).
- Quem já achava (ou ficava ambíguo, em outra edição, com espelho vazio) tem o mesmo resultado do laço antigo.
- TUSS (tabelas TISS 19/20): achado dá (id, código) e a pendência baixa `ligado_tuss`; não achado deixa a pendência da
  primeira tentada visível; TUSS fora do cliente: `tuss_nao_carregado`; o código sem forma de TUSS não vai ao banco.
Sem banco: as consultas são simuladas. Só dados falsos."""
import itertools
import unittest

from sante_conector import carga_mapa, mapa

INEX = [("espelho_codigo_inexistente", "media")]


def _lg(cat, cond=True):
    return {"espelho": {"catalogo": cat, "edicao": "", "edicao_coluna": ""}, "coluna": "COD", "cond": cond}


class _Banco:
    """`_todas` falso da TUSS: termos {código: [ids]}; conta as idas."""
    def __init__(self, termos, carregada=True):
        self.termos, self.carregada, self.idas = termos, carregada, 0

    def __call__(self, sql, args=()):
        self.idas += 1
        assert "termo_terminologia" in sql and "numero_tabela_tiss IN ('19','20')" in sql
        if "LIMIT 1" in sql:
            return [(1,)] if self.carregada else []
        return [(i,) for i in self.termos.get(args[0], [])][:2]


def _cm(espelho, carregados=("brasindice", "simpro"), termos=None, tuss_carregada=True):
    """espelho: {(catálogo, código): resultado}, resultado = id, 'ambiguo', 'edicao' ou ausente (inexistente)."""
    cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    cm._cond = lambda linha, cd, pend: cd
    cm._espelho_carregado = lambda cat: cat in carregados

    def ligar(esp, codigo, linha, pend):
        r = espelho.get((esp["catalogo"], str(codigo)))
        if isinstance(r, int):
            return r
        pend.append(({"ambiguo": "espelho_ambiguo", "edicao": "espelho_edicao_inexistente"}.get(
            r, "espelho_codigo_inexistente"), "media"))
        return None
    cm._ligar_espelho = ligar
    cm._todas = _Banco(termos or {}, tuss_carregada)
    return cm


def _antigo(cm, p, linha):
    """O laço de antes do Y1 (primeira condição verdadeira encerra), para a equivalência."""
    pl, ligado, sem_esp = [], None, None
    for lg in p.get("ligacoes") or ():
        if cm._cond(linha, lg["cond"], []) and linha.get(lg["coluna"]) is not None:
            if not cm._espelho_carregado(lg["espelho"]["catalogo"]):
                sem_esp = ("espelho_nao_carregado", "alta")
                break
            ligado = cm._ligar_espelho(lg["espelho"], linha.get(lg["coluna"]), linha, pl)
            break
    return ligado, sem_esp, pl


class Ordem(unittest.TestCase):
    def test_simpro_depois_do_brasindice(self):
        cm = _cm({("simpro", "55"): 9002})
        p = {"ligacoes": [_lg("brasindice"), _lg("simpro")]}
        self.assertEqual(cm._tentar_ligacoes(p, {"COD": 55}), (9002, None, [], None))

    def test_ordem_declarada_vence(self):
        cm = _cm({("brasindice", "55"): 9001, ("simpro", "55"): 9002})
        self.assertEqual(cm._tentar_ligacoes({"ligacoes": [_lg("brasindice"), _lg("simpro")]}, {"COD": 55})[0], 9001)
        self.assertEqual(cm._tentar_ligacoes({"ligacoes": [_lg("simpro"), _lg("brasindice")]}, {"COD": 55})[0], 9002)

    def test_condicao_falsa_nao_e_tentada(self):
        cm = _cm({("simpro", "55"): 9002})
        p = {"ligacoes": [_lg("brasindice"), _lg("simpro", cond=False)]}
        self.assertEqual(cm._tentar_ligacoes(p, {"COD": 55}), (None, None, INEX, None))

    def test_ambiguo_e_outra_edicao_encerram(self):
        for r, regra in (("ambiguo", "espelho_ambiguo"), ("edicao", "espelho_edicao_inexistente")):
            cm = _cm({("brasindice", "55"): r, ("simpro", "55"): 9002})
            p = {"ligacoes": [_lg("brasindice"), _lg("simpro")]}
            self.assertEqual(cm._tentar_ligacoes(p, {"COD": 55}), (None, None, [(regra, "media")], None))

    def test_nenhuma_acha_fica_a_pendencia_da_primeira(self):
        cm = _cm({}, carregados=("brasindice",))  # o Simpro vazio na tentativa seguinte é pulado, nunca recusa
        p = {"ligacoes": [_lg("brasindice"), _lg("simpro")]}
        self.assertEqual(cm._tentar_ligacoes(p, {"COD": 55}), (None, None, INEX, None))

    def test_equivalencia_com_o_laco_antigo(self):
        """Toda combinação em que o laço antigo achava, recusava ou parava por outro motivo: o mesmo resultado; a
        única diferença é a do código inexistente na primeira com uma seguinte que acha."""
        res = (None, 9001, "ambiguo", "edicao")
        mudou = 0
        for rb, rs, cb, cs, carr, cod in itertools.product(res, (None, 9002, "ambiguo"), (True, False), (True, False),
                                                           (("brasindice", "simpro"), ("simpro",), ("brasindice",)),
                                                           (55, None)):
            esp = {k: v for k, v in ((("brasindice", "55"), rb), (("simpro", "55"), rs)) if v is not None}
            cm = _cm(esp, carregados=carr)
            p = {"ligacoes": [_lg("brasindice", cb), _lg("simpro", cs)]}
            novo, antigo = cm._tentar_ligacoes(p, {"COD": cod}), _antigo(cm, p, {"COD": cod})
            if novo[:3] != antigo:
                mudou += 1
                self.assertEqual(antigo, (None, None, INEX))
                self.assertTrue(cb and cs and rb is None and "simpro" in carr and "brasindice" in carr)
                self.assertIsInstance(rs, int)
                self.assertEqual(novo, (rs, None, [], None))
        self.assertGreater(mudou, 0)


class Tuss(unittest.TestCase):
    P = {"ligacoes": [_lg("brasindice"), _lg("simpro"), _lg("tuss")]}

    def test_achado(self):
        cm = _cm({}, termos={"70012345": [501]})
        self.assertEqual(cm._tentar_ligacoes(self.P, {"COD": 70012345}),
                         (None, None, [("ligado_tuss", "baixa")], (501, "70012345")))

    def test_nao_achado_pendencia_visivel(self):
        cm = _cm({}, termos={"70012345": [501]})
        self.assertEqual(cm._tentar_ligacoes(self.P, {"COD": 90099999}), (None, None, INEX, None))

    def test_licenciado_sem_termo_tuss_liga(self):
        cm = _cm({("brasindice", "70012345"): 9001}, termos={"70099999": [501]})
        self.assertEqual(cm._tentar_ligacoes(self.P, {"COD": 70012345}), (9001, None, [], None))
        self.assertEqual(cm._lig_cat, "brasindice")
        cm = _cm({("brasindice", "123456"): 9001})  # código sem forma TUSS: nem vai ao banco
        self.assertEqual((cm._tentar_ligacoes(self.P, {"COD": 123456}), cm._todas.idas), ((9001, None, [], None), 0))

    def test_codigo_no_licenciado_e_na_tuss_ambiguo_visivel(self):
        """Y3: o código que acha no licenciado e na TUSS não é escolhido calado (nem pela ordem declarada)."""
        for P in (self.P, {"ligacoes": [_lg("tuss"), _lg("brasindice"), _lg("simpro")]}):
            cm = _cm({("simpro", "70012345"): 9002}, termos={"70012345": [501]})
            r = cm._tentar_ligacoes(P, {"COD": 70012345})
            self.assertEqual(r[:2] + (r[3],), (None, None, None))
            self.assertEqual(len(r[2]), 1)
            self.assertEqual(r[2][0][:2], ("ligacao_catalogo_ambiguo", "media"))
            self.assertEqual(set(r[2][0][2].split("+")), {"simpro", "tuss"})
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["ligacao_catalogo_ambiguo"], "media")

    def test_entre_licenciados_segue_a_ordem_declarada(self):
        cm = _cm({("brasindice", "123456"): 9001, ("simpro", "123456"): 9002})
        self.assertEqual(cm._tentar_ligacoes(self.P, {"COD": 123456}), (9001, None, [], None))

    def test_tuss_de_duas_condicoes_tentada_uma_vez(self):
        """Y3: a TUSS pela marca Brasíndice e pela Simpro (tabela só Simpro também chega à TUSS); uma tentativa."""
        p = {"ligacoes": [_lg("brasindice", False), _lg("simpro"), _lg("tuss", False), _lg("tuss")]}
        cm = _cm({}, termos={"70012345": [501]})
        self.assertEqual(cm._tentar_ligacoes(p, {"COD": 70012345}),
                         (None, None, [("ligado_tuss", "baixa")], (501, "70012345")))
        p = {"ligacoes": [_lg("brasindice"), _lg("simpro"), _lg("tuss"), _lg("tuss")]}
        cm = _cm({}, termos={}, tuss_carregada=False)
        self.assertEqual(cm._tentar_ligacoes(p, {"COD": 70012345}),
                         (None, None, INEX + [("tuss_nao_carregado", "media")], None))

    def test_busca_do_termo_so_o_utilizavel(self):
        """Y3: a busca do termo filtra terminologia ativa, termo oficial ativo, vigência e a edição vigente."""
        cm = _cm({}, termos={"70012345": [501]})
        sqls = []
        orig = cm._todas
        cm._todas = lambda sql, args=(): (sqls.append(sql), orig(sql, args))[1]
        cm._termo_tuss("70012345", [])
        sql = sqls[-1]
        for x in ("g.ativo", "g.excluido_em IS NULL", "t.ativo", "NOT t.item_hospital", "t.vigencia_fim IS NULL",
                  "t.vigencia_fim >= CURDATE()", "t.terminologia_edicao_id = g.edicao_vigente_terminologia_edicao_id"):
            self.assertIn(x, sql)


    def test_ambiguo_e_nao_carregada(self):
        cm = _cm({}, termos={"70012345": [501, 502]})
        pend = []
        self.assertIsNone(cm._termo_tuss(70012345, pend))
        self.assertEqual(pend, [("tuss_ambiguo", "media")])
        cm = _cm({}, termos={"70012345": [501]}, tuss_carregada=False)
        pend = []
        self.assertIsNone(cm._termo_tuss(70012345, pend))
        self.assertEqual(pend, [("tuss_nao_carregado", "media")])
        self.assertEqual(cm._tentar_ligacoes(self.P, {"COD": 70012345}),  # depois do licenciado: as duas visíveis
                         (None, None, INEX + [("tuss_nao_carregado", "media")], None))
        self.assertEqual(cm._tentar_ligacoes(self.P, {"COD": 55}), (None, None, INEX, None))  # sem forma TUSS
        p = {"ligacoes": [_lg("tuss")]}  # só a TUSS: a pendência dela fica visível
        self.assertEqual(cm._tentar_ligacoes(p, {"COD": 70012345}), (None, None, [("tuss_nao_carregado", "media")], None))

    def test_codigo_sem_forma_tuss_nao_vai_ao_banco_e_cache(self):
        cm = _cm({}, termos={"70012345": [501]})
        pend = []
        self.assertIsNone(cm._termo_tuss(1234, pend))
        self.assertEqual((pend, cm._todas.idas), (INEX, 0))
        for _ in range(5):
            cm._termo_tuss("70012345", [])
        self.assertEqual(cm._todas.idas, 2)  # uma para "carregada" e uma por código

    def test_declaracoes(self):
        self.assertEqual(mapa.ligar_espelho_spec("ligar_espelho:tuss:COD:TAB>TBCTRMEM>REF_BRA=S,T")["espelho"]["catalogo"],
                         "tuss")
        self.assertIsNone(mapa.ligar_espelho_spec("ligar_espelho:cid:COD:TAB>TBCTRMEM>REF_BRA=S,T"))
        for n in ("@tuss", "@tuss_codigo"):
            self.assertEqual(carga_mapa._tipo_declaracao({"coluna": n, "destino": "x"}), carga_mapa._K_TUSS)
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["ligado_tuss"], "baixa")

    def test_mapa_declara_a_tuss_na_tbmatmed(self):
        from pathlib import Path
        arq = Path(mapa.__file__).resolve().parents[1] / "mapa" / "declarado" / "colunas.d" / "L8-03.tsv"
        linhas = [x.split("\t") for x in arq.read_text(encoding="utf-8").splitlines() if x.startswith("TBMATMED\t")]
        vias = ";".join(x[5] for x in linhas if len(x) > 5)
        self.assertLess(vias.index("ligar_espelho:simpro:"), vias.index("ligar_espelho:tuss:"))
        self.assertIn("ligar_espelho:tuss:COD:TAB>TBCTRMEM>REF_SIMP=S,T", vias)  # Y3: tabela só Simpro
        self.assertTrue({"@tuss", "@tuss_codigo"} <= {x[1] for x in linhas})

class Sincronizar(unittest.TestCase):
    """Y3: no Sincronizar, a linha que entrou PRÓPRIA e agora acha o espelho não perde a pendência calada."""
    def test_propria_que_agora_acha_fica_visivel(self):
        from testes.test_conta_itens_2_ligacao import PLANO, _carga
        c, b = _carga((9700, b"h", b"d", None, None))
        c._lig_cat = "simpro"
        r = c._ligacao_no_sincronizar("TBMATMED", "3", PLANO[0], "item_referencia_matmed", 9601, [])
        self.assertEqual(r, (None, [("ligacao_espelho_disponivel", "media", "simpro")]))
        self.assertEqual((c._atualizar[0], b.pend, c.cont["ligacoes_espelho_disponiveis"]), (9700, [], 1))
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["ligacao_espelho_disponivel"], "media")

    def test_como_antes(self):
        from testes.test_conta_itens_2_ligacao import PLANO, _carga
        for atual, ligado, pl in ((None, 9601, []), ((9601, b"h", b"d", None, None), 9601, []),
                                  ((9700, b"h", b"d", None, None), None, INEX)):
            c, b = _carga(atual)
            self.assertEqual(c._ligacao_no_sincronizar("TBMATMED", "3", PLANO[0], "item_referencia_matmed", ligado,
                                                       pl), (ligado, pl))
        c, b = _carga((9601, b"h", b"d", None, None))  # ligada que liga a outro: desfeita e religa
        self.assertEqual(c._ligacao_no_sincronizar("TBMATMED", "3", PLANO[0], "item_referencia_matmed", 9602, []),
                         (9602, []))
        self.assertEqual(b.pend, [("TBMATMED", "3", "ligacao_espelho_desfeita", "media")])


if __name__ == "__main__":
    unittest.main()
