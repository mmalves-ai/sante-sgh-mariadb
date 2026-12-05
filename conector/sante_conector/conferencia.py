"""Conferência de uma fatia (F4 L5 a L8) na imagem SINTÉTICA: carga dirigida pelo mapa + conciliação, duas vezes.

`conector.sh conferir-fatia <fatia>` (no container, com o MariaDB da rede interna):
1. gera a imagem sintética só com as tabelas da fatia (`sintetica_d/<fatia>.py`, mais as que ela REQUER);
2. cria um banco de cliente descartável (`cliente_cf<fatia>`) com o DDL de destino: o do modelo (db/migracoes, só as
   tabelas de destino da fatia e os catálogos oficiais que ela usa, sem FKs: os pais de fora da fatia não existem
   aqui) ou o `DDL_DESTINO` da fatia `exemplo`; roda o `PREPARO_DESTINO`; registra os `PAIS_EXTERNOS` no
   `conector_origem` como já carregados;
3. carrega (`carga_mapa.CargaMapa`) e confere: toda entidade conciliada (contagem e soma relidas do destino), gravados
   e pendências por regra iguais ao esperado da fatia; depois roda de novo (idempotência: tudo pulado como igual,
   conciliação ainda certa, nenhuma linha nova).
Devolve {"ok", "erros", "entidades", "pendencias_por_regra", "por_tabela"}: só nomes, contagens e regras.
"""
import os
import re
import shutil
from pathlib import Path

from . import abridor, banco, carga_mapa, controle, depara, mapa, sintetica
from .leitor import Leitor

RAIZ_APP = Path(__file__).resolve().parents[1]  # /app no container (db/migracoes montado só leitura)


def _sem_fk(create):
    linhas = [l for l in create.splitlines() if not re.search(r"\bFOREIGN KEY\b|\bREFERENCES\b", l)]
    txt = "\n".join(linhas)
    return re.sub(r",\s*\n(\s*\))", r"\n\1", txt)


# mat/med: as quatro tabelas do espelho do cliente (semente_espelho.CLIENTE_MATMED, ADR 0011); sem a da fonte, o passo
# M13 da execução (semear o espelho do cliente) não reconhecia o banco da fatia como cliente e parava a carga
_MATMED = ["item_referencia_matmed", "preco_referencia_matmed", "edicao_referencia_matmed", "fonte_referencia_matmed"]
ESPELHO_CONSULTA = {"brasindice": _MATMED, "simpro": _MATMED,
                    "cbhpm": ["tabela_referencia_procedimento", "tabela_referencia_procedimento_item"],
                    "cep": ["logradouro_cep"], "tuss": ["terminologia", "termo_terminologia"]}


def _tabelas_cod(x, saida):
    """Tabelas consultadas por `cod:` (também dentro de `#item`/`#rotulo`) em qualquer nível da coluna planejada."""
    if isinstance(x, dict):
        for k, v in x.items():
            if k == "cod" and isinstance(v, (tuple, list)) and v and isinstance(v[0], str):
                saida.append(v[0])
            else:
                _tabelas_cod(v, saida)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _tabelas_cod(v, saida)


def _tabelas_copia(x, saida, mapa_exec):
    """Tabelas do destino lidas pela cópia `ref:<tabela>@<coluna>` (CargaMapa._coluna_destino) em qualquer nível da
    coluna planejada: o destino do passo ou o principal da tabela da origem (I-1: a J-2 copia a descrição da modalidade
    de dieta para o item de protocolo, e a fatia L6-12 não criava a modalidade_dieta)."""
    if isinstance(x, dict):
        if x.get("coluna_destino") and (x.get("destino") or (mapa_exec and x.get("tabela"))):
            saida.append(x.get("destino") or carga_mapa.principal_da_origem(mapa_exec, x["tabela"]))
        for v in x.values():
            _tabelas_copia(v, saida, mapa_exec)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _tabelas_copia(v, saida, mapa_exec)


