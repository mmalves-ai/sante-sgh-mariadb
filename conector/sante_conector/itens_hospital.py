"""Itens próprios do hospital num catálogo oficial (ADR 0006, item 4; regra 7; S8-E2, 09/12/2026).

O catálogo oficial é gravado só pelo carregador versionado da fonte oficial; a tabela da origem que o espelha é de-para
pelo código (`depara_catalogo_oficial`). Quando o hospital usa códigos que a edição oficial não tem, a referência
ficava sem destino (pendência `codigo_inexistente_destino`) e a informação do hospital se perdia. Pela regra 7 o item
próprio do hospital entra ATIVO no mesmo catálogo, marcado (`item_hospital`, `motivo_item_hospital`), ligado pelo
código; o carregador oficial nunca o altera e o código oficial nunca é tocado aqui.

Fontes declaradas em `FONTES` (uma por catálogo). Só contagens saem daqui (o código de um catálogo não é dado de pessoa).
"""
import datetime

VERSAO_FONTE = "hospital"
MOTIVO = "codigo_local"

# origem -> catálogo: consulta da origem (código, descrição, permite reapresentação, início de vigência), códigos que
# significam "sem valor" na referência (o consumidor os grava nulos) e a descrição quando a origem não tem
FONTES = (
    {"origem": "TBMOTGLO", "catalogo": "motivo_glosa", "coluna_codigo": "codigo_tuss", "tamanho_codigo": 10,
     "consulta": "SELECT CODIGO, NOME, REAPRESENTA, DATA_VIGENCIA_INICIAL FROM TBMOTGLO",
     "nulos": frozenset({"0"}), "sem_descricao": "Motivo de glosa %s do hospital"},
)


def normalizar(cod):
    """O código como o consumidor o liga: sem espaços; numérico sem zeros à esquerda (o `cod:` compara o inteiro)."""
    s = "" if cod is None else str(cod).strip()
    return str(int(s)) if s.isdigit() else s.upper()


def _data(v):
    if isinstance(v, datetime.datetime):
        v = v.date()
    return v if isinstance(v, datetime.date) and v.year > 1900 else None


def planejar(fonte, linhas, destino):
    """(linhas a gravar, contagens). `linhas`: as da consulta da origem; `destino`: {código: item_hospital} do catálogo.
    Código oficial presente: nada (liga pelo código). Ausente ou já do hospital: grava (idempotente pelo código).
    Início de vigência ausente ou sentinela: o menor válido da origem (presumido, contado)."""
    validas = [d for d in (_data(x[3]) for x in linhas) if d]
    presumida = min(validas) if validas else datetime.date(1901, 1, 1)
    saida, vistos = [], set()
    cont = {"origem": len(linhas), "oficial": 0, "nulo": 0, "repetido": 0, "presumida": 0, "longo": 0}
    for cod, nome, reap, ini in linhas:
        c = normalizar(cod)
        if not c or c in fonte["nulos"]:
            cont["nulo"] += 1
            continue
        if len(c) > fonte["tamanho_codigo"]:
            cont["longo"] += 1
            continue
        if c in vistos:
            cont["repetido"] += 1
            continue
        vistos.add(c)
        if c in destino and not destino[c]:
            cont["oficial"] += 1
            continue
        d = _data(ini)
        if d is None:
            cont["presumida"] += 1
        desc = " ".join(str(nome or "").split())[:500] or fonte["sem_descricao"] % c
        saida.append((c, desc, str(reap or "").strip().upper() in ("T", "S"), d or presumida))
    cont["gravar"] = len(saida)
    return saida, cont


def sql_gravar(fonte):
    """INSERT idempotente: o item do hospital é criado ou atualizado; o oficial (item_hospital FALSE) não muda."""
    return ("INSERT INTO %s (%s, descricao, permite_reapresentacao, vigencia_inicio, vigencia_fim, versao_fonte, "
            "item_hospital, motivo_item_hospital, criado_em, versao) VALUES (%%s, %%s, %%s, %%s, NULL, '%s', TRUE, '%s', "
            "UTC_TIMESTAMP(3), 1) ON DUPLICATE KEY UPDATE "
            "alterado_em = IF(item_hospital AND NOT (descricao <=> VALUES(descricao) AND permite_reapresentacao <=> "
            "VALUES(permite_reapresentacao)), UTC_TIMESTAMP(3), alterado_em), "
            "descricao = IF(item_hospital, VALUES(descricao), descricao), "
            "permite_reapresentacao = IF(item_hospital, VALUES(permite_reapresentacao), permite_reapresentacao)"
            % (fonte["catalogo"], fonte["coluna_codigo"], VERSAO_FONTE, MOTIVO))


def gravar(cm, fontes=FONTES):
    """O passo da execução (antes da fila): para cada fonte usada pelo plano, grava os itens do hospital no catálogo.
    `cm`: o motor (lt da origem, _todas/_executar/_commit/_pendencia do destino, cont). Devolve as contagens."""
    res = {}
    for f in fontes:
        tem = cm._todas("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND "
                        "TABLE_NAME = %s AND COLUMN_NAME IN ('item_hospital', 'motivo_item_hospital')", (f["catalogo"],))
        if int(tem[0][0] or 0) < 2:  # migração não aplicada: a referência segue pendente, visível
            cm._pendencia(f["origem"], "*", "catalogo_sem_item_hospital", "alta", f["catalogo"])
            res[f["catalogo"]] = {"situacao": "sem_coluna"}
            continue
        destino = {normalizar(c): bool(h) for c, h in cm._todas(
            "SELECT %s, item_hospital FROM %s" % (f["coluna_codigo"], f["catalogo"]))}
        linhas, cont = planejar(f, list(cm.lt.consultar(f["consulta"])), destino)
        sql = sql_gravar(f)
        for x in linhas:
            cm._executar(sql, x)
        cm._commit()
        for k in ("gravar", "presumida"):
            if cont[k]:
                nome = "itens_hospital_%s_%s" % (f["catalogo"], "gravados" if k == "gravar" else "vigencia_presumida")
                cm.cont[nome] = cm.cont.get(nome, 0) + cont[k]
        if cont["presumida"]:
            cm._pendencia(f["origem"], "*", "vigencia_item_hospital_presumida", "baixa",
                          "%s: %d" % (f["catalogo"], cont["presumida"]))
        res[f["catalogo"]] = cont
    return res


def usadas(plano, pular=()):
    """As fontes que a execução precisa: a própria tabela da origem no plano ou um consumidor que liga ao catálogo pelo
    código (`cod:` catálogo.coluna)."""
    tabs = {p["tabela"] for p in plano if p["tabela"] not in pular}
    cats = {c["cod"][0] for p in plano if p["tabela"] not in pular
            for cs in (p.get("colunas") or {}).values() for c in cs if c.get("cod")}
    return tuple(f for f in FONTES if f["origem"] in tabs or f["catalogo"] in cats)
