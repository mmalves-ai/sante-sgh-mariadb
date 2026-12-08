"""recusas-fase3, rodada 2, lote R2c (motor, parte 3), com dados falsos e sem banco:
- `concorrente` na via: a repetição de (tabela, coluna, destino) com outra via não é duplicata;
- assinatura do mapa por tabela e regravação no lugar (remapear.tsv, assinatura mudada, só com reprocessar);
- contagem da conciliação: descarte provado (lixo, redundante, coberto pelo espelho) fora de `recusados`;
- semente do espelho: preço > 0 na repetida, vigência da edição sentinela, recusa por linha e cobertura."""
import datetime
import os
import unittest
from unittest import mock

from sante_conector import carga, carga_mapa, mapa, relatorio, semente_espelho

MAPA = os.path.join(os.path.dirname(__file__), "..", "mapa")


def _cm():
    return carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)


def _c(t, col, dest, via="", arq="declarado/colunas.d/X.tsv", motivo="m"):
    return {"tabela": t, "coluna": col, "destino": dest, "regra": "", "depara": "", "via": via, "motivo": motivo,
            "_arquivo": arq}


class Concorrente(unittest.TestCase):
    def test_opcao(self):
        self.assertIn("concorrente", mapa.OPCOES_COLUNA)

    def test_concorrente_com_outra_via_passa(self):
        d = [_c("T", "A", "x.id", "ref:P.K;complementa"), _c("T", "A", "x.id", "ref:P.(N,K)=(N,A);complementa;concorrente")]
        self.assertEqual(mapa.conflitos_declarados(d), [])

    def test_sem_marca_ou_via_igual_e_duplicata(self):
        d = [_c("T", "A", "x.id", "ref:P.K"), _c("T", "A", "x.id", "ref:Q.K")]
        self.assertEqual(len(mapa.conflitos_declarados(d)), 1)
        d = [_c("T", "A", "x.id", "ref:P.K;concorrente"), _c("T", "A", "x.id", "ref:P.K;concorrente")]
        self.assertEqual(len(mapa.conflitos_declarados(d)), 1)

    def test_mapa_real_sem_conflito(self):
        self.assertEqual(mapa.conflitos_declarados(mapa.ler_colunas_declaradas(MAPA)), [])


