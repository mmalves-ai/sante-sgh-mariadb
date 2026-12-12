"""Carga das entidades do L3: estabelecimento, usuários, pacientes e atendimentos, com conciliação por entidade.

O mapa (MAPA, abaixo) é a única parte que conhece nomes da origem (regra 1: "no mapa do conector, como origem").
Para cada tabela: a entidade de destino, a chave original e SÓ as colunas lidas (credenciais e textos clínicos nunca
entram na leitura). O motor lê pelo usuário Firebird em transação READ ONLY; grava pelo usuário restrito da execução.

Regras (plano F4, seções 6, 6.1 e 7):
- toda linha lida fica em `conector_origem` (tabela, chave original, entidade, id de destino, hash dos bytes crus);
  linha recusada fica com id de destino NULL e uma pendência (tabela, chave, regra; nunca o valor);
- linha já carregada com o mesmo hash é pulada (a importação é idempotente); com hash diferente fica para o
  Sincronizar (L9), com pendência `alteracao_aguarda_sincronizar`, SEM trocar o hash guardado (o L9 a detecta);
  linha que sumiu da origem fica com `apagada_aguarda_sincronizar`; nenhuma das duas faz a execução falhar;
- a recusa é gravada com a linha (regra e gravidade em `conector_origem`) e a pendência vai na mesma transação do
  commit por lote: uma falha no meio não perde o motivo, e a reexecução reemite a regra de toda linha recusada;
- unicidade conferida no próprio banco de destino (mesma collation) antes de inserir; e cada linha nova é inserida
  sob SAVEPOINT: uma restrição violada recusa só aquela linha (`restricao_destino_<código>`), nunca a execução;
- sentinelas (datas 1899-12-30, 1900-01-01, ano < 1800), CPF/CNPJ com dígito errado, telefone fora do padrão viram
  NULL com pendência; conversão CP1252 -> Unicode determinística (texto.py);
- catálogos PRÓPRIOS do cliente que o mapa exige (sexo, tipos de documento, endereço e telefone, categoria de
  atendimento) são criados com o código do mapa quando faltam; catálogo OFICIAL (caráter do atendimento TISS,
  municípios IBGE) nunca é criado aqui: sem ele, a linha vira pendência;
- convênio e profissional do atendimento ainda não têm carga própria (L5): entram como cadastro provisório, por
  chave da origem, registrado em `conector_origem` (hash zero) para a onda que os completar, com pendência;
- conciliação por entidade: registros lidos na origem = gravados no destino (lidos de volta do banco) + recusados,
  e soma de controle (sha256 da lista ordenada de "chave|resumo dos campos") calculada da origem e relida do
  destino. Os campos de texto entram na soma como BYTES CP1252: do lado da origem, os bytes crus normalizados no
  próprio domínio de bytes (`bruto`); do lado do destino, o texto gravado reconvertido por `texto_para_cp1252`.
  Assim a soma prova a conversão de ida e volta, não só a persistência. O resumo de cada linha gravada fica em
  `conector_origem.hash_destino`; numa reexecução, a linha igual entra na soma da origem com esse resumo, e uma
  diferença no destino com rastro de edição (`versao`/`alterado_em`) vira pendência `edicao_no_destino` (conflito
  visível; a origem vence no L9), não falha. Só agregados saem daqui.
"""
import datetime
import decimal
import hashlib
import heapq
import itertools
import json
import os
import re
import time

import pymysql

from . import depara_bloco, memoria
from .depara_compacto import DePara, ResumoOrigem, e_leve, tabela
from .leitor import hash_linha
from .texto import cp1252_para_texto, texto_para_cp1252

VERSAO_MAPA = "l3-2026-11-21b"

MAPA = {
    "TBTPEMP": {"entidade": "tipo_empresa", "chave": "ID", "colunas": ["ID", "NOME"], "sem_destino": True},
    "TBHOSPIT": {"entidade": "estabelecimento", "chave": "COD",
                 "colunas": ["COD", "NOME", "NOME_HOT", "CGC", "CNES", "ENDERECO", "NUMERO", "COMPL", "BAI", "CEP",
                             "FONE", "EMAIL", "DTINI"]},
    "TBUSERS": {"entidade": "usuario", "chave": "NOME",
                "colunas": ["NOME", "ID_TBUSERS", "STATUS", "CPF", "E_MAIL", "BLOQUEADO", "DT_NASC", "NOMEC"]},
    "RICADPAC": {"entidade": "paciente", "chave": "ID",
                 "colunas": ["ID", "NOME", "NASC", "SEXO", "CPF", "CNS", "MAE", "PAI", "PRONT", "ENDERECO", "NUMERO",
                             "COMPL", "BAIRRO", "CEP", "IBGE", "FONE", "CELULAR", "IDENT", "ATIVO", "DTOBITO"]},
    "REALTA": {"entidade": "atendimento", "chave": "ID_RECADATE", "colunas": ["ID_RECADATE", "DATA_HORA"],
               "pre": True},
    # M14 (recusas fase 2, R18): `extras` são lidas para a cobertura do par (paciente, fonte pagadora) e ficam FORA do
    # hash da linha: nenhuma ficha já carregada vira "alterada" por elas
    "RECADATE": {"entidade": "atendimento", "chave": "REG", "colunas": ["REG", "ID_ATCABECATEND"], "pre": True,
                 "extras": ["CONV", "MATRICULA", "DT_ATE"]},
    "ATCABECATEND": {"entidade": "atendimento", "chave": "ID",
                     "colunas": ["ID", "COD_ATENDIMENTO", "ID_RICADPAC", "DATA_HORA_ENTRADA", "DATA_HORA_SAIDA_EFETIVA",
                                 "DATA_HORA_ALTA_MEDICA", "TP_ATENDIMENTO", "CARATER_ATEND", "ID_TBCONVEN",
                                 "ID_TBCBOPRO_ATENDIMENTO", "ATIVO"],
                     "extras": ["DATA_HORA_INCLUSAO"]},  # recusas-fase3: entrada presumida (fora do hash da linha)
}
ORDEM = ["TBTPEMP", "TBHOSPIT", "TBUSERS", "RICADPAC", "REALTA", "RECADATE", "ATCABECATEND"]
# M14 (R18, contrato do P0): a cobertura cujo último atendimento passou deste número de dias (contado da data da carga)
# nasce 'vencida', para a recepção não sugerir convênio sem uso; configurável por CONECTOR_COBERTURA_ANTIGA_DIAS
COBERTURA_ANTIGA_DIAS = 730
# de-para de valores declarado no mapa (catálogos próprios do cliente)
SEXOS = {"M": ("masculino", "Masculino"), "F": ("feminino", "Feminino"), "I": ("indeterminado", "Indeterminado")}
CATEGORIAS = {"A": ("ambulatorio", "Ambulatório"), "I": ("internacao", "Internação"),
              "E": ("externo", "Externo"), "U": ("pronto_atendimento", "Pronto atendimento")}
CARATER = {1: "1", 2: "2"}  # domínio TISS 23 (caráter do atendimento): o catálogo oficial é que diz se existe
# C1 (2026-11-22): caráter vazio ou 0 ("não informado" na origem) não recusa o atendimento (ADR 0006: continuidade).
# Decisão 72 (29/11/2026): também não é estimado pela categoria. O caráter vai à guia TISS e mexe na cobrança (decisão
# 47: nada de estado acionável presumido); na ProntoCardio são 204.945 de 209.147 (119.727 vazios e 85.218 zero; 0 fora
# do domínio). O atendimento migrado entra com o caráter nulo (migração 04_REC/99zz_carater_atendimento_migrado: CHECK
# só do migrado); a guia aponta a falta ao faturar e o hospital completa pela correção do atendimento.


def conciliacao_conferida(lidos, vistas, gravados, recusadas, soma_origem, soma_destino):
    """Conciliação de uma entidade: tudo o que foi lido foi visto e está gravado ou recusado, e as somas de controle
    batem. Tudo recusado (linhas lidas e nada gravado) nunca é conferido: as duas somas vazias empatam sem provar nada
    (C1, 2026-11-22: 209 mil atendimentos recusados apareciam como conferidos)."""
    return (lidos == vistas == gravados + recusadas and soma_origem == soma_destino
            and not (lidos and not gravados))

# Entidade principal com recusa acima do limite nunca fica conferida (2026-11-22: a carga real recusou 100% dos
# atendimentos e a execução saiu "concluída"). A recusa parcial continua registrada como pendência de cada linha; acima
# do limite a conciliação da entidade fica NÃO conferida, a execução falha (estado vermelho do painel) e o relatório L10
# destaca a decisão (`recusa_acima_do_limite`). Configurável por ambiente; os nomes valem também com o sufixo `#n`.
ENTIDADES_PRINCIPAIS = ("estabelecimento", "usuario", "profissional", "paciente", "atendimento", "conta_hospitalar",
                        "conta_hospitalar_item", "agenda", "agenda_servico", "marcacao_horario")
RECUSA_LIMITE_PERCENTUAL = 5.0
RECUSA_LIMITE_LINHAS = 1000
REGRA_RECUSA_LIMITE = "recusa_acima_do_limite"


def limites_recusa(ambiente=None):
    """(entidades principais, percentual, linhas) do ambiente (`CONECTOR_ENTIDADES_PRINCIPAIS` separadas por vírgula,
    `CONECTOR_RECUSA_LIMITE_PERCENTUAL`, `CONECTOR_RECUSA_LIMITE_LINHAS`); valor inválido fica no padrão."""
    amb = os.environ if ambiente is None else ambiente
    ents = tuple(x.strip() for x in (amb.get("CONECTOR_ENTIDADES_PRINCIPAIS") or "").split(",") if x.strip()) \
        or ENTIDADES_PRINCIPAIS
    try:
        pct = float(amb.get("CONECTOR_RECUSA_LIMITE_PERCENTUAL") or RECUSA_LIMITE_PERCENTUAL)
    except ValueError:
        pct = RECUSA_LIMITE_PERCENTUAL
    try:
        lin = int(amb.get("CONECTOR_RECUSA_LIMITE_LINHAS") or RECUSA_LIMITE_LINHAS)
    except ValueError:
        lin = RECUSA_LIMITE_LINHAS
    return ents, pct, lin


def recusa_acima_do_limite(entidade, lidos, recusados, limites=None):
    """Entidade principal (nome sem o sufixo `#n`) com recusa acima do percentual OU acima do número de linhas."""
    ents, pct, lin = limites or limites_recusa()
    lidos, recusados = int(lidos or 0), int(recusados or 0)
    if entidade.split("#", 1)[0] not in ents or recusados <= 0:
        return False
    return recusados > lin or recusados * 100.0 > pct * max(lidos, recusados)


def aplicar_limite_recusa(res, limites=None):
    """Marca na conciliação (`res`: {entidade: {registros_origem, recusados, conferido}}) as entidades principais com
    recusa acima do limite: `recusa_acima_do_limite` verdadeiro e `conferido` falso. Devolve as entidades marcadas."""
    limites = limites or limites_recusa()
    marcadas = []
    for ent, r in res.items():
        if recusa_acima_do_limite(ent, r.get("registros_origem"), r.get("recusados"), limites):
            r[REGRA_RECUSA_LIMITE] = True
            r["conciliacao_sem_limite"] = r.get("conferido")  # contagem e soma conferidas, antes do alerta de recusa
            r["conferido"] = False
            marcadas.append(ent)
    return marcadas


def reprocessar_recusadas(ambiente=None):
    """CONECTOR_REPROCESSAR_RECUSADAS=1 (passada de reprocesso, depois de corrigir a declaração): a linha já vista e
    RECUSADA (conector_origem com id_destino nulo e regra de recusa) é tratada como nova e tentada de novo. A linha
    gravada continua pulada como igual; sem a variável, nada muda (continuidade). Combina com CONECTOR_SO."""
    ambiente = os.environ if ambiente is None else ambiente
    return (ambiente.get("CONECTOR_REPROCESSAR_RECUSADAS") or "").strip().lower() in ("1", "s", "sim", "true") \
        or bool(refazer(ambiente))


def refazer(ambiente=None):
    """I-3 (técnica de jobs, decisão 113): CONECTOR_REFAZER=<tabelas da origem, por vírgula> refaz o job dessas tabelas
    SEM apagar: entram na passada (como CONECTOR_SO), a continuação nunca as pula (nem pela marca de concluída), as
    recusadas são tentadas de novo (como CONECTOR_REPROCESSAR_RECUSADAS) e toda linha já carregada é regravada no
    lugar pelo mapa e pelo código atuais (mesmo id; como `declarado/remapear.tsv`), também quando só o código mudou."""
    ambiente = os.environ if ambiente is None else ambiente
    return frozenset(t.strip() for t in (ambiente.get("CONECTOR_REFAZER") or "").split(",") if t.strip())


def carater_do_atendimento(valor):
    """(código TISS 23 ou None, regra de pendência ou None). 1 e 2 valem como vieram; vazio ou 0: None (não
    informado, nunca estimado: decisão 72) com carater_nao_informado (baixa, agregada: decisão 65); outro número: None
    com carater_fora_do_dominio (média, linha a linha: o valor da origem não tem par no domínio)."""
    if valor in CARATER:
        return CARATER[valor], None
    return None, ("carater_nao_informado" if valor in (None, 0) else "carater_fora_do_dominio")
TIPOS_PROPRIOS = {
    "tipo_documento_identificacao": [("rg", "Registro geral (identidade)")],
    "tipo_endereco": [("residencial", "Residencial")],
    "tipo_telefone": [("residencial", "Residencial"), ("celular", "Celular")],
}
SENTINELAS = {datetime.date(1899, 12, 30), datetime.date(1900, 1, 1)}
AGORA = "UTC_TIMESTAMP(3)"
HASH_ZERO = b"\0" * 16
# Pendências na memória (importação inteira da ProntoCardio, execução 25, 27/11: o gravador de uma tabela de 6,2 milhões
# de linhas "iguais" caiu por memória ao devolver as pendências reemitidas). Toda pendência já está gravada na base de
# controle no commit dela; a lista `pend` existe só para o resumo e para desfazer a linha recusada antes do commit.
# Passado o limite (CONECTOR_PEND_MEMORIA, padrão 200 mil), o COORDENADOR dobra a lista no commit em contagens
# (`pend_dobradas`: (tabela, regra, gravidade, detalhe) -> n), que o resumo soma. O gravador nunca dobra (a diferença
# que ele devolve é a cauda da lista, sobre o tamanho que herdou do coordenador).
PEND_MEMORIA = 200000
# Carga-m M6 (decisão 89): as contagens (`pend_dobradas`, linhas agregadas `_agreg`) são por (tabela, regra, gravidade,
# detalhe); o detalhe que muda a cada linha (ex. `sequencia_renumerada`, texto de conversão) fazia o dicionário crescer
# com uma entrada por pendência (medida M5: 4,66 M pendências, 4,7 GB de objetos Python no coordenador). Passados
# DETALHES_MAX detalhes distintos por (tabela, regra, gravidade) no processo, os seguintes contam em DETALHE_DEMAIS.
# M6b (achado R''-3): o teto vale SÓ para a contagem em memória (`pend_dobradas`); toda pendência gravada (por linha ou
# a linha Agregada) leva o detalhe inteiro. Os detalhes que ficam com nome são os DETALHES_MAX de menor resumo
# (`_ordem_detalhe`, blake2b do texto), não os primeiros que chegaram: a escolha é a mesma em todo processo, e o
# coordenador refaz a escolha sobre as contagens juntadas dos gravadores (`normalizar_contagens`, no `_placar_rebase`).
DETALHES_MAX = 1000
DETALHE_DEMAIS = "(demais detalhes)"
# M6: depois de um commit que soltou ao menos TRIM_PENDENCIAS pendências (gravadas no banco e fora da memória) desde a
# última devolução, malloc_trim(0) devolve ao sistema o heap livre do glibc (sem gc: barato).
TRIM_PENDENCIAS = 100000
EM_GRAVADOR = [False]  # paralelo._gravador liga no processo filho
GRAVADOR_BASE_PEND = [0]  # no gravador: tamanho da lista `pend` herdada no fork (a cauda é dele)
# Decisão 65 (27/11/2026): o aviso de gravidade baixa que não pede ação do hospital vira UMA linha agregada por tabela,
# regra e execução (detalhe junto), com a quantidade e até AMOSTRA_AGREGADA chaves de amostra. A linha agregada tem
# `amostra` preenchida e a chave `*<execução>` (nunca igual entre execuções: a contagem pela cadeia não a junta com a
# de outra execução); nunca é reemitida por chave nem resolvida por ausência (a linha igual de uma execução seguinte não
# a recalcula). Só a linha NOVA nesta execução (sem de-para: `_nova_atual`, marcada em `_situacao`) agrega; na linha
# já vista (igual, alterada no Sincronizar, recusada retentada) o aviso agregável não é gravado de novo: já está contado
# onde nasceu e nunca é resolvido (sem dupla contagem pela cadeia). A pendência acionável (pai pendente, pai
# inexistente, regra violada que recusa a linha, e as baixas que pedem ação ou comandam o Sincronizar) segue linha a
# linha. O aviso agregável antigo (linha a linha, de antes desta versão) nunca é reemitido pela linha igual nem
# resolvido (relatorio.resolver): fica aberto na execução em que nasceu (sem UPDATE de centenas de milhões de linhas).
# `sequencia_renumerada` fica de fora: o detalhe dela muda a cada linha (uma agregada por linha).
AGREGADAS = frozenset(("valor_presumido", "adotado_existente", "data_sentinela", "hora_com_data", "codigo_derivado",
                       "valor_elevado_ao_minimo", "texto_resumido", "ligado_espelho", "ligado_tuss",
                       "sufixo_na_colisao",
                       "escolha_pelo_menor", "virada_de_dia", "fim_do_dia", "carater_nao_informado",
                       # S9-A2 (10/12): dado ausente da prescrição do paciente, sem ação por linha (carga_mapa.gravidade_psn; protocolo: média)
                       "quantidade_nao_informada_na_origem", "velocidade_nao_informada_na_origem",
                       "volume_nao_informado_na_origem"))
AMOSTRA_AGREGADA = 20
# recusas-fase3 (28/11/2026): regra de FECHAMENTO da linha provada lixo (sem dado útil, ou só existe pela chave de um pai
# lixo). Gravada em conector_origem.regra_recusa no lugar da recusa (id_destino nulo), gravidade baixa, agregada como
# a decisão 65; conta como fechada (nunca aberta nem reemitida) e a linha nunca é apagada da origem. O filho cujo pai
# fechou assim fecha também (carga_mapa._referencia_chave).
DESCARTADA_LIXO = "descartada_lixo"
# recusas-fase3 (R2b): linha REDUNDANTE com prova (a informação já está no destino por outra linha): fecha como o lixo,
# sem retentar nem contar como sobra
DESCARTADA_REDUNDANTE = "descartada_redundante"
# recusas-fase3 (R2c): linha de preço licenciado da tabela do hospital pulada pela carga (`!licenca_nao_comprovada`) cujo
# (código, edição) a semente do espelho do cliente gravou (semente_espelho.semear): o preço está no espelho, fecha como
# coberta (informativa, agregada), nunca recusa
COBERTO_PELO_ESPELHO = "coberto_pelo_espelho"
FECHADAS = frozenset({DESCARTADA_LIXO, DESCARTADA_REDUNDANTE, COBERTO_PELO_ESPELHO})


GRAVIDADE_FILTRO = "baixa"
# revisão R-W (1): "filtrada com prova" sai de uma LISTA EXPLÍCITA das regras dos `so_se:...!regra` do mapa cuja prova
# está registrada no motivo da linha do mapa (test_w2 confere que todo `!regra` do mapa está aqui ou fora com motivo).
# Fora de propósito: licenca_nao_comprovada (depende do espelho), aguarda_dimensao_no_modelo (falta modelo, é sobra),
# fora_do_filtro_da_carga (filtro sem nome), sem_item_a_gravar e pai_pendente (não são filtro com prova).
FILTROS_COM_PROVA = frozenset({
    "movimento_sem_lote", "sem_conteudo_util", "dose_alem_do_numero_de_doses", "fator_conversao_zero",
    "formula_sem_expressao", "lote_quantidade_zero", "ponto_fora_da_escala",
    "atendimento_inexistente_origem",  # J-4 (decisão 114): procedimento da recepção sem atendimento na origem
    "checagem_item_protocolo_sem_paciente",  # J-19c (decisão 137): horário de item de protocolo, sem paciente
    "assinatura_exame_excluido_origem"})  # J-19c (decisão 140): assinatura de exame excluído na origem
