"""Fatia L6-04 (agenda: situações da marcação de exame, agenda de exames, vínculos da agenda, grade gerada e cópias
das marcações de consulta canceladas e excluídas): declarações, plano da carga dirigida pelo mapa, descartes e regras
das colunas. Sem banco; só valores inventados (a conciliação na imagem SINTÉTICA roda em
`conector.sh conferir-fatia L6-04`)."""
import csv
import datetime
import unittest

from sante_conector import carga_mapa, mapa, sentinela
from sante_conector.sintetica_d import l6_04

FATIA = list(l6_04.FATIA)
CARREGADAS = {"TBSITAGE": "situacao_marcacao", "SIAGENDA": "agenda_servico", "SIAGECRI": "geracao_grade",
              "REAGENDA_TBCONVEN": "agenda_fonte_pagadora", "SIAGENDA_TBCONVEN": "agenda_fonte_pagadora",
              "REAGENDA_TBESPEC": "agenda_especialidade", "RECANAGE": "registro_excluido",
              "REPACAGD_EXCLUSAO": "registro_excluido", "SIPACAGI": "horario_agenda",
              "SIPACAGD": "marcacao_horario", "REPACAGD": "marcacao_horario",
              # rodada 5 (ADR 0006): as antes descartadas carregam
              "TBESTADOCONFIRMACAO": "parametro_opcao", "AGPARAM": "parametro_valor", "AGCADAGENDA": "agenda_servico",
              "AGCADEIRA": "recurso_agendavel", "AGDIASINDISP": "bloqueio_agenda"}
# rodada 4: as declarações prontas carregam (fim do horário por #data_hora_mais)
PRONTAS = {}
SIGNIFICADOS = {"aguardando", "confirmada", "chegou", "em_atendimento", "realizada", "cancelada", "falta", "bloqueada"}
DESCARTES = {}
BLOQUEADAS = set(PRONTAS)
# a agenda de exames é identificada por NOME e CRM, a junção do próprio sistema antigo (o EXAME é atributo)
# recusas-fase2 P2a: a agenda de exames é achada por nome, conselho e EXAME (a chave da origem inclui o EXAME)
AGENDA_EXAME = [{"tabela": "SIAGENDA", "modo": "alt_composta", "arg": ["NOME", "CRM", "EXAME"],
                 "cols": ["NOME", "CRM", "EXAME"]}]


def _tsv(nome):
    with open(mapa.DIR_PACOTE / "declarado" / nome, encoding="utf-8") as f:
        return list(csv.DictReader((x for x in f if not x.startswith("#")), delimiter="\t"))


def _prontas():
    """Declarações comentadas (prontas) da fatia, por tabela e coluna de destino."""
    with open(mapa.DIR_PACOTE / "declarado" / "colunas.d" / "L6-04.tsv", encoding="utf-8") as f:
        linhas = f.read().splitlines()
    cab = linhas[0].split("\t")
    saida = {}
    for x in linhas[1:]:
        if x.startswith("#"):
            r = dict(zip(cab, x[1:].split("\t")))
            if r["destino"]:
                saida.setdefault(r["tabela"], {})[r["destino"].split(".")[1]] = r
    return saida