class Assinatura(unittest.TestCase):
    def test_muda_com_a_via_e_nao_com_o_motivo(self):
        base = {"colunas_decl": [_c("T", "A", "x.a", "ref:P"), _c("U", "B", "y.b")], "valores": []}
        a = mapa.assinatura_tabela(base, "T")
        outro_motivo = {"colunas_decl": [_c("T", "A", "x.a", "ref:P", motivo="outro texto", arq="z"),
                                         _c("U", "B", "y.b")], "valores": []}
        self.assertEqual(a, mapa.assinatura_tabela(outro_motivo, "T"))
        outra_via = {"colunas_decl": [_c("T", "A", "x.a", "ref:Q"), _c("U", "B", "y.b")], "valores": []}
        self.assertNotEqual(a, mapa.assinatura_tabela(outra_via, "T"))
        valor = dict(base, valores=[{"tabela": "T", "coluna": "A", "destino": "x.a", "valor_origem": "1",
                                     "valor_destino": "um", "motivo": "m"}])
        self.assertNotEqual(a, mapa.assinatura_tabela(valor, "T"))
        self.assertEqual(mapa.assinatura_tabela(base, "U"), mapa.assinatura_tabela(outra_via, "U"))

    def test_remapear_declarado(self):
        tabs = {r["tabela"] for r in mapa.ler_tsv(os.path.join(MAPA, mapa.REMAPEAR))}
        # R2b (correção): faixa antes da versão; ESC-A: a observação da conta volta ao dono depois do diagnóstico
        self.assertEqual(tabs, {"GECADTRA", "CCTPURGENCIA", "SITABELE", "FCCTAEXT"})

    def _regravar(self, ant, reprocessar, remap=()):
        cm = _cm()
        cm.ctl, cm.cont, cm.pular, cm.reprocessar, pend = "ctl", {}, (), reprocessar, []
        cm._garantir = lambda *a: None
        cm._todas = lambda sql, args=(): list(ant.items())
        cm._pendencia = lambda *a, **k: pend.append(a)
        cm.mapa_exec = {"colunas_decl": [_c("T", "A", "x.a", "ref:Q"), _c("U", "B", "y.b"), _c("V", "C", "z.c")],
                        "valores": [], "remapear": [{"tabela": t, "motivo": "m"} for t in remap]}
        cm.plano = [{"tabela": "T"}, {"tabela": "U"}, {"tabela": "V"}]
        return cm, cm._tabelas_a_regravar(), pend

    def test_assinatura_mudada_regrava_so_com_reprocessar(self):
        me = {"colunas_decl": [_c("T", "A", "x.a", "ref:Q"), _c("U", "B", "y.b"), _c("V", "C", "z.c")],
              "valores": []}
        ant = {"T": "velha", "U": mapa.assinatura_tabela(me, "U")}  # V nunca guardada
        _cm1, (reg, grav), pend = self._regravar(ant, True)
        self.assertEqual(reg, {"T"})
        self.assertEqual(set(grav), {"T", "V"})  # a primeira vez só guarda (V), sem regravar
        self.assertEqual(pend, [])
        _cm2, (reg, grav), pend = self._regravar(ant, False)
        self.assertEqual(reg, set())
        self.assertEqual(set(grav), {"V"})  # a velha fica até a passada com reprocessar
        self.assertEqual([p[2] for p in pend], ["mapa_alterado_aguarda_reprocessar"])

    def test_remapear_regrava_com_a_assinatura_igual(self):
        me = {"colunas_decl": [_c("T", "A", "x.a", "ref:Q"), _c("U", "B", "y.b"), _c("V", "C", "z.c")],
              "valores": []}
        ant = {t: mapa.assinatura_tabela(me, t) for t in "TUV"}
        _cm1, (reg, _g), _p = self._regravar(ant, True, remap=("U",))
        self.assertEqual(reg, {"U"})
        _cm2, (reg, _g), _p = self._regravar(ant, False, remap=("U",))
        self.assertEqual(reg, set())

    def test_j21_remapear_regrava_uma_vez_so(self):
        """J-21 (CPE-E): a entrada de remapear.tsv regrava a tabela uma vez; no Sincronizar seguinte, com a assinatura
        guardada da passada anterior e a origem igual, nada é regravado (antes: SITABELE 407 em toda passada)."""
        me = {"colunas_decl": [_c("T", "A", "x.a", "ref:Q"), _c("U", "B", "y.b"), _c("V", "C", "z.c")],
              "valores": []}
        ant = {t: mapa.assinatura_tabela(me, t) for t in "TUV"}
        _cm1, (reg, grav), _p = self._regravar(ant, True, remap=("U",))
        self.assertEqual(reg, {"U"})
        ant2 = dict(ant, **grav)  # o que _gravar_assinaturas guarda no fim da passada
        for _ in range(2):  # Sincronizar seguintes: a mesma entrada não regrava de novo
            _cm2, (reg, grav2), pend = self._regravar(ant2, True, remap=("U",))
            self.assertEqual(reg, set())
            self.assertEqual(pend, [])
            self.assertNotIn("U", grav2)
        cm3, _r, _p = self._regravar(ant2, True, remap=())
        cm3.mapa_exec["remapear"] = [{"tabela": "U", "motivo": "correção nova"}]
        self.assertEqual(cm3._tabelas_a_regravar()[0], {"U"})  # entrada de motivo novo: regrava uma vez
        _cm4, (reg, _g), _p = self._regravar({"T": ant["T"], "V": ant["V"]}, True, remap=("U",))
        self.assertEqual(reg, {"U"})  # nunca guardada: regrava (como antes)

    def test_j21_retomar_compara_a_mesma_assinatura(self):
        """Revisão CPE-E (3): a assinatura que a carga grava (com o remapear) é a que o Retomar compara."""
        from sante_conector import mapa as mapa_mod
        m = {"remapear": [{"tabela": "SITABELE", "motivo": "x"}, {"tabela": "OUTRA", "motivo": "y"}]}
        with mock.patch.object(mapa_mod, "assinatura_tabela", lambda me, t: "a-" + t):
            a = mapa_mod.assinatura_declarada(m, "SITABELE")
            self.assertNotEqual(a, "a-SITABELE")
            self.assertEqual(mapa_mod.assinatura_declarada(m, "SEM"), "a-SEM")
            self.assertEqual(a, mapa_mod._assinatura_com_remapear("a-SITABELE", [{"tabela": "SITABELE", "motivo": "x"}]))
        import inspect
        from sante_conector import carga_mapa, motor
        self.assertIn("mapa.assinatura_declarada(", inspect.getsource(motor))
        self.assertIn("mapa.assinatura_declarada(self.mapa_exec, t)", inspect.getsource(carga_mapa))

    def test_j21_linha_igual_com_blob_nao_e_regravada(self):
        """J-21 (CPE-E): o hash da linha com texto longo (BLOB em bytes) é estável, e fora da lista de regravar a linha
        igual sai 'igual' no Sincronizar (nunca regravada)."""
        from sante_conector.leitor import hash_linha
        linha = [b"GLI", 3, b"Glicose", b"mg/dL", b"70 a 99 mg/dL\r\nadultos", None, 1]
        h = bytes.fromhex(hash_linha(list(linha)))
        self.assertEqual(h, bytes.fromhex(hash_linha([bytes(x) if isinstance(x, bytes) else x for x in linha])))
        cm = _cm()
        cm._regravar, cm.cont, cm.vistas, cm._excluidas, cm.sinc = set(), {"puladas_iguais": 0}, {}, {}, True
        cm.existente = {"SITABELE": {"GLI|3": (10, h, b"r", None, None)}}
        cm._retentar = lambda *a: False
        cm._reemitir_avisos = lambda *a, **k: None
        sit, _ant = cm._situacao("SITABELE", "GLI|3", h)
        self.assertEqual((sit, cm.cont["puladas_iguais"]), ("igual", 1))

    def test_situacao_da_linha_carregada_e_alterada(self):
        cm = _cm()
        h = b"\x01" * 16
        cm._regravar, cm.cont, cm.vistas, cm._excluidas, cm.sinc = {"T"}, {}, {}, {}, False
        cm.existente = {"T": {"1": (10, h, b"r", None, None), "2": (None, h, None, "pai_inexistente", "media"),
                              "3": (11, carga.HASH_ZERO, None, None, None)}}
        self.assertEqual(cm._situacao("T", "1", h), ("alterada", cm.existente["T"]["1"]))
        self.assertEqual(cm.cont["remapeadas"], 1)
        self.assertIn("1", cm.vistas["T"])
        p = {"tabela": "T", "chave": ["ID"]}
        self.assertIsNone(cm._preparar_salto(p, ["t"], {}, [], set()))