FILTROS_SEM_PROVA = frozenset({"licenca_nao_comprovada", "aguarda_dimensao_no_modelo"})


def filtrada(a):
    """Rodada W (W-2): a linha sem destino recusada com gravidade baixa (filtro do mapa com prova: `so_se:...!regra`
    como movimento_sem_lote, sem_conteudo_util, item_sem_intervalo e as do mesmo tipo) é fechamento, não pede ação:
    o painel a conta em 'filtradas com prova', fora de 'recusadas'. A base de controle, o diferencial e a equação da
    conciliação não mudam (a linha continua recusada nelas)."""
    return a[0] is None and len(a) > 4 and a[4] == GRAVIDADE_FILTRO and a[3] in FILTROS_COM_PROVA


def contar_recusadas(existente, vistas, filtradas=False):
    """recusas-fase3 (R2c): (recusadas abertas, descartadas provadas) entre as chaves vistas: id_destino nulo; a regra
    em FECHADAS (lixo, redundante, coberta pelo espelho) é descarte provado, nunca recusa. A conciliação soma as duas.
    `filtradas` (W-2): devolve também quantas das recusadas são filtradas com prova (`filtrada`), já contidas nelas."""
    rec = desc = filt = 0
    for k in vistas:
        a = existente.get(k, (None,))
        if a[0] is None:
            if len(a) > 3 and a[3] in FECHADAS:
                desc += 1
            else:
                rec += 1
                if filtradas and filtrada(a):
                    filt += 1
    return (rec, desc, filt) if filtradas else (rec, desc)
AGREGADAS = AGREGADAS | FECHADAS


def _ordem_detalhe(det):
    """M6b: posição determinística do detalhe (a mesma em todo processo): fica com nome quem tem o menor valor."""
    return int.from_bytes(hashlib.blake2b(det.encode("utf-8", "surrogatepass"), digest_size=8).digest(), "big")


def chave_contagem(obj, tab, regra, grav, det):
    """M6/M6b: a chave da contagem em memória (tabela, regra, gravidade, detalhe). Por (tabela, regra, gravidade) ficam
    com nome no máximo DETALHES_MAX detalhes, os de menor `_ordem_detalhe` entre os vistos (`obj._det_vistos`: conjunto
    e monte); o excedente conta em DETALHE_DEMAIS. O detalhe que sai do conjunto (outro de ordem menor chegou) vai a
    `obj._det_fora`, e `dobrar_excedentes` passa a contagem dele para DETALHE_DEMAIS. Só a memória: a linha gravada
    leva sempre o detalhe inteiro."""
    if not isinstance(det, str) or det == DETALHE_DEMAIS:
        return (tab, regra, grav, det)
    vis = obj.__dict__.setdefault("_det_vistos", {})
    g = vis.get((tab, regra, grav))
    if g is None:
        g = vis[(tab, regra, grav)] = (set(), [])
    nomes, monte = g
    if det in nomes:
        return (tab, regra, grav, det)
    item = (-_ordem_detalhe(det), det)  # monte de máximo: o topo é o de maior ordem entre os com nome
    if len(nomes) < DETALHES_MAX:
        nomes.add(det)
        heapq.heappush(monte, item)
        return (tab, regra, grav, det)
    if item > monte[0]:  # ordem menor que a do pior com nome: entra, e o pior sai
        _, sai = heapq.heapreplace(monte, item)
        nomes.discard(sai)
        nomes.add(det)
        obj.__dict__.setdefault("_det_fora", []).append((tab, regra, grav, sai))
        return (tab, regra, grav, det)
    return (tab, regra, grav, DETALHE_DEMAIS)


def dobrar_excedentes(obj):
    """M6b: a contagem dos detalhes que saíram do conjunto com nome (`_det_fora`) passa para DETALHE_DEMAIS (a soma não
    muda), e a linha agregada deles sai de `_agreg` (a próxima vai a uma linha nova, com o detalhe inteiro, que
    `consolidar_agregadas` junta). No gravador a chave fica com zero (a diferença volta ao coordenador como soma; apagar
    a chave apagaria a contagem dos outros processos)."""
    fora = obj.__dict__.pop("_det_fora", None)
    if not fora:
        return
    dob = obj.__dict__.setdefault("pend_dobradas", {})
    ag = obj.__dict__.get("_agreg") or {}
    for k in fora:
        ag.pop(k, None)
        n = dob.get(k)
        if not n:
            continue
        kd = (k[0], k[1], k[2], DETALHE_DEMAIS)
        dob[kd] = dob.get(kd, 0) + n
        if EM_GRAVADOR[0]:
            dob[k] = 0
        else:
            del dob[k]


def normalizar_contagens(obj):
    """M6b: refaz a escolha dos detalhes com nome sobre todas as chaves de `pend_dobradas` (depois de juntar as
    contagens dos gravadores): ficam os DETALHES_MAX de menor ordem por (tabela, regra, gravidade), o resto soma em
    DETALHE_DEMAIS. O resultado não depende da ordem de chegada nem da divisão entre processos: quem ficou com nome
    no total tem nome em todo processo que o viu (está entre os menores de qualquer parte)."""
    dob = obj.__dict__.get("pend_dobradas")
    if not dob:
        return
    for k in list(dob):
        if len(k) == 4 and isinstance(k[3], str) and k[3] != DETALHE_DEMAIS \
                and chave_contagem(obj, *k)[3] == DETALHE_DEMAIS:
            obj.__dict__.setdefault("_det_fora", []).append(k)
    dobrar_excedentes(obj)


def agregavel(regra, grav):
    return grav == "baixa" and regra in AGREGADAS


def _marcas_linha(tab, chave, ant):
    """(linha nova, linha já vista) da linha em `_situacao`: a nova agrega; a vista não grava o agregável de novo.
    A recusada antes (sem destino, com a regra da recusa) nunca deixou aviso agregável (a recusa não grava os avisos da
    linha, e a recusa pelo destino os desfaz): retentada, conta como nova.
    Limite conhecido: a linha alterada no Sincronizar que passa a ter um aviso agregável que a versão anterior não tinha
    não o grava (o informativo baixo não comanda nada; os dados da linha são gravados normalmente)."""
    k = (tab, str(chave)[:500])
    return (k, None) if ant is None or (ant[0] is None and ant[3]) else (None, k)


class Agregada(tuple):
    """Pendência agregável no buffer: a mesma tupla (tabela, chave, regra, gravidade, detalhe), marcada pelo tipo. Vai
    ao buffer (desfeita com a linha, como as outras) e, no commit, à linha agregada; nunca à lista `pend`."""
    __slots__ = ()


class Cascata(tuple):
    """Decisão 89 (carga-m M1): pendência `pai_pendente` da linha RECUSADA por pai recusado (a cascata). Vai ao buffer
    (desfeita com a linha, gravada linha a linha na base de controle como antes) e, no commit, só às contagens
    (`pend_dobradas`, por tabela, regra, gravidade e detalhe); nunca à lista `pend`: a memória do coordenador e do
    gravador não cresce com o número de filhas. O conector_origem segue por linha (controle do diferencial)."""
    __slots__ = ()
RECUSADO = "-"
# erros de restrição do banco que recusam só a linha (o resto, como conexão perdida, derruba a execução)
ERROS_LINHA = {1048, 1062, 1264, 1292, 1364, 1366, 1406, 1452, 3819, 4025}
_DEPARA_GRANDE = {}  # D7: por banco de controle, as tabelas com o de-para grande (CONECTOR_DEPARA_BLOCO_MIN)
_DEPARA_CONCLUIDO = {}  # E2: por (banco de controle, execução), os pais com a marca de concluída (bloco permitido)
_DEPARA_PEQUENO = {}  # D10: por banco de controle, (tabela, mínimo) sondadas abaixo do mínimo
# C7: de cada erro de linha só sai o METADADO (nome da coluna, da restrição ou da chave), nunca o valor: a mensagem do
# MariaDB traz o valor em 1062 ("Duplicate entry '<valor>' for key ...") e em 1292/1366; por isso a extração só aceita
# um identificador ([A-Za-z0-9_.]) nas posições de nome, nunca o trecho entre aspas do valor.
_DETALHE_ERRO = (
    re.compile(r"CONSTRAINT `([A-Za-z0-9_.]{1,64})` failed"),           # 4025/3819 CHECK
    re.compile(r"FOREIGN KEY \(`([A-Za-z0-9_]{1,64})`\)"),               # 1452 coluna da FK
    re.compile(r"for key '([A-Za-z0-9_.]{1,80})'\s*$"),                   # 1062 chave única
    # J-15a: o MariaDB escreve a coluna de 1366/1292 entre crases e qualificada ("... for column `banco`.`tabela`.`col`
    # at row 1"): sem este padrão a recusa saía sem a coluna (SIRES01, 210.713 recusas 1366 com detalhe nulo na
    # execução 51). Ancorado no fim da mensagem: o valor entre aspas, antes, nunca é lido como nome.
    re.compile(r"for column `[^`]{1,64}`\.`[^`]{1,64}`\.`([A-Za-z0-9_]{1,64})` at row \d+\s*$"),  # 1366, 1292
    re.compile(r"[Cc]olumn '([A-Za-z0-9_]{1,64})'"),                      # 1048, 1264, 1406, 1366, 1292
    re.compile(r"^Field '([A-Za-z0-9_]{1,64})' doesn't have a default"),  # 1364
)


def por_restricao(pend):
    """C7: recusas por restrição do destino com o metadado (tabela de origem:regra:coluna ou restrição) e a contagem."""
    r = {}
    for tab, _, regra, _, det in pend:
        if det:
            k = "%s:%s:%s" % (tab, regra, det)
            r[k] = r.get(k, 0) + 1
    return r


def pend_memoria():
    try:
        return max(1, int(os.environ.get("CONECTOR_PEND_MEMORIA") or PEND_MEMORIA))
    except ValueError:
        return PEND_MEMORIA


def resumo_pendencias(pend, repetidas, entidade, dobradas=None):
    """Resumo das pendências da execução: as gravadas por esta (`pend`, tuplas) mais as repetidas de uma execução
    anterior (`repetidas`, já agregadas no servidor: (tabela, regra, gravidade, detalhe, n)) e as que a carga já dobrou
    em contagens (`dobradas`: (tabela, regra, gravidade, detalhe) -> n). As repetidas nunca vêm linha a linha para a
    memória (46 milhões na execução 11 da ProntoCardio: dezenas de GB)."""
    linhas = [(tab, regra, grav, det, 1) for tab, _, regra, grav, det in pend] + list(repetidas)
    linhas += [(tab, regra, grav, det, n) for (tab, regra, grav, det), n in (dobradas or {}).items()]
    por_regra, restr, total, criticas = {}, {}, 0, 0
    for tab, regra, grav, det, n in linhas:
        k = "%s:%s:%s" % (entidade(tab), regra, grav)
        por_regra[k] = por_regra.get(k, 0) + n
        if det:
            k = "%s:%s:%s" % (tab, regra, det)
            restr[k] = restr.get(k, 0) + n
        total += n
        criticas += n if grav == "critica" else 0
    return {"total": total, "criticas": criticas, "por_regra": por_regra, "por_restricao": restr}


def ligar_titular_cobertura(cur):
    """M14 (R18): liga cada cobertura do atendimento ainda sem titular ao titular da sua cobertura (titular_cobertura é
    um por cobertura). Roda no fim das fichas e deve rodar de novo depois da carga do titular (L5). Devolve as ligadas."""
    cur.execute("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN"
                " ('cobertura_atendimento','titular_cobertura')")
    if int(cur.fetchone()[0]) < 2:
        return 0
    cur.execute("UPDATE cobertura_atendimento ca JOIN titular_cobertura t ON t.cobertura_paciente_id=ca.cobertura_paciente_id"
                " SET ca.titular_cobertura_id=t.id, ca.alterado_em=UTC_TIMESTAMP(3), ca.versao=ca.versao+1"
                " WHERE ca.titular_cobertura_id IS NULL")
    return int(cur.rowcount or 0)


def detalhe_erro(e):
    """Nome da coluna, da restrição ou da chave do erro de linha (metadado sem valor), ou None."""
    msg = e.args[1] if len(getattr(e, "args", ())) > 1 and isinstance(e.args[1], str) else ""
    for rx in _DETALHE_ERRO:
        m = rx.search(msg)
        if m:
            return m.group(1).rsplit(".", 1)[-1][:80]
    return None
ENT_FILHA = {"RECADATE": "atendimento_ficha", "REALTA": "atendimento_alta"}
# entidade de destino de cada tabela (o resumo que sai para o painel nunca leva nome de tabela da origem)
ENTIDADE_DA_TABELA = dict({t: m["entidade"] for t, m in MAPA.items()}, RECADATE="atendimento_ficha",
                          REALTA="atendimento_alta", TBCONVEN="fonte_pagadora", TBCBOPRO="profissional")


class ErroCarga(RuntimeError):
    pass


# ---------------- conversões (determinísticas, sem valores nas mensagens) ----------------
def txt(b, limite=None):
    s = cp1252_para_texto(b) if isinstance(b, (bytes, bytearray)) else b
    if s is None:
        return None
    s = re.sub(r"\s+", " ", s).strip()
    if limite:
        s = s[:limite].rstrip(" ")
    return s or None


# espaços em branco que `str.isspace` vê nos 256 caracteres do CP1252 (teste exaustivo em test_l3)
_ESPACO_B = re.compile(rb"[\t\n\x0b\x0c\r\x1c-\x1f \xa0]+")


def bruto(b, limite=None):
    """Lado da ORIGEM da soma de controle: a mesma normalização de `txt`, feita nos bytes crus (sem decodificar).
    Comparada com `texto_para_cp1252(texto gravado)`, prova a conversão CP1252 -> utf8mb4 de ida e volta."""
    if b is None:
        return None
    if not isinstance(b, (bytes, bytearray)):
        b = texto_para_cp1252(str(b))
    b = _ESPACO_B.sub(b" ", bytes(b)).strip(b" ")
    if limite:
        b = b[:limite].rstrip(b" ")
    return b or None


# recusas-fase3: município achado pelo CEP na base de CEP da própria origem (pendência baixa, visível)
MUNICIPIO_PELA_BASE_CEP = "municipio_pelo_cep_da_base_do_hospital"

def municipio_ibge(cod, por7, por6):
    """C8: id do município pelo código IBGE da origem: 7 dígitos (com verificador) direto; 6 dígitos (sem o
    verificador, como a origem grava) pelo prefixo único do catálogo oficial; vazio ou desconhecido: None."""
    if not cod or len(cod) > 7:
        return None
    if len(cod) == 7:
        return por7.get(cod)
    return por6.get(cod.zfill(6)) or por7.get(cod.zfill(7))


def digitos(v):
    if v is None:
        return ""
    if isinstance(v, float):
        v = int(round(v))
    if isinstance(v, decimal.Decimal):
        v = int(v)
    if isinstance(v, int):
        return str(v) if v > 0 else ""
    return re.sub(r"\D", "", txt(v) or "")


def _dv_ok(num, pesos_list):
    for pesos in pesos_list:
        n = len(pesos)
        s = sum(int(d) * p for d, p in zip(num[:n], pesos))
        r = s % 11
        dv = 0 if r < 2 else 11 - r
        if dv != int(num[n]):
            return False
    return True


def cpf(v):
    d = digitos(v)
    if not d:
        return None, False
    d = d.zfill(11)
    if len(d) != 11 or d == d[0] * 11:
        return None, True
    ok = _dv_ok(d, [range(10, 1, -1), range(11, 1, -1)])
    return (d, False) if ok else (None, True)


def cnpj(v):
    d = digitos(v)
    if not d:
        return None, False
    d = d.zfill(14)
    if len(d) != 14 or d == d[0] * 14:
        return None, True
    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    ok = _dv_ok(d, [p1, [6] + p1])
    return (d, False) if ok else (None, True)


def data(v):
    """(data, era_sentinela)."""
    if v is None:
        return None, False
    d = v.date() if isinstance(v, datetime.datetime) else v
    if d in SENTINELAS or d.year < 1800:
        return None, True
    return d, False


