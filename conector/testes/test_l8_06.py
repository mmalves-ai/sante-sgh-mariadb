"""Fatia L8-06 (faturamento e restantes, módulo FAT): declarações planejadas, regras das colunas, descartes e coerência
da imagem sintética. Sem banco; só valores inventados. A carga e a conciliação rodam em `conector.sh conferir-fatia
L8-06`."""
import datetime
import random
import unittest
from pathlib import Path

from sante_conector import carga_mapa, mapa, sentinela
from sante_conector.sintetica_d import l8_06

TABELAS = set(l8_06.CARREGADAS)
# rodada 3: nenhum descarte e nenhuma bloqueada (FCLANEXTSEQITEM e TBHISTBR carregam como trilha)
BLOQUEADAS = set()
DESCARTES = {}
C = "credencial_fonte_pagadora"
E = "endpoint_tiss_fonte_pagadora"
RAIZ = Path(__file__).resolve().parents[1]


class Plano(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapa = mapa.carregar_execucao()
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(cls.mapa, TABELAS | BLOQUEADAS | set(DESCARTES))}

    def cols(self, t, dt):
        return {c["destino"]: c for c in self.plano[t]["colunas"][dt]}

    def test_tabelas_e_destinos(self):
        self.assertEqual(set(self.plano), TABELAS)
        self.assertEqual(self.plano["TBTISSWEBSERV"]["destinos"], [E, C])
        self.assertEqual(self.plano["TBREPGER"]["destinos"], ["regra_repasse", "regra_repasse_item"])
        self.assertEqual(self.plano["HTPROCTO"]["destinos"], ["trilha_auditoria"])  # nunca item novo por versão

    def test_endpoint_tiss(self):
        cs = self.cols("TBTISSWEBSERV", E)
        self.assertEqual(cs["estabelecimento_id"]["coluna"], "@estabelecimento")
        self.assertEqual(cs["forma_envio"]["coluna"], "=servico_web")
        self.assertEqual(cs["tipo_autenticacao"]["depara"], "valores")
        lidas = {c["coluna"] for c in self.mapa["colunas_decl"] if c["tabela"] == "TBTISSWEBSERV"}
        self.assertFalse({"SENHA_PRESTADOR", "SENHA_PRESTADOR_PADRAO_HASH_MD5"} & lidas)  # senha só pelo #cofre
        self.assertNotIn("referencia_cofre", cs)
        cr = self.cols("TBTISSWEBSERV", C)
        self.assertEqual(cr["credencial_integracao_id"]["coluna"], "#cofre:SENHA_PRESTADOR")
        self.assertEqual(cr["login"]["coluna"], "LOGIN_PRESTADOR")
        self.assertEqual(cr["tipo_acesso"]["coluna"], "=webservice_tiss")
        self.assertEqual(cr["vigencia_inicio"]["coluna"], "@vigencia_carga")
        self.assertEqual(set(cr["autenticacao"]["valores"].values()), {"basica", "nenhuma"})
        op = mapa.opcoes_destino([c for c in self.mapa["colunas_decl"] if c["tabela"] == "TBTISSWEBSERV"])
        self.assertEqual(op[C]["adotar"], ["estabelecimento_id", "fonte_pagadora_id", "tipo_acesso"])

    def test_periodo_e_pendencia_da_conta(self):
        p = self.cols("FCFAIPAC", "conta_hospitalar_periodo")
        self.assertEqual(p["sequencia"]["coluna"], "#seq:ID_FCCTAEXT")  # SEQ repete entre tipos de lançamento
        self.assertEqual(p["competencia"]["regra"], "data_primeiro_dia_mes")
        self.assertEqual(p["tipo_lancamento_id"]["referencia"], "TBTPLANC")  # o período é de um tipo, não de todos
        self.assertEqual(p["conta_hospitalar_id"]["referencia"], "FCCTAEXT")
        q = self.cols("FCIRREGULARID", "pendencia_conta")
        # recusas fase 2 (P6, A06): resolvida PRESUMIDA só com fim; sem fim, aberta PRESUMIDA (concorrente)
        sit = [(x["coluna"], x.get("via")) for x in self.mapa["colunas_decl"]
               if x["tabela"] == "FCIRREGULARID" and x["destino"] == "pendencia_conta.situacao"]
        self.assertEqual(sit, [("=~resolvida", "se:DATA_HORA_FIM"), ("=~aberta", "")])
        self.assertEqual(q["resolvido_em"]["coluna"], "DATA_HORA_FIM")
        self.assertEqual(q["tipo_pendencia_conta_id"]["referencia"], "TBIRREGULARID")

    def test_repasse(self):
        r = self.cols("TBREPGER", "regra_repasse")
        self.assertEqual(r["evento_repasse_id"]["referencia"], "RPEVENTO")
        self.assertEqual(r["beneficiario"]["depara"], "valores")
        i = self.cols("TBREPGER", "regra_repasse_item")
        self.assertEqual(i["regra_repasse_id"]["coluna"], "@id")
        for dc, ref in [("fonte_pagadora_id", "TBCONVEN"), ("especialidade_medica_id", "TBESPEC"),
                        ("unidade_assistencial_id", "TBUNIDAD"), ("centro_custo_id", "TBCENCUS")]:
            self.assertEqual(i[dc]["referencia"], ref, dc)
        self.assertEqual(set(i["escopo_conta"]["valores"].values()), {"internacao", "externa", "todas"})
        self.assertEqual(i["quantidade_final"]["regra"], "decimal_zero_nulo")
        # critérios da regra: nenhum filtro da origem fica de fora (a regra migrada não fica mais ampla)
        for dc, ref in [("tipo_lancamento_id", "TBTPLANC"), ("grupo_ato_id", "TBTABATO"),
                        ("local_atendimento_id", "TBLOCAL"), ("cooperativa_medica_id", "TBCOOPER")]:
            self.assertEqual(i[dc]["referencia"], ref, dc)
        self.assertEqual([x.get("tabela") or x.get("coluna") for x in i["profissional_id"]["passos"]],
                         ["TBCBOPRO", "ID_TBPROFIS", "TBPROFIS"])
        self.assertEqual(i["profissional_id"]["passos"][0]["arg"], "COD")  # código do prestador, não o ID
        pr = self.cols("TBREPGER_TBCBOPRO", "regra_repasse_profissional")
        self.assertEqual([x["tabela"] for x in pr["profissional_id"]["passos"] if "tabela" in x],
                         ["TBCBOPRO", "TBPROFIS"])
        self.assertEqual(pr["vigencia_inicio"]["passos"][-1], {"coluna": "DATA"})

    def test_trilha_e_lote(self):
        t = self.cols("HTPROCTO", "trilha_auditoria")
        self.assertEqual((t["acao"]["coluna"], t["entidade"]["coluna"], t["dados_antes"]["coluna"]),
                         ("=alteracao", "=item_faturavel", "#retrato"))
        lt = self.cols("FCCTAEXT_FCTISSLOTEPROT", "lote_tiss_conta")
        self.assertEqual((lt["lote_tiss_id"]["referencia"], lt["conta_hospitalar_id"]["referencia"]),
                         ("FCTISSLOTEPROT", "FCCTAEXT"))

    def test_sem_bloqueadas_e_descartes(self):
        texto = (RAIZ / "mapa/declarado/colunas.d/L8-06.tsv").read_text(encoding="utf-8")
        for t in TABELAS:
            self.assertNotIn("#%s\t" % t, texto, t)  # nenhuma declaração da fatia fica comentada
        self.assertFalse([c for c in self.mapa["colunas_decl"] if c["tabela"] in DESCARTES])
        sc = {r["tabela"]: r for r in mapa.ler_tsv(RAIZ / "mapa/declarado/sem_carga.tsv")}
        for t, causa in DESCARTES.items():
            self.assertEqual((sc[t]["situacao"], sc[t]["causa"]), ("descarte", causa), t)
            self.assertTrue(sc[t]["motivo"].startswith("L8-06"))
        for t in BLOQUEADAS:  # nunca descarte: o dado carrega quando o pedido for atendido
            self.assertEqual((sc[t]["situacao"], sc[t]["causa"]), ("bloqueada", "mecanismo_pedido"), t)
            self.assertIn("#%s\t" % t, texto, t)  # declaração pronta, comentada

    def test_conta_e_guia_da_internacao(self):
        self.assertEqual(self.plano["RICONTAS"]["destinos"], ["conta_hospitalar", "tipo_conta", "atendimento_conta"])  # pedido L6-02: vínculo opcional
        c = self.cols("RICONTAS", "conta_hospitalar")
        self.assertEqual(c["tipo_conta_id"]["coluna"], "@id:tipo_conta")  # criado uma vez e adotado, nunca duplicado
        self.assertEqual(c["natureza"]["coluna"], "=internacao")
        op = mapa.opcoes_destino([x for x in self.mapa["colunas_decl"] if x["tabela"] == "RICONTAS"])
        self.assertEqual(op["tipo_conta"]["adotar"], ["codigo"])
        s = self.cols("FCDIAINT", "conta_hospitalar_segurado")
        self.assertEqual(s["conta_hospitalar_id"]["passos"][0]["modo"], "alt_composta")
        self.assertEqual(s["numero_carteira"]["passos"][-1], {"coluna": "MATRIC"})
        # ESC-A: o diagnóstico vai à coluna própria do formulário; a conta (dona da observação) só é completada pelo id
        self.assertEqual(s["diagnostico_informado"]["coluna"], "DIAG")
        self.assertEqual(set(self.cols("FCDIAINT", "conta_hospitalar")), {"id"})
        g = self.cols("RICGUIAS", "guia_fonte_pagadora")
        self.assertEqual(g["tipo_guia"]["coluna"], "=internacao")
        self.assertEqual([x.get("tabela") for x in g["paciente_id"]["passos"] if "tabela" in x], ["RICADINT", "RICADPAC"])

    def test_lote_acordo_itens_e_auditoria(self):
        lt = self.cols("FCTISSLOTEPROT", "lote_tiss")
        self.assertEqual(lt["versao_padrao_tiss_id"]["depara"], "versao_tiss")
        self.assertEqual(set(lt["tipo_guia"]["valores"].values()),
                         {"consulta", "sp_sadt", "resumo_internacao", "honorario_individual", "recurso_glosa"})
        for t in ("TBHISTTABDTH", "TBHISTTABMM", "TBHISTTABTHME", "TBHISTTABTHMI"):
            self.assertEqual(self.plano[t]["destinos"], ["contrato_tabela_vigencia", "contrato_fonte_pagadora"], t)
            op = mapa.opcoes_destino([x for x in self.mapa["colunas_decl"] if x["tabela"] == t])
            self.assertEqual(op["contrato_fonte_pagadora"]["adotar"], ["estabelecimento_id", "numero"], t)
        it = self.cols("FCLANEXT", "conta_hospitalar_item")
        self.assertEqual(it["sequencia"]["coluna"], "#seq:ID_FCCTAEXT")
        self.assertEqual(self.plano["FCLANEXT"]["destinos"], ["conta_hospitalar_item", "trilha_auditoria"])
        sit = [c for c in self.plano["FCLANEXT"]["colunas"]["conta_hospitalar_item"] if c["destino"] == "situacao"]
        self.assertEqual(sit[0]["valores"], {"S": "sem_cobranca", "N": "", "X": ""})  # S8-EC: incluso no pacote
        self.assertEqual(sit[1]["valores"], {"1": "glosado", "0": "lancado", "": "lancado"})  # C12: só com motivo
        self.assertEqual([c["coluna"] for c in sit], ["PACOTE", "GLOSADO", "=lancado", "=~lancado"])
        self.assertEqual(tuple(it["motivo_glosa_id"]["cod"]), ("motivo_glosa", "codigo_tuss"))
        tec = it["tecnica_termo_terminologia_id"]
        self.assertEqual((tec["depara"], tec["cod_tiss"]), ("valores", "48"))  # DSO-D: a letra pelo de-para declarado
        self.assertEqual({k: v for k, v in tec["valores"].items() if v}, {"C": "1", "V": "2", "R": "3"})
        tr = self.cols("FCLANEXT", "trilha_auditoria")
        self.assertEqual((tr["entidade"]["coluna"], tr["entidade_id"]["coluna"]), ("=conta_hospitalar_item", "@id"))
        self.assertTrue(mapa.opcoes_destino([x for x in self.mapa["colunas_decl"]
                                             if x["tabela"] == "FCLANEXT"])["trilha_auditoria"]["opcional"])
        pr = self.cols("FCINTEGRPA", "producao_repasse")
        # C11: função = titular (tipo de profissional 1), nunca o ATO do item (grupo de ato, não grau de participação)
        self.assertEqual(pr["funcao_equipe_cobranca_id"]["coluna"], "=tipo_prof_1")
        self.assertEqual(tuple(pr["funcao_equipe_cobranca_id"]["cod"]), ("funcao_equipe_cobranca", "codigo"))
        self.assertEqual(self.plano["FCLANAUD"]["destinos"], ["trilha_auditoria"])
        self.assertEqual(self.cols("FCLANAUD", "trilha_auditoria")["dados_antes"]["coluna"], "#retrato:*")
        for t, ent in (("FCLANEXTSEQITEM", "=conta_hospitalar_item"), ("TBHISTBR", "=tabela_preco")):
            self.assertEqual(self.plano[t]["destinos"], ["trilha_auditoria"], t)
            self.assertEqual(self.cols(t, "trilha_auditoria")["entidade"]["coluna"], ent, t)
            self.assertEqual(self.cols(t, "trilha_auditoria")["dados_depois"]["coluna"], "#retrato:*", t)
        for t in ("REPROEXT", "RIPROEXT"):
            tec = self.cols(t, "conta_hospitalar_item")["tecnica_termo_terminologia_id"]
            self.assertEqual((tec["depara"], tec["cod_tiss"]), ("valores", "48"), t)
            self.assertEqual({k: v for k, v in tec["valores"].items() if v}, {"2": "1", "3": "2", "4": "3"}, t)

    def test_procedimento_externo_principal_e_retrato(self):
        # recusas fase 3: o principal da REPROEXT e da RIPROEXT é o procedimento do atendimento (opção `principal`
        # na via), nunca o item da conta (secundário opcional); o retrato não leva todas as colunas (VARCHAR(500))
        decl = mapa.ler_colunas_declaradas(RAIZ / "mapa")
        for t in ("REPROEXT", "RIPROEXT"):
            cs = [c for c in decl if c["tabela"] == t]
            ds = mapa.principal_e_destinos("conta_hospitalar_item", cs)
            self.assertEqual(ds[0], "atendimento_procedimento", t)
            self.assertIn("conta_hospitalar_item", ds[1:], t)
        r = [c["coluna"] for c in decl if c["tabela"] == "REPROEXT"
             and c.get("destino") == "atendimento_procedimento.observacao"]
        self.assertEqual(len(r), 1)
        self.assertNotEqual(r[0], "#retrato:*")
        self.assertLessEqual(len(r[0].split(":", 1)[1].split(",")), 8)