class Conciliacao(unittest.TestCase):
    def test_descarte_provado_fora_de_recusados(self):
        ex = {"1": (5, b"", b"", None, None), "2": (None, b"", None, "pai_inexistente", "media"),
              "3": (None, b"", None, carga.DESCARTADA_LIXO, "baixa"),
              "4": (None, b"", None, carga.COBERTO_PELO_ESPELHO, "baixa"),
              "5": (None, b"", None, carga.DESCARTADA_REDUNDANTE, "baixa")}
        self.assertEqual(carga.contar_recusadas(ex, set(ex) | {"6"}), (2, 3))  # "6": vista sem registro: recusa
        self.assertIn(carga.COBERTO_PELO_ESPELHO, carga.FECHADAS)
        self.assertTrue(carga.agregavel(carga.COBERTO_PELO_ESPELHO, "baixa"))

    def test_relatorio_totaliza_descartados(self):
        ents = {"a": {"registros_origem": 10, "registros_destino": 6, "recusados": 1, "descartados_provados": 3,
                      "conferido": True}}
        r = relatorio.montar([], [], ents, rede=True)
        self.assertEqual(r["totais"]["descartadosProvados"], 3)
        self.assertEqual(r["totais"]["recusados"], 1)


class LicencaEspelho(unittest.TestCase):
    def test_coberta_fecha_e_a_de_fora_fica_com_a_regra_da_semente(self):
        cm = _cm()
        cm._cobertos_espelho = {"TV": {"1"}}
        cm._recusas_semente = {"TV": {"2": "semente_sem_preco"}}
        orig = ("licenca_nao_comprovada", "baixa")
        self.assertEqual(cm._licenca_espelho("TV", "1", orig), (carga.COBERTO_PELO_ESPELHO, "baixa"))
        self.assertEqual(cm._licenca_espelho("TV", "2", orig), ("semente_sem_preco", "media"))
        self.assertEqual(cm._licenca_espelho("TV", "3", orig), orig)


