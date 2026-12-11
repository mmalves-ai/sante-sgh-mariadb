"""Itens próprios do hospital num catálogo oficial (ADR 0006, item 4; regra 7; S8-E2, 09/12/2026).

O catálogo oficial é gravado só pelo carregador versionado da fonte oficial; a tabela da origem que o espelha é de-para
pelo código (`depara_catalogo_oficial`). Quando o hospital usa códigos que a edição oficial não tem, a referência
ficava sem destino (pendência `codigo_inexistente_destino`) e a informação do hospital se perdia. Pela regra 7 o item
próprio do hospital entra ATIVO no mesmo catálogo, marcado (`item_hospital`, `motivo_item_hospital`), ligado pelo
código; o carregador oficial nunca o altera e o código oficial nunca é tocado aqui.

Fontes declaradas em `FONTES` (uma por catálogo). Só contagens saem daqui (o código de um catálogo não é dado de pessoa).
"""
import datetime

from .texto import cp1252_para_texto

VERSAO_FONTE = "hospital"
MOTIVO = "codigo_local"

# origem -> catálogo: consulta da origem (código, descrição, coluna própria do catálogo, início e fim de vigência),
# códigos que significam "sem valor" na referência (o consumidor os grava nulos) e a descrição quando a origem não tem.
# S11-A: cada fonte declara a coluna própria do catálogo (`coluna_extra`, com a expressão SQL do valor), como a origem
# dá a vigência (`vigencia`: data ou competência AAAAMM), a normalização do código (a do de-para oficial que o
# consumidor usa, `depara`) e o tamanho da descrição no DDL.
FONTES = (
    {"origem": "TBMOTGLO", "catalogo": "motivo_glosa", "coluna_codigo": "codigo_tuss", "tamanho_codigo": 10,
     "consulta": "SELECT CODIGO, NOME, REAPRESENTA, DATA_VIGENCIA_INICIAL, DATA_VIGENCIA_FINAL FROM TBMOTGLO",
     "nulos": frozenset({"0"}), "sem_descricao": "Motivo de glosa %s do hospital",
     "coluna_extra": "permite_reapresentacao", "expr_extra": "%s", "vigencia": "data", "tamanho_descricao": 500},
    # S11-A (equivalencia_sigtap_item 1048, 13 linhas): o procedimento da tabela unificada que o hospital usa e a
    # competência carregada não tem (medido: 2 de 128 códigos usados; 564 de 5.404 da TBPROSUS) entra como item do
    # hospital, ligado pelo código de 10 dígitos; o grupo é a forma de organização vigente dos 6 primeiros dígitos
    {"origem": "TBPROSUS", "catalogo": "procedimento_sigtap", "depara": "sigtap", "coluna_codigo": "codigo_sigtap",
     "tamanho_codigo": 10, "consulta": "SELECT CODSUS, NOME, COMP_INICIAL, COMP_FINAL FROM TBPROSUS",
     "linha": lambda r: (r[0], r[1], r[0], r[2], r[3]),  # a coluna própria (grupo) sai do próprio código
     "nulos": frozenset(), "sem_descricao": "Procedimento %s do hospital",
     "coluna_extra": "grupo_sigtap_id", "vigencia": "competencia", "tamanho_descricao": 250,
     "extra": lambda v: (normalizar_sigtap(v) or "")[:6] or None,
     "expr_extra": "(SELECT g.id FROM grupo_sigtap g WHERE g.nivel = 'forma_organizacao' AND g.codigo_sigtap = %s "
                   "ORDER BY g.vigencia_fim IS NULL DESC, g.vigencia_inicio DESC LIMIT 1)",
     "grupos": "SELECT DISTINCT codigo_sigtap FROM grupo_sigtap WHERE nivel = 'forma_organizacao'"},
)


def normalizar_sigtap(v):
    from .depara import norm_sigtap
    return norm_sigtap(v)


def normalizar(cod, fonte=None):
    """O código como o consumidor o liga: sem espaços; numérico sem zeros à esquerda (o `cod:` compara o inteiro).
    Fonte com de-para oficial (`depara`): a normalização dele (sigtap: 10 dígitos com zeros; inválido dá vazio)."""
    if fonte is not None and fonte.get("depara"):
        from . import depara
        return depara.catalogo(fonte["depara"])["normalizar"](cod) or ""
    s = "" if cod is None else str(cod).strip()
    return str(int(s)) if s.isdigit() else s.upper()


def _data(v):
    if isinstance(v, datetime.datetime):
        v = v.date()
    return v if isinstance(v, datetime.date) and v.year > 1900 else None


