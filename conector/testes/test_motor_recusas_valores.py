"""Motor de colunas, recusas-fase2 (C1a): valores e plano. M1 (dependência não carregada adia a tabela), M3
(`#seq_livre`), R10 (`#seq_faixa`), M4 (ordem dos secundários `antes` pelo `@id:`), M11 (`sufixo_colisao`), R8
(`percentual_delta`), `presumida` na primeira declaração e `pendencia_se_nulo`. Só dados falsos."""
import decimal
import random
import unittest
from unittest import mock

from sante_conector import carga_mapa, mapa, sentinela
try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import gravada, motor
except ImportError:
    from _motor_recusas_falso import gravada, motor


def _destino(pares):
    """`_todas` falso: SELECT id, coluna FROM destino WHERE id IN (..) sobre {id: número gravado}."""
    return lambda sql, a=(): [(i, pares[i]) for i in a if i in pares]

D = decimal.Decimal


class PercentualDelta(unittest.TestCase):
    def test_cem_mais_o_ajuste(self):
        self.assertTrue(sentinela.regra_conhecida("percentual_delta"))
        for v, x in ((0, D(100)), (5, D(105)), (D("-12.5"), D("87.5")), ("7,5", D("107.5"))):
            self.assertEqual(sentinela.aplicar("percentual_delta", v), (x, None))
        self.assertEqual(sentinela.aplicar("percentual_delta", None), (None, None))
        self.assertEqual(sentinela.aplicar("percentual_delta", " "), (None, None))
        self.assertEqual(sentinela.aplicar("percentual_delta", "x"), (None, "valor_fora_do_dominio"))


class OrdemDosSecundarios(unittest.TestCase):
    def test_antes_pela_dependencia_de_id(self):
        dts = ["principal", "b", "c", "d"]
        ops = {"b": {"antes": True}, "c": {"antes": True}}
        ordem, erro = mapa.ordem_gravacao(dts, {"b": ["@id:c"], "c": [], "d": ["@id:b"]}, ops)
        self.assertEqual((ordem, erro), ([2, 1, 0, 3], None))
        self.assertEqual(mapa.ordem_gravacao(dts, {}, ops), ([1, 2, 0, 3], None))  # sem @id: como antes
        ordem, erro = mapa.ordem_gravacao(dts, {"b": ["@id:c"], "c": ["@id:b"]}, ops)
        self.assertIsNone(ordem)
        self.assertIn("ciclo", erro)

    def test_validador_aceita_id_de_destino_gravado_antes(self):
        tabs = [{"tabela": "T", "tabelas_destino": "principal;exame;faixa"}]
        base = [{"tabela": "T", "coluna": "A", "destino": "principal.a", "via": ""},
                {"tabela": "T", "coluna": "B", "destino": "exame.b", "via": ""}]
        ok = base + [{"tabela": "T", "coluna": "@id:exame", "destino": "faixa.exame_id", "via": ""}]
        self.assertFalse([e for e in mapa.erros_especiais_e_opcoes(ok, tabs, {}) if "@id" in e])
        ruim = [{"tabela": "T", "coluna": "@id:faixa", "destino": "exame.faixa_id", "via": ""}] + base[:1] + \
            [{"tabela": "T", "coluna": "C", "destino": "faixa.c", "via": ""}]
        self.assertTrue([e for e in mapa.erros_especiais_e_opcoes(ruim, tabs, {}) if "@id:faixa" in e])
        ciclo = base[:1] + [{"tabela": "T", "coluna": "@id:faixa", "destino": "exame.f", "via": "antes"},
                            {"tabela": "T", "coluna": "@id:exame", "destino": "faixa.e", "via": "antes"}]
        self.assertTrue([e for e in mapa.erros_especiais_e_opcoes(ciclo, tabs, {}) if "ciclo" in e])