class _Inv(Exception):
    pass


class _Lic:
    LinhaInvalida = _Inv
    FONTES = {"simpro": ("matmed", "Simpro")}
    LAYOUTS = {"matmed": {"obrigatorias": ["codigo", "descricao", "tipo_produto"],
                          "opcionais": ["preco_fabrica", "preco_maximo_consumidor"]}}

    def __init__(self):
        self.gravadas = {}

    def _norm(self, r):
        if not r["codigo"]:
            raise _Inv("obrigatoria_vazia")
        pmc = r.get("preco_maximo_consumidor") or None
        return {"_chave": r["codigo"], "codigo": r["codigo"], "preco_maximo_consumidor": pmc}

    @property
    def NORMALIZAR(self):
        return {"matmed": self._norm}

    @property
    def GERAR(self):
        def g(cat, nome, ed, vig, _a, validas, _b):
            self.gravadas[(cat, ed)] = (vig, list(validas))
            return "SQL", None
        return {"matmed": g}

    def blocos(self, cmds):
        return []


class _Cur:
    def __init__(self, lic):
        self.lic, self.ult, self.rowcount = lic, None, 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.ult = (sql, args)

    def nextset(self):
        return False

    def fetchall(self):
        return [("edicao_espelho",), ("tabela_espelho",)]

    def fetchone(self):
        sql, args = self.ult
        if sql.startswith("SELECT situacao FROM edicao_espelho"):
            return None
        if "COUNT(*)" in sql:
            return (len(self.lic.gravadas.get((args[0], args[1]), (None, []))[1]),)
        return None


class _Cx:
    def __init__(self, lic):
        self.c = _Cur(lic)

    def cursor(self):
        return self.c

    def commit(self):
        pass


class _Lt:
    LINHAS = [(1, "A", 10, datetime.date(2024, 3, 1)), (2, "A", 0, datetime.date(2024, 3, 1)),
              (3, "A", 0, datetime.date(2024, 5, 1)), (4, "A", 12, datetime.date(2024, 5, 1)),
              (5, "", 9, datetime.date(2024, 5, 1)), (6, "B", 7, datetime.date(1899, 12, 30))]

    def tabelas(self):
        return ["TV"]

    def chave_primaria(self, t):
        return ["ID"]

    def ler_tudo(self, t, colunas):
        todas = ["ID", "COD", "VALOR", "DATA"]
        return colunas, iter([tuple(r[todas.index(c)] for c in colunas) for r in self.LINHAS])


DECL = {"simpro": {"fontes": [{"tabela": "TV", "campos": {"codigo": "COD", "descricao": "=x", "tipo_produto": "=outro",
                                                           "preco_maximo_consumidor": "VALOR", "#edicao": "DATA",
                                                           "#vigencia": "DATA"}}]}}


