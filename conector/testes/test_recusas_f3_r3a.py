"""Recusas da carga, fase 3, rodada 3 (lote R3a): `senao_destino:<dt>` (a linha sem o destino grava só no
alternativo), `lixo_se:<condição>` (a prova do lixo por linha), `~COL@cod:t.c` (o código NÃO acha o destino) e as
linhas do mapa (RECONTAS, GEUSERS, FHLEITOUTI, PSBENEFI, TBESPPRO, TBREFMEMTUSS). Dados falsos, sem banco."""
import csv
import datetime
import os
import unittest
from unittest import mock

from sante_conector import carga, carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa", "declarado", "colunas.d")


def _decl(arq, tab):
    with open(os.path.join(DECL, arq), encoding="utf-8") as f:
        return [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r["tabela"] == tab]


def _plano():
    """Tabela falsa: principal `etapa` (conta obrigatória por 2 referências concorrentes), secundário `outro` e o
    alternativo `trilha`."""
    return {"opcoes": {"etapa": {"senao_destino": {"destino": "trilha", "coluna": "conta_id"}}},
            "colunas": {"etapa": [{"coluna": "CONTA", "destino": "conta_id", "referencia": "CONTAS"},
                                  {"coluna": "CONTA", "destino": "conta_id", "passos": [{"tabela": "CONTAS"}]},
                                  {"coluna": "USUARIO", "destino": "usuario_id", "referencia": "USUARIOS"}],
                        "outro": [], "trilha": []}}


def _pi(dt="etapa", dc="conta_id"):
    """pai_inexistente marcado com a coluna que o gerou (o que `_valores` faz pelo `_marcar_coluna`)."""
    pend = [("pai_inexistente", "media")]
    carga_mapa._marcar_coluna(pend, 0, dt, dc)
    return pend[0]


def _vals(conta):
    return ({"etapa": [("", {"conta_id": conta, "usuario_id": 7})], "outro": [("", {"x": 1})],
             "trilha": [("", {"entidade_id": 3})]},
            {"etapa": [([], [])], "outro": [([], [])], "trilha": [([], [])]})