class SeqLivre(unittest.TestCase):
    LINHAS = [(1, 1, 1), (2, 1, 2), (3, 1, 2), (4, 1, 3), (5, 1, None), (6, 1, 2), (7, 2, 1), (8, 2, 9)]

    def _plano(self):
        c = {"coluna": "#seq_livre:DOC:SEQ", "destino": "sequencia"}
        return {"tabela": "T", "chave": ["ID"], "destinos": ["item"], "colunas": {"item": [c]}}

    def test_unicos_preservados_repetidos_sem_salto(self):
        cm = motor({"T": (["ID", "DOC", "SEQ"], list(self.LINHAS))})
        cm._seq_livre = cm._preparar_seq_livre(self._plano())
        m = cm._seq_livre["#seq_livre:DOC:SEQ"]
        self.assertEqual({k: v[0] for k, v in m.items()}, {"3": 4, "5": 5, "6": 6})  # ordem da chave
        pend = []
        self.assertEqual(cm._seq_livre_valor("#seq_livre:DOC:SEQ", {"SEQ": 2}, "2", pend), 2)
        self.assertEqual(cm._seq_livre_valor("#seq_livre:DOC:SEQ", {"SEQ": 2}, "6", pend), 6)
        self.assertEqual(pend, [("sequencia_renumerada", "baixa", "original=2")])
        self.assertEqual(cm._seq_livre_valor("#seq_livre:DOC:SEQ", {"SEQ": 9}, "8", []), 9)

    def test_reexecucao_nao_renumera(self):
        linhas = list(self.LINHAS)
        random.Random(7).shuffle(linhas)  # outra ordem de leitura: o mesmo número
        a = motor({"T": (["ID", "DOC", "SEQ"], list(self.LINHAS))})._preparar_seq_livre(self._plano())
        b = motor({"T": (["ID", "DOC", "SEQ"], linhas)})._preparar_seq_livre(self._plano())
        self.assertEqual(a, b)

    def test_reexecucao_diferencial_linha_nova_nao_colide(self):
        n = "#seq_livre:DOC:SEQ"
        um = motor({"T": (["ID", "DOC", "SEQ"], [(10, 1, 1), (11, 1, 1)])})._preparar_seq_livre(self._plano())
        self.assertEqual(um[n], {"11": (2, 1)})  # execução 1: o 10 fica com 1, o 11 vira 2
        ex = {"T": {"10": gravada(100), "11": gravada(101)}}
        for nova, esperado in (((12, 1, 2), {"11": (2, 1), "12": (3, 2)}),   # chave maior, o 2 já é do 11
                               ((5, 1, 1), {"11": (2, 1), "5": (3, 1)})):    # chave menor, o 1 já é do 10
            cm = motor({"T": (["ID", "DOC", "SEQ"], [(10, 1, 1), (11, 1, 1), nova])}, existente=dict(ex),
                       todas=_destino({100: 1, 101: 2}))
            m = cm._preparar_seq_livre(self._plano())[n]
            self.assertEqual(m, esperado)
            finais = {"10": 1, "11": 2}  # as carregadas: o número gravado, nunca outro
            finais.update({k: v[0] for k, v in m.items()})
            finais.setdefault(str(nova[0]), nova[2])
            self.assertEqual(sorted(finais.values()), [1, 2, 3])  # nenhuma colisão no grupo


class SeqFaixa(unittest.TestCase):
    def test_um_numero_por_chave_acima_do_piso(self):
        cm = motor({"GECADSAI": (["ID", "ANO"], [(70, 1), (65, 2)])}, um=lambda *a: 50)
        conc = {"coluna": "DOC", "destino": "numero", "passos": mapa.passos_ref("GECADSAI>ID")}
        p = {"tabela": "REQ", "colunas": {"req": [conc, {"coluna": "#seq_faixa:ANO+DOC", "destino": "numero"}]}}
        n = "#seq_faixa:ANO+DOC"
        self.assertEqual(cm._seq_faixa_valor(p, "req", "numero", n, {"ANO": 2026, "DOC": 3}), 71)
        self.assertEqual(cm._seq_faixa_valor(p, "req", "numero", n, {"ANO": 2026, "DOC": 3}), 71)
        self.assertEqual(cm._seq_faixa_valor(p, "req", "numero", n, {"ANO": 2026, "DOC": 4}), 72)

    def test_reexecucao_chave_ja_numerada_guarda_o_numero(self):
        # execução 1 gravou a linha 1 (chave 2026|3) com o número 71; a execução 2 lê a linha nova 2 da MESMA chave
        cm = motor({"REQ": (["ID", "ANO", "DOC"], [(1, 2026, 3), (2, 2026, 3), (3, 2026, 4)])},
                   existente={"REQ": {"1": gravada(500)}}, um=lambda *a: 71, todas=_destino({500: 71}))
        p = {"tabela": "REQ", "chave": ["ID"], "destinos": ["req"],
             "colunas": {"req": [{"coluna": "#seq_faixa:ANO+DOC", "destino": "numero"}]}}
        n = "#seq_faixa:ANO+DOC"
        self.assertEqual(cm._seq_faixa_valor(p, "req", "numero", n, {"ANO": 2026, "DOC": 3}), 71)  # o mesmo documento
        self.assertEqual(cm._seq_faixa_valor(p, "req", "numero", n, {"ANO": 2026, "DOC": 4}), 72)