class Semente(unittest.TestCase):
    def test_validar_repetida_fica_com_o_preco(self):
        lic = _Lic()
        linhas = [("TV", "1", {"codigo": "A", "preco_maximo_consumidor": "0"}),
                  ("TV", "2", {"codigo": "A", "preco_maximo_consumidor": "5"}),
                  ("TV", "3", {"codigo": "", "preco_maximo_consumidor": "5"})]
        val, rec, donos, fora, _pr = semente_espelho._validar(lic, "matmed", linhas)
        self.assertEqual([v["preco_maximo_consumidor"] for v in val], ["5"])
        self.assertEqual(rec, {"codigo_repetido": 1, "obrigatoria_vazia": 1})
        self.assertEqual(donos, {"A": [("TV", "1"), ("TV", "2")]})
        self.assertEqual(fora, [("TV", "3", "obrigatoria_vazia")])

    def test_semear_sentinela_cobertura_e_recusa_por_linha(self):
        lic = _Lic()
        res = semente_espelho.semear(_Lt(), _Cx(lic), decl=DECL, lic=lic, chaves=True)
        eds = res["simpro"]
        sent = [ed for ed in eds if ed.startswith("1899")][0]
        self.assertEqual(eds[sent]["situacao"], "semeada")  # antes: sem_vigencia (a edição inteira fora)
        self.assertEqual(eds[sent]["vigencia_presumida"], "evidencia_mais_antiga_do_catalogo")
        # corretor: a menor vigência menos 1 dia (nunca empata com a edição mais antiga)
        self.assertEqual(lic.gravadas[("simpro", sent)][0], "2024-02-29")
        self.assertEqual(eds[sent]["tabelas_origem"], ["TV"])
        # a repetida de preço 0 não toma o lugar da de preço (as duas ordens)
        self.assertEqual([v["preco_maximo_consumidor"] for v in lic.gravadas[("simpro", "2024-03-01")][1]], ["10"])
        self.assertEqual([v["preco_maximo_consumidor"] for v in lic.gravadas[("simpro", "2024-05-01")][1]], ["12"])
        self.assertEqual(sorted(res["_cobertos"]["TV"]), ["1", "2", "3", "4", "6"])
        self.assertEqual(res["_recusas_linhas"], {"TV": {"5": "semente_obrigatoria_vazia"}})
        # fechamento: distintos (código, edição) = preços no espelho + recusas por linha
        distintos = {(c, d) for _i, c, _v, d in _Lt.LINHAS if c}
        self.assertEqual(len(distintos), sum(len(v[1]) for v in lic.gravadas.values()))

    def test_sem_chaves_o_resumo_so_tem_contagens(self):
        lic = _Lic()
        res = semente_espelho.semear(_Lt(), _Cx(lic), decl=DECL, lic=lic)
        self.assertNotIn("_cobertos", res)
        self.assertNotIn("_recusas_linhas", res)



class _CurCliente(_Cur):
    """Banco do cliente com a edição já semeada: o espelho guarda o preço `gravado` por código."""
    def __init__(self, lic, gravado):
        super().__init__(lic)
        self.gravado = gravado

    def fetchall(self):
        sql, _a = self.ult
        if "information_schema" in sql:
            return [(t,) for t in semente_espelho.CLIENTE_MATMED]
        if "i.codigo_referencia" in sql:
            return [(c,) + p for c, p in self.gravado.items()]
        return []

    def fetchone(self):
        sql, args = self.ult
        if sql.startswith("SELECT e.id, e.dados"):
            return (1, None)
        if "COUNT(*)" in sql:
            return (len(self.gravado),)
        return None