def ddl_destino(plano, raiz=RAIZ_APP, preparo="", provas=(), mapa_exec=None):
    """CREATE TABLE (sem FK) das tabelas de destino do plano, dos catálogos oficiais que ele usa, das tabelas que um
    `cod:` consulta e das que o `PREPARO_DESTINO` das fatias usa (conferidor r5), mais os ADD COLUMN. `provas`: o SQL
    das provas de "não copiar" das tabelas presentes, cujas tabelas do destino (FROM/JOIN e `TABLE_NAME = '...'` do
    CHECK consultado) também são criadas (rodada 6: sem elas a prova dava tudo "faltando" ou nem rodava)."""
    ddl = mapa.ler_ddl(raiz)
    alvo = []
    # a tabela que o próprio preparo cria (CREATE TABLE) fica com ele
    criadas = set(re.findall(r"(?i)CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?(\w+)`?", preparo or ""))
    for p in plano:
        for dt in p["destinos"]:
            _tabelas_cod(p["colunas"][dt], alvo)
            copia = []
            _tabelas_copia(p["colunas"][dt], copia, mapa_exec)
            alvo += [t for t in copia if t not in criadas]
    alvo += [t for t in re.findall(r"(?i)\b(?:INSERT\s+(?:IGNORE\s+)?INTO|UPDATE|FROM|JOIN)\s+`?(\w+)`?", preparo or "")
             if t in ddl and t not in criadas]
    for sql in provas:
        alvo += [t for t in re.findall(r"(?i)\b(?:FROM|JOIN)\s+`?(\w+)`?(?!\s*\.)", sql) if t in ddl]
        alvo += [t for t in re.findall(r"(?i)\bTABLE_NAME\s*=\s*'(\w+)'", sql) if t in ddl]
    for p in plano:
        # `ligar_espelho:` (ligação da linha ao espelho): o passo M13 semeia o espelho do cliente também por ela
        # (carga_mapa._semear_espelho_cliente), então o banco da fatia precisa das tabelas que a ligação consulta
        for lg in p.get("ligacoes") or ():
            alvo += ESPELHO_CONSULTA.get(lg["espelho"]["catalogo"], [])
        for dt in p["destinos"]:
            alvo.append(dt)
            for c in p["colunas"][dt]:
                cat = depara.catalogo(c["depara"])
                if cat:
                    alvo.append(cat["tabela"])
                    if cat.get("pai"):
                        alvo.append(cat["pai"])
                    if c["depara"] == "cid10":
                        alvo.append("terminologia")
                if c["coluna"].startswith("#arquivo:"):  # registro do binário no armazenamento (conferidor r4)
                    alvo.append("arquivo")
                if c.get("espelho"):  # ligação ao espelho (rodada 5): as tabelas que a ligação consulta
                    alvo += ESPELHO_CONSULTA[c["espelho"]["catalogo"]]
    faltam = sorted({t for t in alvo if t not in ddl})
    if faltam:
        raise RuntimeError("destino sem DDL no modelo: %s" % ", ".join(faltam))
    saida, vistos = [], set()
    for t in alvo:
        if t in vistos:
            continue
        vistos.add(t)
        saida.append(_sem_fk(ddl[t]["create"]))
        saida += [a for a in ddl[t]["alter"] if "FOREIGN KEY" not in a]
    return "\n".join(saida)


def _rodar(lt, cc, ctl, eid, mapa_exec, presentes, contagens):
    c = carga_mapa.CargaMapa(lt, cc, ctl, eid, 1, mapa_exec)
    return c, c.executar(presentes, contagens)


def _comparar(c, res, esperado, erros, rodada, externos=()):
    # rodada 5 (ADR 0006 e 0007): prova de "não copiar" e ligação filho -> pai de código derivado
    for t, r in (res.get("provas") or {}).items():
        if not r["conferido"]:
            erros.append("%s: prova de não copiar de %s não conferiu (%d divergentes, %d faltando, %d sobrando)" % (
                rodada, t, r["divergentes"], r["faltando_no_destino"], r["sobrando_no_destino"]))
    for k, r in (res.get("filho_pai") or {}).items():
        if not r["conferido"]:
            erros.append("%s: filho -> pai divergente em %s (%d de %d)" % (rodada, k, r["divergentes"], r["verificados"]))
    for ent, r in res["entidades"].items():
        # pai externo (PAIS_EXTERNOS) lido na origem: registrado como já carregado por outra fatia, nunca regravado
        # aqui; a conciliação dele é da fatia dona (rodada 5: o principal do pai pode ser o mesmo destino da fatia)
        # a recusa acima do limite (C9, alerta da carga real) não é divergência na imagem sintética: as recusas da
        # fatia são deliberadas e conferidas uma a uma pelo esperado (gravados e pendências por regra); vale a
        # conciliação de contagem e soma, guardada antes do alerta
        ok = r.get("conciliacao_sem_limite") if r.get("recusa_acima_do_limite") else r["conferido"]
        if not ok and r.get("tabela_origem") not in externos:
            erros.append("%s: conciliação divergiu em %s (origem %d, destino %d, recusados %d)" % (
                rodada, ent, r["registros_origem"], r["registros_destino"], r["recusados"]))
    principal = {p["tabela"]: c._nome_ent(p["tabela"], p["destinos"][0]) for p in c.plano}
    for t, esp in sorted(esperado.items()):
        if t not in principal:
            erros.append("%s: tabela da fatia fora da carga (sem coluna declarada ou fora do mapa): %s" % (rodada, t))
            continue
        r = res["entidades"][principal[t]]
        if rodada == "primeira" and r["registros_destino"] != esp.get("gravados", r["registros_destino"]):
            erros.append("%s: %s gravou %d, esperado %d" % (rodada, t, r["registros_destino"], esp["gravados"]))
        if rodada == "primeira":
            obtido = {}
            for tab, _, regra, _, _ in c.pend:
                if tab == t:
                    obtido[regra] = obtido.get(regra, 0) + 1
            for (tab, regra, _, _), n in (c.__dict__.get("pend_dobradas") or {}).items():
                if tab == t:
                    obtido[regra] = obtido.get(regra, 0) + n
            if obtido != esp.get("pendencias", {}):
                dif = sorted(set(obtido) | set(esp.get("pendencias", {})))
                erros.append("%s: pendências de %s diferentes do esperado: %s" % (rodada, t, ", ".join(
                    "%s=%d/%d" % (k, obtido.get(k, 0), esp.get("pendencias", {}).get(k, 0)) for k in dif
                    if obtido.get(k, 0) != esp.get("pendencias", {}).get(k, 0))))


