"""Fatia L8-03 (faturamento e restantes, módulo FAT): imagem SINTÉTICA, dados 100% falsos.

Rodada 4: TBMATMED (só tabela própria, filtro de licença), TBREFMEMTUSS e TBPERTHM carregam; TBITEATE lê a
tabela do tipo pela lista TBCTRTAT (só lida). Rodada 3: 16 tabelas carregam pelo mapa (TBPROCTO vira o item faturável com um grupo de migração por tabela de
honorários; TBPORMED o valor do porte com o porte agrupado pelo código); TBIRREGCTRCTA, TBCONVPERCTAPAC e TBCTRTAT são
descarte (domínio fixo do produto); TBMATMED, TBPACTHM e TBPERTHM aguardam regra genérica ou arquivo de outra fatia
(pedidos em docs/obra/fatias/f4/saida/L8-03.json) e não entram na imagem. TBCOOPER e TBINDPRO passaram à L8-02.
O DDL sai do dicionário (`mapa/colunas.tsv`: todas as colunas, mesmos nomes e tipos; só a chave é NOT NULL). Pais de
fora da fatia lidos pelas referências encadeadas ou por chave alternativa (inscrição -> profissional, prestador pelo
código, diária pela operação) entram na imagem só com as colunas usadas e são PAIS_EXTERNOS (já carregados); a
cooperativa (TBCOOPER, carregada pela L8-02) entra como pai externo. TBCBOPRO não é pai externo: ela é lida e carregada
(recusada por falta das colunas do conselho) e a referência encadeada usa só a linha da origem.
Anomalias: nome vazio (1048), descrição em BLOB vazia, nula e longa demais (1048, 1406), S/N e A/I fora do domínio,
presumidos (valor_presumido), vigência sem fonte, pai inexistente (nullable e NOT NULL), pai ambíguo pela chave
alternativa, pai recusado (pai_pendente), CHECK do destino (profissional ou prestador: 4025), código repetido entre
tabelas da origem (1062), índice adotado pelo código (adotado_existente), competência com mês inválido e código TISS
zero (valor_fora_do_dominio).
"""
import csv
import datetime
from decimal import Decimal as D
from pathlib import Path

_MAPA = Path(__file__).resolve().parents[2] / "mapa"
FATIA = ["TBCOSPPROF", "TBCRECOO", "TBCREMED", "TBCREPRS", "TBCTRDTH", "TBCTRMEM", "TBCTRTHM", "TBDTHCDC", "TBINDICE",
         "FCPARAM", "TBIRREGULARID", "TBIRREGULARID_TBMODULO", "TBITEATE", "TBLOCCON", "TBPORMED", "TBPROCTO",
         "TBTIPPRO", "TBMATMED", "TBREFMEMTUSS", "TBPERTHM", "TBREFUNI",
         # R5 (ADR 0006): listas de opções -> parametro_opcao (TBCTRTAT, também lida pelo TBITEATE, em PAIS_ORIGEM)
         "TBIRREGCTRCTA", "TBCONVPERCTAPAC",
         # r6 (ADR 0006): pacote pelo procedimento na tabela de honorários do convênio (TBCONVEN.THM, lida da origem)
         "TBPACTHM"]
# r4: TBCTRTAT é só LIDA (a TAB do tipo de atendimento segue pelo nome da lista; a lista é descarte de produto)
PAIS_ORIGEM = ["TBCBOPRO", "TBPRESER", "TBTABDTH", "TBCTRTAT", "TBCONVEN"]