def momento(v):
    """DATETIME(3): truncado ao milissegundo (o que volta do banco é igual ao que foi gravado)."""
    if v is None:
        return None, False
    d, sent = data(v)
    if sent:
        return None, True
    return v.replace(microsecond=(v.microsecond // 1000) * 1000), False


def telefone(v):
    d = digitos(v)
    if not d:
        return None, False
    if d.startswith("55") and len(d) in (12, 13):
        d = d[2:]
    if d.startswith("0"):
        d = d.lstrip("0")
    if len(d) in (10, 11) and re.fullmatch(r"[1-9][0-9]", d[:2]):
        return (d[:2], d[2:]), False
    return None, True


ADIAR_ENDERECO = "#adiar_endereco"


def cep_origem(v):
    cep = digitos(v)
    return cep.zfill(8) if cep and len(cep) <= 8 else None


def local_com_ddd(v, ddd):
    """C8: número local (8 dígitos fixo, 9 celular começando por 9) sem DDD recebe o DDD dado; senão None."""
    d = digitos(v).lstrip("0")
    if len(d) == 8 or (len(d) == 9 and d[0] == "9"):
        return ddd, d
    return None


def nota_endereco(l):
    """NUMERO é numérico na origem real (como em `_gravar_endereco`): vai por `digitos`, nunca por `txt`."""
    return "Endereço da origem sem município identificado: %s" % ", ".join(
        x for x in (txt(l["ENDERECO"], 150), digitos(l["NUMERO"])[:20] or None, txt(l["COMPL"], 100), txt(l["BAIRRO"], 100),
                    "CEP " + digitos(l["CEP"]) if digitos(l["CEP"]) else None,
                    "IBGE " + digitos(l["IBGE"]) if digitos(l["IBGE"]) else None) if x)


def fmt(v):
    """Forma canônica de um campo na soma de controle. Texto vira os bytes CP1252 (hex): o texto gravado no destino e
    os bytes crus normalizados da origem têm de dar o mesmo resultado."""
    if v is None:
        return ""
    if isinstance(v, (bytes, bytearray)):
        return "b" + bytes(v).hex()
    if isinstance(v, str):
        try:
            return "b" + texto_para_cp1252(v).hex()
        except KeyError:  # fora do CP1252: só pode vir do destino; nunca casa com a origem
            return "u" + v.encode("utf-8").hex()
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, datetime.datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S.") + "%03d" % (v.microsecond // 1000)
    if isinstance(v, datetime.date):
        return v.isoformat()
    return str(v)


def resumo(campos):
    return hashlib.sha256("|".join(fmt(c) for c in campos).encode()).digest()


def login_de(nome):
    return re.sub(r"[\s:]+", ".", (txt(nome) or "").lower()).strip(".")[:60]


def soma(linhas):
    return hashlib.sha256("\n".join(sorted(linhas)).encode()).hexdigest()


def chave_txt(v):
    if isinstance(v, (bytes, bytearray)):
        return cp1252_para_texto(v).rstrip(" ")
    return str(v)


def codigo_estabelecimento(chave):
    """Código do estabelecimento no formato do modelo (ck_estabelecimento_codigo_formato: letra minúscula seguida de 1
    a 9 letras ou dígitos). A chave da origem que já cabe fica igual; senão: minúsculas, só [a-z0-9], prefixo 'e'
    quando não começa por letra, no máximo 10 caracteres (colisão: recusa codigo_duplicado, como antes)."""
    c = re.sub(r"[^a-z0-9]", "", chave.lower())
    if not c[:1].isalpha():
        c = "e" + c
    c = c[:10]
    return c if len(c) >= 2 else (c + "0")


# ---------------- batimento ----------------
class Batimento:
    """Progresso com batimento dentro da tabela (rodada pendencia-quadratica, 2026-11-23): a plataforma só via o
    batimento no início de cada tabela, e a tabela longa ficava dezenas de minutos sem ele (o vigia acusava parada
    falsa). `pulsar` repete a última etapa, com a contagem de linhas processadas da tabela, no máximo a cada
    INTERVALO segundos: custo de uma comparação de relógio por lote e um UPDATE por minuto."""
    INTERVALO = float(os.environ.get("CONECTOR_BATIMENTO_S", "15"))  # tela de carga: batimento de no máximo 15 s

    def __init__(self, progresso):
        self.fn, self.frac, self.etapa, self.ultimo = progresso, 0.0, None, time.monotonic()

    def __call__(self, frac, etapa=None):
        self.frac, self.etapa, self.ultimo = frac, etapa, time.monotonic()
        return self.fn(frac, etapa)

    def pulsar(self, linhas=None):
        if self.etapa is None or time.monotonic() - self.ultimo < self.INTERVALO:
            return False
        self.ultimo = time.monotonic()
        self.fn(self.frac, self.etapa if linhas is None else "%s: %d linhas processadas" % (self.etapa, linhas))
        return True


class PausaPedida(BaseException):
    """Pausa pedida pela plataforma (obra carga-painel): levantada SÓ num ponto seguro, depois de um commit (nenhuma
    linha pela metade) ou antes de uma mudança de estado. BaseException: nenhum `except Exception` da carga a engole."""


class Placar:
    """Contadores ao vivo da carga (`contadores.progresso`, obra carga-painel). Um por execução, no coordenador.

    - Cada commit da carga (Carga._commit) mede a diferença desde o commit anterior: linhas processadas da tabela
      (chaves vistas), gravadas e recusadas (os registros do conector_origem desse commit, só chave principal),
      puladas iguais e pendências de aviso, e as recusas por regra. Só entra o que foi commitado.
    - O gravador (fork, paralelo.py) manda a diferença ao coordenador pelo canal (`_placar_envio`); o coordenador soma.
    - O pedido de pausa fica em memória compartilhada (`multiprocessing.Value`, criada antes do fork): todo gravador
      vê o pedido e para no próximo commit.
    Só contagens e nomes de tabela e de regra (regra 5)."""
    # descartadas_provadas: linhas não copiadas COM prova (FECHADAS: descartada_redundante, descartada_lixo,
    # coberto_pelo_espelho), contadas à parte e fora de recusadas, recusas_por_regra e recusas_por_tabela
    # filtradas (W-2): recusa de gravidade baixa (filtro do mapa com prova, ex.: movimento_sem_lote), também fora de
    # recusadas; 'filtradas_com_prova' = descartadas_provadas + filtradas, por regra em 'filtradas_por_regra'
    CAMPOS = ("processadas", "gravadas", "puladas_iguais", "recusadas", "pendencias_aviso", "descartadas_provadas",
              "filtradas")

    def __init__(self, ao_evento=None):
        import multiprocessing
        self._pausa = multiprocessing.Value("b", 0, lock=False)
        self.ao_evento = ao_evento
        self.contagens, self.nomes, self.por_tabela, self.regras = {}, {}, {}, {}
        self.regras_filtro = {}
        self.feitas, self.em_curso, self._seq = set(), {}, 0
        self.onda = self.ondas = None
        self.recusadas_conciliacao = None
        self.filtradas_conciliacao = None

    # ----- plano e pausa -----
    def planejar(self, contagens, nomes):
        """`contagens`: {tabela da origem: linhas} das tabelas que esta execução carrega; `nomes`: destino de cada."""
        self.contagens.update({t: int(n or 0) for t, n in contagens.items()})
        self.nomes.update(nomes)

    def pedir_pausa(self):
        self._pausa.value = 1

    @property
    def pausa_pedida(self):
        return bool(self._pausa.value)

    def _evento(self, tipo, t):
        if self.ao_evento is not None:
            try:
                self.ao_evento(tipo, t)
            except Exception:  # noqa: BLE001 - o log nunca derruba a carga
                pass

    def inicio(self, t):
        if t in self.feitas or t in self.em_curso:
            return
        self._seq += 1
        self.em_curso[t] = self._seq
        self._evento("inicio", t)

    def fim(self, t, evento=True):
        if t in self.feitas:
            return
        self.em_curso.pop(t, None)
        self.feitas.add(t)
        if evento:
            self._evento("fim", t)

    def somar(self, delta):
        """Soma a diferença de um commit: {"t": {tabela: [processadas, gravadas, puladas, recusadas, avisos,
        descartadas_provadas, filtradas]}, "r": {regra: n}, "f": {regra: n}} (lista mais curta: os campos que faltam
        valem 0; "r" são as recusas que pedem ação, "f" as filtradas com prova)."""
        for t, v in (delta.get("t") or {}).items():
            a = self.por_tabela.setdefault(t, [0] * len(self.CAMPOS))
            if len(a) < len(self.CAMPOS):
                a.extend([0] * (len(self.CAMPOS) - len(a)))
            for i, x in enumerate(v):
                a[i] += int(x)
        for r, n in (delta.get("r") or {}).items():
            self.regras[r] = self.regras.get(r, 0) + int(n)
        for r, n in (delta.get("f") or {}).items():
            self.regras_filtro[r] = self.regras_filtro.get(r, 0) + int(n)

    # ----- leitura -----
    def tabela(self, t):
        return dict(zip(self.CAMPOS, self.por_tabela.get(t) or [0] * len(self.CAMPOS)))

    def linhas_total(self):
        return sum(self.contagens.values())

    def linhas_processadas(self):
        n = 0
        for t, total in self.contagens.items():
            n += total if t in self.feitas else min(total, (self.por_tabela.get(t) or [0])[0])
        return n

    def fracao(self):
        tot = self.linhas_total()
        return self.linhas_processadas() / tot if tot else 0.0

    def json(self):
        tot = [0] * len(self.CAMPOS)
        for v in self.por_tabela.values():
            for i, x in enumerate(v):
                tot[i] += x
        atual = None
        if self.em_curso:  # a tabela em curso com mais linhas por processar (em paralelo, a que mais demora)
            atual = max(self.em_curso, key=lambda t: (self.contagens.get(t, 0) - self.tabela(t)["processadas"],
                                                      -self.em_curso[t]))
        rec_tab = sorted(((self.nomes.get(t, t), v[3]) for t, v in self.por_tabela.items() if v[3]),
                         key=lambda x: (-x[1], x[0]))[:20]
        recusadas = tot[3] if self.recusadas_conciliacao is None else max(tot[3], self.recusadas_conciliacao)
        filtradas = tot[6] if self.filtradas_conciliacao is None else max(tot[6], self.filtradas_conciliacao)
        return {
            "tabela_atual": self.nomes.get(atual, atual) if atual else None,
            "tabela_origem_linhas": self.contagens.get(atual, 0) if atual else 0,
            "tabela_processadas": min(self.contagens.get(atual, 0), self.tabela(atual)["processadas"]) if atual else 0,
            "onda": self.onda, "ondas": self.ondas,
            "tabelas_feitas": len(self.feitas & set(self.contagens)), "tabelas_total": len(self.contagens),
            "linhas_total": self.linhas_total(), "linhas_processadas": self.linhas_processadas(),
            "gravadas": tot[1], "puladas_iguais": tot[2], "recusadas": recusadas, "pendencias_aviso": tot[4],
            "descartadas_provadas": tot[5], "filtradas": filtradas, "filtradas_com_prova": tot[5] + filtradas,
            "recusas_por_regra": dict(sorted(self.regras.items())),
            "filtradas_por_regra": dict(sorted(self.regras_filtro.items())),
            "recusas_por_tabela": [{"tabela": t, "recusadas": n} for t, n in rec_tab],
            "atualizado_em": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        }


# ---------------- carga ----------------
class Carga:
    reprocessar = False  # padrão (continuidade) também para a instância montada sem __init__ (testes)

    def __init__(self, leitor, cr, ctl, eid, imagem_id, progresso=None, pular=None, placar=None):
        self.placar = placar                # contadores ao vivo e pedido de pausa (Placar; None = sem tela)
        self.lt, self.cr, self.ctl, self.eid, self.img = leitor, cr, "`%s`" % ctl, eid, imagem_id
        self.pular = dict(pular or {})      # continuação: {tabela: execução que a concluiu} (continuar.concluidas_propria)
        self.progresso = Batimento(progresso or (lambda pct, etapa: None))
        self.pend = []                      # (tabela, chave, regra, gravidade): todas, para o resumo
        self.pend_repetidas = []            # (tabela, regra, gravidade, detalhe, n): herdadas da cadeia (sem cópia)
        self.pend_dobradas = {}             # (tabela, regra, gravidade, detalhe) -> n: `pend` já dobrada (PEND_MEMORIA)
        self._buf = []                      # pendências ainda não gravadas (vão no próximo commit)
        self._diario = []                   # registros em memória desde o último SAVEPOINT (para desfazer)
        self.origem = {}                    # entidade -> {chave: resumo hex da linha, calculado da origem}
        self.aguardam = {}                  # entidade -> chaves alteradas na origem (ficam para o L9)
        self.vistas = {}                    # tabela -> chaves lidas nesta execução
        self.cont = {"catalogos_criados": 0, "provisorios": 0, "puladas_iguais": 0, "alteradas_aguardam": 0,
                     "recusas_por_restricao": 0}
        self.existente = {}                 # tabela -> {chave: (id_destino, hash, hash_destino, regra, gravidade)}
        self.reprocessar = reprocessar_recusadas()  # recusada já vista volta a ser tentada (CONECTOR_REPROCESSAR_...)
        self._avisos_ant = {}               # tabela -> {chave: {(regra, gravidade)}}: abertas de execuções anteriores
        self._reemitidas = {}               # (tabela, chave, regra) -> vezes: reemitidas, ainda não recalculadas
        self._reemitidas_fim = {}           # idem, das regras que a fase 2 recalcula depois da tabela (CargaMapa)
        self.pre = {}                       # REALTA/RECADATE lidos antes do atendimento
        self.atend_novos = set()            # atendimentos gravados nesta execução
        self.tabelas = []

    # ----- utilidades -----
    def _c(self):
        return self.cr.cursor()

    def _pendencia(self, tab, chave, regra, grav, detalhe=None, recusa=False):
        p = (tab, None if chave is None else str(chave)[:500], regra, grav, detalhe)
        k = (tab, p[1], regra)
        for r in (self._reemitidas, self.__dict__.get("_reemitidas_fim") or {}):
            if r.get(k):  # a linha recalculou a mesma pendência que já foi reemitida: conta uma vez só
                r[k] -= 1
                return
        if agregavel(regra, grav) and (not recusa or regra in FECHADAS):
            if self.__dict__.get("_nova_atual") == (tab, p[1]):
                self._buf.append(Agregada(p))
                return
            if self.__dict__.get("_vista_atual") == (tab, p[1]):
                return  # linha já vista: o aviso está contado onde nasceu
            # fora da linha marcada por `_situacao` (carregador especial): linha a linha, como antes
        if recusa and regra == "pai_pendente":  # decisão 89: a cascata não fica na lista por chave
            self._buf.append(Cascata(p))
            return
        self.pend.append(p)
        self._buf.append(p)

    def _contar_cascata(self):
        """Decisão 89: as pendências da cascata deste commit somam em `pend_dobradas`; as chaves (tabela, chave, regra)
        ficam só até o placar deste commit (`_placar_commit`), que as conta como recusas e não como avisos."""
        cas = [p for p in self._buf if type(p) is Cascata]
        if cas:
            n, ks = self.__dict__.get("_cascata_commit") or (0, set())
            self.__dict__["_cascata_commit"] = (n + len(cas), ks | {(p[0], p[1], p[2]) for p in cas})
            dob = self.__dict__.setdefault("pend_dobradas", {})
            for p in cas:
                k = chave_contagem(self, p[0], p[2], p[3], p[4])
                dob[k] = dob.get(k, 0) + 1
            dobrar_excedentes(self)

    def _commit(self):
        """Pendências e linhas na MESMA transação: uma falha depois deste ponto não perde nenhum motivo."""
        self._gravar_agregadas()
        self._contar_cascata()
        nbuf = len(self._buf)
        if self._buf:
            with self._c() as c:
                c.executemany("INSERT INTO %s.pendencia (execucao_id, tabela_origem, chave_original, regra, gravidade,"
                              " detalhe, criado_em) VALUES (%s, %%s, %%s, %%s, %%s, %%s, %s)" % (self.ctl, int(self.eid), AGORA),
                              self._buf)
            self._buf = []
        self.cr.commit()
        self._placar_commit()
        self._diario = []
        self._dobrar_pend()
        self._devolver_heap(nbuf)
        self._pulsar()
        pl = getattr(self, "placar", None)
        if pl is not None and pl.pausa_pedida and not getattr(self, "_parando", False):
            self._parando = True  # depois do commit: nada pela metade; os commits seguintes (marca) não levantam
            raise PausaPedida()

    def _devolver_heap(self, n):
        """M6: as pendências deste commit já estão no banco e fora da memória (`_buf` vazio, `pend` dobrada passado o
        limite); a cada TRIM_PENDENCIAS soltas no processo (coordenador ou gravador), malloc_trim(0)."""
        s = self.__dict__.get("_trim_soltas", 0) + n
        if s >= TRIM_PENDENCIAS:
            memoria.devolver()
            s = 0
        self.__dict__["_trim_soltas"] = s

    def _gravar_agregadas(self):
        """Decisão 65: as agregáveis do buffer somam na linha agregada da execução (tabela, regra, gravidade, detalhe),
        na mesma transação das linhas, e nas contagens do resumo (`pend_dobradas`). Cada processo (coordenador ou
        gravador) tem as suas linhas agregadas (`_agreg`, fora da diferença do gravador: nenhuma trava disputada entre
        gravadores); `consolidar_agregadas` junta as de mesma chave no fim da carga.
        M6b (R''-3): a linha gravada é sempre por detalhe inteiro (o teto DETALHES_MAX é só da contagem em memória).
        `_agreg` guarda só a linha dos detalhes com nome na contagem (limitado); o detalhe excedente vai a uma linha
        nova por commit, que `consolidar_agregadas` junta pela chave inteira."""
        if not any(type(p) is Agregada for p in self._buf):
            return
        grupos, conta = {}, {}
        resto = []
        for p in self._buf:
            if type(p) is not Agregada:
                resto.append(p)
                continue
            ck = chave_contagem(self, p[0], p[2], p[3], p[4])
            conta[ck] = conta.get(ck, 0) + 1
            g = grupos.setdefault((p[0], p[2], p[3], p[4]), [0, [], ck[3] == p[4]])
            g[0] += 1
            if p[1] is not None and len(g[1]) < AMOSTRA_AGREGADA and p[1] not in g[1]:
                g[1].append(p[1])
        self._buf[:] = resto
        ids = self.__dict__.setdefault("_agreg", {})
        dob = self.__dict__.setdefault("pend_dobradas", {})
        with self._c() as c:
            for k in sorted(grupos, key=lambda x: tuple("" if v is None else str(v) for v in x)):
                n, am, com_nome = grupos[k]
                atual = ids.get(k)
                if atual is None:
                    c.execute("INSERT INTO %s.pendencia (execucao_id, tabela_origem, chave_original, regra, gravidade,"
                              " detalhe, quantidade, amostra, criado_em) VALUES (%s, %%s, %%s, %%s, %%s, %%s, %%s, %%s,"
                              " %s)" % (self.ctl, int(self.eid), AGORA),
                              (k[0], "*%d" % int(self.eid), k[1], k[2], k[3], n, json.dumps(am)))
                    if com_nome:
                        ids[k] = [c.lastrowid, list(am)]
                else:
                    rid, amostra = atual
                    novas = [x for x in am if x not in amostra][:max(0, AMOSTRA_AGREGADA - len(amostra))]
                    amostra.extend(novas)
                    c.execute("UPDATE %s.pendencia SET quantidade=quantidade+%%s, amostra=%%s, alterado_em=%s,"
                              " versao=versao+1 WHERE id=%%s" % (self.ctl, AGORA), (n, json.dumps(amostra), rid))
                    if c.rowcount != 1:  # a linha sumiu (nunca esperado): a contagem não se perde, entra noutra
                        c.execute("INSERT INTO %s.pendencia (execucao_id, tabela_origem, chave_original, regra,"
                                  " gravidade, detalhe, quantidade, amostra, criado_em) VALUES (%s, %%s, %%s, %%s,"
                                  " %%s, %%s, %%s, %%s, %s)" % (self.ctl, int(self.eid), AGORA),
                                  (k[0], "*%d" % int(self.eid), k[1], k[2], k[3], n, json.dumps(amostra)))
                        ids[k] = [c.lastrowid, amostra]
        for k, n in conta.items():
            dob[k] = dob.get(k, 0) + n
        dobrar_excedentes(self)

    def consolidar_agregadas(self):
        """Fim da carga (coordenador): as linhas agregadas da execução com a mesma chave (tabela, regra, gravidade,
        detalhe), uma por processo que gravou, viram uma: a primeira fica com a soma e a amostra juntada (até
        AMOSTRA_AGREGADA), as outras saem. Uma consulta por tabela com agregada (as chaves de `pend_dobradas`), pelo
        ix_pendencia_mesma (tabela, regra, chave '*<execução>'). `_agreg` passa a apontar a linha que ficou (um aviso
        agregável depois daqui soma nela). Devolve o número de linhas removidas."""
        tabs = sorted({k[0] for k in (self.__dict__.get("pend_dobradas") or {}) if agregavel(k[1], k[2])})
        regras = sorted(AGREGADAS)
        grupos = {}
        with self._c() as c:
            for t in tabs:
                c.execute("SELECT id, tabela_origem, regra, gravidade, detalhe, quantidade, amostra FROM %s.pendencia"
                          " WHERE tabela_origem=%%s AND regra IN (%s) AND chave_original=%%s AND execucao_id=%%s"
                          " AND amostra IS NOT NULL ORDER BY id" % (self.ctl, ",".join(["%s"] * len(regras))),
                          [t] + regras + ["*%d" % int(self.eid), int(self.eid)])
                for i, t2, r, g, d, n, am in c.fetchall():
                    grupos.setdefault((t2, r, g, d), []).append((i, int(n), json.loads(am or "[]")))
            fora = 0
            ids = self.__dict__.setdefault("_agreg", {})
            for k, linhas in grupos.items():
                amostra = []
                for _, _, am in linhas:
                    amostra.extend(x for x in am if x not in amostra)
                if not isinstance(k[3], str) or k[3] in (self.__dict__.get("_det_vistos") or {}).get(k[:3], ((),))[0]:
                    ids[k] = [linhas[0][0], amostra[:AMOSTRA_AGREGADA]]  # M6b: só os detalhes com nome (limitado)
                if len(linhas) < 2:
                    continue
                c.execute("UPDATE %s.pendencia SET quantidade=%%s, amostra=%%s, alterado_em=%s, versao=versao+1"
                          " WHERE id=%%s" % (self.ctl, AGORA),
                          (sum(x[1] for x in linhas), json.dumps(amostra[:AMOSTRA_AGREGADA]), linhas[0][0]))
                c.execute("DELETE FROM %s.pendencia WHERE id IN (%s)"
                          % (self.ctl, ",".join(str(int(x[0])) for x in linhas[1:])))
                fora += len(linhas) - 1
        return fora

    def _pend_total(self):
        """Pendências desta execução na memória: a lista mais as já dobradas em contagens."""
        return len(self.pend) + sum((self.__dict__.get("pend_dobradas") or {}).values())

    def _dobrar_pend(self):
        """Depois do commit (as pendências já estão na base de controle e nenhum índice de desfazer está aberto: o
        diário e o buffer acabaram de esvaziar), a lista é dobrada em contagens quando passa do limite. A lista é
        esvaziada no lugar (a mesma lista). No gravador, só a CAUDA dele (acima do tamanho herdado no fork) é dobrada:
        as contagens voltam ao coordenador por `pend_dobradas` (contador rastreado, somado por chave) e a cauda que
        sobra pela diferença da lista. Importação inteira da ProntoCardio, execução 29 (28/11/2026): a tabela das
        respostas do registro clínico (14 M linhas, todas recusadas antes) reemitiu 31,8 M pendências; no gravador,
        que não dobrava, a lista inteira ficou na memória e voltou pelo canal, e a VM foi à troca."""
        base = GRAVADOR_BASE_PEND[0] if EM_GRAVADOR[0] else 0
        if len(self.pend) - base <= pend_memoria():
            return
        d = self.__dict__.setdefault("pend_dobradas", {})
        for p in self.pend[base:]:
            k = chave_contagem(self, p[0], p[2], p[3], p[4] if len(p) > 4 else None)
            d[k] = d.get(k, 0) + 1
        del self.pend[base:]
        dobrar_excedentes(self)

    def _placar_rebase(self):
        """Base do placar no estado atual, sem contar: depois de juntar o estado dos gravadores (paralelo._juntar), que
        já mandaram a diferença deles pelo canal, o próximo commit do coordenador não a conta de novo."""
        normalizar_contagens(self)  # M6b: a escolha dos detalhes com nome sobre as contagens juntadas (soma igual)
        vistas = self.vistas if isinstance(getattr(self, "vistas", None), dict) else {}
        self._pl_base = {"pend": self._pend_total(), "pul": int(self.cont.get("puladas_iguais", 0)),
                         "vistas": {t: len(v) for t, v in vistas.items() if hasattr(v, "__len__")}}

    def _placar_commit(self):
        """Diferença do que este commit gravou (Placar): só chave principal (a vista nesta execução), cada chave
        uma vez pelo estado final; puladas e pendências pela diferença dos contadores desde o commit anterior."""
        n_cas, cas = self.__dict__.pop("_cascata_commit", None) or (0, set())  # decisão 89: só nas contagens
        pl = getattr(self, "placar", None)
        if pl is None:
            return
        b = self.__dict__.get("_pl_base") or {"pend": 0, "pul": 0, "vistas": {}}
        vistas = self.vistas if isinstance(getattr(self, "vistas", None), dict) else {}
        finais, rec_todas = {}, 0
        # recusas que ENTRARAM em self.pend neste commit (a cauda desde a base): a fechada agregada foi ao _buf, e a
        # reemitida não entrou; descontar essas comeria avisos verdadeiros da diferença `pend - base`.
        n_cauda = min(len(self.pend), max(0, self._pend_total() - b["pend"] - n_cas))
        na_pend = {(p[0], p[1], p[2]) for p in self.pend[len(self.pend) - n_cauda:]} if n_cauda else set()
        na_pend |= cas
        for tab, chave, _ in self._diario:
            if (tab, chave) in finais:
                continue
            r = (self.existente.get(tab) or {}).get(chave) if isinstance(self.existente.get(tab), dict) else None
            finais[(tab, chave)] = r
        d, regras, filtro = {}, {}, {}
        for (tab, chave), r in finais.items():
            if r is None:
                continue
            if r[0] is None and r[3] and (tab, None if chave is None else str(chave)[:500], r[3]) in na_pend:
                rec_todas += 1
            vs = vistas.get(tab)
            if hasattr(vs, "tem"):  # X-1 (paralelo.CompactoPartes): a chave do lote (parte em memória ou `ult`)
                if not vs.tem(chave):
                    continue
            elif not isinstance(vs, (set, dict)) or chave not in vs:
                continue
            a = d.setdefault(tab, [0, 0, 0, 0, 0, 0, 0])
            if r[0] is None and r[3] in FECHADAS:  # não copiada com prova: à parte, nunca recusa
                a[5] += 1
                filtro[r[3]] = filtro.get(r[3], 0) + 1
            elif filtrada(r):  # W-2: filtro do mapa com prova (gravidade baixa): fechamento, não recusa
                a[6] += 1
                filtro[r[3]] = filtro.get(r[3], 0) + 1
            elif r[0] is None:
                a[3] += 1
                regras[r[3] or "recusada"] = regras.get(r[3] or "recusada", 0) + 1
            else:
                a[1] += 1
        t = getattr(self, "_tab_atual", None)
        pend, pul = self._pend_total(), int(self.cont.get("puladas_iguais", 0))
        bv = dict(b["vistas"])
        if t is not None:
            a = d.setdefault(t, [0, 0, 0, 0, 0, 0, 0])
            vs = vistas.get(t)
            n = len(vs) if isinstance(vs, (set, dict)) or hasattr(vs, "atual") else bv.get(t, 0)
            a[0] += max(0, n - bv.get(t, 0))
            bv[t] = n
            a[2] += max(0, pul - b["pul"])
            a[4] += max(0, pend - b["pend"] - rec_todas)
        self._pl_base = {"pend": pend, "pul": pul, "vistas": bv}
        d = {k: v for k, v in d.items() if any(v)}
        if not d and not regras and not filtro:
            return
        delta = {"t": d, "r": regras, "f": filtro}
        envio = getattr(self, "_placar_envio", None)
        if envio is not None:
            envio(delta)
        else:
            pl.somar(delta)

    def _entre_tabelas_pausa(self):
        """Entre as tabelas da contagem das pendências herdadas (continuar.repetir_pendencias): com a pausa pedida
        (lida pelo batimento `progresso`), para; nada foi gravado e a próxima continuação refaz a contagem."""
        pl = getattr(self, "placar", None)
        if pl is not None and pl.pausa_pedida:
            raise PausaPedida()

    def _pulsar(self):
        """Batimento dentro da tabela (a cada lote commitado, limitado pelo Batimento.INTERVALO)."""
        pulsar = getattr(getattr(self, "progresso", None), "pulsar", None)
        if pulsar is not None:
            t = getattr(self, "_tab_atual", None)
            pulsar(len(self.vistas.get(t) or ()) if t and isinstance(getattr(self, "vistas", None), dict) else None)

    def _um(self, sql, args=()):
        with self._c() as c:
            c.execute(sql, args)
            r = c.fetchone()
            return r[0] if r else None

    def _todas(self, sql, args=()):
        with self._c() as c:
            c.execute(sql, args)
            return c.fetchall()

    def _existe(self, tabela, coluna, valor):
        """Unicidade conferida pelo próprio banco (mesma collation do índice único: sem acento e sem caixa)."""
        return valor is not None and bool(self._um("SELECT COUNT(*) FROM `%s` WHERE `%s`=%%s" % (tabela, coluna),
                                                   (valor,)))

    def _inserir(self, tabela, valores):
        # `criado_em` declarado (data de gravação da origem, rodada 6) vale; sem valor, o relógio do banco
        cols = [c for c in valores if c != "criado_em"]
        marcas = ["%s"] * len(cols)
        args = [valores[k] for k in cols]
        cols.append("criado_em")
        if valores.get("criado_em") is not None:
            marcas.append("%s")
            args.append(valores["criado_em"])
        else:
            marcas.append(AGORA)
        sql = "INSERT INTO `%s` (%s) VALUES (%s)" % (tabela, ", ".join("`%s`" % c for c in cols), ", ".join(marcas))
        with self._c() as c:
            c.execute(sql, args)
            return c.lastrowid

    def _carregar_existente(self, tab):
        """De-para da tabela (D7: pai gigante no gravador por bloco, `depara_bloco`; senão inteiro em fluxo)."""
        if getattr(self.existente, "depara_bloco", False) and tab != self.__dict__.get("_tab_atual") \
                and self._depara_grande(tab) and self._pai_concluido(tab):
            self.existente[tab] = depara_bloco.DeParaBloco(
                tab, lambda ks: self._depara_ler(tab, ks), lambda: self._depara_inteiro(tab),
                lambda: self._depara_contar(tab))
            return
        self.existente[tab] = self._depara_inteiro(tab)

    def _depara_cur(self):
        return self.cr.cursor() if isinstance(self.cr, pymysql.connections.Connection) else self._c()

    def _depara_grande(self, tab):
        """D7: o conector_origem tem CONECTOR_DEPARA_BLOCO_MIN entradas ou mais da tabela (pelo índice, sem contar
        tudo: a linha de posição mínimo-1). Positivo memorizado no processo (as entradas não diminuem). D10: o negativo
        também, por tabela e mínimo (o pai que um filho lê já terminou; num ciclo em duas fases com o pai ainda
        crescendo, o que muda é só o modo da leitura, inteira, com as mesmas respostas), sem a sonda por recarga."""
        m = depara_bloco.minimo()
        if m <= 0:
            return False
        memo = _DEPARA_GRANDE.setdefault(self.ctl, set())
        if tab in memo:
            return True
        neg = _DEPARA_PEQUENO.setdefault(self.ctl, set())
        if (tab, m) in neg:
            return False
        c = self._depara_cur()
        try:
            c.execute("SELECT 1 FROM %s.conector_origem WHERE tabela_origem=%%s ORDER BY tabela_origem, chave_original"
                      " LIMIT 1 OFFSET %d" % (self.ctl, m - 1), (tab,))
            ok = c.fetchone() is not None
        finally:
            c.close()
        if ok:
            memo.add(tab)
        else:
            neg.add((tab, m))
        return ok

    def _pai_concluido(self, tab):
        """E2 (revisão D11): o pai só vai por bloco com a marca de tabela concluída NESTA execução
        (conector_tabela_concluida, gravada no commit do fim da tabela, `paralelo._fim_onda`; `continuada` também: a
        tabela pulada não muda nesta execução). Concluído, o conector_origem dele não muda mais, e a leitura viva por
        bloco em READ COMMITTED responde o mesmo que a foto da leitura inteira. Sem a marca (pai ainda crescendo, ciclo
        em duas fases, controle sem a tabela da marca): lê inteiro, como antes. Positivo memorizado por execução."""
        eid = getattr(self, "eid", None)
        if eid is None:
            return False
        memo = _DEPARA_CONCLUIDO.setdefault((self.ctl, eid), set())
        if tab in memo:
            return True
        c = self._depara_cur()
        try:
            c.execute("SELECT 1 FROM %s.conector_tabela_concluida WHERE execucao_id=%%s AND tabela_origem=%%s LIMIT 1"
                      % self.ctl, (int(eid), tab))
            ok = c.fetchone() is not None
        except pymysql.err.ProgrammingError:  # controle sem a tabela da marca: inteiro
            ok = False
        finally:
            c.close()
        if ok:
            memo.add(tab)
        return ok

    def _depara_ler(self, tab, chaves):
        """D7: as entradas das chaves pedidas (lote), como a leitura inteira as guardaria."""
        if not chaves:
            return []
        c = self._depara_cur()
        try:
            c.execute("SELECT chave_original, id_destino, hash_linha, hash_destino, regra_recusa, gravidade_recusa"
                      # D10: FORCE INDEX: com mais de eq_range_index_dive_limit (200) valores no IN o otimizador estima
                      # pela estatística (cardinalidade 1 sem ANALYZE) e escolhe a varredura inteira (EXPLAIN: ALL);
                      # forçado, range no índice único com rows = chaves pedidas
                      " FROM %s.conector_origem FORCE INDEX (uq_conector_origem_chave)"
                      " WHERE tabela_origem=%%s AND chave_original IN (%s)"
                      % (self.ctl, ",".join(["%s"] * len(chaves))), [tab] + list(chaves))
            linhas = c.fetchall()
            for k, i, _h, _hd, r, g in linhas:
                self._anotar_pai_pendente(tab, k, i, r, g)
            return [(k, (i, bytes(h), bytes(hd) if hd is not None else None, r, g)) for k, i, h, hd, r, g in linhas]
        finally:
            c.close()

    def _depara_contar(self, tab):
        c = self._depara_cur()
        try:
            c.execute("SELECT COUNT(*) FROM %s.conector_origem WHERE tabela_origem=%%s" % self.ctl, (tab,))
            return int(c.fetchone()[0])
        finally:
            c.close()

    def prefetch_depara(self, tab, chaves):
        """D7: junta as chaves do bloco de linhas antes (uma consulta por lote, não por linha). Só no pai por bloco."""
        d = dict.get(self.existente, tab) if isinstance(self.existente, dict) else None
        if isinstance(d, depara_bloco.DeParaBloco):
            d.prefetch(chaves)

    def _depara_inteiro(self, tab):
        """De-para da tabela, lido em fluxo (cursor sem buffer, em blocos): a leitura inteira de uma vez (`fetchall`)
        punha na memória, ao mesmo tempo, todas as tuplas do driver e o dicionário (32,9 milhões de linhas na tabela de
        auditoria da ProntoCardio, execução 26). Regra e gravidade da recusa: um objeto por valor."""
        d, nomes = DePara(), {None: None}
        c = self.cr.cursor(pymysql.cursors.SSCursor) if isinstance(self.cr, pymysql.connections.Connection) \
            else self._c()
        try:
            c.execute("SELECT chave_original, id_destino, hash_linha, hash_destino, regra_recusa, gravidade_recusa"
                      " FROM %s.conector_origem WHERE tabela_origem=%%s" % self.ctl, (tab,))
            while True:
                bloco = c.fetchmany(50000)
                if not bloco:
                    break
                for k, i, h, hd, r, g in bloco:
                    d[k] = (i, bytes(h), bytes(hd) if hd is not None else None, nomes.setdefault(r, r),
                            nomes.setdefault(g, g))
                    if i is None and r == "pai_pendente":
                        self._anotar_pai_pendente(tab, k, i, r, g)
        finally:
            c.close()
        return d

    def _anotar_pai_pendente(self, tab, k, i, r, g):
        """S14-A1C: a recusa em cascata (`pai_pendente`, gravidade acima da do filtro) LIDA DO BANCO, isto é, de uma
        execução anterior, é a única que `_retentar` tenta de novo. O de-para (`DePara`, `DeParaBloco`) a guarda leve
        (M6: `RESUMO_LEVE`), igual à filha recusada nesta execução; por isso a marca vem da leitura, não do valor. Cada
        chave é retentada uma vez por execução (`_pp_feitas`: a releitura por bloco não a marca de novo). Medido em
        12/12/2026 no controle do ensaio pc14: 1 linha crítica e 1 baixa em todo o conector_origem."""
        if i is None and r == "pai_pendente" and (g or "alta") != GRAVIDADE_FILTRO \
                and k not in self.__dict__.get("_pp_feitas", {}).get(tab, ()):
            self.__dict__.setdefault("_pp_banco", {}).setdefault(tab, set()).add(k)

    def _registrar(self, tab, chave, entidade, id_destino, h, hd=None, recusa=None):
        regra, grav = recusa or (None, None)
        with self._c() as c:
            c.execute("INSERT INTO %s.conector_origem (tabela_origem, chave_original, entidade_destino, id_destino,"
                      " hash_linha, hash_destino, regra_recusa, gravidade_recusa, imagem_id, criado_em)"
                      " VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%%s,%%s,%%s,%s)"
                      " ON DUPLICATE KEY UPDATE entidade_destino=VALUES(entidade_destino),"
                      " id_destino=VALUES(id_destino), hash_linha=VALUES(hash_linha),"
                      " hash_destino=VALUES(hash_destino), regra_recusa=VALUES(regra_recusa),"
                      " gravidade_recusa=VALUES(gravidade_recusa), imagem_id=VALUES(imagem_id), alterado_em=%s,"
                      " versao=versao+1" % (self.ctl, AGORA, AGORA),
                      (tab, chave, entidade, id_destino, h, hd, regra, grav, self.img))
        t = tabela(self.existente, tab, DePara)
        self._diario.append((tab, chave, t.get(chave)))
        t[chave] = (id_destino, h, hd, regra, grav)

    def _recusar(self, tab, chave, entidade, h, regra, grav, detalhe=None):
        self._pendencia(tab, chave, regra, grav, detalhe, recusa=True)
        self._registrar(tab, chave, entidade, None, h, recusa=(regra, grav))

    def _linha_nova(self, tab, chave, entidade, h, fazer):
        """Grava uma linha nova (todas as inserções dela) sob SAVEPOINT. Restrição violada no destino: desfaz só esta
        linha (banco, memória e pendências) e a recusa com o código do erro, sem valor. Devolve o retorno de `fazer`
        ou None."""
        marca = (len(self._diario), len(self.pend), len(self._buf), dict(self.cont))
        with self._c() as c:
            c.execute("SAVEPOINT linha_conector")
        try:
            return fazer()
        except pymysql.err.MySQLError as e:
            cod = e.args[0] if e.args and isinstance(e.args[0], int) else None
            if cod not in ERROS_LINHA:
                raise
            with self._c() as c:
                c.execute("ROLLBACK TO SAVEPOINT linha_conector")
            for t, k, ant in reversed(self._diario[marca[0]:]):
                if ant is None:
                    self.existente[t].pop(k, None)
                else:
                    self.existente[t][k] = ant
            del self._diario[marca[0]:]
            del self.pend[marca[1]:]
            del self._buf[marca[2]:]
            self.cont = marca[3]
            self.cont["recusas_por_restricao"] += 1
            self._recusar(tab, chave, entidade, h, "restricao_destino_%d" % cod, "critica", detalhe_erro(e))
            return None

    def _de_para(self, tab, chave):
        """id de destino da linha `chave` de `tab` já carregada: (id ou None, existe_registro)."""
        r = self.existente.get(tab, {}).get(str(chave))
        return (r[0], True) if r else (None, False)

    def _linhas(self, tab):
        m = MAPA[tab]
        disponiveis = {c["nome"] for c in self.lt.colunas(tab)}
        faltam = [c for c in m["colunas"] if c not in disponiveis]
        if faltam:
            raise ErroCarga("tabela %s sem as colunas do mapa: %s" % (tab, ", ".join(faltam)))
        # extras (M14): lidas quando a origem as tem, fora do hash (o hash é sempre o de m["colunas"])
        cols = list(m["colunas"]) + [c for c in m.get("extras", ()) if c in disponiveis and c not in m["colunas"]]
        pk = self.lt.chave_primaria(tab)
        inteira = pk == [m["chave"]] and next(c for c in self.lt.colunas(tab) if c["nome"] == m["chave"])[
            "codigo_tipo"] in (7, 8, 16)
        if inteira:
            for ini, fim in self.lt.faixas(tab, m["chave"]):
                nomes, it = self.lt.ler_faixa(tab, m["chave"], ini, fim, colunas=cols)
                for t in it:
                    yield dict(zip(nomes, t))
        else:
            nomes, it = self.lt.ler_tudo(tab, colunas=cols)
            i = nomes.index(m["chave"])  # sem chave inteira: ordem fixa pela chave (decisões de duplicidade estáveis)
            for t in sorted(it, key=lambda t: bytes(t[i]) if isinstance(t[i], (bytes, bytearray)) else str(t[i]).encode()):
                yield dict(zip(nomes, t))

    # Pendências que só existem enquanto o estado vale (recalculadas a cada execução) ou que registram um fato da
    # execução que as gerou: nunca reemitidas para a linha que não foi reprocessada.
    # S8-F: `destino_retirado_pela_condicao` também é fato da execução que retirou o destino (exec 84: 4.618 reais e
    # 20.094 reemitidas da linha igual).
    # S9-B: `conflito_possivel_mapa_alterado` é o conflito da execução cujo mapa mudou sem a lista do resumo anterior.
    NAO_REEMITIR = frozenset(("alteracao_aguarda_sincronizar", "conflito_origem_venceu",
                              "mescla_conflito_origem_guardada", "destino_retirado_pela_condicao",
                              "conflito_possivel_mapa_alterado"))
    # S8-F (refaz a DSO-C2): as regras que a conciliação refaz a cada execução (continuar.CONCILIACAO_PROPRIA, aqui por
    # extenso: continuar importa este módulo) só são reemitidas pela linha ALTERADA na origem e não regravada (Importar:
    # vai para `aguardam`, fora da busca de edição da conciliação, e sem a reemissão a edição real no destino seria
    # dada como resolvida). A linha igual é conferida de novo pela conciliação: reemitir era eco (exec 86, GECTRVMM: 0
    # edições na conciliação e 31 `edicao_no_destino` reemitidas da exec 85).
    SO_ALTERADA = frozenset(("apagada_aguarda_sincronizar", "edicao_no_destino"))

    def _reemitir_avisos(self, tab, chave, ja=None, recusada=False, alterada=False):
        """L10: linha da origem que esta execução NÃO reprocessa (igual; ou alterada no Importar, que não regrava)
        mantém as pendências abertas da execução anterior (ex.: segredo_aguarda_cofre, vigencia_sem_fonte): são
        copiadas para esta execução, para o relatório não as dar como resolvidas só porque a linha foi pulada.
        `ja`: regra já reemitida pela recusa. `recusada`: a linha pulada é uma recusada (nada foi gravado): nenhuma
        fase desta execução a recalcula, então a reemitida não entra na janela das reemitidas (`_reemitidas` e, dela,
        `_reemitidas_fim`). Execuções 29 e 30 da ProntoCardio (28/11/2026): 14 M respostas recusadas guardavam uma
        entrada cada na janela da fase 2, que voltava inteira do gravador ao coordenador e levou a VM à troca."""
        if tab not in self._avisos_ant:
            self._avisos_ant[tab] = self._ler_avisos_anteriores(tab)
        ck = str(chave)[:500]
        for r, g in sorted(self._avisos_ant[tab].get(ck, ())):
            if r in self.NAO_REEMITIR or r == ja or (r in self.SO_ALTERADA and not alterada):
                continue
            if agregavel(r, g):  # decisão 65: o agregável antigo fica aberto onde nasceu (nunca resolvido)
                continue
            p = (tab, ck, r, g, None)
            self.pend.append(p)
            self._buf.append(p)
            if not recusada:
                self._reemitidas[(tab, ck, r)] = self._reemitidas.get((tab, ck, r), 0) + 1

    # recusas-fase3 (R3b): lote da leitura em fluxo das pendências anteriores (batimento entre os lotes)
    LOTE_AVISOS_ANT = 50000

    def _desde_avisos(self, tab):
        """Primeira execução cujas pendências abertas de `tab` ainda valem para a reemissão: a última anterior que
        CARREGOU a tabela inteira (marca `carregada` em conector_tabela_concluida), inclusive ela. Ela já reemitiu
        todas as abertas das anteriores (a linha pulada reemite; a reprocessada recalcula); as posteriores que pararam
        no meio da tabela entram pela faixa (execução > ela). Sem marca (execução anterior à marca): 0, a cadeia
        inteira, como antes. Importações 29 e 30 da ProntoCardio: a releitura de toda a cadeia examinava 260 M linhas
        por tabela grande (21 min)."""
        try:
            with self._c() as c:
                c.execute("SELECT MAX(execucao_id) FROM %s.conector_tabela_concluida WHERE tabela_origem=%%s"
                          " AND origem='carregada' AND execucao_id<%%s" % self.ctl, (tab, int(self.eid)))
                r = c.fetchall()
        except pymysql.err.ProgrammingError:  # controle sem a tabela da marca (versão antiga): a cadeia inteira
            return 0
        return int(r[0][0]) if r and r[0] and r[0][0] is not None else 0

    def _c_fluxo(self):
        """Cursor sem buffer (as linhas chegam em fluxo, sem levar o resultado inteiro à memória). A conexão falsa dos
        testes, ou o `_c` trocado, usa o cursor de sempre."""
        if "_c" in self.__dict__ or not isinstance(getattr(self, "cr", None), pymysql.connections.Connection):
            return self._c()
        return self.cr.cursor(pymysql.cursors.SSCursor)

    def _rotulo_destino(self, tab):
        """Nome do destino de `tab` para a etapa na tela (nunca o nome da origem)."""
        r = self.__dict__.get("_rotulo_tab")
        if r and r[0] == tab:
            return r[1]
        return (MAPA.get(tab) or {}).get("entidade") or "a tabela em carga"

    def _etapa_leitura(self, tab, n, forcar=False):
        """Etapa na tela durante a leitura das pendências anteriores, com batimento (no máximo a cada
        Batimento.INTERVALO). Não troca a etapa guardada: o próximo batimento da carga volta à dela."""
        b = getattr(self, "progresso", None)
        texto = "lendo as pendências anteriores de %s (%d linhas)" % (self._rotulo_destino(tab), n)
        if not isinstance(b, Batimento):
            # gravador paralelo (paralelo._gravador): sem Batimento, a etapa vai ao coordenador pelo canal, que a
            # mostra no Batimento dele e volta à etapa da onda (`_etapa_envio(None)`)
            envio = getattr(self, "_etapa_envio", None)
            if envio is None:
                return False
            agora = time.monotonic()
            if not forcar and agora - self.__dict__.get("_etapa_ultimo", 0.0) < Batimento.INTERVALO:
                return False
            self._etapa_ultimo = agora
            envio(texto)
            return True
        if not forcar and time.monotonic() - b.ultimo < b.INTERVALO:
            return False
        b.ultimo = time.monotonic()
        b.fn(b.frac, texto)
        return True

    def _ler_avisos_anteriores(self, tab):
        """{chave: frozenset((regra, gravidade))} das pendências abertas de `tab` desde `_desde_avisos` (recusas-fase3,
        R3b). Lidas em fluxo (sem GROUP BY: o conjunto por chave já tira a repetição, com a chave exata, como o BINARY
        de antes), com a etapa "lendo as pendências anteriores" e o batimento entre os lotes. A faixa de execuções deixa
        o otimizador escolher entre o índice da tabela (ix_pendencia_mesma) e o da execução (ix_pendencia_execucao)."""
        desde = self._desde_avisos(tab)
        av, n = {}, 0
        mostrou = self._etapa_leitura(tab, 0, forcar=True)
        with self._c_fluxo() as c:
            c.execute("SELECT chave_original, regra, gravidade FROM %s.pendencia WHERE tabela_origem=%%s"
                      " AND situacao='aberta' AND execucao_id>=%%s AND execucao_id<%%s AND chave_original IS NOT NULL"
                      " AND amostra IS NULL AND chave_original<>'*'" % self.ctl, (tab, int(desde), int(self.eid)))
            lote = getattr(c, "fetchmany", None)
            while True:
                rs = lote(self.LOTE_AVISOS_ANT) if lote else c.fetchall()
                for k, r, g in rs:
                    av.setdefault(k, set()).add((r, g))
                n += len(rs)
                if rs and lote:
                    mostrou = self._etapa_leitura(tab, n) or mostrou
                if not lote or not rs:
                    break
        iguais = {}  # poucas combinações de (regra, gravidade): um objeto só para cada uma (6,2 milhões de chaves)
        for k, s in av.items():
            f = frozenset(s)
            av[k] = iguais.setdefault(f, f)
        b = getattr(self, "progresso", None)
        if mostrou and isinstance(b, Batimento) and b.etapa is not None:
            b.fn(b.frac, b.etapa)  # a tela volta à etapa da carga
        elif mostrou and getattr(self, "_etapa_envio", None) is not None:
            self._etapa_envio(None)  # gravador paralelo: o coordenador volta à etapa da onda
        return av

    def _situacao(self, tab, chave, h):
        """'nova', 'igual' ou 'alterada', contra o estado guardado. Linha já vista e recusada: reemite a regra da
        recusa (todo recusado tem regra no resumo de toda execução). Alterada: pendência, e nada é regravado."""
        self.vistas.setdefault(tab, set()).add(chave)
        ant = self.existente.get(tab, {}).get(chave)
        self._nova_atual, self._vista_atual = _marcas_linha(tab, chave, ant)
        if ant is None:
            return "nova", None
        if self._retentar(tab, ant, chave) or self._cobertura_desfeita(tab, chave, ant):
            return "nova", None
        ja = None
        if ant[0] is None and not MAPA.get(tab, {}).get("sem_destino") and ant[3] not in FECHADAS:
            ja = ant[3] or "recusa_sem_regra_registrada"
            self._pendencia(tab, chave, ja, ant[4] or "alta", recusa=True)
        alterada = not (ant[1] == h or e_leve(ant))  # vai para `aguardam` (a conciliação não a confere)
        self._reemitir_avisos(tab, chave, ja, recusada=ant[0] is None, alterada=alterada)  # no Importar a linha já vista nunca é regravada
        # M6b (R''-2): a filha leve (recusa em cascata, sem o resumo verdadeiro) é a mesma recusa, reemitida acima:
        # nunca "alterada" nem alteracao_aguarda_sincronizar (chave repetida, gravador que renasce, execução seguinte)
        if ant[1] == h or e_leve(ant):
            self.cont["puladas_iguais"] += 1
            return "igual", ant
        self.cont["alteradas_aguardam"] += 1
        self._pendencia(tab, chave, "alteracao_aguarda_sincronizar", "baixa")
        return "alterada", ant

    def _cobertura_desfeita(self, tab, chave, ant):
        """recusas-fase3 (corretor do R2c): `coberto_pelo_espelho` depende do espelho do cliente, não da origem. Se a
        semente DESTA execução não cobre mais a chave (ex.: ressemeadura que apagou os preços da edição), a linha é
        reaberta e passa de novo pela carga, que a recusa com a regra da semente (nunca fica como descarte provado).
        Sem a semente nesta execução, nada muda."""
        if ant[0] is not None or ant[3] != COBERTO_PELO_ESPELHO or not self.__dict__.get("_semente_rodou"):
            return False
        if chave in self.__dict__.get("_cobertos_espelho", {}).get(tab, ()):
            return False
        self.cont["cobertas_reabertas"] = self.cont.get("cobertas_reabertas", 0) + 1
        return True

    def _retentar(self, tab, ant, chave=None):
        """Recusada já vista que esta passada tenta de novo (reprocessar_recusadas): id_destino nulo COM regra de recusa
        (a linha sem destino por natureza nunca é recusa). Gravando, nenhuma pendência dela se repete nesta execução, e
        a antiga fica resolvida (relatorio.resolver); recusada de novo, a pendência é a recalculada agora."""
        pp = self.__dict__.get("_pp_banco", {}).get(tab)
        if ant[0] is None and ant[3] == "pai_pendente" and not self.reprocessar and pp and chave in pp \
                and (ant[4] or "alta") != GRAVIDADE_FILTRO and not MAPA.get(tab, {}).get("sem_destino"):
            pp.discard(chave)
            self.__dict__.setdefault("_pp_feitas", {}).setdefault(tab, set()).add(chave)
            # S14-A1 (lote_tiss_conta FCCTAEXT_FCTISSLOTEPROT, aberta desde a exec 62): a linha recusada só porque o pai
            # estava recusado não muda na origem quando o pai entra; com o hash igual ela era pulada para sempre. É
            # tentada de novo (o pai gravado liga; ainda recusado, volta a pai_pendente). A cascata de pai FILTRADO
            # com prova (gravidade baixa, ex.: milhões de movimento_sem_lote) não muda sem mudar a origem do pai: fica.
            # A filha leve (M6b: recusada NESTA execução, chave repetida ou gravador que renasce) é a mesma recusa: só
            # a lida do banco (`_anotar_pai_pendente`) é retentada, uma vez por execução (S14-A1C).
            self.cont["pai_pendente_retentadas"] = self.cont.get("pai_pendente_retentadas", 0) + 1
            return True
        if not (self.reprocessar and ant[0] is None and ant[3]) or MAPA.get(tab, {}).get("sem_destino") \
                or ant[3] in FECHADAS:  # recusas-fase3: a linha fechada como lixo não é retentada
            return False
        self.cont["recusadas_reprocessadas"] = self.cont.get("recusadas_reprocessadas", 0) + 1
        return True

    def _ciclo(self, tab, linha):
        m = MAPA[tab]
        chave = chave_txt(linha[m["chave"]])
        h = bytes.fromhex(hash_linha([linha[c] for c in m["colunas"]]))
        sit, ant = self._situacao(tab, chave, h)
        return chave, h, sit, ant

    def _ja_carregada(self, ent, chave, sit, ant):
        """Linha aceita numa execução anterior: entra na soma da origem com o resumo do que foi gravado (a conversão
        já foi provada quando a linha entrou); alterada na origem fica fora da soma, à espera do L9."""
        if sit == "alterada":
            self.aguardam.setdefault(ent, set()).add(chave)
        else:
            tabela(self.origem, ent, ResumoOrigem)[chave] = ant[2].hex() if ant[2] is not None else "sem_resumo_gravado"

    def _resumir(self, ent, chave, *campos):
        hd = resumo(campos)
        tabela(self.origem, ent, ResumoOrigem)[chave] = hd.hex()
        return hd

    # ----- catálogos -----
    def _catalogo(self, tabela, codigo, valores):
        cid = self._um("SELECT id FROM `%s` WHERE codigo=%%s" % tabela, (codigo,))
        if cid:
            return cid
        self.cont["catalogos_criados"] += 1
        return self._inserir(tabela, dict(codigo=codigo, **valores))

    def _preparar_catalogos(self):
        self.sexo = {}
        for sig, (cod, desc) in SEXOS.items():
            sid = self._um("SELECT id FROM sexo WHERE sigla=%s", (sig,))
            self.sexo[sig] = sid or self._catalogo("sexo", cod, {"descricao": desc, "sigla": sig})
        self.tipo = {}
        for tabela, itens in TIPOS_PROPRIOS.items():
            for cod, desc in itens:
                self.tipo[(tabela, cod)] = self._catalogo(tabela, cod, {"descricao": desc})
        with self._c() as c:
            c.execute("SELECT codigo_tiss, id FROM carater_atendimento_tiss")
            self.carater = {k: i for k, i in c.fetchall()}
            c.execute("SELECT codigo_ibge, id FROM municipio_ibge")
            self.municipio = {k: i for k, i in c.fetchall()}
        # C8: o código do município na origem vem com 6 dígitos (sem o dígito verificador do IBGE; agregado na cópia
        # real: 46.931 de 47.024 endereços com 6 dígitos, nenhum com 7). Os 6 primeiros dígitos identificam o
        # município no catálogo oficial (o 7º é verificador); só entra o prefixo que aponta para um município só.
        seis = {}
        for k, i in self.municipio.items():
            if k and len(k) == 7:
                seis.setdefault(k[:6], set()).add(i)
        self.municipio6 = {k: next(iter(v)) for k, v in seis.items() if len(v) == 1}
        self.municipio_cod = {i: k for k, i in self.municipio.items()}
        if not self.carater:
            self._pendencia("ATCABECATEND", None, "catalogo_oficial_ausente_carater_tiss", "critica")
        if not self.municipio:
            self._pendencia("RICADPAC", None, "catalogo_oficial_ausente_municipio_ibge", "alta")
        self._commit()

    # ----- entidades -----
    def _tipo_empresa(self, linhas):
        for l in linhas:
            chave, h, sit, ant = self._ciclo("TBTPEMP", l)
            if sit == "nova":
                self._registrar("TBTPEMP", chave, "tipo_empresa", None, h)
            tabela(self.origem, "tipo_empresa", ResumoOrigem)[chave] = ""
        self._commit()

    def _estabelecimentos(self, linhas):
        for l in linhas:
            chave, h, sit, ant = self._ciclo("TBHOSPIT", l)
            if sit != "nova":
                if ant[0] is not None:
                    self._ja_carregada("estabelecimento", chave, sit, ant)
                continue
            razao = txt(l["NOME"], 150) or txt(l["NOME_HOT"], 150)
            if not razao:
                self._recusar("TBHOSPIT", chave, "estabelecimento", h, "nome_ausente", "critica"); continue
            codigo = codigo_estabelecimento(chave)
            if codigo != chave:
                self._pendencia("TBHOSPIT", chave, "codigo_derivado", "baixa")
            if self._existe("estabelecimento", "codigo", codigo):
                self._recusar("TBHOSPIT", chave, "estabelecimento", h, "codigo_duplicado", "critica"); continue
            doc, ruim = cnpj(l["CGC"])
            if ruim:
                self._pendencia("TBHOSPIT", chave, "cnpj_invalido", "media")
            if self._existe("estabelecimento", "cnpj", doc):
                self._pendencia("TBHOSPIT", chave, "cnpj_duplicado", "alta"); doc = None
            cnes = digitos(l["CNES"]); cnes = cnes.zfill(7) if cnes and len(cnes) <= 7 else None
            if self._existe("estabelecimento", "codigo_cnes", cnes):
                self._pendencia("TBHOSPIT", chave, "cnes_duplicado", "alta"); cnes = None
            cep = digitos(l["CEP"]); cep = cep.zfill(8) if cep and len(cep) <= 8 else None
            inicio, sent = data(l["DTINI"])
            if sent:
                self._pendencia("TBHOSPIT", chave, "data_sentinela", "baixa")
            num = digitos(l["NUMERO"])[:10] or None
            v = dict(codigo=codigo, nome_fantasia=txt(l["NOME_HOT"], 150) or razao, razao_social=razao,
                     cnpj=doc, codigo_cnes=cnes, cep=cep, logradouro=txt(l["ENDERECO"], 150),
                     numero=num, complemento=txt(l["COMPL"], 100), bairro_nome=txt(l["BAI"], 100),
                     telefone=txt(l["FONE"], 20), email=txt(l["EMAIL"], 254), inicio_atividade=inicio,
                     origem="migracao")
            razao_b = bruto(l["NOME"], 150) or bruto(l["NOME_HOT"], 150)
            hd = resumo((codigo, doc, cnes, cep, razao_b, bruto(l["NOME_HOT"], 150) or razao_b,
                         bruto(l["ENDERECO"], 150), bruto(l["BAI"], 100), num, inicio))

            def gravar():
                self._registrar("TBHOSPIT", chave, "estabelecimento", self._inserir("estabelecimento", v), h, hd)
                return True
            if self._linha_nova("TBHOSPIT", chave, "estabelecimento", h, gravar):
                tabela(self.origem, "estabelecimento", ResumoOrigem)[chave] = hd.hex()
        self._commit()

    def _usuarios(self, linhas):
        agora = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
        for l in linhas:
            chave, h, sit, ant = self._ciclo("TBUSERS", l)
            if sit != "nova":
                if ant[0] is not None:
                    self._ja_carregada("usuario", chave, sit, ant)
                continue  # recusada antes: segue recusada (a regra foi reemitida; o Sincronizar reavalia)
            login = login_de(l["NOME"])
            nome = txt(l["NOMEC"], 150) or txt(l["NOME"], 150)
            if not login and not txt(l["NOMEC"]) and not txt(l["CPF"]):  # recusas-fase3: sem login, nome nem documento
                self._recusar("TBUSERS", chave, "usuario", h, DESCARTADA_LIXO, "baixa"); continue
            if not login or not nome:
                self._recusar("TBUSERS", chave, "usuario", h, "login_ausente", "alta"); continue
            if self._existe("usuario", "login", login):  # 'JOÃO' = 'joao' na collation do índice único
                self._recusar("TBUSERS", chave, "usuario", h, "login_duplicado", "alta"); continue
            doc, ruim = cpf(l["CPF"])
            if ruim:
                self._pendencia("TBUSERS", chave, "cpf_invalido", "media")
            if self._existe("usuario", "cpf", doc):
                self._pendencia("TBUSERS", chave, "cpf_duplicado", "alta"); doc = None
            if not doc:
                self._pendencia("TBUSERS", chave, "usuario_sem_cpf", "media")
            bloq = (txt(l["BLOQUEADO"]) or "").upper() == "S"
            situacao = "bloqueado" if bloq else ("inativo" if (txt(l["STATUS"]) or "").upper() == "I" else "ativo")
            nasc, sent = data(l["DT_NASC"])
            if sent:
                self._pendencia("TBUSERS", chave, "data_sentinela", "baixa")
            email = txt(l["E_MAIL"], 254)
            v = dict(login=login, nome=nome, cpf=doc, dispensa_cpf=doc is None, tipo_conta="pessoa",
                     situacao=situacao, bloqueado_em=agora if bloq else None, data_nascimento=nasc,
                     email=email if email and "@" in email else None, exige_troca_senha=True, origem="migracao")
            hd = resumo((login, doc, situacao, bruto(l["NOMEC"], 150) or bruto(l["NOME"], 150), nasc))
            if self._linha_nova("TBUSERS", chave, "usuario", h, lambda: self._registrar(
                    "TBUSERS", chave, "usuario", self._inserir("usuario", v), h, hd) or True):
                tabela(self.origem, "usuario", ResumoOrigem)[chave] = hd.hex()
        self._commit()

    def _pacientes(self, linhas):
        self._enderecos_adiados = []
        pronts = {r[0] for r in self._todas("SELECT numero_prontuario FROM paciente")}
        cpfs = {r[0] for r in self._todas("SELECT cpf FROM pessoa_fisica WHERE cpf IS NOT NULL")}
        estab = self._estab_principal()
        n = 0
        for l in linhas:
            n += 1
            if n % 1000 == 0:
                self._commit()
            chave, h, sit, ant = self._ciclo("RICADPAC", l)
            if sit != "nova":
                if ant[0] is not None:
                    self._ja_carregada("paciente", chave, sit, ant)
                    self._subs_ja_carregadas(chave, l, somar=sit == "igual", h=h)
                continue
            nome = txt(l["NOME"], 150)
            pront = l["PRONT"] if isinstance(l["PRONT"], int) and l["PRONT"] > 0 else None
            regra = None if nome else "nome_ausente"
            regra = regra or (None if pront else "prontuario_ausente")
            regra = regra or ("prontuario_duplicado" if pront in pronts else None)
            if regra:
                self._recusar("RICADPAC", chave, "paciente", h, regra, "critica"); continue
            doc, ruim = cpf(l["CPF"])
            if ruim:
                self._pendencia("RICADPAC", chave, "cpf_invalido", "media")
            if doc and doc in cpfs:
                self._pendencia("RICADPAC", chave, "cpf_duplicado", "alta"); doc = None
            nasc, sent = data(l["NASC"])
            if sent:
                self._pendencia("RICADPAC", chave, "data_sentinela", "baixa")
            obito, s2 = data(l["DTOBITO"])
            if s2:
                self._pendencia("RICADPAC", chave, "data_sentinela", "baixa")
            if obito and nasc and obito < nasc:
                self._pendencia("RICADPAC", chave, "obito_antes_nascimento", "alta"); obito = None
            situacao = "obito" if obito else ("inativo" if (txt(l["ATIVO"]) or "S").upper() == "N" else "ativo")
            cns = digitos(l["CNS"])
            if cns and len(cns) != 15:
                self._pendencia("RICADPAC", chave, "cns_invalido", "baixa"); cns = ""
            sexo = (txt(l["SEXO"]) or "").upper()
            pf = dict(nome=nome, cpf=doc, cns=cns or None, data_nascimento=nasc, sexo_id=self.sexo.get(sexo),
                      nome_mae=txt(l["MAE"], 150), nome_pai=txt(l["PAI"], 150), falecida=bool(obito),
                      data_obito=obito, origem="migracao")
            hd = resumo((pront, nasc, doc, situacao, bruto(l["NOME"], 150), bruto(l["MAE"], 150), cns or None, obito))
            subs = []

            def gravar():
                pfid = self._inserir("pessoa_fisica", pf)
                pid = self._inserir("paciente", dict(pessoa_fisica_id=pfid, numero_prontuario=pront, situacao=situacao,
                                                     falecido=bool(obito), nome_mae=pf["nome_mae"],
                                                     cadastro_estabelecimento_id=estab, origem="migracao"))
                self._registrar("RICADPAC", chave, "paciente", pid, h, hd)
                subs.extend(self._sub_paciente(chave, l, pfid, h))
                return True
            if self._linha_nova("RICADPAC", chave, "paciente", h, gravar):
                tabela(self.origem, "paciente", ResumoOrigem)[chave] = hd.hex()
                for ent, k, v in subs:
                    if ent == ADIAR_ENDERECO:
                        self._enderecos_adiados.append(v)
                        continue
                    tabela(self.origem, ent, ResumoOrigem)[k] = v
                pronts.add(pront)
                if doc:
                    cpfs.add(doc)
        self._commit()
        self._resolver_enderecos()

    SUBS = (("IDENT", "documento", "documento_pessoa"), ("ENDERECO", "endereco", "endereco_pessoa"),
            ("FONE", "telefone_residencial", "telefone_pessoa"), ("CELULAR", "telefone_celular", "telefone_pessoa"))

    @staticmethod
    def _presente(col, v):
        """C8: a subentidade existe na origem. Telefone só com dígitos: a máscara vazia da origem (só pontuação e
        espaço; 33.158 de 33.161 telefones "inválidos" na cópia real, agregado) não é telefone, e não gera recusa."""
        # recusas-fase3: telefone só de zeros (com ou sem máscara) é a máscara vazia, como a sem dígito
        return bool(digitos(v).strip("0")) if col in ("FONE", "CELULAR") else bool(txt(v))

    AGUARDA_EVIDENCIA = "endereco_aguarda_evidencia"

    def _refazer_sub(self, chave, l, h, col, sub, ant):
        """Subentidade do paciente já gravado que esta passada refaz pelas regras atuais: a recusada, com
        CONECTOR_REPROCESSAR_RECUSADAS (ex.: as correções do C8 chegam ao cliente já carregado), e o endereço que ficou
        à espera da evidência do CEP numa execução interrompida antes de resolvê-lo (registro provisório
        `endereco_aguarda_evidencia`, ou sem registro nenhum)."""
        if sub == "endereco" and (ant is None or ant[0] is None and ant[3] == self.AGUARDA_EVIDENCIA):
            return True
        return bool(self.reprocessar and ant is not None and ant[0] is None and ant[3] and ant[3] not in FECHADAS)

    def _subs_ja_carregadas(self, chave, l, somar=True, h=None):
        """Paciente já carregado: reemite a regra das subentidades recusadas e os avisos abertos das gravadas (L10:
        município estimado, DDD do outro telefone continuam pendentes) e, se igual, põe as subentidades que a linha
        da origem produz na soma, com o resumo gravado; a recusada (com reprocessar) e o endereço que aguardava a
        evidência são refeitos pelas regras atuais. Alterado (fora da soma): só a reemissão."""
        for col, sub, ent in self.SUBS:
            k = "%s/%s" % (chave, sub)
            ant = self.existente.get("RICADPAC", {}).get(k)
            if ant is not None and ant[0] is not None:
                # S8-FC: paciente alterado no Importar (`pais_fora` na conciliação: a subentidade dele não é conferida)
                # reemite a edição real do endereço/telefone; o igual é conferido de novo (reemitir seria eco)
                self._reemitir_avisos("RICADPAC", k, alterada=not somar)
            if not somar:
                if ant is not None and ant[0] is None and ant[3] not in FECHADAS:
                    self._pendencia("RICADPAC", k, ant[3] or "recusa_sem_regra_registrada", ant[4] or "baixa")
                continue
            if not self._presente(col, l[col]):
                if h is not None and self.reprocessar and ant is not None and ant[0] is None and ant[3] \
                        and ant[3] not in (DESCARTADA_LIXO, self.AGUARDA_EVIDENCIA):  # recusas-fase3: a subentidade
                    self._pendencia("RICADPAC", k, DESCARTADA_LIXO, "baixa", recusa=True)  # recusada que deixou de
                    self._registrar("RICADPAC", k, ent, None, h, recusa=(DESCARTADA_LIXO, "baixa"))  # existir fecha
                continue
            if h is not None and self._refazer_sub(chave, l, h, col, sub, ant):
                self._refazer(chave, l, h, sub, ent, k)
                continue
            if ant is None:
                v = "sem_registro"
            elif ant[0] is None:
                v = RECUSADO
                if ant[3] not in FECHADAS:
                    self._pendencia("RICADPAC", k, ant[3] or "recusa_sem_regra_registrada", ant[4] or "baixa")
            else:
                v = ant[2].hex() if ant[2] is not None else "sem_resumo_gravado"
            tabela(self.origem, ent, ResumoOrigem)[k] = v

    def _refazer(self, chave, l, h, sub, ent, k):
        """Refaz uma subentidade do paciente já gravado, sob o SAVEPOINT dela, ligada à pessoa do paciente e na
        sequência seguinte; restrição do destino recusa só ela."""
        pid = self.existente["RICADPAC"][chave][0]
        pfid = self._todas("SELECT pessoa_fisica_id FROM paciente WHERE id=%s", (pid,))[0][0]
        seq = 0
        if sub.startswith("telefone_"):
            seq = self._todas("SELECT COALESCE(MAX(sequencia), 0) FROM telefone_pessoa WHERE pessoa_fisica_id=%s",
                              (pfid,))[0][0] or 0
        self.cont["recusadas_reprocessadas"] = self.cont.get("recusadas_reprocessadas", 0) + 1
        out = []

        def fazer():
            out[:] = self._sub_paciente(chave, l, pfid, h, so={sub}, seq=int(seq))
            return True
        if not self._linha_nova("RICADPAC", k, ent, h, fazer):
            tabela(self.origem, ent, ResumoOrigem)[k] = RECUSADO
            return
        for e, kk, v in out:
            if e == ADIAR_ENDERECO:
                self._enderecos_adiados = getattr(self, "_enderecos_adiados", [])
                self._enderecos_adiados.append(v)
            else:
                tabela(self.origem, e, ResumoOrigem)[kk] = v

    def _sub_paciente(self, chave, l, pfid, h, so=None, seq=0):
        """Documento, endereço e telefones da pessoa (dentro do SAVEPOINT do paciente). Devolve as linhas da soma da
        origem: (entidade, chave, resumo ou RECUSADO). `so`: só essas subentidades (refeitas), telefones a partir
        da sequência `seq`."""
        out = []

        def sub(nome, ent, idd, campos, recusa=None):
            k = "%s/%s" % (chave, nome)
            if recusa:
                self._recusar("RICADPAC", k, ent, h, *recusa)
                out.append((ent, k, RECUSADO))
            else:
                hd = resumo(campos)
                self._registrar("RICADPAC", k, ent, idd, h, hd)
                out.append((ent, k, hd.hex()))
        ident = txt(l["IDENT"], 40)
        if ident and (so is None or "documento" in so):
            did = self._inserir("documento_pessoa", dict(
                pessoa_fisica_id=pfid, sequencia=1, numero=ident,
                tipo_documento_identificacao_id=self.tipo[("tipo_documento_identificacao", "rg")], principal=True,
                origem="migracao"))
            sub("documento", "documento_pessoa", did, (bruto(l["IDENT"], 40),))
        notas = []
        if txt(l["ENDERECO"]) and (so is None or "endereco" in so):
            cep = cep_origem(l["CEP"])
            ibge = digitos(l["IBGE"])
            mun = municipio_ibge(ibge, self.municipio, getattr(self, "municipio6", {}))
            if cep and not mun:
                # C8 (ADR 0007, 18): município estimado pelo CEP com a evidência dos endereços já gravados no cliente;
                # a evidência depende dos outros pacientes, então o endereço é resolvido no fim (_resolver_enderecos)
                # registro provisório: interrompida a execução antes do fim, a próxima passada resolve o endereço
                # (_subs_ja_carregadas), em vez de perdê-lo em silêncio
                self._registrar("RICADPAC", "%s/endereco" % chave, "endereco_pessoa", None, h,
                                recusa=(self.AGUARDA_EVIDENCIA, "baixa"))
                out.append((ADIAR_ENDERECO, "%s/endereco" % chave, (chave, l, pfid, h)))
            elif not cep and mun:
                # S14-B2 (decisão N?, precedente da 72): sem CEP na origem e com o município pelo IBGE, o endereço
                # migrado grava sem CEP (CHECK só do migrado, 03_CAD/99zy) com o aviso; nunca um CEP presumido
                self._gravar_endereco(chave, l, pfid, h, None, mun, ibge, sub)
                self._pendencia("RICADPAC", "%s/endereco" % chave, "cep_nao_informado", "media")
            elif not cep:
                sub("endereco", "endereco_pessoa", None, None, ("endereco_sem_cep_ou_municipio", "media"))
                notas.append(nota_endereco(l))
            else:
                self._gravar_endereco(chave, l, pfid, h, cep, mun, ibge, sub)
        lidos = {}
        for col, nome, _ in self.SUBS[2:]:
            if self._presente(col, l[col]):
                lidos[col] = telefone(l[col])
        # C8 (ADR 0007, 18): número local de 8 ou 9 dígitos sem DDD: o DDD do outro telefone válido da mesma linha
        ddd_linha = next((t[0] for t, ruim in lidos.values() if t and not ruim), None)
        for col, nome, _ in self.SUBS[2:]:
            if col not in lidos or so is not None and nome not in so:
                continue
            tel, ruim = lidos[col]
            estimado = False
            if (ruim or not tel) and ddd_linha:
                tel = local_com_ddd(l[col], ddd_linha)
                estimado = tel is not None
            if ruim and not estimado or not tel:
                # recusas-fase3: o número não reconhecido fica como nota na observação da pessoa (a prova de não
                # perda) e a subentidade fecha como lixo
                sub(nome, "telefone_pessoa", None, None, (DESCARTADA_LIXO, "baixa"))
                notas.append("Telefone da origem não reconhecido (%s): %s" % (col, txt(l[col], 40)))
                continue
            if estimado:
                self._pendencia("RICADPAC", "%s/%s" % (chave, nome), "telefone_ddd_do_outro_telefone", "baixa")
            seq += 1
            tipo = nome.split("_", 1)[1]
            tid = self._inserir("telefone_pessoa", dict(
                pessoa_fisica_id=pfid, sequencia=seq, ddi="55", ddd=tel[0], numero=tel[1],
                tipo_telefone_id=self.tipo[("tipo_telefone", tipo)], principal=seq == 1, origem="migracao"))
            sub(nome, "telefone_pessoa", tid, (tel[0], tel[1]))
        if notas:
            self._anotar_pessoa(pfid, notas)
        return out

    def _gravar_endereco(self, chave, l, pfid, h, cep, mun, ibge, sub):
        num = digitos(l["NUMERO"])[:10] or None
        eid = self._inserir("endereco_pessoa", dict(
            pessoa_fisica_id=pfid, sequencia=1, tipo_endereco_id=self.tipo[("tipo_endereco", "residencial")],
            logradouro=txt(l["ENDERECO"], 150), cep=cep, municipio_ibge_id=mun, numero=num,
            sem_numero=not num, complemento=txt(l["COMPL"], 100), bairro_nome=txt(l["BAIRRO"], 100),
            principal=True, origem="migracao"))
        # o resumo leva o código do catálogo (7 dígitos), o mesmo que a conferência lê do destino
        ibge = getattr(self, "municipio_cod", {}).get(mun, ibge)
        sub("endereco", "endereco_pessoa", eid, (bruto(l["ENDERECO"], 150), cep, ibge, num,
                                                 bruto(l["COMPL"], 100), bruto(l["BAIRRO"], 100)))

    def _anotar_pessoa(self, pfid, notas):
        """ADR 0006 (nada perdido): o que a origem tinha e não virou subentidade fica na observação da pessoa."""
        with self._c() as c:  # idempotente: a nota já anotada (passada de reprocesso) não se repete
            for n in notas:
                c.execute("UPDATE pessoa_fisica SET observacao=CONCAT_WS('\\n', observacao, %s) WHERE id=%s"
                          " AND (observacao IS NULL OR LOCATE(%s, observacao)=0)", (n, pfid, n))

    MIN_EVIDENCIA_FAIXA = 3  # endereços (não estimados) da faixa de 5 dígitos, todos do mesmo município

    def _evidencia_cep(self):
        """(CEP -> município, faixa de 5 dígitos -> município) dos endereços do cliente, só onde a evidência aponta
        para um município só. Calculada UMA vez, no fim da carga dos pacientes, e nunca com os endereços que o próprio
        conector estimou (pendência municipio_estimado_* em qualquer execução): estimativa não é evidência, e o
        resultado não depende da ordem dos lotes. A faixa exige MIN_EVIDENCIA_FAIXA endereços."""
        por_cep, por_faixa = {}, {}
        for cep, mun, n in self._todas(
                "SELECT e.cep, e.municipio_ibge_id, COUNT(*) FROM endereco_pessoa e"
                " WHERE e.cep IS NOT NULL AND e.municipio_ibge_id IS NOT NULL AND e.id NOT IN ("
                "SELECT o.id_destino FROM {0}.conector_origem o JOIN {0}.pendencia p"
                " ON p.tabela_origem=o.tabela_origem AND p.chave_original=o.chave_original"
                " WHERE o.tabela_origem='RICADPAC' AND o.id_destino IS NOT NULL AND p.regra IN"
                " ('municipio_estimado_pelo_cep', 'municipio_estimado_pela_faixa_do_cep'))"
                " GROUP BY e.cep, e.municipio_ibge_id".format(self.ctl)):
            por_cep.setdefault(cep, set()).add(mun)
            f = por_faixa.setdefault(cep[:5], {})
            f[mun] = f.get(mun, 0) + int(n)
        return ({k: next(iter(v)) for k, v in por_cep.items() if len(v) == 1},
                {k: next(iter(v)) for k, v in por_faixa.items()
                 if len(v) == 1 and sum(v.values()) >= self.MIN_EVIDENCIA_FAIXA})

    def _resolver_enderecos(self):
        """C8 (ADR 0007, 18): endereço com CEP e sem município do catálogo. Município pela evidência do cliente: o
        único do mesmo CEP (pendência baixa `municipio_estimado_pelo_cep`) ou o único da faixa de 5 dígitos
        (`municipio_estimado_pela_faixa_do_cep`). Sem evidência: recusa `endereco_sem_cep_ou_municipio` e o endereço
        como veio fica na observação da pessoa (ADR 0006).
        recusas-fase3: ANTES da evidência, o município pelo CEP na base de CEP da própria origem (leitura só da origem;
        CEP com mais de um código: ignorado), pendência baixa `municipio_pelo_cep_da_base_do_hospital`."""
        adiados, self._enderecos_adiados = getattr(self, "_enderecos_adiados", []), []
        if not adiados:
            return
        por_cep, por_faixa = self._evidencia_cep()
        base_cep = self._cep_base_origem({cep_origem(l["CEP"]) for _, l, _, _ in adiados} - {None})
        for chave, l, pfid, h in adiados:
            cep = cep_origem(l["CEP"])
            k = "%s/endereco" % chave
            ibge = digitos(l["IBGE"])
            mun, regra = None, None
            if cep and cep in base_cep:
                mun = municipio_ibge(base_cep[cep], self.municipio, self.municipio6)
                if mun is not None:
                    ibge, regra = base_cep[cep], MUNICIPIO_PELA_BASE_CEP
            if mun is None:
                mun, regra = por_cep.get(cep), "municipio_estimado_pelo_cep"
            if mun is None and cep:
                mun, regra = por_faixa.get(cep[:5]), "municipio_estimado_pela_faixa_do_cep"
            feitos = []

            def sub(nome, ent, idd, campos, recusa=None):
                if recusa:
                    self._recusar("RICADPAC", k, ent, h, *recusa)
                    feitos.append(RECUSADO)
                else:
                    hd = resumo(campos)
                    self._registrar("RICADPAC", k, ent, idd, h, hd)
                    feitos.append(hd.hex())
            if mun is None:
                sub("endereco", "endereco_pessoa", None, None, ("endereco_sem_cep_ou_municipio", "media"))
                self._anotar_pessoa(pfid, [nota_endereco(l)])
            else:
                def fazer(mun=mun, regra=regra, ibge=ibge):
                    self._gravar_endereco(chave, l, pfid, h, cep, mun, ibge, sub)
                    self._pendencia("RICADPAC", k, regra, "baixa")
                    return True
                if not self._linha_nova("RICADPAC", k, "endereco_pessoa", h, fazer):
                    feitos[:] = [RECUSADO]
            tabela(self.origem, "endereco_pessoa", ResumoOrigem)[k] = feitos[-1] if feitos else RECUSADO
        self._commit()

    BASE_CEP_ORIGEM = "TBSUSCEP"  # base de CEP da origem (catálogo da origem: só lido, nunca carregado)

    def _cep_base_origem(self, ceps):
        """recusas-fase3: {CEP: código IBGE} da base de CEP da própria origem, só para os `ceps` pedidos (a base tem
        perto de 900 mil linhas: lida em fluxo, guardado só o que interessa). CEP com mais de um código: fora. Tabela
        ou colunas ausentes: vazio (segue o caminho da evidência)."""
        tab, lt = self.BASE_CEP_ORIGEM, getattr(self, "lt", None)
        if not ceps or lt is None or tab not in set(lt.tabelas()):
            return {}
        nomes_col = [c["nome"] for c in self.lt.colunas(tab)]
        col_cep = "CEP" if "CEP" in nomes_col else None
        col_ibge = next((x for x in ("IBGE", "COD_IBGE", "CODIGO_IBGE", "CD_IBGE") if x in nomes_col), None) or \
            next((x for x in nomes_col if "IBGE" in x), None)
        if not col_cep or not col_ibge:
            return {}
        achados, amb = {}, set()
        nomes, it = self.lt.ler_tudo(tab, colunas=[col_cep, col_ibge])
        ic, ii = nomes.index(col_cep), nomes.index(col_ibge)
        for r in it:
            cep = cep_origem(r[ic])
            if cep not in ceps:
                continue
            cod = digitos(r[ii])
            if not cod or set(cod) == {"0"}:
                continue
            if cep in achados and achados[cep] != cod:
                amb.add(cep)
            achados.setdefault(cep, cod)
        return {k: v for k, v in achados.items() if k not in amb}

    def _estab_principal(self):
        """O estabelecimento do atendimento: o de menor código entre os carregados da origem (a origem medida tem
        um só; com mais de um, pendência para o de-para por unidade, que entra no L5)."""
        ids = [(k, v[0]) for k, v in self.existente.get("TBHOSPIT", {}).items() if v[0]]
        if len(ids) > 1 and not getattr(self, "_avisou_estab", False):
            self._avisou_estab = True
            self._pendencia("TBHOSPIT", None, "varios_estabelecimentos_atendimento_no_principal", "baixa")
        if not ids:
            return None
        return sorted(ids, key=lambda kv: (len(kv[0]), kv[0]))[0][1]

    def _pre(self, tab, linhas):
        """REALTA e RECADATE: lidos antes do atendimento (o desfecho entra junto com o atendimento)."""
        self.pre[tab] = [(chave_txt(l[MAPA[tab]["chave"]]), l, bytes.fromhex(
            hash_linha([l[c] for c in MAPA[tab]["colunas"]]))) for l in linhas]

    # J-9: tabela da origem cujo principal no mapa NÃO é a entidade do provisório (TBCBOPRO carrega a inscrição no
    # conselho, o provisório é um profissional): o provisório fica sob chave própria `<chave>/<entidade>` (padrão das
    # secundárias), e a chave da linha fica livre para a linha real (antes: a inscrição real via a chave ocupada pelo
    # profissional, ficava 'alterada' para sempre e não era gravada; execução 48: 452 de 2.095)
    PROVISORIO_CHAVE_PROPRIA = {"TBCBOPRO": "profissional"}

    def _chave_provisorio(self, tab, chave):
        ent = self.PROVISORIO_CHAVE_PROPRIA.get(tab)
        return "%s/%s" % (chave, ent) if ent else chave

    def _provisorio(self, tab, chave, criar):
        k = self._chave_provisorio(tab, chave)
        idd, existe = self._de_para(tab, k)
        if existe:
            return idd
        if k != chave:  # provisório de antes da J-9, ainda sob a chave da linha (hash zero: a linha real nunca o tem)
            r = self.existente.get(tab, {}).get(str(chave))
            if r and r[0] is not None and r[1] == HASH_ZERO:
                return r[0]
        idd = criar()
        self.cont["provisorios"] += 1
        self._pendencia(tab, k, "cadastro_provisorio_a_completar", "baixa")
        self._registrar(tab, k, tab == "TBCONVEN" and "fonte_pagadora" or "profissional", idd, HASH_ZERO)
        return idd

    def _fonte(self, conv):
        chave = str(conv)
        return self._provisorio("TBCONVEN", chave, lambda: self._inserir("fonte_pagadora", dict(
            codigo=("origem-%s" % chave)[:30], nome="Fonte pagadora %s da origem (a completar)" % chave, tipo="outro",
            origem="migracao")))

    def _profissional(self, cbo):
        chave = str(cbo) if cbo else "nao_informado"

        def criar():
            pf = self._inserir("pessoa_fisica", dict(nome="Profissional %s da origem (a completar)" % chave,
                                                     origem="migracao"))
            return self._inserir("profissional", dict(pessoa_fisica_id=pf, tipo="assistencial", origem="migracao"))
        return self._provisorio("TBCBOPRO", chave, criar)

    def _atendimentos(self, linhas):
        # alta: REALTA -> RECADATE -> atendimento
        ficha_atend = {k: l["ID_ATCABECATEND"] for k, l, _ in self.pre.get("RECADATE", [])}
        altas = {}
        for k, l, _ in self.pre.get("REALTA", []):
            at = ficha_atend.get(k)
            if at is not None and l["DATA_HORA"] is not None:
                altas[str(at)] = max(altas.get(str(at), l["DATA_HORA"]), l["DATA_HORA"])
        estab = self._estab_principal()
        numeros = {r[0] for r in self._todas("SELECT numero FROM atendimento WHERE estabelecimento_id=%s", (estab,))} \
            if estab else set()
        categoria = {}
        n = 0
        for l in linhas:
            n += 1
            if n % 1000 == 0:
                self._commit()
            chave, h, sit, ant = self._ciclo("ATCABECATEND", l)
            if sit != "nova":
                if ant[0] is not None:
                    self._ja_carregada("atendimento", chave, sit, ant)
                continue
            numero = str(l["COD_ATENDIMENTO"])[:20] if l["COD_ATENDIMENTO"] is not None else None
            pac_chave = str(l["ID_RICADPAC"])
            pac, pac_existe = self._de_para("RICADPAC", pac_chave)
            tp = (txt(l["TP_ATENDIMENTO"]) or "").upper()
            car, car_pend = carater_do_atendimento(l["CARATER_ATEND"])
            entrada, s0 = momento(l["DATA_HORA_ENTRADA"])
            entrada_presumida = False
            if entrada is None and s0 and l.get("DATA_HORA_INCLUSAO") is not None:
                entrada, _ = momento(l["DATA_HORA_INCLUSAO"])  # recusas-fase3: entrada sentinela, a inclusão vale
                entrada_presumida = entrada is not None
            regra = None
            if not estab:
                regra = ("estabelecimento_ausente", "critica")
            elif not pac:
                regra = ("pai_pendente" if pac_existe else "paciente_inexistente", "critica")
            elif not numero or numero in numeros:
                regra = ("numero_duplicado" if numero else "numero_ausente", "critica")
            elif tp not in CATEGORIAS:
                regra = ("categoria_desconhecida", "alta")
            elif car is not None and car not in self.carater:
                regra = ("catalogo_oficial_ausente_carater_tiss", "critica")
            elif entrada is None:  # depois de momento(): sentinela (1899-12-30, ano < 1800) também não serve
                regra = ("entrada_sentinela" if s0 else "entrada_ausente", "critica")
            if regra:
                self._recusar("ATCABECATEND", chave, "atendimento", h, *regra); continue
            if entrada_presumida:
                self._pendencia("ATCABECATEND", chave, "entrada_presumida_pela_inclusao", "media")
            if car_pend:
                self._pendencia("ATCABECATEND", chave, car_pend,
                                "baixa" if car_pend == "carater_nao_informado" else "media")
            saida, s1 = momento(l["DATA_HORA_SAIDA_EFETIVA"])
            if saida and saida < entrada:
                self._pendencia("ATCABECATEND", chave, "saida_antes_entrada", "media"); saida = None
            alta, s2 = momento(l["DATA_HORA_ALTA_MEDICA"] or altas.get(chave))
            if alta and alta < entrada:
                self._pendencia("ATCABECATEND", chave, "alta_antes_entrada", "media"); alta = None
            if s1 or s2:
                self._pendencia("ATCABECATEND", chave, "data_sentinela", "baixa")
            desfecho = None
            if (txt(l["ATIVO"]) or "S").upper() == "N":
                situacao = "cancelado"
            elif saida:
                situacao = "encerrado"
                desfecho = "alta" if (chave in altas or alta) else "administrativo"
                if desfecho == "administrativo":
                    self._pendencia("ATCABECATEND", chave, "desfecho_nao_informado", "baixa")
            else:
                situacao = "aberto"
            hd = resumo((numero, pac_chave, entrada, saida, alta, situacao, desfecho))

            def gravar():
                if tp not in categoria:
                    cod, desc = CATEGORIAS[tp]
                    categoria[tp] = self._catalogo("categoria_atendimento", cod, {"descricao": desc, "tipo_base": cod})
                v = dict(estabelecimento_id=estab, numero=numero, paciente_id=pac,
                         categoria_atendimento_id=categoria[tp], carater_atendimento_tiss_id=self.carater[car] if car else None,
                         fonte_pagadora_id=self._fonte(l["ID_TBCONVEN"]),
                         profissional_id=self._profissional(l["ID_TBCBOPRO_ATENDIMENTO"]), entrada_em=entrada,
                         saida_em=saida, alta_medica_em=alta, situacao=situacao, desfecho=desfecho, origem="migracao")
                self._registrar("ATCABECATEND", chave, "atendimento", self._inserir("atendimento", v), h, hd)
                return True
            cat_antes = dict(categoria)
            if self._linha_nova("ATCABECATEND", chave, "atendimento", h, gravar):
                tabela(self.origem, "atendimento", ResumoOrigem)[chave] = hd.hex()
                numeros.add(numero)
                self.atend_novos.add(chave)
            else:
                categoria.clear(); categoria.update(cat_antes)
        self._commit()
        # fichas (RECADATE) e altas (REALTA) ligadas ao atendimento de destino
        com_atend = []  # M14: fichas com atendimento gravado (novas, iguais e alteradas): a cobertura do par vem delas
        for tab, pai_de in (("RECADATE", lambda k, l: str(l["ID_ATCABECATEND"])),
                            ("REALTA", lambda k, l: str(ficha_atend.get(k)) if k in ficha_atend else None)):
            ent = ENT_FILHA[tab]
            for k, l, h in self.pre.get(tab, []):
                sit, ant = self._situacao(tab, k, h)
                if sit != "nova":
                    if ant[0] is not None:
                        self._ja_carregada(ent, k, sit, ant)
                        if self._cobertura_da_ficha(tab, sit):
                            com_atend.append((k, l, h, ant[0]))
                    continue
                pai = pai_de(k, l)
                aid, existe = self._de_para("ATCABECATEND", pai) if pai else (None, False)
                if aid is None:
                    self._recusar(tab, k, "atendimento", h, "pai_pendente" if existe else "atendimento_inexistente",
                                  "alta")
                    continue
                if tab == "REALTA" and pai not in self.atend_novos:
                    # a alta muda o atendimento já carregado (alta_medica_em, desfecho): só o Sincronizar (L9) aplica
                    self._recusar(tab, k, "atendimento", h, "alta_de_atendimento_ja_carregado_aguarda_sincronizar",
                                  "baixa")
                    continue
                hd = resumo((pai,))
                self._registrar(tab, k, "atendimento", aid, h, hd)
                tabela(self.origem, ent, ResumoOrigem)[k] = hd.hex()
                if tab == "RECADATE":
                    com_atend.append((k, l, h, aid))
        self._commit()
        self._coberturas(com_atend)
        self._commit()

    # ----- M14 (recusas fase 2, R18): cobertura do par (paciente, fonte pagadora) pela ficha do atendimento -----
    @staticmethod
    def _cobertura_da_ficha(tab, sit):
        """Ficha já carregada que garante a cobertura do par (M14). A ALTERADA (outra ficha na origem, à espera do
        Sincronizar) também: a cobertura nasce do atendimento que está gravado (`ant[0]`), e o registro
        `<REG>/cobertura_paciente` dela existe; sem ele, `_cobertura_por_fazer` ficava verdadeiro para sempre e a
        continuação nunca mais pulava o grupo do atendimento (corretor do C1)."""
        return tab == "RECADATE" and sit in ("igual", "alterada")

    def _cobertura_por_fazer(self):
        """Ficha já carregada sem o registro `<REG>/cobertura_paciente` (carga anterior ao M14): o grupo do atendimento
        não pode ser pulado na continuação, senão a cobertura nunca nasce."""
        ex = self.existente.get("RECADATE", {})
        feitas = {k.split("/", 1)[0] for k in ex if k.endswith("/cobertura_paciente")}
        return any(v[0] is not None and "/" not in k and k not in feitas for k, v in ex.items())

    def _coberturas(self, fichas):
        """M14 (R18; contrato do P0). Cada ficha (RECADATE) com atendimento gravado garante a cobertura do par
        (paciente do atendimento, fonte pagadora do convênio da ficha) e liga o atendimento a ela:
        - cobertura_paciente: ADOTA a existente do par (a do vínculo paciente-convênio ou a de outra ficha), nunca pela
          carteira; sem nenhuma, cria com origem 'migracao', titular (o titular da origem completa depois),
          vigencia_inicio = o menor atendimento do par (sem data válida: a data da carga, com `valor_presumido`),
          ultimo_uso_em = o maior, numero_carteira = a matrícula da ficha mais recente e situação 'vencida' quando o
          último atendimento passou de COBERTURA_ANTIGA_DIAS. A adotada sem carteira recebe a do par; carteira da ficha
          diferente da cobertura fica na cobertura do atendimento, com `carteira_divergente` (baixa);
        - cobertura_atendimento: uma por (atendimento, fonte), com a carteira da PRÓPRIA ficha (nenhuma carteira se
          perde) e o titular da cobertura quando já houver (`ligar_titular_cobertura`);
        - registro `<REG>/cobertura_paciente` e `<REG>/cobertura_atendimento` no conector_origem da ficha, com o hash
          dela: é o pai de `ref:RECADATE/cobertura_paciente`. Ficha sem convênio ou sem paciente: recusa visível.
        Só contagens saem daqui."""
        if not fichas:
            return
        if int(self._um("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME"
                        " IN ('cobertura_paciente','cobertura_atendimento')") or 0) < 2:
            return
        ex = tabela(self.existente, "RECADATE", DePara)

        def por_fazer(k):
            out = []
            for dt in ("cobertura_paciente", "cobertura_atendimento"):
                e = ex.get("%s/%s" % (k, dt))
                if e is None or (e[0] is None and self.reprocessar and e[3]):
                    out.append(dt)
            return out
        if not any(por_fazer(f[0]) for f in fichas):
            return
        for c in ("coberturas_criadas", "coberturas_adotadas", "coberturas_vencidas", "carteiras_divergentes",
                  "cobertura_atendimento_criadas", "cobertura_atendimento_adotadas"):
            self.cont.setdefault(c, 0)
        pac, aids = {}, sorted({f[3] for f in fichas})
        for i in range(0, len(aids), 5000):
            b = aids[i:i + 5000]
            pac.update({a: p for a, p in self._todas("SELECT id, paciente_id FROM atendimento WHERE id IN (%s)"
                                                      % ",".join(["%s"] * len(b)), b)})
        grupos, par_da = {}, {}
        for k, l, _h, aid in fichas:  # o grupo do par usa TODAS as fichas (novas e já carregadas)
            conv, p = l.get("CONV"), pac.get(aid)
            conv = None if conv is None else (chave_txt(conv).strip() or None)
            if conv is None or p is None:
                continue
            par_da[k] = (p, conv)
            d, _s = data(l.get("DT_ATE"))
            g = grupos.setdefault((p, conv), {"min": None, "max": None, "cart": None, "ordem": None})
            if d is not None:
                g["min"] = d if g["min"] is None else min(g["min"], d)
                g["max"] = d if g["max"] is None else max(g["max"], d)
            cart = txt(l.get("MATRICULA"), 30)
            o = (d or datetime.date.min, int(k) if k.isdigit() else 0, k)
            if cart and (g["ordem"] is None or o > g["ordem"]):
                g["cart"], g["ordem"] = cart, o
        cobs = {}  # (paciente, fonte) -> [[id, carteira]]: adoção pelo par
        for i, p, f, cart in self._todas("SELECT id, paciente_id, fonte_pagadora_id, numero_carteira FROM"
                                         " cobertura_paciente WHERE excluido_em IS NULL ORDER BY id"):
            cobs.setdefault((p, f), []).append([i, cart])
        cat, ordem_at = {}, {}
        for i, a, f, o in self._todas("SELECT id, atendimento_id, fonte_pagadora_id, ordem FROM cobertura_atendimento"):
            cat[(a, f)] = i
            ordem_at[a] = max(ordem_at.get(a, 0), int(o))
        hoje = datetime.date.today()
        try:
            antiga = int(os.environ.get("CONECTOR_COBERTURA_ANTIGA_DIAS") or COBERTURA_ANTIGA_DIAS)
        except ValueError:
            antiga = COBERTURA_ANTIGA_DIAS
        titular = self._titular_da_cobertura()
        ids_par, n = {}, 0
        for k, l, h, aid in fichas:
            faltam = por_fazer(k)
            if not faltam:
                continue
            n += 1
            if n % 1000 == 0:
                self._commit()
            kc, ka = k + "/cobertura_paciente", k + "/cobertura_atendimento"
            par = par_da.get(k)
            if par is None:
                regra = "cobertura_sem_convenio" if pac.get(aid) is not None else "cobertura_sem_paciente"
                for kk, dt in ((kc, "cobertura_paciente"), (ka, "cobertura_atendimento")):
                    if dt in faltam:
                        self._recusar("RECADATE", kk, dt, h, regra, "media")
                continue
            g, fonte = grupos[par], self._fonte(par[1])
            pf = (par[0], fonte)
            cid = ids_par.get(pf)
            if cid is None:
                cid = self._linha_nova("RECADATE", kc, "cobertura_paciente", h,
                                       lambda: self._cobertura_do_par(kc, pf, g, cobs, hoje, antiga))
                if cid is None:  # recusada pelo destino (regra no registro de kc): o atendimento fica sem cobertura
                    if "cobertura_atendimento" in faltam:
                        self._recusar("RECADATE", ka, "cobertura_atendimento", h, "pai_pendente", "alta")
                    continue
                ids_par[pf] = cid
            if "cobertura_paciente" in faltam or ex.get(kc, (None,))[0] != cid:
                self._registrar("RECADATE", kc, "cobertura_paciente", cid, h)
            cart = txt(l.get("MATRICULA"), 30)
            cc = next((x[1] for x in cobs.get(pf, ()) if x[0] == cid), None)
            if cart and cc and cart != cc:
                self.cont["carteiras_divergentes"] += 1
                self._pendencia("RECADATE", kc, "carteira_divergente", "baixa")
            if "cobertura_atendimento" not in faltam:
                continue

            def gravar_ca(aid=aid, fonte=fonte, cid=cid, cart=cart, ka=ka, h=h):
                ida = cat.get((aid, fonte))
                if ida is not None:  # a mesma fonte já está no atendimento: adota e completa o que falta
                    with self._c() as c:
                        c.execute("UPDATE cobertura_atendimento SET cobertura_paciente_id=COALESCE(cobertura_paciente_id,"
                                  " %%s), numero_carteira=COALESCE(numero_carteira, %%s), alterado_em=%s,"
                                  " versao=versao+1 WHERE id=%%s AND (cobertura_paciente_id IS NULL OR"
                                  " (numero_carteira IS NULL AND %%s IS NOT NULL))" % AGORA, (cid, cart, ida, cart))
                    self.cont["cobertura_atendimento_adotadas"] += 1
                else:
                    o = ordem_at.get(aid, 0) + 1
                    ida = self._inserir("cobertura_atendimento", dict(
                        atendimento_id=aid, ordem=o, fonte_pagadora_id=fonte, cobertura_paciente_id=cid,
                        numero_carteira=cart, titular_cobertura_id=titular(cid)))
                    cat[(aid, fonte)], ordem_at[aid] = ida, o
                    self.cont["cobertura_atendimento_criadas"] += 1
                self._registrar("RECADATE", ka, "cobertura_atendimento", ida, h)
                return ida
            self._linha_nova("RECADATE", ka, "cobertura_atendimento", h, gravar_ca)
        self._commit()
        with self._c() as c:
            self.cont["cobertura_atendimento_titular_ligado"] = ligar_titular_cobertura(c)

    def _titular_da_cobertura(self):
        """id do titular (titular_cobertura é um por cobertura) ou None; sem a tabela, sempre None."""
        if not int(self._um("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND"
                            " TABLE_NAME='titular_cobertura'") or 0):
            return lambda cid: None
        return lambda cid: self._um("SELECT MIN(id) FROM titular_cobertura WHERE cobertura_paciente_id=%s", (cid,))

    def _cobertura_do_par(self, kc, pf, g, cobs, hoje, antiga):
        """A cobertura do par `pf` = (paciente, fonte): adotada (a da carteira do par, se houver mais de uma) ou criada
        pelo contrato do M14. Devolve o id."""
        lst = cobs.get(pf)
        if lst:
            esc = next((x for x in lst if g["cart"] and x[1] == g["cart"]), lst[0])
            if esc[1] is None and g["cart"]:
                with self._c() as c:
                    c.execute("UPDATE cobertura_paciente SET numero_carteira=%%s, alterado_em=%s, versao=versao+1"
                              " WHERE id=%%s AND numero_carteira IS NULL" % AGORA, (g["cart"], esc[0]))
                esc[1] = g["cart"]
            self.cont["coberturas_adotadas"] += 1
            return esc[0]
        vig = g["min"]
        if vig is None:  # sem atendimento datado: vigente desde a carga, à vista
            vig = hoje
            self._nova_atual = ("RECADATE", str(kc)[:500])  # decisão 65: a cobertura é criada agora (linha nova)
            self._pendencia("RECADATE", kc, "valor_presumido", "baixa", "vigencia_inicio")
        vencida = g["max"] is not None and (hoje - g["max"]).days > antiga
        idc = self._inserir("cobertura_paciente", dict(
            paciente_id=pf[0], fonte_pagadora_id=pf[1], numero_carteira=g["cart"], vigencia_inicio=vig, titular=True,
            situacao="vencida" if vencida else "ativa", origem="migracao",
            ultimo_uso_em=datetime.datetime.combine(g["max"], datetime.time()) if g["max"] else None))
        cobs.setdefault(pf, []).append([idc, g["cart"]])
        self.cont["coberturas_criadas"] += 1
        if vencida:
            self.cont["coberturas_vencidas"] += 1
        return idc

    # ----- execução -----
    def executar(self, presentes, contagens):
        """`presentes`: tabelas da origem; carrega só as do mapa que existem. Devolve o resumo por entidade."""
        self.tabelas = [t for t in ORDEM if t in presentes]
        if not self.tabelas:
            return {}
        for t in self.tabelas:
            self._carregar_existente(t)
        for t in ("TBCONVEN", "TBCBOPRO"):
            self._carregar_existente(t)
        self._preparar_catalogos()
        fn = {"TBTPEMP": self._tipo_empresa, "TBHOSPIT": self._estabelecimentos, "TBUSERS": self._usuarios,
              "RICADPAC": self._pacientes, "ATCABECATEND": self._atendimentos,
              "REALTA": lambda ls: self._pre("REALTA", ls), "RECADATE": lambda ls: self._pre("RECADATE", ls)}
        if "ATCABECATEND" in self.tabelas and "RICADPAC" not in self.tabelas:
            raise ErroCarga("atendimento sem a tabela de pacientes na origem")
        from . import continuar
        grupo = {t for t in continuar.GRUPO_PROPRIA if t in self.tabelas}
        pulados = grupo if grupo and grupo <= set(getattr(self, "pular", None) or {}) and not self.reprocessar else set()
        if pulados and "RECADATE" in pulados and self._cobertura_por_fazer():
            pulados = set()  # M14: fichas carregadas sem a cobertura do par: o grupo do atendimento é refeito
        if pulados:  # continuação: pendências antes da marca (sem a marca, a próxima herda da anterior pela cadeia)
            self.cont["pendencias_repetidas"] = continuar.repetir_pendencias(
                self, {t: self.pular[t] for t in pulados},
                lambda n: self.progresso(0, "pendências herdadas do atendimento já concluído (%d)" % n),
                excluir_regras=continuar.CONCILIACAO_PROPRIA, entre_tabelas=self._entre_tabelas_pausa)
            continuar.marcar(self, pulados, None, "continuada")
        if getattr(self, "pular", None):  # decisão 65: avisos agregáveis das anteriores da cadeia (resumo)
            ag = continuar.agregadas_da_cadeia(self, self.tabelas)
            if ag:
                self.pend_repetidas.extend(ag)
                self.cont["pendencias_repetidas"] = self.cont.get("pendencias_repetidas", 0) + sum(x[4] for x in ag)
        pl = getattr(self, "placar", None)
        for i, t in enumerate(self.tabelas):
            self._tab_atual = t
            self._rotulo_tab = (t, MAPA[t]["entidade"])
            self.progresso(i / len(self.tabelas), "carregando %s" % MAPA[t]["entidade"])
            if t in pulados:
                self._reconstruir(t)
                if pl is not None:
                    self._placar_rebase()  # o refeito do controle não é linha processada nesta execução
                    pl.fim(t, evento=False)
                continue
            if pl is not None:
                pl.inicio(t)
            fn[t](self._linhas(t))
            self._commit()
            if pl is not None:
                pl.fim(t)
            # marca de concluída depois do commit (base da continuação); o grupo do atendimento só junto, quando o
            # atendimento gravou as fichas e as altas lidas antes dele
            if t not in grupo:
                continuar.marcar(self, [t])
            elif t == "ATCABECATEND":
                continuar.marcar(self, grupo)
        self._commit()
        res = self.conciliar(contagens)
        self._commit()
        return res

    def _reconstruir(self, t):
        """Tabela do grupo do atendimento pulada na continuação: chaves vistas e soma da origem refeitas do
        conector_origem pelo mesmo caminho da linha "igual" de uma reexecução (concluidas_propria garante o mesmo
        arquivo, a contagem exata de chaves e nenhuma alterada); a origem não é lida."""
        ent = "atendimento" if t == "ATCABECATEND" else ENT_FILHA[t]
        vistas = self.vistas.setdefault(t, set())
        for k, ant in self.existente.get(t, {}).items():
            if t == "RECADATE" and "/" in k:  # M14: registro da cobertura da ficha, não é linha da origem
                continue
            vistas.add(k)
            if ant[0] is not None:
                self._ja_carregada(ent, k, "igual", ant)
        self.cont["puladas_continuacao"] = self.cont.get("puladas_continuacao", 0) + len(vistas)

    # ----- conciliação (destino relido do banco) -----
    # (entidade, tabela de origem, SELECT chave, campos do resumo (mesma ordem do lado da origem), editado)
    EDITADO = "(d.versao > 1 OR d.alterado_em IS NOT NULL)"
    DESTINO = {
        "estabelecimento": ("TBHOSPIT",
                            "SELECT co.chave_original, d.codigo, d.cnpj, d.codigo_cnes, d.cep, d.razao_social,"
                            " d.nome_fantasia, d.logradouro, d.bairro_nome, d.numero, d.inicio_atividade, {ed}"
                            " FROM {ctl}.conector_origem co JOIN estabelecimento d ON d.id=co.id_destino"
                            " AND d.origem='migracao' WHERE co.tabela_origem='TBHOSPIT'"),
        "usuario": ("TBUSERS",
                    "SELECT co.chave_original, d.login, d.cpf, d.situacao, d.nome, d.data_nascimento, {ed}"
                    " FROM {ctl}.conector_origem co JOIN usuario d ON d.id=co.id_destino AND d.origem='migracao'"
                    " WHERE co.tabela_origem='TBUSERS'"),
        "paciente": ("RICADPAC",
                     "SELECT co.chave_original, d.numero_prontuario, pf.data_nascimento, pf.cpf, d.situacao, pf.nome,"
                     " pf.nome_mae, pf.cns, pf.data_obito,"
                     " ({ed} OR pf.versao > 1 OR pf.alterado_em IS NOT NULL)"
                     " FROM {ctl}.conector_origem co JOIN paciente d ON d.id=co.id_destino AND d.origem='migracao'"
                     " JOIN pessoa_fisica pf ON pf.id=d.pessoa_fisica_id"
                     " WHERE co.tabela_origem='RICADPAC' AND co.entidade_destino='paciente'"),
        "atendimento": ("ATCABECATEND",
                        "SELECT co.chave_original, d.numero, cp.chave_original, d.entrada_em, d.saida_em,"
                        " d.alta_medica_em, d.situacao, d.desfecho, {ed}"
                        " FROM {ctl}.conector_origem co JOIN atendimento d ON d.id=co.id_destino"
                        " AND d.origem='migracao' LEFT JOIN {ctl}.conector_origem cp ON cp.entidade_destino='paciente'"
                        " AND cp.id_destino=d.paciente_id AND cp.tabela_origem='RICADPAC'"
                        " WHERE co.tabela_origem='ATCABECATEND'"),
        "atendimento_ficha": ("RECADATE",
                              "SELECT co.chave_original, ca.chave_original, {ed} FROM {ctl}.conector_origem co"
                              " JOIN atendimento d ON d.id=co.id_destino LEFT JOIN {ctl}.conector_origem ca"
                              " ON ca.entidade_destino='atendimento' AND ca.id_destino=d.id"
                              " AND ca.tabela_origem='ATCABECATEND' WHERE co.tabela_origem='RECADATE'"
                              " AND co.entidade_destino='atendimento'"),  # M14: sem os registros da cobertura
        "atendimento_alta": ("REALTA",
                             "SELECT co.chave_original, ca.chave_original, {ed} FROM {ctl}.conector_origem co"
                             " JOIN atendimento d ON d.id=co.id_destino LEFT JOIN {ctl}.conector_origem ca"
                             " ON ca.entidade_destino='atendimento' AND ca.id_destino=d.id"
                             " AND ca.tabela_origem='ATCABECATEND' WHERE co.tabela_origem='REALTA'"),
    }
    SUB = {"documento_pessoa": "SELECT co.chave_original, co.id_destino, d.id, d.numero, {ed}",
           "endereco_pessoa": "SELECT co.chave_original, co.id_destino, d.id, d.logradouro, d.cep, m.codigo_ibge,"
                              " d.numero, d.complemento, d.bairro_nome, {ed}",
           "telefone_pessoa": "SELECT co.chave_original, co.id_destino, d.id, d.ddd, d.numero, {ed}"}

    def _conferir(self, ent, tab, destino, vistas, excluir, ajuste=None):
        """destino: {chave: (resumo hex, editado)} só das chaves vistas na origem. Linha diferente com rastro de
        edição no destino vira pendência (conflito visível), fora da soma; o resto tem de bater linha a linha.
        `ajuste` (J-10): {chave: resumo} que vale no lugar do guardado (registro adotado coerente, CargaMapa)."""
        origem = self.origem.get(ent, {})
        if ajuste:
            origem = dict(origem.items())
            origem.update((k, v) for k, v in ajuste.items() if k in origem)
        fora = set(excluir)
        editados = 0
        for k, (hx, ed) in destino.items():
            if k not in fora and ed and origem.get(k) != hx:
                self._pendencia(tab, k, "edicao_no_destino", "media")
                editados += 1
                fora.add(k)
        so = soma("%s|%s" % (k, v) for k, v in origem.items() if k not in fora)
        sd = soma("%s|%s" % (k, v[0]) for k, v in destino.items() if k not in fora)
        return so, sd, editados

    # S14-F2 (execuções 48 e 109 do ensaio_pc14: paciente `conferido=false` só pela soma, 3 de 47.063 linhas): o registro
    # da pessoa que esta carga criou e que uma tabela do mapa ADOTOU depois (TBPROFIS -> pessoa_fisica, pelo CPF) recebe
    # na mescla não destrutiva (ADR 0007, 20) a coluna que aqui veio vazia (nome da mãe), sem rastro de edição; o resumo
    # guardado na gravação fica velho para sempre. {entidade: (SELECT das chaves com a prova da adoção por OUTRA tabela,
    # posições do resumo que a mescla pode preencher)}. A prova linha a linha está no `_mesclados`.
    MESCLA = {
        "paciente": ("SELECT DISTINCT co.chave_original FROM {ctl}.conector_origem co JOIN paciente d ON d.id=co.id_destino"
                     " JOIN {ctl}.conector_origem o2 ON o2.entidade_destino='pessoa_fisica'"
                     " AND o2.id_destino=d.pessoa_fisica_id AND o2.tabela_origem<>'RICADPAC'"
                     " WHERE co.tabela_origem='RICADPAC' AND co.entidade_destino='paciente'"
                     " AND co.chave_original IN ({ks})",
                     (1, 2, 4, 5, 6, 7)),  # data_nascimento, cpf, nome, nome_mae, cns, data_obito (pessoa_fisica)
    }

    def _mesclados(self, ent, cands, destino):
        """S14-F2: {chave: resumo do destino} das linhas cujo registro foi completado pela mescla de uma adoção de outra
        tabela, com prova linha a linha: (1) outra tabela da origem tem a adoção registrada no mesmo registro (controle);
        (2) o resumo guardado na gravação é EXATAMENTE o resumo do destino de hoje com algumas colunas preenchíveis
        (`MESCLA`) vazias, isto é, tudo o mais igual e essas colunas vazias na origem (coluna vazia preenchida, nunca
        valor trocado). Só então os dois lados usam o resumo do destino (o `ajuste` do `_conferir`, como na J-10). Linha
        com rastro de edição, que aguarda o Sincronizar ou que não passa nas duas provas fica como estava: divergente."""
        m = self.MESCLA.get(ent)
        if not m or not cands:
            return {}
        sql, cols = m
        ks, prova = sorted(cands), set()
        for i in range(0, len(ks), 1000):
            lote = ks[i:i + 1000]
            prova.update(r[0] for r in self._todas(sql.format(ctl=self.ctl, ks=",".join(["%s"] * len(lote))),
                                                   tuple(lote)))
        org, ajuste = self.origem.get(ent, {}), {}
        for k in ks:
            if k not in prova:
                continue
            campos = list(cands[k])
            cheias = [j for j in cols if campos[j] is not None]
            alvo = org.get(k)
            for n in range(1, len(cheias) + 1):
                if any(resumo([None if j in vazias else x for j, x in enumerate(campos)]).hex() == alvo
                       for vazias in itertools.combinations(cheias, n)):
                    ajuste[k] = destino[k][0]
                    break
        return ajuste

    def conciliar(self, contagens):
        res = {}
        for ent, (tab, sql) in self.DESTINO.items():
            if tab not in self.tabelas:
                continue
            vistas = self.vistas.get(tab, set())
            destino, apagadas, cands = {}, 0, {}
            org, aguardam = self.origem.get(ent, {}), self.aguardam.get(ent, set())
            for r in self._todas(sql.format(ctl=self.ctl, ed=self.EDITADO)):
                if r[0] not in vistas:
                    apagadas += 1
                    self._pendencia(tab, r[0], "apagada_aguarda_sincronizar", "media")
                    continue
                destino[r[0]] = (resumo(r[1:-1]).hex(), bool(r[-1]))
                if ent in self.MESCLA and not r[-1] and r[0] not in aguardam and org.get(r[0]) != destino[r[0]][0]:
                    cands[r[0]] = r[1:-1]  # S14-F2: só a linha que diverge (poucas), para a prova da mescla
            ajuste = self._mesclados(ent, cands, destino)
            so, sd, editados = self._conferir(ent, tab, destino, vistas, aguardam, ajuste=ajuste)
            recusadas, descartadas, filtradas_ = contar_recusadas(self.existente.get(tab, {}), vistas, True)
            lidos = int(contagens.get(tab, 0))
            ok = conciliacao_conferida(lidos, len(vistas), len(destino), recusadas + descartadas, so, sd)
            res[ent] = {"tabela_origem": tab, "registros_origem": lidos, "registros_destino": len(destino),
                        "recusados": recusadas, "descartados_provados": descartadas, "filtrados": filtradas_,
                        "aguardam_sincronizar": len(aguardam),
                        "editados_no_destino": editados, "apagados_na_origem": apagadas,
                        "soma_origem": so, "soma_destino": sd, "conferido": ok, "mesclados_por_adocao": len(ajuste)}
        if "RICADPAC" in self.tabelas:
            pais_fora = self.aguardam.get("paciente", set())
            vistos = self.vistas.get("RICADPAC", set())
            for ent, sel in self.SUB.items():
                juncao = " LEFT JOIN `%s` d ON d.id=co.id_destino" % ent
                if ent == "endereco_pessoa":
                    juncao += " LEFT JOIN municipio_ibge m ON m.id=d.municipio_ibge_id"
                destino = {}
                for r in self._todas(sel.format(ed=self.EDITADO) + " FROM %s.conector_origem co%s WHERE"
                                     " co.tabela_origem='RICADPAC' AND co.entidade_destino=%%s" % (self.ctl, juncao),
                                     (ent,)):
                    pai = r[0].split("/", 1)[0]
                    if pai not in vistos or pai in pais_fora:
                        continue
                    if r[1] is None:
                        destino[r[0]] = (RECUSADO, False)
                    elif r[2] is None:
                        destino[r[0]] = ("destino_ausente", False)
                    else:
                        destino[r[0]] = (resumo(r[3:-1]).hex(), bool(r[-1]))
                so, sd, editados = self._conferir(ent, "RICADPAC", destino, None, ())
                origem = self.origem.get(ent, {})
                gravados = sum(1 for v in destino.values() if v[0] != RECUSADO)
                res[ent] = {"tabela_origem": "RICADPAC", "registros_origem": len(origem), "registros_destino": gravados,
                            "recusados": len(destino) - gravados, "editados_no_destino": editados,
                            "soma_origem": so, "soma_destino": sd,
                            "conferido": set(origem) == set(destino) and so == sd and not (destino and not gravados)}
        if "TBTPEMP" in self.tabelas:
            ks = [r[0] for r in self._todas("SELECT chave_original FROM %s.conector_origem WHERE tabela_origem="
                                            "'TBTPEMP'" % self.ctl)]
            vistas = self.vistas.get("TBTPEMP", set())
            ks = [k for k in ks if k in vistas]
            so, sd = soma(self.origem.get("tipo_empresa", {})), soma(ks)
            lidos = int(contagens.get("TBTPEMP", 0))
            res["tipo_empresa"] = {"tabela_origem": "TBTPEMP", "registros_origem": lidos,
                                   "registros_destino": len(ks), "recusados": 0, "soma_origem": so, "soma_destino": sd,
                                   "conferido": len(ks) == lidos and so == sd,
                                   "observacao": "de-para guardado; vira campo do estabelecimento"}
        aplicar_limite_recusa(res)
        pend = resumo_pendencias(self.pend, self.pend_repetidas, lambda t: ENTIDADE_DA_TABELA.get(t, "outra"),
                                 self.__dict__.get("pend_dobradas"))
        aprox = self.__dict__.get("herdadas_aproximadas")
        if aprox:  # contagem herdada que passou do teto: aproximada (continuar._agregar_tabela), nunca como exata
            pend["herdadas_aproximadas"] = sorted(aprox)
        with self._c() as c:
            for ent, r in res.items():
                c.execute("INSERT INTO %s.conciliacao (execucao_id, entidade, registros_origem, registros_destino,"
                          " pendencias, soma_controle, conferido, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%%s,%s)"
                          " ON DUPLICATE KEY UPDATE registros_origem=VALUES(registros_origem),"
                          " registros_destino=VALUES(registros_destino), pendencias=VALUES(pendencias),"
                          " soma_controle=VALUES(soma_controle), conferido=VALUES(conferido), versao=versao+1"
                          % (self.ctl, AGORA),
                          (self.eid, ent, r["registros_origem"], r["registros_destino"], r["recusados"],
                           r["soma_destino"], r["conferido"]))
        return {"versao_mapa": VERSAO_MAPA, "entidades": res, "pendencias": pend, "carga": dict(self.cont)}