class CorretorR2c(unittest.TestCase):
    def test_repetida_com_preco_diferente_fica_aberta(self):
        lic = _Lic()
        linhas = [("TV", "1", {"codigo": "A", "preco_maximo_consumidor": "5"}),
                  ("TV", "2", {"codigo": "A", "preco_maximo_consumidor": "7"}),
                  ("TV", "3", {"codigo": "A", "preco_maximo_consumidor": "5.0"}),
                  ("TV", "4", {"codigo": "A", "preco_maximo_consumidor": "0"})]
        val, rec, donos, fora, _pr = semente_espelho._validar(lic, "matmed", linhas)
        self.assertEqual([v["preco_maximo_consumidor"] for v in val], ["5"])
        self.assertEqual(donos, {"A": [("TV", "1"), ("TV", "3"), ("TV", "4")]})  # igual ou sem preço: redundante
        self.assertEqual(fora, [("TV", "2", "codigo_repetido_preco_divergente")])
        self.assertEqual(rec, {"codigo_repetido": 2, "codigo_repetido_preco_divergente": 1})

    def test_ja_semeada_com_preco_0_no_espelho_nao_cobre_a_linha_com_preco(self):
        import decimal

        class Lt(_Lt):
            LINHAS = [(1, "A", 0, datetime.date(2024, 3, 1)), (2, "A", 9, datetime.date(2024, 3, 1)),
                      (3, "B", 4, datetime.date(2024, 3, 1))]
        lic = _Lic()
        cx = _Cx(lic)
        cx.c = _CurCliente(lic, {"A": (None, decimal.Decimal("0.0000")), "B": (None, decimal.Decimal("4.0000"))})
        res = semente_espelho.semear(Lt(), cx, decl=DECL, lic=lic, chaves=True)
        r = res["simpro"]["2024-03-01"]
        self.assertEqual(r["situacao"], "ja_semeada")
        self.assertEqual(r["divergentes_do_espelho"], 1)
        self.assertEqual(sorted(res["_cobertos"]["TV"]), ["1", "3"])  # a de preço 0 é redundante; B confere
        self.assertEqual(res["_recusas_linhas"], {"TV": {"2": "semente_preco_divergente_do_espelho"}})
        self.assertEqual(lic.gravadas, {})  # nada regravado

    def test_vigencia_presumida_vira_pendencia_e_contagem(self):
        from unittest import mock
        cm = _cm()
        cm.plano = [{"tabela": "TV", "ligacoes": [{"espelho": {"catalogo": "simpro"}}], "colunas": {}}]
        cm.pular, cm.cont, cm.lt = set(), {}, None
        cm.cr = type("C", (), {"user": "u", "password": "p"})()
        cm._um = lambda sql: "cliente_x"
        pend = []
        cm._pendencia = lambda *a, **k: pend.append(a)
        res = {"simpro": {"0": {"situacao": "semeada", "vigencia_presumida": "evidencia_mais_antiga_do_catalogo",
                                "tabelas_origem": ["TV"]}, "1": {"situacao": "semeada"}},
               "_cobertos": {"TV": ["1"]}, "_recusas_linhas": {}}
        with mock.patch.object(semente_espelho, "semear_no_cliente", return_value=res):
            cm._semear_espelho_cliente()
        self.assertEqual(pend, [("TV", "*", "vigencia_edicao_presumida", "baixa", "simpro:0")])
        self.assertEqual(cm.cont["espelho_cliente_vigencia_presumida"], 1)
        self.assertEqual(cm.cont["espelho_cliente_semeada"], 2)
        self.assertTrue(cm._semente_rodou)

    def test_uma_ativa_desempata_pela_edicao(self):
        cur = _Cur(_Lic())
        feitos = []
        v = datetime.date(2024, 1, 1)
        cur.execute = lambda sql, args=(): (feitos.append((sql, args)), setattr(cur, "ult", (sql, args)))
        cur.fetchone = lambda: (v,)
        semente_espelho._uma_ativa(cur, "simpro", "1", v)
        self.assertIn("n.numero_edicao>%s", feitos[0][0])
        self.assertEqual(feitos[0][1], ("simpro", "1", v, v, "1"))
        self.assertIn("GREATEST", feitos[1][0])
        self.assertEqual(feitos[1][1], (v, v, "simpro", "1"))

    def test_coberta_reabre_quando_a_semente_nao_cobre_mais(self):
        cm = _cm()
        cm.cont = {}
        ant = (None, b"h", None, carga.COBERTO_PELO_ESPELHO, "baixa")
        self.assertFalse(cm._cobertura_desfeita("TV", "1", ant))  # sem a semente nesta execução: nada muda
        cm._semente_rodou, cm._cobertos_espelho = True, {"TV": {"1"}}
        self.assertFalse(cm._cobertura_desfeita("TV", "1", ant))
        self.assertTrue(cm._cobertura_desfeita("TV", "2", ant))
        self.assertEqual(cm.cont["cobertas_reabertas"], 1)
        self.assertFalse(cm._cobertura_desfeita("TV", "2", (None, b"h", None, carga.DESCARTADA_LIXO, "baixa")))


if __name__ == "__main__":
    unittest.main()