def _competencia(v, fim=False):
    """Competência AAAAMM da origem (INTEGER): o primeiro dia do mês, ou o último quando é fim de vigência. Zero,
    ausente ou fora do formato: None (início presumido, fim "sem fim")."""
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    a, m = divmod(n, 100)
    if not (1901 <= a <= 8999 and 1 <= m <= 12):
        return None
    if not fim:
        return datetime.date(a, m, 1)
    return datetime.date(a + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)


def _fim(v):
    """Fim de vigência da origem: ano 9000 em diante é a sentinela "sem fim" (a origem usa 9999); sentinela 1899 e
    ausente também são "sem fim"."""
    d = _data(v)
    return d if d and d.year < 9000 else None


def colunas_da_consulta(fonte):
    """As colunas da `consulta` declarada, na ordem (a consulta é só documentação conferida pelo verificador)."""
    sel = fonte["consulta"].split("SELECT", 1)[1].split("FROM", 1)[0]
    return [c.strip() for c in sel.split(",")]


def colunas_ausentes(lt, fonte):
    """S9-M (baixa da RQY): as colunas da consulta que a tabela da origem não tem (catálogo `RDB$RELATION_FIELDS` do
    leitor); a tabela ausente dá todas. Sem isso, `leitor._select` (`por[c]`) derrubava a carga com KeyError."""
    tem = {c["nome"] for c in lt.colunas(fonte["origem"])}
    return [c for c in colunas_da_consulta(fonte) if c not in tem]


def ler_origem(lt, fonte):
    """S8-QY (exec 94 caiu com UnicodeDecodeError ao ler a TBMOTGLO por `consultar` com charset UTF8): lê pelo
    `ler_tudo` do leitor, que traz o texto em bytes crus (CAST para OCTETS, nada transliterado), e decodifica como o
    resto do conector (CP1252, preenchimento de CHAR aparado)."""
    _nomes, linhas = lt.ler_tudo(fonte["origem"], colunas_da_consulta(fonte))
    adapta = fonte.get("linha") or (lambda r: r)
    return [adapta(tuple(cp1252_para_texto(v, aparar=True) if isinstance(v, (bytes, bytearray)) else v for v in r))
            for r in linhas]


def planejar(fonte, linhas, destino):
    """(linhas a gravar, contagens). `linhas`: as da consulta da origem; `destino`: {código: item_hospital} do catálogo.
    Código oficial presente: nada (liga pelo código). Ausente ou já do hospital: grava (idempotente pelo código).
    Início de vigência ausente ou sentinela: o menor válido da origem (presumido, contado). Fim de vigência: o da origem
    (o vencido entra com o fim declarado e segue ligável pelo histórico; contado); fim antes do início presumido fica no
    início (contado)."""
    comp = fonte.get("vigencia") == "competencia"
    ini_de = (lambda v: _competencia(v)) if comp else _data
    fim_de = (lambda v: _competencia(v, fim=True)) if comp else _fim
    extra_de = fonte.get("extra") or (lambda v: str(v or "").strip().upper() in ("T", "S"))
    validas = [d for d in (ini_de(x[3]) for x in linhas) if d]
    presumida = min(validas) if validas else datetime.date(1901, 1, 1)
    saida, vistos = [], set()
    cont = {"origem": len(linhas), "oficial": 0, "nulo": 0, "repetido": 0, "presumida": 0, "longo": 0, "vencido": 0,
            "fim_ajustado": 0}
    for cod, nome, extra, ini, fim in linhas:
        c = normalizar(cod, fonte)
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
        d = ini_de(ini)
        if d is None:
            cont["presumida"] += 1
        desc = " ".join(str(nome or "").split())[:fonte.get("tamanho_descricao", 500)] or fonte["sem_descricao"] % c
        d, f = d or presumida, fim_de(fim)
        if f is not None and f < d:
            cont["fim_ajustado"] += 1
            f = d
        if f is not None and f < datetime.date.today():
            cont["vencido"] += 1
        saida.append((c, desc, extra_de(extra), d, f))
    cont["gravar"] = len(saida)
    return saida, cont