class SufixoColisao(unittest.TestCase):
    def test_colisao_ganha_a_chave_da_origem(self):
        cm = motor(um=lambda sql, a: 1 if a == [1, "Agenda A"] else 0)
        cm._unicos_dc = {("agenda", "nome"): [["estabelecimento_id", "nome"]]}
        pend = []
        self.assertEqual(cm._sufixo_colisao("agenda", "nome", {"estabelecimento_id": 1, "nome": "Agenda A"}, "12",
                                            pend), "Agenda A (12)")
        self.assertEqual(cm._sufixo_colisao("agenda", "nome", {"estabelecimento_id": 1, "nome": "Agenda B"}, "13",
                                            pend), "Agenda B")
        self.assertEqual(cm._sufixo_colisao("agenda", "nome", {"estabelecimento_id": 1, "nome": "agenda b "}, "14",
                                            pend), "agenda b  (14)")  # a mesma desta execução, sem caixa
        self.assertEqual([r for r, _ in pend], ["sufixo_na_colisao", "sufixo_na_colisao"])

    def test_nome_no_tamanho_maximo_cabe_com_o_sufixo(self):
        def um(sql, a):
            if "CHARACTER_MAXIMUM_LENGTH" in sql:
                return 10
            return 1 if a in ([1, "Agenda A12"], [1, "Agenda (7)"]) else 0
        cm = motor(um=um)
        cm._unicos_dc = {("agenda", "nome"): [["estabelecimento_id", "nome"]]}
        pend = []
        x = cm._sufixo_colisao("agenda", "nome", {"estabelecimento_id": 1, "nome": "Agenda A12"}, "7", pend)
        self.assertEqual(x, "Agen (7-2)")  # 'Agenda (7)' também existe: o valor final é conferido de novo
        self.assertLessEqual(len(x), 10)
        x = cm._sufixo_colisao("agenda", "nome", {"estabelecimento_id": 1, "nome": "Agenda A12"}, "8", pend)
        self.assertEqual(x, "Agenda (8)")
        self.assertEqual(len(pend), 2)


def _col(coluna, destino, **kw):
    return dict({"coluna": coluna, "destino": destino, "regra": "texto", "depara": "", "referencia": "",
                 "valores": None}, **kw)


class PresumidaESeNulo(unittest.TestCase):
    def _valores(self, cols, linha):
        cm = motor()
        cm.info = {"d": {c: (True, "varchar", None, False, None) for c in ("a", "b", "c")}}
        p = {"tabela": "T", "destinos": ["d"], "opcoes": {"d": {}}, "colunas": {"d": cols}, "duas_fases": {"T"}}
        vals, _, pend, recusa, _ = cm._valores(p, linha, "1")
        return vals["d"][0][1], pend, recusa, cm._presumidas

    def test_presumida_na_unica_declaracao(self):
        v, pend, recusa, pres = self._valores([_col("A", "a", presumida=True)], {"A": "x"})
        self.assertEqual((v["a"], recusa, pend, pres), ("x", None, [("valor_presumido", "baixa")], {("d", "a")}))
        v, pend, _, _ = self._valores([_col("A", "a", presumida=True)], {"A": None})
        self.assertEqual(pend, [])

    def test_pendencia_se_nulo_pelo_valor_final(self):
        cols = [_col("A", "a", pendencia_se_nulo="carteira_ausente_migrada"), _col("B", "a")]
        v, pend, _, _ = self._valores(cols, {"A": None, "B": None})
        self.assertEqual((v["a"], pend), (None, [("carteira_ausente_migrada", "media")]))
        v, pend, _, _ = self._valores(cols, {"A": None, "B": "y"})  # a concorrente deu o valor: sem pendência
        self.assertEqual((v["a"], pend), ("y", []))