def _conferir_valores(cc, ctl, conferencias, erros):
    """Valor gravado, não só a contagem (revisão de 20c4b234): a fatia declara `CONFERIR_DESTINO` = [(descrição, SQL)]
    sobre o banco do cliente; `{ctl}` é o banco de controle (conector_origem liga a chave original ao id gravado). A
    consulta devolve uma linha com 1 quando o valor está certo; outra coisa (0, NULL, nenhuma linha) é erro."""
    with cc.cursor() as cur:
        for desc, sql in conferencias:
            cur.execute(sql.replace("{ctl}", "`%s`" % ctl))
            r = cur.fetchone()
            if not r or r[0] != 1:
                erros.append("primeira: valor gravado errado: %s (obtido %r)" % (desc, r[0] if r else None))


def conferir(fatia, trabalho=None, manter=False, depois_da_primeira=None):
    """Conferência completa de uma fatia. `depois_da_primeira(conn_cliente)` (testes) roda entre as duas cargas."""
    nome = sintetica.nome_modulo(fatia)
    mod = sintetica.modulo_fatia(nome)
    trabalho = trabalho or os.environ.get("CONECTOR_TRABALHO_DIR", "/trabalho")
    d = os.path.join(trabalho, "conferir-" + nome)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    # armazenamento de arquivos (`#arquivo`, ADR 0004) da conferência: pasta descartável no trabalho, se não configurado
    if not os.environ.get("ARQUIVOS_RAIZ"):
        os.environ["ARQUIVOS_RAIZ"] = os.path.join(d, "arquivos")
    os.makedirs(os.environ["ARQUIVOS_RAIZ"], exist_ok=True)
    arq = os.path.join(d, nome + ".fdb")
    manif = sintetica.gerar(arq, fatias=[nome])
    esperado = {}
    for f in sintetica.resolver_fatias([nome]):
        esperado.update(manif["fatias"][f])
    mapa_exec = getattr(mod, "MAPA_TESTE", None) or mapa.carregar_execucao()
    codigo = "cf" + nome
    cliente, ctl = "cliente_" + codigo, controle.nome_ctl(codigo)
    root = banco.conectar(None, multi=True)
    erros, saida = [], {}
    try:
        with root.cursor() as cur:
            for b in (cliente, ctl):
                cur.execute("DROP DATABASE IF EXISTS `%s`" % b)
            cur.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % cliente)
        controle.preparar(root, codigo, cliente)
        with abridor.abrir(arq, modo="snapshot", cow_mb=64) as ab:
            with Leitor(ab.dispositivo) as lt:
                presentes = set(lt.tabelas())
                contagens = {t: lt.contar(t) for t in presentes}
                # recusas-e2 U1: o banco do cliente ainda não tem as tabelas (o DDL sai do plano): a trava da referência
                # gerada confere no plano as FKs do modelo (db/migracoes); a carga (executar) segue lendo as do banco
                fks_modelo = mapa.fks_ddl(mapa.ler_ddl(RAIZ_APP))
                plano = carga_mapa.planejar(dict(mapa_exec, fks_colunas=frozenset(fks_modelo)) if fks_modelo
                                            else mapa_exec, presentes)
                root.select_db(cliente)
                # com PREPARO_DOS_REQUERIDOS = True na fatia, o preparo das fatias de REQUER roda antes do dela (rodada
                # 2, pedido da L7-01); opcional porque preparos diferentes que criam o estabelecimento colidiriam
                fs = sintetica.resolver_fatias([nome]) if getattr(mod, "PREPARO_DOS_REQUERIDOS", False) else [nome]
                prep = "\n".join(getattr(sintetica.modulo_fatia(f), "PREPARO_DESTINO", None) or "" for f in fs)
                provas = [pv["sql"] for pv in mapa_exec.get("provas") or [] if pv["tabela"] in presentes]
                ddl = getattr(mod, "DDL_DESTINO", None) or ddl_destino(plano, preparo=prep, provas=provas, mapa_exec=mapa_exec)
                if ddl.strip():  # fatia sem tabela carregável: nada a criar (L6-12, L6-13)
                    banco.aplicar_script(root, ddl)
                for f in fs:
                    preparo = getattr(sintetica.modulo_fatia(f), "PREPARO_DESTINO", None)
                    if preparo:
                        # o banco da conferência cria as tabelas REAIS de `cod:` e do preparo (rodada 5): o preparo
                        # grava só as colunas que a fatia consulta (pai dado como já carregado); as outras NOT NULL
                        # recebem o padrão implícito (sql_mode sem STRICT, só nesta sessão; CHECK e FK continuam)
                        banco.aplicar_script(root, "SET SESSION sql_mode = REPLACE(REPLACE(@@sql_mode,"
                                             " 'STRICT_TRANS_TABLES', ''), 'STRICT_ALL_TABLES', '')")
                        try:
                            banco.aplicar_script(root, preparo)
                        finally:
                            banco.aplicar_script(root, "SET SESSION sql_mode = DEFAULT")
                with root.cursor() as cur:
                    i = 0
                    for t, ks in sorted(manif["pais_externos"].items()):
                        for k in ks:
                            i += 1
                            cur.execute("INSERT INTO `%s`.conector_origem (tabela_origem, chave_original,"
                                        " entidade_destino, id_destino, hash_linha, imagem_id, criado_em) VALUES"
                                        " (%%s,%%s,'externo',%%s,%%s,0,UTC_TIMESTAMP(3))" % ctl, (t, k, i, b"\0" * 16))
                cc = banco.conectar(cliente, autocommit=False)
                try:
                    c, res = _rodar(lt, cc, "%s" % ctl, 1, mapa_exec, presentes, contagens)
                    _comparar(c, res, esperado, erros, "primeira", set(manif["pais_externos"]))
                    _conferir_valores(cc, ctl, getattr(mod, "CONFERIR_DESTINO", ()), erros)
                    saida = {"entidades": {k: {x: v[x] for x in ("tabela_origem", "registros_origem",
                                                                 "registros_destino", "recusados", "conferido")}
                                           for k, v in res["entidades"].items()},
                             "pendencias_por_regra": res["pendencias"]["por_regra"],
                             "por_tabela": res["carga"]["por_tabela"],
                             "fase2": {k: res["carga"][k] for k in ("fase2_gravadas", "fase2_pendentes")},
                             "provas": res.get("provas") or {}, "filho_pai": res.get("filho_pai") or {},
                             "continuidade": {k: res["carga"].get(k, 0) for k in (
                                 "mescla_preenchidas", "mescla_conflitos", "segredos_no_cofre")}}
                    if depois_da_primeira:
                        depois_da_primeira(cc)
                        cc.commit()
                    c2, res2 = _rodar(lt, cc, ctl, 2, mapa_exec, presentes, contagens)
                    _comparar(c2, res2, esperado, erros, "segunda", set(manif["pais_externos"]))
                    lidas = sum(int(contagens.get(p["tabela"], 0)) for p in c2.plano)
                    # pai externo com principal próprio não é regravado (aguarda o Sincronizar da fatia dona)
                    ext = sum(int(contagens.get(p["tabela"], 0)) for p in c2.plano
                              if p["tabela"] in manif["pais_externos"])
                    if lidas - ext <= res2["carga"]["puladas_iguais"] <= lidas:
                        lidas = res2["carga"]["puladas_iguais"]
                    novas = sum(v["registros_destino"] for k, v in res2["entidades"].items()) - \
                        sum(v["registros_destino"] for k, v in res["entidades"].items())
                    if res2["carga"]["puladas_iguais"] != lidas or novas:
                        erros.append("segunda: reexecução não foi idempotente (puladas %d de %d, %d linhas novas)"
                                     % (res2["carga"]["puladas_iguais"], lidas, novas))
                    saida["segunda"] = {"puladas_iguais": res2["carga"]["puladas_iguais"],
                                        "pendencias_por_regra": res2["pendencias"]["por_regra"]}
                finally:
                    cc.close()
        if not esperado and plano:  # fatia sem tabela carregável (plano vazio): esperado {} é o correto (L6-13)
            erros.append("a fatia não declarou o esperado no destino (linhas() devolveu vazio)")
    finally:
        if not manter:
            with root.cursor() as cur:
                for b in (cliente, ctl):
                    cur.execute("DROP DATABASE IF EXISTS `%s`" % b)
            shutil.rmtree(d, ignore_errors=True)
        root.close()
    return dict(saida, ok=not erros, erros=erros, fatia=nome, cliente=cliente if manter else None)