def sql_gravar(fonte):
    """INSERT idempotente: o item do hospital é criado ou atualizado; o oficial (item_hospital FALSE) não muda.
    A coluna própria do catálogo (`coluna_extra`) vem da expressão declarada (`expr_extra`, um parâmetro)."""
    x = fonte.get("coluna_extra", "permite_reapresentacao")
    return ("INSERT INTO %s (%s, descricao, %s, vigencia_inicio, vigencia_fim, versao_fonte, "
            "item_hospital, motivo_item_hospital, criado_em, versao) VALUES (%%s, %%s, %s, %%s, %%s, '%s', TRUE, '%s', "
            "UTC_TIMESTAMP(3), 1) ON DUPLICATE KEY UPDATE "
            "alterado_em = IF(item_hospital AND NOT (descricao <=> VALUES(descricao) AND %s <=> "
            "VALUES(%s) AND vigencia_fim <=> VALUES(vigencia_fim)), UTC_TIMESTAMP(3), alterado_em), "
            "descricao = IF(item_hospital, VALUES(descricao), descricao), "
            "%s = IF(item_hospital, VALUES(%s), %s), "
            "vigencia_fim = IF(item_hospital, VALUES(vigencia_fim), vigencia_fim)"
            % (fonte["catalogo"], fonte["coluna_codigo"], x, fonte.get("expr_extra", "%s"), VERSAO_FONTE, MOTIVO,
               x, x, x, x, x))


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
        destino = {normalizar(c, f): bool(h) for c, h in cm._todas(
            "SELECT %s, item_hospital FROM %s" % (f["coluna_codigo"], f["catalogo"]))}
        if not any(not h for h in destino.values()):
            # S8-E2C: sem a edição oficial carregada, todo código pareceria do hospital e o oficial ficaria congelado
            # como local: o passo não roda; a referência segue pendente, visível, até o carregador oficial rodar
            cm._pendencia(f["origem"], "*", "catalogo_oficial_vazio", "alta", f["catalogo"])
            res[f["catalogo"]] = {"situacao": "sem_oficial"}
            continue
        faltam = colunas_ausentes(cm.lt, f)
        if faltam:  # S9-M (baixa da RQY): base de outra versão sem a coluna: pendência visível, nunca KeyError na carga
            cm._pendencia(f["origem"], "*", "coluna_ausente_na_origem", "alta", ",".join(faltam)[:80])
            res[f["catalogo"]] = {"situacao": "coluna_ausente", "colunas": faltam}
            continue
        linhas, cont = planejar(f, ler_origem(cm.lt, f), destino)
        if f.get("grupos"):  # S11-A: sem o grupo no catálogo oficial o item não entra (NOT NULL): pendência visível
            grupos = {str(g).strip() for (g,) in cm._todas(f["grupos"])}
            sem = [x for x in linhas if x[2] not in grupos]
            if sem:
                linhas = [x for x in linhas if x[2] in grupos]
                cont["sem_grupo"], cont["gravar"] = len(sem), len(linhas)
                cm._pendencia(f["origem"], "*", "item_hospital_sem_grupo_oficial", "alta",
                              "%s: %d" % (f["catalogo"], len(sem)))
        sql = sql_gravar(f)
        for x in linhas:
            cm._executar(sql, x)
        cm._commit()
        for k, n in (("gravar", "gravados"), ("presumida", "vigencia_presumida"), ("vencido", "vencidos"),
                     ("fim_ajustado", "fim_ajustado")):
            if cont[k]:
                nome = "itens_hospital_%s_%s" % (f["catalogo"], n)
                cm.cont[nome] = cm.cont.get(nome, 0) + cont[k]
        if cont["presumida"]:
            cm._pendencia(f["origem"], "*", "vigencia_item_hospital_presumida", "baixa",
                          "%s: %d" % (f["catalogo"], cont["presumida"]))
        if cont["fim_ajustado"]:
            cm._pendencia(f["origem"], "*", "vigencia_item_hospital_fim_antes_do_inicio", "baixa",
                          "%s: %d" % (f["catalogo"], cont["fim_ajustado"]))
        if cont["gravar"] and f.get("depara"):  # o de-para já lido (tabela pulada) relê com os itens novos
            getattr(cm, "deparas", {}).pop(f["depara"], None)
        res[f["catalogo"]] = cont
    return res


def usadas(plano, pular=()):
    """As fontes que a execução precisa: a própria tabela da origem no plano ou um consumidor que liga ao catálogo pelo
    código (`cod:` catálogo.coluna) ou pelo de-para oficial do catálogo (S11-A: `depara` sigtap)."""
    tabs = {p["tabela"] for p in plano if p["tabela"] not in pular}
    cols = [c for p in plano if p["tabela"] not in pular for cs in (p.get("colunas") or {}).values() for c in cs]
    cats = {c["cod"][0] for c in cols if c.get("cod")}
    deps = {c["depara"] for c in cols if c.get("depara")}
    return tuple(f for f in FONTES if f["origem"] in tabs or f["catalogo"] in cats or f.get("depara") in deps)