class DependenciaNaoCarregada(unittest.TestCase):
    def _cm(self, concluidas=()):
        cm = motor(todas=lambda sql, *a: [(t,) for t in concluidas])
        cm.mapa_exec = {"deps": [{"tabela": "FILHO", "depende_de": "PAI"}, {"tabela": "NETO", "depende_de": "FILHO"},
                                 {"tabela": "CICLO", "depende_de": "PAI", "quebra": "1"}]}
        cm.plano = [{"tabela": t} for t in ("FILHO", "NETO", "CICLO", "OUTRA")]
        return cm

    def test_filho_e_neto_adiados_com_uma_pendencia_cada(self):
        cm = self._cm()
        todas = [{"tabela": t} for t in ("PAI", "FILHO", "NETO", "CICLO", "OUTRA")]
        with mock.patch.object(carga_mapa, "planejar", return_value=todas):
            self.assertEqual(cm._adiar_dependentes({"FILHO", "NETO", "CICLO", "OUTRA"}, {"PAI": 10}),
                             {"FILHO": "PAI", "NETO": "FILHO"})
        self.assertEqual(cm.tabelas, ["CICLO", "OUTRA"])  # nunca entram no plano: nenhuma linha recusada
        self.assertEqual([(t, k, r) for t, k, r, _, _ in cm.pendencias],
                         [("FILHO", "*", "dependencia_nao_carregada"), ("NETO", "*", "dependencia_nao_carregada")])

    def test_dependencia_concluida_antes_nao_adia(self):
        cm = self._cm(concluidas=("PAI",))
        todas = [{"tabela": t} for t in ("PAI", "FILHO", "NETO", "CICLO", "OUTRA")]
        with mock.patch.object(carga_mapa, "planejar", return_value=todas):
            self.assertEqual(cm._adiar_dependentes({"FILHO", "NETO", "CICLO", "OUTRA"}, {"PAI": 10}), {})
        self.assertEqual(len(cm.plano), 4)

    def test_tudo_adiado_grava_a_pendencia_e_devolve_resumo_completo(self):
        cm = self._cm()
        cm.pend, cm.sinc, cm.sinc_res, cm._commit = cm.pendencias, False, {}, mock.Mock()
        so_filho = [{"tabela": "FILHO"}]
        todas = [{"tabela": t} for t in ("PAI", "FILHO")]
        with mock.patch.object(carga_mapa, "planejar", side_effect=[so_filho, todas]):
            r = cm.executar({"FILHO"}, {"PAI": 10, "FILHO": 5})
        cm._commit.assert_called_once_with()  # a pendência dependencia_nao_carregada vai ao controle
        self.assertEqual(r["pendencias"]["total"], 1)
        self.assertEqual(r["carga"]["adiadas_por_dependencia"], ["FILHO"])
        self.assertEqual((r["sincronizar"]["modo"], r["provas"]), ("importar", {}))  # motor.py lê as duas chaves


if __name__ == "__main__":
    unittest.main()