def _ler(arq):
    with open(_MAPA / arq, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


_COLS, _CHAVE = {}, {}
for _r in _ler("colunas.tsv"):
    if _r["tabela"] in FATIA or _r["tabela"] in PAIS_ORIGEM:
        _COLS.setdefault(_r["tabela"], []).append((_r["coluna"], _r["forma"], _r["regra"]))
for _r in _ler("tabelas.tsv"):
    if _r["tabela"] in _COLS:
        _CHAVE[_r["tabela"]] = [x for x in _r["chave"].split(",") if x]
COLUNAS = {t: [c for c, _, _ in v] for t, v in _COLS.items()}


def _tipo(forma, regra):
    if forma == "BLOB":
        return "BLOB SUB_TYPE %d" % (1 if regra == "texto_longo" else 0)
    return "DOUBLE PRECISION" if forma == "DOUBLE" else forma


DDL = "".join('CREATE TABLE %s (%s%s);\n' % (
    t, ", ".join('"%s" %s%s' % (c, _tipo(f, rg), " NOT NULL" if c in _CHAVE[t] else "") for c, f, rg in _COLS[t]),
    (", PRIMARY KEY (%s)" % ", ".join('"%s"' % c for c in _CHAVE[t])) if _CHAVE[t] else "")
    for t in FATIA + PAIS_ORIGEM)

PAIS_EXTERNOS = {
    "TBCENCUS": ["5"], "TBCONVEN": ["1", "2"], "TBCOOPER": ["1"], "TBMODULO": ["1", "2"],
    "TBPROFIS": ["1", "2"], "TBTABATO": ["1"],
    # r4: preço do procedimento 10 na tabela 1 (L8-04), lido pela chave composta do percentual
    "TBTABTHM": ["1|10", "1|30"]}
# TBPRESER (L8-04) e TBTABDTH (L8-05) são carregadas pelas fatias delas DEPOIS desta na ordem do mapa (dependência
# pedida no L8-03.json): na imagem entram como origem (lidas pela chave alternativa) e são carregadas na mesma
# execução, depois; por isso aqui a referência a elas fica pai_inexistente (ou pai_ambiguo) e a linha é recusada.

# o credenciamento e a competência são do único estabelecimento do cliente (@estabelecimento)
PREPARO_DESTINO = (
    "CREATE TABLE IF NOT EXISTS estabelecimento (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY);"
    " INSERT INTO estabelecimento (id) SELECT 1 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM estabelecimento);"
    # r3 (correção): semente do catálogo do produto tipo_conta (sem urgencia, de propósito: codigo_inexistente_destino)
    " CREATE TABLE IF NOT EXISTS tipo_conta (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, codigo VARCHAR(30) NOT NULL,"
    " descricao VARCHAR(150) NOT NULL, natureza VARCHAR(20) NOT NULL, ativo BOOLEAN NOT NULL DEFAULT TRUE,"
    " criado_em DATETIME(3) NOT NULL, UNIQUE KEY uq_tipo_conta_codigo (codigo));"
    " INSERT IGNORE INTO tipo_conta (codigo, descricao, natureza, criado_em) VALUES"
    " ('internacao', 'Internação', 'internacao', UTC_TIMESTAMP(3)),"
    " ('ambulatorial', 'Ambulatorial', 'ambulatorial', UTC_TIMESTAMP(3));"
    # r4 (revisão): cadastro de unidades do cliente (só a forma; vazio: a unidade do item fica codigo_inexistente_destino)
    " CREATE TABLE IF NOT EXISTS unidade_medida (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,"
    " sigla VARCHAR(10) NOT NULL);"
    # r4: o preço do procedimento (L8-04) é lido pela cópia de coluna do percentual: só a forma
    " CREATE TABLE IF NOT EXISTS preco_procedimento (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,"
    " item_faturavel_id BIGINT UNSIGNED NULL);"
    # r4: o papel do carregador oficial da TUSS (tabelas 19, materiais e OPME, e 20, medicamentos), códigos falsos
    " INSERT IGNORE INTO terminologia (id, codigo, nome, tipo, numero_tabela_tiss, criado_em) VALUES"
    " (9019, 'tuss_19', 'Terminologia exemplo 19', 'material_medicamento', '19', UTC_TIMESTAMP(3)),"
    " (9020, 'tuss_20', 'Terminologia exemplo 20', 'material_medicamento', '20', UTC_TIMESTAMP(3));"
    " INSERT IGNORE INTO termo_terminologia (id, terminologia_id, codigo_termo, descricao, criado_em) VALUES"
    " (9101, 9019, '70000001', 'Termo exemplo material', UTC_TIMESTAMP(3)),"
    " (9102, 9020, '90000001', 'Termo exemplo medicamento', UTC_TIMESTAMP(3));"
    # r6: preço do procedimento dos pais externos TBTABTHM 1|10 (id 10) e 1|30 (id 11, o procedimento do pacote),
    # com os itens faturáveis falsos (só a forma; FK desligada só na semente)
    " ALTER TABLE preco_procedimento ADD COLUMN IF NOT EXISTS descricao_cobranca VARCHAR(150) NULL;"
    " SET FOREIGN_KEY_CHECKS=0;"
    " INSERT IGNORE INTO item_faturavel (id, codigo, descricao, tipo_item, grupo_faturamento_id, criado_em) VALUES"
    " (9001, 'ex_hon_10', 'Honorário exemplo', 'procedimento', 1, UTC_TIMESTAMP(3)),"
    " (9002, 'ex_pac_30', 'Pacote exemplo', 'procedimento', 1, UTC_TIMESTAMP(3));"
    " INSERT IGNORE INTO preco_procedimento (id, item_faturavel_id, descricao_cobranca) VALUES"
    " (10, 9001, 'Honorário exemplo'), (11, 9002, 'Pacote exemplo cirurgia');"
    # r6: as fontes pagadoras dos pais externos TBCONVEN 1 (id 2) e 2 (id 3): a linha da origem as completa
    " INSERT IGNORE INTO fonte_pagadora (id, codigo, nome, tipo, criado_em) VALUES"
    " (2, 'ex_fonte_1', 'Fonte exemplo um', 'operadora', UTC_TIMESTAMP(3)),"
    " (3, 'ex_fonte_2', 'Fonte exemplo dois', 'operadora', UTC_TIMESTAMP(3));"
    # conta-itens-2 (ADR 0006, 3): o espelho padrão da base no cliente (criar_cliente): o item Brasíndice 100, ao qual
    # o item 3 da tabela licenciada 1 LIGA pelo código (o 104 da mesma tabela não está no espelho: entra próprio)
    " INSERT IGNORE INTO item_referencia_matmed (id, fonte_referencia, codigo_referencia, descricao, tipo_produto,"
    " criado_em) VALUES (9601, 'brasindice', '100', 'Item exemplo do espelho', 'outro', UTC_TIMESTAMP(3));"
    " SET FOREIGN_KEY_CHECKS=1")


def _b(s):
    return None if s is None else s.encode("cp1252")


def linhas(r, ins):
    def q(t, **kw):
        fora = set(kw) - set(COLUNAS[t])
        assert not fora, (t, fora)
        ins(t, [kw.get(c) for c in COLUNAS[t]])

    # pais lidos da origem (só as colunas usadas): inscrição 3 aponta profissional não carregado; prestador 20 e
    # operação 200 repetem (pai_ambiguo pela chave alternativa)
    for i, prof in ((1, 1), (2, 2), (3, 9)):
        q("TBCBOPRO", ID=i, ID_TBPROFIS=prof)
    # r3 (correção): o par (ato, código) é a chave alternativa composta; (2, 20) repete (pai_ambiguo)
    for i, ato, cod in ((1, 1, 10), (2, 2, 20), (3, 3, 20), (4, 2, 20)):
        q("TBPRESER", ID=i, ATO=ato, COD=cod)
    # r3 (correção): o par (tabela, operação) é a chave alternativa composta; (1, 200) repete (pai_ambiguo)
    for i, tab, ope in ((1, 1, 100), (2, 1, 200), (3, 2, 200), (4, 1, 200)):
        q("TBTABDTH", ID=i, TAB=tab, OPE=ope)

    # função da equipe: nome só de espaços (1048); tipo presumido em toda linha lida
    for i, n in ((1, "Função exemplo um"), (2, "Função  exemplo   ação"), (3, "Anestesia exemplo"), (4, "   ")):
        q("TBCOSPPROF", ID=i, NOME=n)
    # membro da cooperativa: 1 completo; 2 inscrição com profissional não carregado; 3 cooperativa inexistente
    q("TBCRECOO", COO=1, ID_TBCBOPRO=1, CRM=111.0)
    q("TBCRECOO", COO=1, ID_TBCBOPRO=3, CRM=222.0)
    q("TBCRECOO", COO=9, ID_TBCBOPRO=2, CRM=333.0)
    # credenciamento do médico (só credenciamento_cobranca; o profissional x fonte vem de TBCBOPRO_TBCONVEN, L5-06):
    # 1 completo; 2 fonte inexistente (1048); 3 sem profissional (CHECK)
    q("TBCREMED", ID_TBCBOPRO=1, CRM=111, CON=1, CONTAS="A")
    q("TBCREMED", ID_TBCBOPRO=2, CRM=222, CON=9, CONTAS="I")
    q("TBCREMED", ID_TBCBOPRO=3, CRM=333, CON=2, CONTAS="U")
    # credenciamento do prestador: 1 e 3 prestador ainda não carregado (ordem), 2 prestador ambíguo e ato inexistente;
    # sem profissional nem prestador o CHECK do destino recusa (4025); R9 (recusas fase 2): o prestador pendente (1 e 3)
    # deixa a coluna anulável nula com aviso pai_pendente e a linha chega ao mesmo CHECK (4025, religada no reprocessamento)
    q("TBCREPRS", ATO=1, PS=10, CON=1, CONTAS="A")
    q("TBCREPRS", ATO=2, PS=20, CON=1)
    q("TBCREPRS", ATO=1, PS=10, CON=2)
    # cabeçalhos de tabela de preço: o mesmo COD nas três origens (prefixo de domínio evita a colisão)
    q("TBCTRDTH", COD=1, NOME="Tabela exemplo diárias", IV="S", EQUIV_TISS=18, SITUACAO="A",
      OBSERVACAO=_b("Observação exemplo\r\n  segunda linha"))
    q("TBCTRDTH", COD=2, NOME="Tabela  exemplo   taxas", EQUIV_TISS=0, SITUACAO="I")
    q("TBCTRDTH", COD=3, SITUACAO="X")
    q("TBCTRMEM", COD=1, NOME="Tabela exemplo mat/med", REF_BRA="S", ALT_EST="N", REF_SIMP="N", GPC="S", SITUACAO="A",
      GRAVAR_REFERENCIA_ABC_FARMA="N")
    q("TBCTRMEM", COD=2, NOME="Tabela exemplo própria")
    q("TBCTRTHM", COD=1, NOME="Tabela exemplo honorários", VLR_CIR="S", COD_CONS=10101, IV="N", SITUACAO="A")
    q("TBCTRTHM", COD=2, NOME="Tabela exemplo inativa", SITUACAO="I")
    # diária x centro de custo: 1 diária recusada (pai_pendente); 2 par (tabela, operação) ambíguo; 3 par e centro de
    # custo inexistentes: todas recusadas
    q("TBDTHCDC", TAB=1, DTH=100, CDC=5)
    q("TBDTHCDC", TAB=1, DTH=200, CDC=5)
    q("TBDTHCDC", TAB=2, DTH=100, CDC=6)
    # índice: o tipo 0 é criado e depois adotado; o tipo 2 sem valor (1048 no valor, linha inteira recusada)
    d = datetime.date
    q("TBINDICE", CON=1, IND=0, DATA=d(2025, 1, 1), VALOR=D("0.50000"))
    q("TBINDICE", CON=1, IND=0, DATA=d(2026, 1, 1), VALOR=D("0.60000"))
    q("TBINDICE", CON=1, IND=1, DATA=d(2025, 1, 1), VALOR=D("1.25000"))
    q("TBINDICE", CON=1, IND=2, DATA=d(2025, 1, 1))
    # competência: mês válido; mês 13 (valor_fora_do_dominio e 1048)
    # r3 (correção): a numeração fiscal corrente vira uma sequência de negócio por contador com valor (4 aqui:
    # ULTNOTA_C e NUMEROLOTENFS vazios não geram linha); a linha recusada (mês 13) não grava sequência
    q("FCPARAM", MESPRO=11, ANOPRO=2026, FONE="0000", IMPRES="N", IMPDEPO="N", ULTNOTA_LOJA=0, ID_TBIRREGCTRCTA=1,
      ULTNOTA_H=150, NUMERONOTANFS="321", NUMEROLOTERPS=12.0)
    q("FCPARAM", MESPRO=13, ANOPRO=2026, FONE="0001", IMPRES="N", IMPDEPO="N", ULTNOTA_LOJA=0, ID_TBIRREGCTRCTA=1)
    # tipo de pendência: 3 nula e 6 vazia (1048), 4 longa demais (1406); 2 com quebra de linha preservada
    for i, n in ((1, "Pendência exemplo de diagnóstico"), (2, "Pendência exemplo\r\n  de assinatura"), (3, None),
                 (4, "Descrição exemplo longa " * 8), (5, "Guia exemplo não autorizada"), (6, "")):
        q("TBIRREGULARID", ID=i, NOME=_b(n))
    # módulos do tipo: 1 e 2 completos; 3 tipo recusado (pai_pendente); 5 módulo inexistente (1048)
    for ti, mo in ((1, 1), (2, 2), (3, 1), (5, 9)):
        q("TBIRREGULARID_TBMODULO", ID_TBIRREGULARID=ti, ID_TBMODULO=mo)
    # r4: a tabela do tipo de atendimento (lida pelo nome; a lista é descarte de produto)
    # R5 (ADR 0006): a lista também CARREGA (parametro_opcao); 4 sem nome: rótulo presumido
    for cod, n in ((1, "TUSS"), (2, "SUS"), (4, None)):
        q("TBCTRTAT", COD=cod, NOME=n)
    # R5: modo de controle da irregularidade (3 só espaços: 1048) e percentual de taxa em pacote
    for i, n in ((1, "Somente alerta"), (2, "Bloqueia  a conta"), (3, "   ")):
        q("TBIRREGCTRCTA", ID=i, NOME=n)
    for i, n in ((1, "Percentual exemplo"), (2, "Sem percentual")):
        q("TBCONVPERCTAPAC", ID=i, NOME=n)
    # tipo de atendimento: recusas fase 2 (P6, A04): código pela tabela e pelo código (TAB+COD), o COD 1 da tabela 2
    # grava como atendimento_2_1 (antes 1062); 2|3 sem nome (1048); r4: tabela 3 inexistente
    # (pai_inexistente, padrão próprio presumido)
    for tab, cod, n in ((1, 1, "Consulta exemplo"), (1, 2, "Exame  exemplo"), (2, 1, "Consulta exemplo SUS"),
                        (2, 3, None), (3, 5, "Tipo exemplo sem tabela")):
        q("TBITEATE", TAB=tab, COD=cod, NOME=n)
    # local: CDC 5 carregado, 7 inexistente (pai_inexistente, coluna anulável)
    for v in ((1, "Local exemplo internação", 10, 5, 11, "S", 1, "N", 2, "S"),
              (2, "Local  exemplo   ação", None, None, None, None, None, None, None, "N"),
              (3, None, None, None, None, None, None, None, None, "S"),
              (4, "Local exemplo fora", None, 7, None, "N", None, "S", None, "X"),
              (5, "Local exemplo sem ativo", None, None, None, None, None, None, None, None)):
        q("TBLOCCON", **dict(zip(("COD", "NOME", "CODMEM", "CDC", "CODMAT", "CPP", "REFUNI", "DESPAC", "REFGEAP",
                                   "ATIVO"), v)))
    # rodada 3: porte por fonte e data; o porte é agrupado pelo código (1A criado uma vez e usado de novo); 3C sem valor
    # (1048: o porte criado pela linha é desfeito); fonte 9 inexistente (CHECK de escopo, 4025); código vazio (1048)
    for conv, data, porte, valor in ((1, d(2025, 1, 1), "1A", D("100.00")), (1, d(2026, 1, 1), "1A", D("110.00")),
                                     (2, d(2025, 1, 1), "2B", D("200.00")), (1, d(2025, 1, 1), "3C", None),
                                     (9, d(2025, 1, 1), "4A", D("50.00")), (1, d(2025, 1, 1), "   ", D("10.00"))):
        q("TBPORMED", CONV=conv, DATA=data, PORTE=porte, VALOR=valor)
    # rodada 3: procedimento de cada tabela de honorários -> item faturável; um grupo de migração por tabela (1 e 2);
    # 4 sem nome: recusas fase 2 (P6, A08) descrição presumida pelo código ("Procedimento 40301010", valor_presumido),
    # gravada; 5 tabela 9 inexistente (grupo sem descrição: 1048)
    for i, tab, cod, n, mod in ((1, 1, 10101012, "Consulta exemplo em consultório", "A"),
                                (2, 1, 30602076, "Procedimento  exemplo   cirúrgico", "I"), (3, 2, 10101012, "Consulta exemplo", None),
                                (4, 1, 40301010, None, None), (5, 9, 10101039, "Procedimento exemplo sem tabela", None)):
        q("TBPROCTO", ID=i, ID_TBCTRTHM=tab, COD_PROCEDIMENTO=cod, NOME=n, TP_MODULO=mod)
    # r3 (correção): tipo de serviço por TIPO, criado pela primeira linha e adotado pelas outras do mesmo tipo
    for procto, tipo in ((10101012, 1), (30602076, 1), (10101012, 2)):
        q("TBTIPPRO", PROCTO=procto, TIPO=tipo)
    # r4: item de mat/med: só a tabela própria (2) carrega; a 1 é licenciada (licenca_nao_comprovada, nunca gravada)
    for i, tab, cod, n, opm, sit in ((1, 2, 100, "Material exemplo seringa", "N", "A"), (2, 2, 101, "Prótese exemplo", "S", "I"),
                                     (3, 1, 100, "Item exemplo licenciado", "N", "A"), (4, 2, 102, None, None, None),
                                     (5, 2, 103, "Medicamento exemplo", None, "X"),
                                     (6, 2, 100, "Material exemplo seringa caixa", "N", "A"),
                                     # conferidor F4: tabela 9 sem linha em TBCTRMEM (pai inexistente): recusada
                                     # (pai_inexistente), nunca gravada como própria (o nulo casava com o vazio)
                                     (7, 9, 100, "Item exemplo tabela inexistente", "N", "A"),
                                     # conta-itens-2: tabela licenciada 1, código fora do espelho: item PRÓPRIO
                                     # ativo com espelho_codigo_inexistente (nada fica fora); o 3 liga ao espelho
                                     (8, 1, 104, "Item exemplo licenciado fora do espelho", "N", "A")):
        # r4 (revisão): 6 = mesmo TAB e COD da 1 com CLASSIF 2 (código TAB_COD_CLASSIF distinto: os dois gravados);
        # fator 100 na 1, zero na 2 (fora da faixa: NULL); unidade 'CX' fora do cadastro na 6 (codigo_inexistente_destino)
        q("TBMATMED", ID=i, TAB=tab, COD=cod, CLASSIF=2 if i == 6 else 1, NOME=n, OPM=opm, SITUACAO=sit, FATOR_Q=1.0,
          LAB=3, FATOR={1: 100.0, 2: 0.0}.get(i), UNI_CON="CX" if i == 6 else None,
          REGISTRO_ANVISA="10000000001" if i == 1 else None, REF_TISS=70000001 if i == 1 else 0)
    # r4: equivalência TUSS: 1 material (tabela 19), 2 medicamento (tabela 20, sem vigência: data da carga),
    # 3 licenciada (grava no item ligado ao espelho), 4 item inexistente (1048), 5 termo inexistente (recusas fase 3,
    # R3a: grava com o código preservado e termo nulo só no migrado, termo_tuss_edicao_anterior)
    for i, tab, cod, tuss, ini in ((1, 2, 100, 70000001, d(2025, 1, 1)), (2, 2, 101, 90000001, None),
                                   (3, 1, 100, 70000001, None), (4, 2, 999, 70000001, None), (5, 2, 103, 11111111, None)):
        q("TBREFMEMTUSS", ID=i, TAB_FCREFUND=tab, COD_FCREFUND=cod, CLASSIF_FCREFUND=1, COD_TUSS=tuss,
          DATA_VIGENCIA_INICIAL=ini)
    # r4 (conferidor): equivalência à referência UNIFICADA (sem fonte pagadora): 1 e 5 gravadas; 2 sem código (0 ->
    # NULL, 1048); 3 do item licenciado (pai_pendente); 4 item inexistente (pai_inexistente, 1048)
    for tab, cod, it, ref, alfa in ((2, 100, 1, 123456, "AB"), (2, 101, 2, 0, None), (1, 100, 3, 222222, None),
                                    (2, 999, 99, 333333, None), (2, 103, 5, 654321, "CD")):
        q("TBREFUNI", TAB=tab, COD=cod, ID_TBMATMED=it, CODREF=ref, CLASSIFREF=1, COD_ALFAREF=alfa)
    # r4 (revisão): procedimento pelo código na tabela (TAB, PROCTO) -> TBPROCTO (ID_TBCTRTHM, COD_PROCEDIMENTO): 10101012
    # r4: percentual por componente (desdobrado): 1 dois componentes; 2 procedimento sem preço na tabela (RECUSADA:
    # item NULL valeria para a tabela inteira); 3 tipo de paciente fora do domínio (RECUSADA, nunca 'todos'); 4 sem
    # percentual (sem_item_a_gravar); 5 fonte inexistente (1048); 6 internado, horário especial: recusas fase 2 (R8)
    # FILME, N_CRED e APOS_HORARIO não geram regra (0 em todas na origem), então a 6 fica sem_item_a_gravar e só a 1
    # grava (dois componentes, 100 + x)
    for conv, tab, procto, data, tp, kw in ((1, 1, 10101012, d(2025, 1, 1), "T", dict(PERC_CH=D("100.00"), PERC_COPE=D("80.00"))),
                                            (2, 1, 99, d(2025, 1, 1), "I", dict(PERC_ANEST=D("50.00"), CH_VALOR_CRED="S")),
                                            (1, 1, 10101012, d(2025, 2, 1), "X", dict(PERC_FILME=D("10.00"))),
                                            (1, 1, 10101012, d(2026, 1, 1), "E", {}),
                                            (9, 1, 10101012, d(2025, 1, 1), "T", dict(PERC_CH=D("10.00"))),
                                            (2, 1, 10101012, d(2025, 3, 1), "I", dict(PERC_APOS_HORARIO=D("15.00")))):
        q("TBPERTHM", CONV=conv, TAB=tab, PROCTO=procto, DATA=data, TIPO_PAC=tp, **kw)
    # r6: convênios lidos da origem só pela tabela de honorários (THM); pacote A (1, I, 30): a1 honorário gravado
    # (grupo de ato 1), a2 mat/med sem item (CHECK do alvo recusa; quantidade 0), a3 honorário sem preço na
    # tabela (pai_inexistente, CHECK); pacote B (2, A, 99): procedimento do pacote ausente na tabela 2 (NOT NULL)
    # (r6: TBCONVEN é pai EXTERNO (L5, já carregado) e também lida na origem pela encadeada CON>TBCONVEN>THM; a
    # fonte pagadora externa vem semeada no PREPARO_DESTINO e a linha da origem a completa)
    q("TBCONVEN", COD=1, NOME="Convênio exemplo um", THM=1)
    q("TBCONVEN", COD=2, NOME="Convênio exemplo dois", THM=2)
    for con, contas, thm, tipo, tab, procto, kw in (
            # recusas fase 3: domínio do TIPO medido na origem (3 honorário, 4 mat/med; mapa L8-03.tsv:203)
            (1, "I", 30, 3, 1, 10, dict(NOME="Honorário exemplo", QTDE=D("1.00"), ATO=1, QTDE_DIARIA="N", CDC=5)),
            (1, "I", 30, 4, 2, 101, dict(QTDE=D("0.00"), ATO=0, QTDE_DIARIA="S")),
            (1, "I", 30, 3, 1, 77, dict(NOME="Honorário sem preço", ATO=7, QTDE_DIARIA="N")),
            (2, "A", 99, 3, 1, 10, dict(NOME="Honorário exemplo", ATO=1, QTDE_DIARIA="N"))):
        q("TBPACTHM", CON=con, CONTAS=contas, THM=thm, TIPO=tipo, TABELA=tab, PROCTO=procto, **kw)
    return {
        # r6: a1 (honorário, centro de custo 5) e a2 (mat/med da tabela própria, conferidor r6) gravados sob o pacote A (a2 adota o acordo do convênio que a1 criou); a3 recusada pelo CHECK do alvo (4025); B recusada pelo NOT
        # NULL do pacote (1048); pai_inexistente (conta-itens-2: ATO = grupo de ato, TBTABATO): grupo 7 de a3 (a1 e B têm
        # o grupo 1, carregado; nova chave externa mudaria os ids semeados), preço 1|77 de a3 e os 3 do procedimento de B;
        # presumidos: tipo do pacote nas 4 linhas e descrição de B; vigência pela evidência no pacote e no acordo
        "TBPACTHM": {"gravados": 2, "pendencias": {"adotado_existente": 1, "pai_inexistente": 5, "restricao_destino_1048": 1,
                                                   "restricao_destino_4025": 1, "valor_fora_do_dominio": 1,
                                                   "valor_presumido": 5, "vigencia_sem_fonte": 8}},
        # R5 (ADR 0006): listas -> parametro_opcao; TBCTRTAT 4 sem nome com rótulo presumido; TBIRREGCTRCTA 3 (1048)
        # módulo faturamento e definição do parâmetro: a 1ª lista na ordem do mapa (TBCONVPERCTAPAC) cria os dois e
        # a 2ª linha adota (2); nas outras o módulo já existe (adotado em toda linha, a definição da 2ª em diante)
        "TBCTRTAT": {"gravados": 3, "pendencias": {"valor_presumido": 1, "adotado_existente": 5}},
        "TBIRREGCTRCTA": {"gravados": 2, "pendencias": {"restricao_destino_1048": 1, "adotado_existente": 3}},
        "TBCONVPERCTAPAC": {"gravados": 2, "pendencias": {"adotado_existente": 2}},
        # conta-itens-2: 3 (licenciada, código no espelho) LIGADA ao item do espelho (gravados conta a ligação, nada
        # é inserido); 8 (licenciada, fora do espelho) gravada como própria com espelho_codigo_inexistente
        # conta-itens-3: secundários item_faturavel e grupo_faturamento (um por tabela, agrupado por TAB como em
        # TBPROCTO: a primeira linha da tabela cria e as outras usam, sem adotado_existente por linha); presumidos:
        # tipo do item (material, menos a OPME 2) e tipo do grupo em cada linha gravada, mais os da linha 3 ligada
        "TBMATMED": {"gravados": 6, "pendencias": {"ligado_espelho": 1, "espelho_codigo_inexistente": 1,
                                                   "restricao_destino_1048": 1, "pai_inexistente": 1,
                                                   "valor_fora_do_dominio": 2, "valor_presumido": 19,
                                                   "codigo_inexistente_destino": 1}},
        # o código de material (tabela 19) também é procurado na 20 e o contrário (concorrentes): uma
        # catalogo_codigo_inexistente por tabela que não tem o código (pedido r4: tiss com várias tabelas)
        # conta-itens-2: a 3 (item da tabela licenciada) grava ligada ao item do espelho (antes: pai_pendente)
        "TBREFUNI": {"gravados": 3, "pendencias": {"pai_inexistente": 1,
                                                   "restricao_destino_1048": 2, "vigencia_sem_fonte": 5}},
        # conta-itens-2 (conferidor): a 3 (tabela licenciada) grava a equivalência no item ligado ao espelho (9601);
        # a busca do código na tabela concorrente e a vigência pela data da carga somam 1 cada (antes: licença)
        # recusas fase 2 (P6, A03): concorrente cod: pelo item de referência próprio (TAB+COD+CLASSIF, fonte outra);
        # a 3 é ligada ao espelho pela primeira (a concorrente nem é avaliada, V3b); a 4 (item inexistente) não tem
        # item próprio com o código: codigo_inexistente_destino. Termo: a tabela 20 só é tentada quando a 19 não
        # achou (2: 19 sem par e 20 acha; 5: as duas sem par): catalogo_codigo_inexistente 3
        # recusas fase 3 (R3a, mapa L8-03.tsv:308-310): a 5 (termo fora da edição) grava com o termo nulo no migrado
        "TBREFMEMTUSS": {"gravados": 4, "pendencias": {"catalogo_codigo_inexistente": 3, "codigo_inexistente_destino": 1,
                                                       "pai_inexistente": 1, "restricao_destino_1048": 1,
                                                       "termo_tuss_edicao_anterior": 1,
                                                       # rodada 5 (ADR 0007, 16): a linha com data própria de
                                                       # evidência não é mais "sem fonte"
                                                       "vigencia_sem_fonte": 4}},
        # r4 (revisão): 2 recusada (procedimento ausente: item e tabela pai_inexistente, tabela NOT NULL 1048); 3 recusada
        # (tipo de paciente fora do domínio); 5 fonte inexistente (pai_inexistente, 1048)
        # recusas fase 2 (R8): gravados conta os componentes; só a 1 grava (CH e COPE), a 6 (só APOS_HORARIO) e a 4
        # ficam sem_item_a_gravar
        "TBPERTHM": {"gravados": 2, "pendencias": {"pai_inexistente": 3, "restricao_destino_1048": 2,
                                                   "sem_item_a_gravar": 2, "valor_fora_do_dominio": 1}},
        "TBTIPPRO": {"gravados": 3, "pendencias": {"valor_presumido": 3, "adotado_existente": 1}},
        "TBPORMED": {"gravados": 3, "pendencias": {"pai_inexistente": 1, "restricao_destino_1048": 2,
                                                   "restricao_destino_4025": 1}},
        # recusas fase 2 (P6, A08): a 4 sem nome grava com a descrição presumida pelo código (valor_presumido)
        "TBPROCTO": {"gravados": 4, "pendencias": {"pai_inexistente": 1, "restricao_destino_1048": 1,
                                                   "valor_presumido": 1}},
        "TBCOSPPROF": {"gravados": 3, "pendencias": {"restricao_destino_1048": 1, "valor_presumido": 4}},
        "TBCRECOO": {"gravados": 1, "pendencias": {"vigencia_sem_fonte": 3, "pai_inexistente": 2,
                                                   "restricao_destino_1048": 2}},
        # r3 (correção): U (urgencia) sem linha no catálogo semeado: codigo_inexistente_destino
        "TBCREMED": {"gravados": 1, "pendencias": {"vigencia_sem_fonte": 3, "pai_inexistente": 2,
                                                   "codigo_inexistente_destino": 1,
                                                   "restricao_destino_1048": 1, "restricao_destino_4025": 1}},
        # rodada 2: com as arestas pedidas (TBCREPRS -> TBPRESER/TBTABATO, TBDTHCDC -> TBCENCUS) os pais carregam antes;
        # pai recusado agora recusa a linha com pai_pendente antes das outras regras
        # R9 (recusas fase 2): o prestador pendente não recusa a linha antes (coluna anulável): as 3 chegam ao CHECK
        # (4025) e à vigência da carga (vigencia_sem_fonte), com o aviso pai_pendente nas 2 de prestador pendente
        "TBCREPRS": {"gravados": 0, "pendencias": {"vigencia_sem_fonte": 3, "pai_ambiguo": 1, "pai_inexistente": 1,
                                                   "pai_pendente": 2, "restricao_destino_4025": 3}},
        "TBCTRDTH": {"gravados": 2, "pendencias": {"valor_presumido": 3, "valor_fora_do_dominio": 2,
                                                   "restricao_destino_1048": 1}},
        "TBCTRMEM": {"gravados": 2, "pendencias": {"valor_presumido": 4}},
        "TBCTRTHM": {"gravados": 2, "pendencias": {"valor_presumido": 4}},
        # r3 (correção): pela chave composta (TAB, DTH), (1, 200) é ambíguo e (2, 100) não existe (pai_inexistente,
        # com o centro de custo 6 também inexistente)
        "TBDTHCDC": {"gravados": 0, "pendencias": {"vigencia_sem_fonte": 2, "pai_ambiguo": 1, "pai_pendente": 1,
                                                   "pai_inexistente": 2, "restricao_destino_1048": 2}},
        "TBINDICE": {"gravados": 3, "pendencias": {"valor_presumido": 8, "adotado_existente": 1,
                                                   "restricao_destino_1048": 1}},
        "FCPARAM": {"gravados": 1, "pendencias": {"valor_presumido": 6, "valor_fora_do_dominio": 1,
                                                  "restricao_destino_1048": 1}},
        "TBIRREGULARID": {"gravados": 3, "pendencias": {"restricao_destino_1048": 2, "restricao_destino_1406": 1,
                                                        "valor_presumido": 12}},
        "TBIRREGULARID_TBMODULO": {"gravados": 2, "pendencias": {"pai_pendente": 1, "pai_inexistente": 1,
                                                                 "restricao_destino_1048": 1}},
        # recusas fase 2 (P6, A04): código TAB+COD, sem colisão: o COD 1 da tabela 2 grava (antes 1062)
        "TBITEATE": {"gravados": 4, "pendencias": {"valor_presumido": 1, "pai_inexistente": 1,
                                                   "restricao_destino_1048": 1}},
        "TBLOCCON": {"gravados": 4, "pendencias": {"restricao_destino_1048": 1, "valor_fora_do_dominio": 1,
                                                   "valor_presumido": 5, "pai_inexistente": 1}},
    }

# valor gravado, não só a contagem (conta-itens-2; conferencia._conferir_valores): o ATO do honorário do pacote é o
# GRUPO de ato (TBTABATO), gravado em pacote_item_incluso.grupo_ato_id, e a função da equipe fica vazia
CONFERIR_DESTINO = [
    ("conta-itens-2 (conferidor): equivalência TUSS da linha 3 (tabela licenciada) no item 9601 do espelho",
     "SELECT COUNT(*) = 1 FROM equivalencia_matmed_tuss e JOIN {ctl}.conector_origem co ON co.id_destino=e.id"
     " WHERE co.tabela_origem='TBREFMEMTUSS' AND co.chave_original='3' AND e.item_referencia_matmed_id=9601"),
    ("conta-itens-2: item 3 da tabela licenciada LIGADO ao item 9601 do espelho (nada inserido, descrição intacta)",
     "SELECT (SELECT id_destino FROM {ctl}.conector_origem WHERE tabela_origem='TBMATMED' AND chave_original='3'"
     " LIMIT 1) = 9601 AND (SELECT descricao FROM item_referencia_matmed WHERE id=9601) = 'Item exemplo do espelho'"
     " AND (SELECT COUNT(*) FROM item_referencia_matmed WHERE fonte_referencia='brasindice') = 1"),
    ("conta-itens-2: item 8 da tabela licenciada fora do espelho entra PRÓPRIO e ativo (fonte outra)",
     "SELECT COUNT(*) = 1 FROM item_referencia_matmed i JOIN {ctl}.conector_origem co ON co.id_destino=i.id"
     " WHERE co.tabela_origem='TBMATMED' AND co.chave_original='8' AND i.fonte_referencia='outra'"
     " AND i.situacao='ativo'"),
    ("conta-itens-3: item próprio 1 com item faturável de material ligado ao item de referência dele",
     "SELECT COUNT(*) = 1 FROM item_faturavel f JOIN {ctl}.conector_origem co ON co.id_destino=f.id"
     " AND co.tabela_origem='TBMATMED' AND co.chave_original='1/item_faturavel'"
     " WHERE f.tipo_item='material' AND f.insumo_id IS NULL AND f.item_referencia_matmed_id = (SELECT id_destino"
     " FROM {ctl}.conector_origem WHERE tabela_origem='TBMATMED' AND chave_original='1' LIMIT 1)"),
    ("conta-itens-3: OPM = S (item 2) vira item faturável OPME",
     "SELECT tipo_item = 'opme' FROM item_faturavel WHERE id = (SELECT id_destino FROM {ctl}.conector_origem"
     " WHERE tabela_origem='TBMATMED' AND chave_original='2/item_faturavel')"),
    ("conta-itens-3: item 3 LIGADO ao espelho tem item faturável do CLIENTE apontando o 9601 (espelho intacto)",
     "SELECT COUNT(*) = 1 AND (SELECT descricao FROM item_referencia_matmed WHERE id=9601) = 'Item exemplo do espelho'"
     " FROM item_faturavel f JOIN {ctl}.conector_origem co ON co.id_destino=f.id AND co.tabela_origem='TBMATMED'"
     " AND co.chave_original='3/item_faturavel' WHERE f.item_referencia_matmed_id = 9601"),
    ("conta-itens-3: item 8 licenciado fora do espelho (próprio) com item faturável no item de referência dele",
     "SELECT COUNT(*) = 1 FROM item_faturavel f JOIN item_referencia_matmed i ON i.id=f.item_referencia_matmed_id"
     " JOIN {ctl}.conector_origem co ON co.id_destino=i.id AND co.tabela_origem='TBMATMED' AND co.chave_original='8'"
     " WHERE i.fonte_referencia='outra'"),
    ("conta-itens-3: todo item faturável de mat/med tem insumo ou item de referência; um grupo por tabela",
     "SELECT (SELECT COUNT(*) FROM item_faturavel WHERE tipo_item IN ('material','medicamento','opme')"
     " AND insumo_id IS NULL AND item_referencia_matmed_id IS NULL) = 0"
     " AND (SELECT COUNT(*) FROM grupo_faturamento WHERE codigo LIKE 'tabela_matmed_%') = 2"),
    ("item a1 do pacote (ATO 1 = grupo de ato) com o grupo 1 e sem função da equipe",
     "SELECT COUNT(*) = 1 AND MIN(grupo_ato_id) = (SELECT id_destino FROM {ctl}.conector_origem"
     " WHERE tabela_origem='TBTABATO' AND chave_original='1' LIMIT 1) AND MAX(funcao_equipe_cobranca_id) IS NULL"
     " FROM pacote_item_incluso WHERE grupo_ato_id IS NOT NULL"),
]
