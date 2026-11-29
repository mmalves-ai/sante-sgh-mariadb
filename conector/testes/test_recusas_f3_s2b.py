"""Recusas da carga, fase 3, lote S2b: declarações do mapa e migrações que recuperam linhas antes recusadas pelo
modelo (só no migrado). Sem banco e sem dados: confere as declarações, o plano e o texto das migrações."""
import pathlib
import unittest

from sante_conector import carga_mapa, mapa

DECL = pathlib.Path(__file__).resolve().parent.parent / "mapa" / "declarado"


def declaracoes(arq, tabela, destino, pasta="colunas.d"):
    out = []
    for l in (DECL / pasta / arq).read_text(encoding="utf-8").splitlines():
        c = l.split("\t")
        if len(c) > 2 and c[0] == tabela and c[2] == destino:
            out.append(c)
    return out


class PlanoS2b(unittest.TestCase):
    def test_faixa_ate_meia_noite_grava_24h(self):
        d = declaracoes("L6-03.tsv", "RECTRAGE", "agenda_escala.hora_fim")
        self.assertEqual([(c[1], c[5]) for c in d][:2], [("=24:00:00", "se:HOR_FIN=0000"), ("HOR_FIN", "")])
        self.assertEqual(mapa.condicao("HOR_FIN=0000")["valores"], ["0000"])

    def test_origem_migracao_onde_o_modelo_relaxa(self):
        for arq, t, dt in (("L6-08.tsv", "TBDIGITAL_VIAACESSO", "mapeamento_codigo_externo.origem"),
                           ("L8-04.tsv", "TBPRESER", "prestador_terceiro.origem"),
                           ("L8-05.tsv", "TBSEGUIA", "sequencial_guia.origem"),
                           ("L8-18.tsv", "TBBTNOPREL", "relatorio_tela.origem")):
            self.assertEqual(declaracoes(arq, t, dt)[0][1], "=migracao", t)

    def test_codigo_de_barras_em_conflito_marca_o_segundo(self):
        (c,) = declaracoes("L7-06.tsv", "GEBARRAS", "insumo_codigo_barras.conflito_migracao")
        self.assertEqual((c[1], c[4]), ("#seq:BARRA", "valores"))
        pares = {(v[3], v[4]) for v in declaracoes("L7-06.tsv", "GEBARRAS", "insumo_codigo_barras.conflito_migracao",
                                                   "valores.d")}
        self.assertEqual(pares, {("1", "0"), ("2", "1")})

    def test_auditoria_pela_conta_unica_do_atendimento(self):
        for dt in ("auditoria_conta.conta_hospitalar_id", "auditoria_conta_versao.conta_hospitalar_id"):
            d = declaracoes("L8-05.tsv", "FCCTAAUD", dt)
            self.assertEqual(d[-1][1], "REG_ATE")
            via = d[-1][5].split(";")
            self.assertIsNotNone(mapa.passos_ref(via[0][4:]))
            self.assertEqual(via[1], "pendencia_se_nulo:conta_ausente_na_origem")

    def test_conta_sem_atendimento_com_pendencia(self):
        for dt in ("conta_hospitalar.atendimento_id", "conta_hospitalar.paciente_id"):
            self.assertIn("pendencia_se_nulo:atendimento_ausente_migrado",
                          declaracoes("L8-05.tsv", "FCCTAEXT", dt)[0][5].split(";"))

    def test_prestador_um_por_linha_sem_adotar(self):
        (c,) = declaracoes("L8-04.tsv", "TBPRESER", "prestador_terceiro.cnpj")
        self.assertNotIn("adotar", c[5])

    def test_devedor_l_e_nao_identificado(self):
        pares = {v[3]: v[4] for v in declaracoes("L8-11.tsv", "MFCTAREC", "titulo_receber.tipo_devedor", "valores.d")}
        self.assertEqual((pares["L"], pares["T"], pares["O"]), ("cliente", "nao_identificado", "nao_identificado"))
        (c,) = declaracoes("L8-11.tsv", "MFCTAREC", "titulo_receber.cliente_financeiro_id")
        self.assertTrue(c[5].endswith("se:DEV=L"))

    def test_saldo_sem_conta_cria_conta_encerrada(self):
        for t in ("MFSALATU", "MFSALDOS"):
            cod = declaracoes("L8-11.tsv", t, "conta_bancaria.codigo")[0]
            self.assertIn("destino_se:ID_TBCTABAN=", cod[5].split(";"))
            self.assertIn("adotar:codigo", cod[5].split(";"))
            self.assertEqual(declaracoes("L8-11.tsv", t, "conta_bancaria.situacao")[0][1], "=encerrada")
            d = declaracoes("L8-11.tsv", t, "saldo_diario_conta.conta_bancaria_id")
            self.assertEqual((d[-1][1], d[-1][5]), ("@id:conta_bancaria", "se:ID_TBCTABAN=;senao"))

    def test_envio_de_receita_pela_referencia_encadeada(self):
        for dt in ("envio_prescricao_plataforma.paciente_id", "envio_prescricao_plataforma.profissional_id"):
            (c,) = declaracoes("L8-17.tsv", "PRCABNEXODATA", dt)
            self.assertIsNotNone(mapa.passos_ref(c[5][4:]), dt)

    def test_valores_novos(self):
        self.assertIn(("16", "nao_identificado"), {(v[3], v[4]) for v in declaracoes(
            "L8-05.tsv", "TBSEGUIA", "sequencial_guia.tipo_guia", "valores.d")})
        self.assertIn(("0", "normal"), {(v[3], v[4]) for v in declaracoes(
            "L8-09.tsv", "COSPEDHSTSEMP", "situacao_especial_empresa.situacao", "valores.d")})