class SenaoDestino(unittest.TestCase):
    dts = ["etapa", "outro", "trilha"]

    def test_opcao_lida_do_mapa(self):
        self.assertIn("senao_destino:", mapa.OPCOES_DESTINO)
        o = mapa.opcoes_destino([{"tabela": "T", "coluna": "C", "destino": "etapa.conta_id",
                                  "via": "etapa;ref:CONTAS;senao_destino:trilha"}])
        self.assertEqual(o["etapa"]["senao_destino"], {"destino": "trilha", "coluna": "conta_id"})

    def test_sem_conta_grava_so_no_alternativo(self):
        vals, campos = _vals(None)
        pend = [_pi(), _pi(), _pi("etapa", "usuario_id")]
        r = carga_mapa.CargaMapa._senao_destino(_plano(), self.dts, vals, campos, pend, None)
        self.assertEqual(r, ("etapa", "trilha"))
        self.assertEqual((vals["etapa"], vals["outro"]), ([], []))  # no principal, os outros também saem
        self.assertEqual(len(vals["trilha"]), 1)
        # as 2 da coluna saem; a terceira (outra coluna, ex.: o usuário) fica visível
        self.assertEqual(pend, [("pai_inexistente", "media"), ("destino_alternativo", "baixa")])
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["destino_alternativo"], "baixa")

    def test_com_conta_o_alternativo_nunca_grava(self):
        vals, campos = _vals(10)
        pend = []
        self.assertIsNone(carga_mapa.CargaMapa._senao_destino(_plano(), self.dts, vals, campos, pend, None))
        self.assertEqual(vals["trilha"], [])
        self.assertEqual(len(vals["etapa"]), 1)
        self.assertEqual(pend, [])

    def test_nulo_sem_pai_inexistente_nao_desvia(self):
        vals, campos = _vals(None)  # nulo por outro motivo (ex.: coluna vazia): a recusa segue como antes
        self.assertIsNone(carga_mapa.CargaMapa._senao_destino(_plano(), self.dts, vals, campos, [], None))
        self.assertEqual(vals["trilha"], [])

    def test_alternativo_sem_o_obrigatorio_segue_recusa_visivel(self):
        vals, campos = _vals(None)
        vals["trilha"], campos["trilha"] = [], []  # `exige:entidade_id` do alternativo (sem atendimento)
        pend = [_pi()]
        self.assertIsNone(carga_mapa.CargaMapa._senao_destino(_plano(), self.dts, vals, campos, pend, None))
        self.assertEqual(len(vals["etapa"]), 1)
        self.assertEqual(pend, [("pai_inexistente", "media")])

    def test_coluna_vazia_e_pai_inexistente_de_outra_coluna_nao_desvia(self):
        # correção R3a: CONTA vazia (NULL sem referência buscada) e o USUARIO inexistente: nada de desvio
        vals, campos = _vals(None)
        pend = [_pi("etapa", "usuario_id"), ("pai_inexistente", "media")]  # a sem marca (outra origem) também não
        self.assertIsNone(carga_mapa.CargaMapa._senao_destino(_plano(), self.dts, vals, campos, pend, None))
        self.assertEqual(vals["trilha"], [])
        self.assertEqual(len(pend), 2)  # nada removido

    def test_remove_so_as_da_coluna_pela_identidade(self):
        vals, campos = _vals(None)
        u, c = _pi("etapa", "usuario_id"), _pi()
        pend = [u, c]  # a do usuário vem ANTES: a remoção por contagem a apagaria
        self.assertEqual(carga_mapa.CargaMapa._senao_destino(_plano(), self.dts, vals, campos, pend, None),
                         ("etapa", "trilha"))
        self.assertTrue(pend[0] is u and getattr(pend[0], "col") == ("etapa", "usuario_id"))
        self.assertEqual(pend, [("pai_inexistente", "media"), ("destino_alternativo", "baixa")])

    def test_marcar_coluna(self):
        pend = [("pai_inexistente", "media"), ("codigo_inexistente_destino", "media"), ("pai_inexistente", "media")]
        carga_mapa._marcar_coluna(pend, 1, "etapa", "conta_id")
        self.assertIsNone(getattr(pend[0], "col", None))  # de antes de n0: intocada
        self.assertIsNone(getattr(pend[1], "col", None))
        self.assertEqual(pend[2].col, ("etapa", "conta_id"))
        self.assertEqual(pend[2], ("pai_inexistente", "media"))
        self.assertEqual(tuple(pend[2]), ("pai_inexistente", "media"))  # desempacota igual no _pendencia

    def test_aplicar_em_sem_linha_no_principal(self):
        vals, campos = _vals(10)
        r = carga_mapa.CargaMapa._senao_destino(_plano(), self.dts, vals, campos, [],
                                                ("aplicar_em_sem_linha", "media"))
        self.assertEqual(r, ("etapa", "trilha"))
        self.assertEqual(vals["etapa"], [])
        r = carga_mapa.CargaMapa._senao_destino(_plano(), self.dts, *_vals(10), [], ("pai_pendente", "media"))
        self.assertIsNone(r)


class _Falso(carga_mapa.CargaMapa):
    def __init__(self, codigos):  # noqa: D401 - sem banco: só o que _cond e _fecho_l usam
        self._codigos = codigos

    def _id_por_codigo(self, tab, col, s):
        return self._codigos.get(s)


class _Grava(carga_mapa.CargaMapa):
    """CargaMapa falso (sem banco) que passa UMA linha pelo `_tabela` (e o `gravar` dela) com o `_valores` dado."""

    def __init__(self, valores, sit=("nova", None), ent_ant=None, sinc=False):  # noqa: D401
        self._v, self._sit, self._ent, self.sinc = valores, sit, ent_ant, sinc
        self.existente, self.cont, self.origem, self.adiadas, self._fila = {"T": {}}, {"alteradas_aguardam": 0}, {}, [], []
        self._cab, self._avisos_ant, self.por_tabela, self.seq, self._bloco = set(), {}, {}, {}, None
        self._faixa_lim = self._salto = None
        self.reg, self.pend_, self.ins = [], [], []
        self._ids_repetidos = lambda *a: {}  # CPE-F: a trava do reparo no início lê o controle (sem banco aqui)
        self._reparar_registro_duplo = lambda *a: 0  # ESC-B2: o reparo no início lê o controle
        if sit[1] is not None:
            self.existente["T"]["1"] = sit[1]

    def _nome_ent(self, t, dt): return dt
    def _preparar(self, p): pass
    def _colisoes(self, p): return set()
    def _colisoes_maiusculo(self, p): return set()
    def _montar_grupos(self, p): self._grupos = None
    def _montar_leituras(self, p): pass
    def _preparar_completar(self, p): pass
    def _preparar_seq_livre(self, p): return None
    def _adiavel(self, p, adotar=False): return False
    def _nulas_duas_fases(self, p): return ()
    def _preparar_salto(self, *a): return None
    def _linhas_mapa(self, p): yield {"ID": 1, "CONTA": None}, "1"
    def _commit(self): pass
    def _situacao(self, t, chave, h): return self._sit
    def _desfazer_ligacao(self, *a): pass
    def _valores(self, p, linha, chave): return self._v()
    def _adocao_presumida(self, *a): return None
    def _desdobrado(self, p, dt): return False
    def _alvos_aplicar(self, p, linha, vals): return [], None
    def _pendencia(self, t, chave, regra, grav, *a, **k): self.pend_.append(regra)
    def _linha_nova(self, t, chave, ent, h, gravar): return gravar()
    def _ent_registrada(self, t, chave): return self._ent
    def _recusar(self, *a): raise AssertionError("recusada: %r" % (a,))
    def _linha_adiada(self, *a): raise AssertionError("recusada (lote)")

    def _gravar_ou_adotar(self, dt, v, *a, **k):
        self.ins.append(dt)
        return 900 + len(self.ins), False

    def _registrar(self, tab, chave, ent, rid, h, hd=None, recusa=None):
        self.reg.append((tab, chave, ent, rid))
        self.existente.setdefault(tab, {})[chave] = (rid, h, hd, None, None)