class TecnicaPeloMotor(unittest.TestCase):
    """DSO-D: a técnica do item da conta passa pelo motor (`_valores`) com a declaração real: a letra (FCLANEXT) ou o
    número (REPROEXT) da origem vira o código do termo da TISS 48 e o id dele; N e 0/1 ficam NULL sem pendência; a
    letra sem par fica NULL e visível (valor_fora_do_dominio), nunca catalogo_codigo_inexistente."""
    TERMOS = {"1": 901, "2": 902, "3": 903}

    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"FCLANEXT", "REPROEXT"})}

    def _um(self, t, valor):
        from testes._motor_recusas_falso import motor
        c = [x for x in self.plano[t]["colunas"]["conta_hospitalar_item"]
             if x["destino"] == "tecnica_termo_terminologia_id"]
        p = {"tabela": t, "destinos": ["conta_hospitalar_item"], "duas_fases": set(),
             "colunas": {"conta_hospitalar_item": c}}
        sqls = []

        def todas(sql, a=()):
            sqls.append(a)
            return [(self.TERMOS[a[1]],)] if a[0] == "48" and a[1] in self.TERMOS else []
        cm = motor(todas=todas)
        cm._cod, cm.data_carga = {}, datetime.date(2026, 12, 9)
        cm.info = {"conta_hospitalar_item": {"tecnica_termo_terminologia_id": (True, "bigint", None, False, 0)}}
        vals, _campos, pend, recusa, _ = cm._valores(p, {"TECNICA": valor}, "1")
        self.assertIsNone(recusa)
        v = vals["conta_hospitalar_item"][0][1].get("tecnica_termo_terminologia_id")
        return v, sorted({x[0] for x in pend}), sqls

    def test_letras_do_item(self):
        for letra, termo in (("C", 901), ("V", 902), ("R", 903)):
            v, pend, sqls = self._um("FCLANEXT", letra)
            self.assertEqual((v, pend), (termo, []), letra)
            self.assertEqual(sqls[-1][0], "48")  # só na terminologia TISS 48
        for sem in ("N", "n", None):
            self.assertEqual(self._um("FCLANEXT", sem)[:2], (None, []), sem)
        v, pend, _ = self._um("FCLANEXT", "d")
        self.assertEqual((v, pend), (None, ["valor_fora_do_dominio"]))

    def test_numero_do_complemento(self):
        for n, termo in ((2, 901), (3, 902), (4, 903)):
            self.assertEqual(self._um("REPROEXT", n)[:2], (termo, []), n)
        for sem in (0, 1):
            self.assertEqual(self._um("REPROEXT", sem)[:2], (None, []), sem)
        self.assertEqual(self._um("REPROEXT", 5)[:2], (None, ["valor_fora_do_dominio"]))