class DetalheDaPendenciaDeColuna(PresumidaESeNulo):
    """W1: toda pendência que nasce de coluna leva no detalhe a coluna da origem, a do destino e a classe do valor;
    o próprio valor só como código curto de domínio (de-para), nunca o dado de pessoa."""

    def test_classe_do_valor(self):
        cv = carga_mapa._classe_valor
        self.assertEqual([cv(None), cv("  "), cv(12345), cv("00123"), cv("Maria da Silva"), cv(b"\x00\x01"),
                          cv(D("1.50")), cv("UN", True), cv("UNIDADE", True), cv("Ana")],
                         ["vazio", "vazio", "num(5)", "num(5)", "txt(14)", "bin(2)", "num(3)", "cod=UN", "txt(7)",
                          "txt(3)"])

    def test_fora_do_dominio_com_coluna_e_codigo(self):
        v, pend, recusa, _ = self._valores([_col("UNID", "a", valores={"CX": "caixa"})], {"UNID": "XY"})
        self.assertEqual((v["a"], recusa, pend), (None, None, [("valor_fora_do_dominio", "media")]))
        self.assertEqual(carga_mapa._pa(pend[0]), ("valor_fora_do_dominio", "media", "UNID>d.a:cod=XY"))

    def test_texto_de_pessoa_nunca_sai(self):
        v, pend, _, _ = self._valores([_col("NOME", "a", valores={"CX": "caixa"})], {"NOME": "Maria Souza"})
        self.assertEqual(carga_mapa._pa(pend[0])[2], "NOME>d.a:txt(11)")
        self.assertNotIn("Maria", carga_mapa._pa(pend[0])[2])

    def test_outra_pendencia_de_coluna_pelo_valor_cru(self):
        v, pend, _, _ = self._valores([_col("A", "a", presumida=True)], {"A": "x"})
        self.assertEqual(carga_mapa._pa(pend[0]), ("valor_presumido", "baixa", "A>d.a:txt(1)"))
        self.assertEqual(pend, [("valor_presumido", "baixa")])  # a comparação com a tupla comum não muda

    def test_recusa_exige_dominio_com_detalhe_e_limite(self):
        cm = motor()
        cm.info = {"d": {"a": (True, "varchar", None, False, None)}}
        nome = "COLUNA_DE_NOME_MUITO_COMPRIDO_" * 4
        cols = [_col(nome, "a", valores={"1": "x"}, exige_dominio=True)]
        p = {"tabela": "T", "destinos": ["d"], "opcoes": {"d": {}}, "colunas": {"d": cols}, "duas_fases": {"T"}}
        _, _, _, recusa, _ = cm._valores(p, {nome: 1234}, "1")
        rc = [recusa]
        carga_mapa._detalhar(rc, 0, cm._col_atual)
        d = carga_mapa._pa(rc[0])
        self.assertEqual(d[:2], ("valor_fora_do_dominio", "media"))
        self.assertTrue(d[2].endswith(">d.a:num(4)") and len(d[2]) <= 80)


class DominiosW1NoMapa(unittest.TestCase):
    """W1 (execução 35): código de despesa vazio (FCREFUND) e T da consolidação (GECADTRA) no de-para; zero de PIS e
    CNS do profissional (TBPROFIS) é "sem valor" (`se:COL>0`): NULL sem pendência."""

    def test_pares_e_condicoes(self):
        raiz = mapa.DIR_PACOTE
        v = {(r["tabela"], r["coluna"], r["valor_origem"]): r["valor_destino"] for r in mapa.ler_valores(raiz)}
        self.assertEqual(v[("FCREFUND", "COD_DESPESA_TISS", "")], "")
        self.assertEqual(v[("GECADTRA", "CONSOL", "T")], "concluido")
        vias = {(c["tabela"], c["coluna"]): c.get("via") or "" for c in mapa.ler_colunas_declaradas(raiz)
                if c["tabela"] == "TBPROFIS"}
        self.assertIn("se:NUM_PIS>0", vias[("TBPROFIS", "NUM_PIS")])
        self.assertIn("se:CNS>0", vias[("TBPROFIS", "CNS")])

    def test_zero_fora_pela_condicao(self):
        cm = motor()
        cond = mapa.condicao("CNS>0")
        self.assertEqual([cm._cond({"CNS": x}, cond) for x in (0, None, 900000000000001)], [False, False, True])

    def test_vazio_no_de_para_vira_nulo_sem_pendencia(self):
        v, pend, recusa, _ = PresumidaESeNulo._valores(
            self, [_col("COD", "a", regra="inteiro_zero_nulo", valores={"": "", "2": "medicamento"})], {"COD": ""})
        self.assertEqual((v["a"], pend, recusa), (None, [], None))