def _plano_grava():
    p = _plano()
    p.update({"tabela": "T", "destinos": ["etapa", "outro", "trilha"], "chave": ["ID"], "lidas": ["ID", "CONTA"]})
    return p


def _valores_desviada():
    vals, campos = _vals(None)
    return vals, campos, [_pi()], None, []


def _valores_com_conta():
    vals, campos = _vals(10)
    return vals, campos, [], None, []


class GravarDesviada(unittest.TestCase):
    """correção R3a: a linha desviada passa pelo `gravar`: registrada pela chave da linha (sem '/destino') com o id
    do alternativo, nada no principal, gravada (sem recusa nem retentativa); e o Sincronizar segue o mesmo id."""

    def test_carga(self):
        g = _Grava(_valores_desviada)
        g._tabela(_plano_grava())
        self.assertEqual(g.ins, ["trilha"])  # nada no principal nem no secundário
        self.assertEqual(g.reg, [("T", "1", "trilha", 901)])  # chave da linha, sem '/trilha'
        self.assertIn("destino_alternativo", g.pend_)
        self.assertNotIn("pai_inexistente", g.pend_)
        self.assertEqual(g.existente["T"]["1"][0], 901)  # gravada: não retenta, concilia pela chave

    def test_sincronizar_desviada_segue_o_mesmo_id(self):
        g = _Grava(_valores_desviada, sit=("alterada", (55, b"x", b"y", None, None)), ent_ant="trilha", sinc=True)
        with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
                mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
                mock.patch.object(carga_mapa.sincronizar_mod, "conflito", return_value=False), \
                mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", return_value=55) as at:
            g._tabela(_plano_grava())
        self.assertEqual(g.ins, [])  # nenhuma trilha nova
        self.assertEqual(at.call_args[0][1:3], ("trilha", 55))
        self.assertEqual(g.reg, [("T", "1", "trilha", 55)])

    def test_sincronizar_desviada_que_ganha_conta_cria_o_principal(self):
        g = _Grava(_valores_com_conta, sit=("alterada", (55, b"x", b"y", None, None)), ent_ant="trilha", sinc=True)
        with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
                mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
                mock.patch.object(carga_mapa.sincronizar_mod, "conflito", return_value=False), \
                mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", return_value=55) as at:
            g._tabela(_plano_grava())
        self.assertEqual(at.call_count, 0)  # nunca UPDATE do principal com o id do alternativo
        self.assertEqual(g.ins[0], "etapa")
        self.assertEqual(g.reg[0][:3], ("T", "1", "etapa"))

    def test_sincronizar_principal_que_perde_a_conta(self):
        g = _Grava(_valores_desviada, sit=("alterada", (55, b"x", b"y", None, None)), ent_ant="etapa", sinc=True)
        with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
                mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
                mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", return_value=55) as at:
            g._tabela(_plano_grava())
        self.assertEqual(at.call_count, 0)  # a trilha nasce; o principal antigo fica, visível
        self.assertEqual(g.ins, ["trilha"])
        self.assertIn("destino_alternativo_principal_mantido", g.pend_)