class L604(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = mapa.carregar_execucao()
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(cls.m, set(FATIA))}

    def cols(self, t):
        return {c["destino"]: c for c in self.plano[t]["colunas"][CARREGADAS[t]]}

    def todas(self, t, dc):
        return [c for c in self.plano[t]["colunas"][CARREGADAS[t]] if c["destino"] == dc]

    def test_cobertura_da_fatia(self):
        self.assertEqual(set(self.plano), set(CARREGADAS))
        for t, dt in CARREGADAS.items():
            self.assertEqual(self.plano[t]["destinos"][0], dt)
        sc = {r["tabela"]: r for r in _tsv("sem_carga.tsv")}
        for t, causa in DESCARTES.items():
            self.assertEqual((sc[t]["situacao"], sc[t]["causa"]), ("descarte", causa), t)
            self.assertTrue(sc[t]["motivo"].strip(), t)
        self.assertEqual(set(FATIA), set(CARREGADAS) | set(DESCARTES) | BLOQUEADAS)

    def test_literais_e_padroes(self):
        # o convênio da agenda era oferecido na marcação online (o portão é o modo online da agenda): padrão TRUE
        self.assertNotIn("aceita_marcacao_online", self.cols("REAGENDA_TBCONVEN"))
        self.assertNotIn("aceita_marcacao_online", self.cols("SIAGENDA_TBCONVEN"))
        self.assertEqual(self.cols("REAGENDA_TBESPEC")["principal"]["coluna"], "=~0")

    def test_agenda_de_exames(self):
        c = self.cols("SIAGENDA")
        # categoria pelo cadastro do cliente com a natureza fixa do produto, nunca id fixo
        self.assertEqual((c["categoria_agenda_id"]["coluna"], c["categoria_agenda_id"]["cod"]),
                         ("=exame", ("categoria_agenda", "natureza")))
        self.assertEqual(c["duracao_horario_minutos"]["regra"], "minutos_hhmm")
        self.assertEqual(sentinela.aplicar("minutos_hhmm", b"0030"), (30, None))
        self.assertEqual(sentinela.aplicar("minutos_hhmm", "0000"), (None, None))
        self.assertEqual([x.get("tabela") or x.get("coluna") for x in c["profissional_id"]["passos"]],
                         ["TBCBOPRO", "ID_TBPROFIS", "TBPROFIS"])
        self.assertEqual(c["profissional_id"]["passos"][0]["modo"], "alt")
        self.assertEqual(c["ativo"]["regra"], "booleano_sn")
        self.assertEqual(c["dias_retorno"]["regra"], "inteiro_zero_nulo")
        self.assertEqual(c["estabelecimento_id"]["coluna"], "@estabelecimento")
        # a agenda de exames é identificada por nome e número do conselho (chave alternativa composta)
        self.assertEqual(self.todas("SIAGECRI", "agenda_servico_id")[0]["passos"], AGENDA_EXAME)

    def test_grade_gerada(self):
        c = self.cols("SIAGECRI")
        st = self.todas("SIAGECRI", "situacao")
        self.assertEqual([(x["coluna"], x["depara"]) for x in st], [("STATUS", "valores"), ("=concluida", "")])
        self.assertEqual((st[0]["valores"]["C"], st[0]["valores"]["E"]), ("concluida", "revertida"))
        self.assertEqual(c["solicitada_em"]["coluna"], "#data_hora:DT_CRIACAO,HR_CRIACAO")
        self.assertEqual(carga_mapa.data_hora_composta(datetime.date(2026, 2, 20), b"1015"),
                         (datetime.datetime(2026, 2, 20, 10, 15), None))
        self.assertEqual(carga_mapa.data_hora_composta(datetime.date(2026, 2, 20), "2575")[1], "hora_invalida")
        self.assertTrue(c["mensagem_processo"]["coluna"].startswith("#retrato:SEM1,"))
        self.assertEqual(c["responsavel_usuario_id"]["referencia"], "TBUSERS")

    def test_cancelamento_de_consulta_vira_registro_cancelado(self):
        c = self.cols("RECANAGE")
        # o PROTOCOLO é a sequência própria do cancelamento, não o id da marcação: entidade própria, para não
        # misturar dois espaços de números sob (entidade, entidade_id) com as cópias de marcação excluída
        self.assertEqual((c["entidade"]["coluna"], c["operacao"]["coluna"]),
                         ("=cancelamento_marcacao", "=cancelamento"))
        self.assertNotEqual(c["entidade"]["coluna"], self.cols("REPACAGD_EXCLUSAO")["entidade"]["coluna"])
        self.assertEqual((c["entidade_id"]["coluna"], c["dados"]["coluna"]), ("PROTOCOLO", "#retrato:*"))
        self.assertEqual(c["ocorrido_em"]["coluna"], "#data_hora:DT_CAN,HR_CAN")
        j = self.todas("RECANAGE", "justificativa")
        self.assertEqual(j[0]["coluna"], "MOTIVO")
        self.assertTrue(j[1]["coluna"].startswith("="))
        self.assertNotIn("marcacao_horario_id", c)   # a marcação foi apagada na origem: nada a ligar

    def test_tipo_de_marcacao_adota_o_ativo_da_natureza(self):
        # cliente que já tem o tipo 'consulta' de natureza primeira_vez: a marcação adota ESSE (o ativo de menor id da
        # natureza, que o produto usa), sem criar 'primeira_vez' nem mesclar a configuração do cliente
        c = object.__new__(carga_mapa.CargaMapa)
        sqls, ins = [], []
        c._todas = lambda sql, args=(): sqls.append(sql) or ([(3,)] if "ativo ORDER BY id" in sql else [])
        c._inserir = lambda dt, v: ins.append(v) or 99
        v = {"codigo": "primeira_vez", "descricao": "Primeira vez", "natureza": "primeira_vez"}
        self.assertEqual(c._gravar_ou_adotar("tipo_marcacao", v, ["codigo"], ativo=["natureza"]), (3, True))
        self.assertEqual(ins, [])
        self.assertIn("`natureza`=%s AND ativo ORDER BY id LIMIT 1", sqls[0])
        # natureza ausente no cliente: cria pelo código
        c._todas = lambda sql, args=(): []
        self.assertEqual(c._gravar_ou_adotar("tipo_marcacao", v, ["codigo"], ativo=["natureza"]), (99, False))

    def test_horario_e_marcacao_carregam(self):
        self.assertEqual(_prontas(), {})
        self.assertEqual(set(self.plano["SIPACAGI"]["destinos"]),
                         {"horario_agenda", "bloqueio_agenda", "motivo_bloqueio_agenda", "agenda_servico"})
        # causa da recusa 1048 em todas as marcações da carga real: o cliente novo não tem tipo de marcação; a linha
        # cria ou adota pelo código o seu ANTES do principal, e o principal aponta para ele (@id:tipo_marcacao)
        for t in ("SIPACAGD", "REPACAGD"):
            # recusas-fase2 P2a: a agenda de exames cria (ou adota) o seu canal de marcação pelo TP_AGE
            self.assertEqual(set(self.plano[t]["destinos"]),
                             {"marcacao_horario", "pre_cadastro", "marcacao_horario_item", "trilha_auditoria",
                              "tipo_marcacao", "horario_agenda"} | ({"canal_marcacao"} if t == "SIPACAGD" else
                                                                    {"agenda_servico"}))  # recusas-fase3: recriados
            op = self.plano[t]["opcoes"]["tipo_marcacao"]
            self.assertTrue(op["antes"])
            self.assertEqual(op["adotar"], ["codigo"])
            # o tipo ATIVO de menor id da mesma natureza (critério do produto) vence o código: cliente que já tem
            # 'consulta' (primeira_vez) não ganha um segundo tipo da mesma natureza
            self.assertEqual(op["adotar_ativo"], ["natureza"])
            self.assertEqual([c["coluna"] for c in self.todas(t, "tipo_marcacao_id")], ["@id:tipo_marcacao"])
        self.assertEqual([c["coluna"] for c in self.plano["REPACAGD"]["colunas"]["tipo_marcacao"]
                          if c["destino"] == "codigo"], ["=retorno", "=primeira_vez", "=~primeira_vez"])
        fim = self.todas("SIPACAGI", "fim_em")[0]
        self.assertEqual((fim["coluna"], fim["regra"]), ("#data_hora_mais:DATA,HORA,DATA", "data_fim_aberta:1801"))
        dc = [c for c in self.m["colunas_decl"] if (c["tabela"], c["destino"]) == ("SIPACAGI", "horario_agenda.fim_em")]
        # carga única (29/11): a marcação da origem não tem a coluna EXAME (só a agenda tem); a ligação é por nome e CRM
        self.assertEqual(dc[0]["via"], "ref:SIAGENDA.(NOME,CRM)=(NOME,CRM)@duracao_horario_minutos")
        # a coluna de minutos anulada sem pendência: a duração vem da agenda
        self.assertEqual(sentinela.aplicar("data_fim_aberta:1801", datetime.date(2026, 3, 2)), (None, None))
        via = {}  # a primeira declaração (recusas-fase3: os concorrentes presumidos vêm depois)
        for c in self.m["colunas_decl"]:
            if c["destino"]:
                via.setdefault((c["tabela"], c["destino"]), c["via"])
        self.assertEqual(via[("SIPACAGI", "horario_agenda.agenda_servico_id")],
                         "ref:SIAGENDA.(NOME,CRM,EXAME)=(NOME,CRM,EXAME)")
        # a marcação não traz EXAME e acha o horário como o sistema antigo: NOME, CRM, DATA e HORA
        self.assertEqual(via[("SIPACAGD", "marcacao_horario.horario_agenda_id")],
                         "ref:SIPACAGI.(NOME,CRM,DATA,HORA)=(NOME,CRM,DATA,HORA)")
        self.assertEqual([c["coluna"] for c in self.todas("REPACAGD", "duracao_minutos")], ["HORA", "NOME"])
        self.assertEqual([c["coluna"] for c in self.todas("REPACAGD", "responsavel_usuario_id")],
                         ["USUARIO", "ID_TBUSERS_INCLUSAO"])
        for t in ("SIPACAGD", "REPACAGD"):
            self.assertIn("destino_se:ID_RICADPAC=", via[(t, "pre_cadastro.estabelecimento_id")])

    def test_marcacao_carrega_procedimento_solicitante_municipio_e_retrato(self):
        """r4b: nada da marcação fica sem carga por falta de coluna: procedimento no item, solicitante externo pelo
        nome, município pelo IBGE e todas as colunas no retrato da trilha (sem segredo)."""
        via = {(c["tabela"], c["destino"], c["coluna"]): c for c in self.m["colunas_decl"] if c["destino"]}
        for t in ("SIPACAGD", "REPACAGD"):
            p = via[(t, "marcacao_horario_item.item_faturavel_id", "PROCED")]
            self.assertEqual(p["regra"], "inteiro_zero_nulo")
            self.assertIn("ref:TBPROCTO.COD_PROCEDIMENTO", p["via"])
            self.assertIn("opcional", p["via"])
            s = via[(t, "marcacao_horario.solicitante_externo_id", "MED_SOL")]
            self.assertIn("ref:TBMEDSOL.NOME", s["via"])
            self.assertIn("se:CRM_SOL=,0", s["via"])
            self.assertEqual(via[(t, "pre_cadastro.municipio_ibge_id", "IBGE")]["depara"], "ibge_municipio")
            self.assertEqual(via[(t, "pre_cadastro.cep", "CEP")]["regra"], "inteiro_zeros_esquerda:8")
            self.assertIn((t, "trilha_auditoria.dados_depois", "#retrato:*"), via)
            self.assertIn((t, "trilha_auditoria.entidade_id", "@id"), via)
        self.assertEqual(sentinela.aplicar("inteiro_zeros_esquerda:8", 1310100)[0], "01310100")
        # a coluna de minutos do horário de exame é a DATA anulada: ano < 1801 ou sentinela nunca vira minutos
        self.assertEqual(sentinela.aplicar("data_fim_aberta:1801", datetime.date(1700, 1, 1)), (None, "data_sentinela"))
        self.assertEqual(sentinela.aplicar("data_fim_aberta:1801", datetime.date(1899, 12, 30)),
                         (None, "data_sentinela"))

    def test_horario_fechado_sem_motivo_carrega_indisponivel(self):
        vs = {v["valor_origem"]: v["valor_destino"] for v in self.m["valores"]
              if (v["tabela"], v["coluna"], v["destino"]) == ("SIPACAGI", "LIVRE", "horario_agenda.situacao")}
        self.assertEqual((vs["S"], vs["N"]), ("livre", "cancelado"))

    def test_significado_pelo_de_para_de_valores(self):
        # recusas-fase2 P2a (decisão 3): a situação de COD em branco entra como não informada, presumida
        self.assertEqual([(x["coluna"], x["depara"]) for x in self.todas("TBSITAGE", "significado")],
                         [("COD", "valores"), ("=~nao_informada", "")])
        c = self.todas("TBSITAGE", "significado")[0]
        v = c["valores"]
        # 15 pares: as 16 situações menos a de COD em branco, que não tem par no de-para; ela não é recusada: entra
        # pela concorrente '=~nao_informada' (significado) e pelo código fixo 'exame_sem_codigo' (ver abaixo)
        self.assertEqual(len(v), 15)
        self.assertTrue(set(v.values()) <= SIGNIFICADOS)
        self.assertEqual((v["C"], v["X"], v["F"], v["S"], v["A"], v["HR"]),
                         ("confirmada", "cancelada", "falta", "realizada", "chegou", "bloqueada"))

    def test_estado_de_confirmacao_de_alergia_nao_vai_para_a_agenda(self):
        self.assertEqual(self.plano["TBESTADOCONFIRMACAO"]["destinos"], ["parametro_opcao"])
        self.assertEqual(self.cols("TBESTADOCONFIRMACAO")["parametro_definicao_id"]["coluna"],
                         "=" + l6_04.PARAMETROS_LISTA["TBESTADOCONFIRMACAO"])
        for p in self.plano.values():
            self.assertNotIn("situacao_confirmacao", p["destinos"])

    def test_referencias_pelos_pais_da_origem(self):
        for t, ag in (("REAGENDA_TBCONVEN", "REAGENDA"), ("SIAGENDA_TBCONVEN", "SIAGENDA")):
            c = self.cols(t)
            self.assertEqual(c["agenda_servico_id"]["referencia"], ag)
            self.assertEqual(c["fonte_pagadora_id"]["referencia"], "TBCONVEN")
            self.assertEqual(c["observacao_marcacao_online"]["regra"], "texto_longo")
        c = self.cols("REAGENDA_TBESPEC")
        self.assertEqual(c["agenda_servico_id"]["referencia"], "REAGENDA")
        self.assertEqual(c["especialidade_medica_id"]["referencia"], "TBESPEC")
        e = self.cols("REPACAGD_EXCLUSAO")
        self.assertEqual((e["entidade"]["coluna"], e["operacao"]["coluna"]), ("=marcacao_horario", "=exclusao"))
        self.assertEqual((e["entidade_id"]["coluna"], e["entidade_id"]["regra"]), ("ID_REPACAGD", "inteiro"))
        self.assertEqual(e["usuario_id"]["referencia"], "TBUSERS")
        # decisão única das *_EXCLUSAO: retrato completo e justificativa/autor presumidos (valor_presumido)
        self.assertEqual(e["dados"]["coluna"], "#retrato:*")
        self.assertTrue(e["justificativa"]["coluna"].startswith("=~"))
        self.assertIn("usuário presumido", e["justificativa"]["coluna"])
        self.assertEqual(e["paciente_id"]["referencia"], "RICADPAC")

    def test_codigo_da_situacao_tem_prefixo_do_dominio_de_exame(self):
        # recusas-fase2 P2a: a situação com COD em branco entra pela concorrente de código fixo
        self.assertEqual([(x["coluna"], x["regra"]) for x in self.todas("TBSITAGE", "codigo")],
                         [("#codigo_derivado:COD:30:exame_", "codigo_char"), ("=exame_sem_codigo", "")])
        self.assertEqual(carga_mapa.codigo_derivado("C", 30, "exame_"), ("exame_C", False))
        self.assertEqual(carga_mapa.codigo_derivado("HR", 30, "exame_"), ("exame_HR", False))
        self.assertEqual(sentinela.aplicar("codigo_char", "a "), ("a", None))

    def test_regras_das_colunas(self):
        self.assertEqual(sentinela.aplicar("booleano_sn", "S"), (True, None))
        self.assertEqual(sentinela.aplicar("booleano_sn", "X")[1], "valor_fora_do_dominio")
        self.assertEqual(sentinela.aplicar("texto_nome", "  Confirmada   exemplo  ")[0], "Confirmada exemplo")
        txt = sentinela.aplicar("texto_longo", "Aviso\r\n  linha  ".encode("cp1252"))[0]
        self.assertEqual(txt, "Aviso\r\n  linha  ")

    def test_declaracoes_com_motivo(self):
        with open(mapa.DIR_PACOTE / "declarado" / "colunas.d" / "L6-04.tsv", encoding="utf-8") as f:
            linhas = f.read().splitlines()
        decl = list(csv.DictReader((x for x in linhas if not x.startswith("#")), delimiter="\t"))
        self.assertEqual({r["tabela"] for r in decl if r["destino"]}, set(CARREGADAS))
        for r in decl:
            self.assertTrue(r["motivo"])
        self.assertEqual({x[1:].split("\t")[0] for x in linhas if x.startswith("#")}, BLOQUEADAS)

    def test_imagem_sintetica_cobre_as_carregadas(self):
        linhas = []
        esp = l6_04.linhas(__import__("random").Random(1), lambda t, v: linhas.append(t))
        self.assertEqual(set(esp), set(CARREGADAS))
        for t, e in esp.items():
            if t in l6_04.LINHAS_COM_ITEM:  # desdobrar: "gravados" conta itens
                self.assertEqual(linhas.count(t), l6_04.LINHAS_COM_ITEM[t], t)
                continue
            recusas = sum(n for r, n in e["pendencias"].items() if r.startswith("restricao_destino_"))
            self.assertEqual(e["gravados"] + recusas + l6_04.RECUSAS_SEM_RESTRICAO.get(t, 0), linhas.count(t), t)

    def test_r5_agenda_de_cadeiras_e_parametros(self):
        self.assertEqual(self.plano["AGCADAGENDA"]["destinos"][0], "agenda_servico")
        self.assertEqual(set(self.plano["AGCADAGENDA"]["destinos"]), {"agenda_servico", "categoria_agenda", "setor_funcional"})
        self.assertEqual(set(self.plano["AGCADEIRA"]["destinos"]), {"recurso_agendavel", "agenda_recurso"})
        tipos = [c["coluna"] for c in self.todas("AGCADEIRA", "tipo")]
        self.assertEqual(tipos, ["TIPO", "=~cadeira"])
        self.assertEqual([c["coluna"] for c in self.todas("AGCADEIRA", "codigo")][0], "COD_IDENT")
        self.assertFalse(self.todas("AGCADEIRA", "codigo_integracao"))
        self.assertEqual(self.cols("AGDIASINDISP")["criado_em"]["coluna"], "DATA_GRAV")
        # o plano não leva a "via" crua (o motor a desmonta em passos/condição): confere a declaração da fatia
        with open(mapa.DIR_PACOTE / "declarado" / "colunas.d" / "L6-04.tsv", encoding="utf-8") as f:
            decl = list(csv.DictReader((x for x in f.read().splitlines() if not x.startswith("#")), delimiter="\t"))
        via = {}
        for r in decl:
            if r["tabela"] == "AGCADAGENDA":
                via[(r["tabela"], r["destino"])] = via.get((r["tabela"], r["destino"]), "") + "|" + (r["via"] or "")
        self.assertIn("ref:TBCENCUS.ID", via[("AGCADAGENDA", "setor_funcional.centro_custo_id")])
        self.assertIn("se:AGENDA_DOMICILIAR=S", via[("AGCADAGENDA", "categoria_agenda.codigo")])
        ag = self.plano["AGCADAGENDA"]["colunas"]
        self.assertTrue(next(c for c in ag["setor_funcional"] if c["destino"] == "centro_custo_id")["passos"])
        self.assertTrue(any(c.get("se") for c in ag["categoria_agenda"] if c["destino"] == "codigo"))
        self.assertEqual(set(self.plano["AGDIASINDISP"]["destinos"]), {"bloqueio_agenda", "motivo_bloqueio_agenda"})
        item = self.todas("AGPARAM", "valor")[0]
        self.assertEqual(item["coluna"], "#item")
        for c in ("agenda.cadeira.quantidadeAgendas", "agenda.cadeira.digitarEnfermeiroResponsavel"):
            self.assertIn(c, l6_04.PREPARO_DESTINO)

    def test_mapa_da_conferencia_so_com_esta_fatia(self):
        m = l6_04.MAPA_TESTE
        self.assertTrue(m["colunas_decl"])
        self.assertTrue(all(c["tabela"] in l6_04.FATIA for c in m["colunas_decl"]))


if __name__ == "__main__":
    unittest.main()