class PercentualEPacotePeloMotor(unittest.TestCase):
    """S8-E: pelo motor (`_valores`) com a declaração real da FCLANEXT. O percentual da origem é RELATIVO e já está no
    valor unitário: vai a percentual_reducao_acrescimo (negativo, zero e positivo, sem pendência) e o percentual de
    cobrança fica no padrão 100 (nunca 0 nem o ajuste); PACOTE S/N/X: S dentro do pacote, X a linha do próprio pacote
    (valorização por pacote, fora de outro pacote), sem valor_fora_do_dominio; letra sem par segue visível."""
    INFO = {"percentual_reducao_acrescimo": (True, "decimal", None, False, None),
            "percentual_cobranca": (False, "decimal", None, False, 100),
            "pertence_pacote": (False, "tinyint", None, False, 0),
            "tipo_valorizacao": (False, "varchar", 20, False, "tabela"),
            "situacao": (False, "varchar", 20, False, "lancado")}

    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"FCLANEXT"})}

    def _um(self, linha):
        from testes._motor_recusas_falso import motor
        c = [x for x in self.plano["FCLANEXT"]["colunas"]["conta_hospitalar_item"] if x["destino"] in self.INFO]
        p = {"tabela": "FCLANEXT", "destinos": ["conta_hospitalar_item"], "duas_fases": set(),
             "colunas": {"conta_hospitalar_item": c}}
        cm = motor(todas=lambda sql, a=(): [])
        cm._cod, cm.data_carga = {}, datetime.date(2026, 12, 9)
        cm.info = {"conta_hospitalar_item": dict(self.INFO)}
        vals, _campos, pend, recusa, _ = cm._valores(p, {"PERC": None, "PACOTE": "N", "GLOSADO": "F", "MOTGLO": 0,
                                                         **linha}, "1")
        self.assertIsNone(recusa)
        return vals["conta_hospitalar_item"][0][1], sorted({x[0] for x in pend})

    def test_percentual_relativo_nao_vai_a_cobranca(self):
        # S8-EC: a cobrança é 100 DECLARADA (o Sincronizar regrava os itens já gravados com o relativo, 3,09 M com 0)
        import decimal
        for perc in ("-20.00", "-50.00", "0.00", "38.24", "30.00"):
            v, pend = self._um({"PERC": decimal.Decimal(perc)})
            self.assertEqual(pend, [], perc)
            self.assertEqual(v.get("percentual_reducao_acrescimo"), decimal.Decimal(perc), perc)
            self.assertEqual(decimal.Decimal(str(v["percentual_cobranca"])), 100, perc)

    def test_pacote_s_n_x_no_padrao_do_dominio(self):
        # S8-EC: como o domínio grava (conta-ajustes-propria): o pacote cobrado = 'pacote' + pertence; o incluso =
        # pertence + sem_cobranca (fora da soma da conta); N e X levam a situação da glosa
        for letra, dentro, valorizacao, situacao in (("S", 1, "tabela", "sem_cobranca"), ("N", 0, "tabela", "lancado"),
                                                     ("X", 1, "pacote", "lancado")):
            v, pend = self._um({"PACOTE": letra})
            self.assertEqual(pend, [], letra)
            self.assertEqual((int(v["pertence_pacote"]), v["tipo_valorizacao"], v["situacao"]),
                             (dentro, valorizacao, situacao), letra)
        _v, pend = self._um({"PACOTE": "Q"})
        self.assertIn("valor_fora_do_dominio", pend)