class _Cod(carga_mapa.CargaMapa):
    def __init__(self, ids):  # noqa: D401
        self._ids = ids

    def _id_por_codigo(self, tab, col, v):
        return self._ids.get((tab, col, v))


class LixoComProva(unittest.TestCase):
    def test_sentinela(self):
        cd = mapa.condicao("ADESAO=~sentinela")
        g = _Falso({})
        self.assertTrue(g._cond({"ADESAO": datetime.datetime(1899, 12, 30)}, cd))
        self.assertTrue(g._cond({"ADESAO": datetime.date(1900, 1, 1)}, cd))
        self.assertFalse(g._cond({"ADESAO": datetime.date(2020, 3, 1)}, cd))
        self.assertFalse(g._cond({"ADESAO": None}, cd))

    def test_beneficiario_sem_a_prova_nao_fecha(self):
        decl = [x for x in _decl("L8-15.tsv", "PSBENEFI") if x["coluna"] == "EMP"][0]
        c = {"pai_inexistente_lixo": True,
             "lixo_se": [mapa.condicao(x[8:]) for x in decl["via"].split(";") if x.startswith("lixo_se:")]}
        self.assertEqual(len(c["lixo_se"]), 2)
        g = _Falso({})
        real = {"PLANO": 7, "ADESAO": datetime.date(2021, 5, 10), "EMP": 3}
        self.assertIsNone(g._fecho_l("PSBENEFI", "1", real, c))  # plano e adesão reais, contrato ausente: visível
        self.assertIsNone(g._fecho_l("PSBENEFI", "1", dict(real, PLANO=None), c))  # só sem plano: visível
        self.assertIsNone(g._fecho_l("PSBENEFI", "1", dict(real, ADESAO=datetime.date(1899, 12, 30)), c))
        lixo = {"PLANO": 0, "ADESAO": datetime.datetime(1899, 12, 30), "EMP": 3}
        self.assertEqual(g._fecho_l("PSBENEFI", "1", lixo, c), carga.DESCARTADA_LIXO)
        self.assertEqual(g._fecho_l("PSBENEFI", "1", dict(lixo, PLANO=None), c), carga.DESCARTADA_LIXO)

    def test_cod_depois(self):
        g = _Cod({("termo_terminologia", "codigo_termo", "10101012"): 40, ("item_faturavel", "termo_terminologia_id", 40): 77,
                  ("termo_terminologia", "codigo_termo", "20202020"): 41})
        c1, c2 = mapa.cod_spec("termo_terminologia.codigo_termo"), mapa.cod_spec("item_faturavel.termo_terminologia_id")
        pend = []
        self.assertEqual(g._resolver_cod(c2, g._resolver_cod(c1, "10101012", pend), pend), 77)
        self.assertEqual(pend, [])
        self.assertIsNone(g._resolver_cod(c2, g._resolver_cod(c1, "20202020", pend), pend))  # termo sem item
        self.assertEqual(pend, [("codigo_inexistente_destino", "media")])
        ruim = [{"tabela": "T", "coluna": "C", "destino": "d.c", "regra": "", "depara": "",
                 "via": "cod_depois:item_faturavel.termo_terminologia_id", "motivo": "m"}]
        self.assertTrue(any("cod_depois" in e for e in mapa.erros_especiais_e_opcoes(ruim, {}, {})))
        boa = [dict(ruim[0], via="cod:termo_terminologia.codigo_termo;cod_depois:item_faturavel.termo_terminologia_id")]
        self.assertFalse(any("cod_depois" in e for e in mapa.erros_especiais_e_opcoes(boa, {}, {})))

    def test_cod_negado(self):
        cd = mapa.condicao("~PROCTO@cod:termo_terminologia.codigo_termo")
        self.assertTrue(cd and cd.get("negar") and cd["cod"])
        g = _Falso({"10101012": 5, "99": carga_mapa._AMBIGUO})
        self.assertFalse(g._cond({"PROCTO": "10101012"}, cd))  # acha o termo: não é lixo
        self.assertFalse(g._cond({"PROCTO": "99"}, cd))        # ambíguo também acha
        self.assertTrue(g._cond({"PROCTO": "12345678"}, cd))   # não acha: lixo provado
        cp = mapa.condicao("PROCTO@cod:termo_terminologia.codigo_termo")  # sem `~`: como antes
        self.assertTrue(g._cond({"PROCTO": "10101012"}, cp))
        self.assertFalse(g._cond({"PROCTO": "99"}, cp))
        self.assertFalse(g._cond({"PROCTO": "12345678"}, cp))

    def test_fecho_lixo_so_com_a_prova(self):
        g = _Falso({"10101012": 5})
        c = {"pai_inexistente_lixo": True, "lixo_se": [mapa.condicao("~PROCTO@cod:termo_terminologia.codigo_termo")]}
        self.assertEqual(g._fecho_l("T", "1", {"PROCTO": "12345678"}, c), carga.DESCARTADA_LIXO)
        self.assertIsNone(g._fecho_l("T", "1", {"PROCTO": "10101012"}, c))  # visível, retentável
        self.assertEqual(g._fecho_l("T", "1", {"PROCTO": "10101012"}, {"pai_inexistente_lixo": True}),
                         carga.DESCARTADA_LIXO)  # sem lixo_se: como antes

    def test_validador(self):
        ruim = [{"tabela": "T", "coluna": "C", "destino": "d.c", "regra": "", "depara": "",
                 "via": "ref:X;lixo_se:~C@cod:d.c", "motivo": "m"}]
        self.assertTrue(any("lixo_se sem pai_inexistente_lixo" in e
                            for e in mapa.erros_especiais_e_opcoes(ruim, {}, {})))