def _cm_valores(info, referencia=None, seguir=None):
    """Motor sem banco: `_valores` real; o pai da referência simples e da encadeada vem dos dublês."""
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c._info = lambda dt: info
    c.subtipo = {}
    c._referencia = referencia or (lambda *a, **k: (None, "pai_inexistente", "media"))
    c._seguir = seguir or (lambda linha, nome, passos, pend=None, zero=False, _de=None: (None, None, "pai_inexistente"))
    return c


def _col(coluna, destino, regra="", via="", valores=None, **k):
    d = {"coluna": coluna, "destino": destino, "regra": regra, "depara": "", "referencia": "", "valores": valores}
    for x in via.split(";"):
        if x.startswith("se:"):
            d["se"] = mapa.condicao(x[3:])
        elif x in mapa.OPCOES_COLUNA:
            d[x] = True
    d.update(k)
    return d


class CorretorS2b(unittest.TestCase):
    """Correções do revisor do lote S2b: o comportamento no motor, com dados falsos."""

    def test_devedor_t_e_o_presumido_com_codigo_na_observacao(self):
        dev = declaracoes("L8-11.tsv", "MFCTAREC", "titulo_receber.tipo_devedor")
        self.assertEqual([(c[1], c[5]) for c in dev][:2], [("=~nao_identificado", "se:DEV=T,O"), ("DEV", "exige_dominio")])
        obs = declaracoes("L8-11.tsv", "MFCTAREC", "titulo_receber.observacao")
        self.assertEqual([c[1].split(":")[0] for c in obs], ["#codigo_derivado", "OBS"])
        self.assertEqual(obs[0][5], "se:DEV=T,O;juntar_nao_vazios")  # R2g: só as colunas com valor
        pares = {v[3]: v[4] for v in declaracoes("L8-11.tsv", "MFCTAREC", "titulo_receber.tipo_devedor", "valores.d")}
        p = {"tabela": "MFCTAREC", "destinos": ["titulo_receber"], "opcoes": {}, "duas_fases": set(),
             "colunas": {"titulo_receber": [
                 _col(dev[0][1], "tipo_devedor", via=dev[0][5]),
                 _col("DEV", "tipo_devedor", "codigo_char", "exige_dominio", valores=pares),
                 _col(obs[0][1], "observacao", "texto", via=obs[0][5]),
                 _col("OBS", "observacao", "texto")]}}
        info = {"tipo_devedor": (False, "varchar", None, False, None), "observacao": (True, "varchar", None, False, None)}
        cm = _cm_valores(info)
        for dv in ("T", "O"):
            vals, _, pend, recusa, _ = cm._valores(p, {"DEV": dv, "COD": 4321, "OBS": "obs falsa"}, "1")
            self.assertIsNone(recusa, dv)
            ((_, v),) = vals["titulo_receber"]
            self.assertEqual(v["tipo_devedor"], "nao_identificado")
            self.assertIn("4321", v["observacao"])
            self.assertIn("obs falsa", v["observacao"])
            self.assertIn(("valor_presumido", "baixa"), pend)
        vals, _, pend, recusa, _ = cm._valores(p, {"DEV": "I", "COD": 4321, "OBS": "obs falsa"}, "1")
        ((_, v),) = vals["titulo_receber"]
        self.assertEqual((v["tipo_devedor"], v["observacao"]), ("fonte_pagadora", "obs falsa"))  # recusas-e2 X2: I = conta de internação
        self.assertNotIn(("valor_presumido", "baixa"), pend)

    def test_saida_a_paciente_sem_fonte_de_atendimento_grava_nulo_com_pendencia(self):
        dts = declaracoes("L7-08.tsv", "GECADSAI", "documento_estoque.atendimento_id")
        self.assertEqual([c[1] for c in dts], ["PAC", "CONTA", "ID"])
        p = {"tabela": "GECADSAI", "destinos": ["documento_estoque"], "opcoes": {}, "duas_fases": set(),
             "colunas": {"documento_estoque": [
                 _col("PAC", "atendimento_id", "chave_origem", passos=mapa.passos_ref(dts[0][5].split(";")[0][4:])),
                 _col("CONTA", "atendimento_id", "chave_origem", referencia="RECADATE"),
                 _col("ID", "atendimento_id", "chave_origem", passos=mapa.passos_ref(dts[2][5].split(";")[0][4:]))]}}
        self.assertTrue(all(c.get("passos") for c in p["colunas"]["documento_estoque"][::2]))
        info = {"atendimento_id": (True, "bigint", None, False, None)}
        vals, _, pend, recusa, _ = _cm_valores(info)._valores(p, {"PAC": 11, "CONTA": 22, "ID": 33, "DEST": 1}, "1")
        self.assertIsNone(recusa)
        ((_, v),) = vals["documento_estoque"]
        self.assertIsNone(v["atendimento_id"])
        self.assertIn("pai_inexistente", [r for r, _ in pend])