class Regras(unittest.TestCase):
    def test_conversoes_da_fatia(self):
        a = sentinela.aplicar
        self.assertEqual(a("texto", b"  https://x.exemplo.invalid/ws  "), ("https://x.exemplo.invalid/ws", None))
        self.assertEqual(a("decimal_zero_nulo", 0), (None, None))
        self.assertEqual(a("inteiro_zero_nulo", 0), (None, None))
        self.assertEqual(str(a("data_primeiro_dia_mes", datetime.datetime(2025, 3, 17, 8))[0]), "2025-03-01")
        self.assertEqual(a("hora_hhmm", 700)[0].strftime("%H:%M"), "07:00")


class Sintetica(unittest.TestCase):
    def test_esperado_coerente_com_as_linhas(self):
        cont = {}
        esp = l8_06.linhas(random.Random(1), lambda t, v: cont.__setitem__(t, cont.get(t, 0) + 1))
        self.assertEqual(set(esp), TABELAS)
        self.assertEqual(set(cont) - TABELAS, set(l8_06.CADEIA))
        for t, e in esp.items():
            recusas = sum(n for k, n in e["pendencias"].items() if k.startswith(("restricao_destino_", "pai_pendente")))
            if t in ("FCDIAINT", "REPROEXT"):  # complementa sem a linha do pai: recusa com pai_inexistente
                recusas += e["pendencias"].get("pai_inexistente", 0)
                recusas += e["pendencias"].get("descartada_lixo", 0)  # CPE-D: conta nunca vista em competência alguma
            if t == "TBTISSWEBSERV" and l8_06.REFERENCIA_OBRIGATORIA:
                recusas += 2  # transação nunca vista para a mesma fonte: recusada com a referência obrigatória
            self.assertEqual(cont[t], e["gravados"] + recusas, t)