class MapaDeclarado(unittest.TestCase):
    def test_recontas(self):
        r = _decl("L8-01.tsv", "RECONTAS")
        c = [x for x in r if x["coluna"] == "CONTA"][0]
        self.assertIn("senao_destino:trilha_auditoria", c["via"].split(";"))
        t = [x for x in r if x["destino"].startswith("trilha_auditoria.")]
        self.assertEqual({x["destino"] for x in t} >= {"trilha_auditoria.entidade", "trilha_auditoria.entidade_id",
                                                       "trilha_auditoria.acao", "trilha_auditoria.ocorrido_em",
                                                       "trilha_auditoria.dados_depois"}, True)
        self.assertIn("exige:entidade_id", [x for x in t if x["destino"].endswith(".entidade_id")][0]["via"])

    def test_geusers(self):
        r = _decl("L7-06.tsv", "GEUSERS")
        self.assertIn("senao_destino:trilha_auditoria",
                      [x for x in r if "aplicar_em:" in x["via"]][0]["via"].split(";"))
        self.assertTrue(any(x["destino"] == "trilha_auditoria.dados_depois" for x in r))

    def test_fechamento_por_linha(self):
        f = [x for x in _decl("L8-08.tsv", "FHLEITOUTI") if x["coluna"] == "QTDE_LEITO"][0]
        self.assertEqual((f["regra"], f["via"]), ("inteiro_zero_nulo", "so_se:QTDE_LEITO!descartada_lixo"))
        p = [x for x in _decl("L8-15.tsv", "PSBENEFI") if x["coluna"] == "EMP"][0]
        self.assertEqual(p["via"], "ref:PSEMPBEN;pai_inexistente_lixo;lixo_se:PLANO=,0;lixo_se:ADESAO=~sentinela||ADESAO=1899-12-31")
        e = [x for x in _decl("L5-04.tsv", "TBESPPRO") if x["destino"].endswith("item_faturavel_id")]
        self.assertEqual(len(e), 3)
        self.assertNotIn("pai_inexistente_lixo", e[0]["via"])  # o procedimento da origem primeiro
        self.assertIn("lixo_se:~PROCTO@cod:termo_terminologia.codigo_termo", e[1]["via"].split(";"))
        self.assertIn("lixo_se:~PROCTO>TBVLRTHM.COD>COD", e[1]["via"].split(";"))
        cd = mapa.condicao("~PROCTO>TBVLRTHM.COD>COD")
        self.assertTrue(cd and cd.get("negar") and cd["passos"])
        self.assertEqual(e[2]["via"], "concorrente;cod:termo_terminologia.codigo_termo;cod_tiss:22;"
                                      "cod_depois:item_faturavel.termo_terminologia_id;cria_item_do_termo")

    def test_tuss_preservada(self):
        r = _decl("L8-03.tsv", "TBREFMEMTUSS")
        self.assertTrue(any(x["destino"] == "equivalencia_matmed_tuss.codigo_tuss_origem" for x in r))
        self.assertTrue(any(x["destino"] == "equivalencia_matmed_tuss.origem" and x["coluna"] == "=migracao"
                            for x in r))


if __name__ == "__main__":
    unittest.main()
