"""Continuação de uma importação interrompida (rodada retomar-importacao, 2026-11-23).

Uma importação que parou no meio (o vigia de memória derrubou o worker, a VM caiu, um erro numa tabela) não precisa
reler a origem inteira: `enfileirar <cliente> importar --continuar` (plataforma.enfileirar(..., continuar=True)) cria
uma execução nova que aponta para a interrompida (`contadores.continuar_de`). O motor dessa execução:

- confere que o arquivo é o MESMO da interrompida (sha256 da imagem gravada no controle); outro arquivo recusa;
- conta as tabelas, confronta com o gstat e grava a imagem como sempre (a prova de não alterar a origem continua);
- refaz a carga própria do L3 (pula pelo hash o que já entrou), menos o grupo do atendimento (atendimento, fichas e
  altas) que uma execução da cadeia marcou como concluído (`concluidas_propria`, rodada pendencia-quadratica): esse é
  pulado sem ler a origem, com o estado refeito do controle e as pendências repetidas; o paciente roda sempre;
- na carga pelo mapa, PULA as tabelas que a interrompida concluiu (regra abaixo), sem reler a origem delas; a tabela
  pela metade e as seguintes rodam normalmente: a linha já vista é pulada pelo hash (nunca regravada), a nova entra;
- respeita CONECTOR_ADIAR e CONECTOR_SO (o plano é o mesmo da execução normal; só tira as concluídas);
- o estado em memória das tabelas puladas não é relido da origem: o de-para (`existente`) vem do conector_origem sob
  demanda (como sempre), e na conciliação a tabela pulada tem as chaves vistas e a soma da origem refeitas do
  conector_origem pelo mesmo caminho da linha "igual" (`_secundarias_ja_carregadas`); as pendências abertas da
  interrompida nessas tabelas NÃO são copiadas (rodada pendencia-cadeia): ficam na execução em que nasceram, e todo
  leitor segue a cadeia de continuações (`controle.cadeia`, gravada no controle pelo motor) sem dupla contagem;
- marca as tabelas puladas como concluídas também na execução nova (`origem='continuada'`): a continuação de uma
  continuação funciona pela marca.

Regra das tabelas concluídas da execução interrompida Y (tabela de controle `conector_tabela_concluida`):
1. Marca: se Y tem marca (toda execução desta versão grava a marca de cada onda concluída e commitada), concluídas são
   exatamente as marcadas.
2. Dedução (execução anterior à marca, como a execução 11 da ProntoCardio): a tabela T do plano está concluída quando
   a imagem de Y registrou n > 0 linhas de T, a contagem desta execução também é n (mesmo arquivo), e o
   conector_origem tem EXATAMENTE n chaves principais de T com `imagem_id` = imagem de Y. Chave principal é a que não
   tem a forma das secundárias (`<chave>/<destino>` ou `<chave>/<destino>/<rótulo>`). Cada chave com a imagem de Y foi
   gravada por Y a partir de uma linha lida do mesmo arquivo, e o registro sai no mesmo commit da linha: n chaves
   distintas = as n linhas da tabela foram processadas e commitadas. Tabela com chave de imagem anterior (linha
   "igual" de uma importação mais antiga), linhas filtradas pelo mapa ou vazia NÃO é deduzida: roda de novo (pula pelo
   hash), o que é sempre seguro.
3. Nas duas regras, o total de chaves principais de T no conector_origem (de QUALQUER imagem) não pode passar da
   contagem desta execução: chave de linha que sumiu do arquivo (trazida por importação anterior) entraria nas chaves
   vistas refeitas e a conciliação divergiria; a tabela roda de novo (na dedução o total é exatamente n).
   Prova sem ler o conector_origem (rodada retomada-rapida): toda imagem do controle é da mesma base (resumo
   aceito) e contou T com n linhas; cada chave principal é uma linha distinta da base, logo não passam de n. Sem a
   prova, conta-se pelo índice da chave (uq_conector_origem_chave, sem ir à linha); a dedução para na primeira
   chave de outra imagem.
4. Tabela com coluna em duas fases (autorreferência ou ciclo declarado: NULL na linha, UPDATE no `_fase2` depois de
   todas as ondas) NUNCA é pulada: a referência adiada só existe na memória e a interrompida pode ter caído antes do
   `_fase2` (a marca da onda vem antes dele). Ela roda de novo; na linha "igual" cujo destino tem a coluna NULL, a
   referência adiada é refeita da linha lida (`CargaMapa._readiar`) e o `_fase2` a grava só se continuar NULL
   (`AND coluna IS NULL`: nunca sobrescreve).
5. Cadeia: se Y é ela mesma uma continuação (`contadores.continuar_de` = X) e falhou cedo (sem imagem, ou antes de
   marcar o que herdou), as concluídas de X entram também; as pendências de cada tabela pulada são lidas da cadeia
   da execução que a concluiu. A ponta da cadeia que caiu antes da imagem (e não continua outra) não traz nada,
   sem derrubar o que as outras concluíram (antes, o SemImagem dela subia e a continuação relia tudo).
7. Assinatura do mapa (decisão 121, 2026-12-04): a marca guarda a assinatura do mapa da tabela com que ela foi carregada
   (`mapa.assinatura_pulo`: as linhas declaradas da `assinatura_tabela` e toda linha do mapa com a tabela). Tabela marcada cuja assinatura atual é
   DIFERENTE da guardada não é pulada: roda de novo pelo hash (com a pendência mapa_alterado_aguarda_reprocessar, se
   for o caso, pela regra de sempre). Marca sem assinatura (anterior à decisão, ou da carga própria) segue as regras
   acima. A marca `continuada` repete a assinatura da marca que ela herda.
6. Base declarada (0094, ADR 0010): quando a origem da execução tem `continua_de_origem_id` (o administrador declarou
   que a origem nova lê a MESMA base da anterior, como a cópia do arquivo que passou a ser servida pelo servidor
   Firebird), as concluídas da última importação da origem anterior (e da cadeia dela) entram também, aceitando o
   resumo da imagem dela (sha256 do arquivo) como o da mesma base. Prova que difere (ODS, página, data de criação)
   recusa a herança; sem prova, vale a declaração, que fica no evento do cliente. Sem declaração: como sempre.
"""
import os
import sys

from . import carga
from .carga import AGORA, ORDEM


class NaoContinuavel(RuntimeError):
    pass


class SemImagem(NaoContinuavel):
    pass


def secundaria(chave, destinos):
    """Chave de linha secundária no conector_origem: `<chave>/<destino>` ou `<chave>/<destino>/<rótulo>`."""
    for dt in destinos:
        m = "/" + dt
        if chave.endswith(m) or (m + "/") in chave:
            return True
    return False


def _sql_principal(destinos):
    cond, args = [], []
    for dt in destinos:
        cond.append("LOCATE(CONCAT('/', %s, '/'), chave_original) = 0 AND RIGHT(chave_original, %s) <> CONCAT('/', %s)")
        args += [dt, len(dt) + 1, dt]
    return " AND ".join(cond) or "TRUE", args


def duas_fases(p):
    """A tabela tem coluna que pode ir para a fase 2 (autorreferência ou ciclo declarado em duas fases: NULL na
    linha, UPDATE no fim). A referência adiada vive só na memória até o `_fase2`: tabela assim nunca é pulada."""
    from .carga_mapa import _passos_em_duas_fases
    return any((c.get("referencia") in p["duas_fases"] and not c.get("passos")) or _passos_em_duas_fases(c, p)
               for cs in (p.get("colunas") or {}).values() for c in cs)


def _aceitos(sha256):
    """Resumos da imagem aceitos como a mesma base: um sha256 ou um conjunto (base declarada, regra 6)."""
    return {sha256} if isinstance(sha256, str) else set(sha256 or ())


def _total_principal(c, ctl, tabela, destinos, cache):
    """Chaves principais da tabela no conector_origem, de QUALQUER imagem. Só o índice uq_conector_origem_chave
    (tabela_origem, chave_original): a condição da chave principal está no próprio índice, sem ir à linha (antes, o
    agrupamento por imagem_id lia a linha de cada chave: 14,6 min no preparo da execução 24 da ProntoCardio). Uma vez
    por tabela na continuação inteira (`cache` vale para todos os elos da cadeia e da base declarada)."""
    tot = cache.setdefault("total", {})
    if tabela not in tot:
        cond, args = _sql_principal(destinos)
        c.execute("SELECT COUNT(*) FROM `%s`.conector_origem FORCE INDEX (uq_conector_origem_chave)"
                  " WHERE tabela_origem=%%s AND %s" % (ctl, cond), [tabela] + args)
        tot[tabela] = int(c.fetchone()[0])
        cache["consultas"] = cache.get("consultas", 0) + 1
    return tot[tabela]


def _outra_imagem(c, ctl, tabela, destinos, img, cache):
    """Há chave principal da tabela com imagem diferente de `img`? (dedução). Para na primeira: na tabela que a
    execução não leu inteira, a primeira chave já responde; só a tabela de fato deduzida é lida até o fim."""
    k = (tabela, img)
    out = cache.setdefault("outra", {})
    if k not in out:
        cond, args = _sql_principal(destinos)
        c.execute("SELECT 1 FROM `%s`.conector_origem FORCE INDEX (uq_conector_origem_chave)"
                  " WHERE tabela_origem=%%s AND imagem_id<>%%s AND %s LIMIT 1" % (ctl, cond), [tabela, img] + args)
        out[k] = c.fetchone() is not None
        cache["consultas"] = cache.get("consultas", 0) + 1
    return out[k]


def _mesma_base(c, ctl, tabela, n, aceitos, cache):
    """Prova SEM ler o conector_origem de que as chaves principais da tabela não passam de `n` (regra 3): toda imagem
    gravada no controle tem o MESMO resumo (arquivo idêntico, logo as mesmas chaves), aceito por esta execução, e
    contou a tabela com exatamente `n` linhas. Toda chave do conector_origem tem a imagem da execução que leu a linha
    (imagem nunca é apagada), e cada chave principal é uma linha distinta da tabela: de um arquivo só, com n linhas,
    saem no máximo n chaves. Resumos diferentes, mesmo os aceitos como a mesma base declarada (regra 6), NÃO provam:
    dois arquivos com a mesma contagem podem ter chaves diferentes (a chave que sumiu entre as duas cópias continua no
    conector_origem com a imagem velha). Sem a prova (mais de um resumo, resumo não aceito ou contagem diferente),
    conta-se pelo índice (_total_principal).
    Só vale para imagem de ARQUIVO, onde o sha256 é do conteúdo. Na leitura direta do servidor (`arquivo` começa por
    "servidor:", `tamanho_bytes`=0) o resumo é a identidade da base (ods, página, criação, nome, versão), que fica igual
    numa base viva enquanto as linhas mudam: a prova é recusada se houver qualquer imagem de servidor no controle."""
    if "imagens" not in cache:
        c.execute("SELECT id, sha256, arquivo, tamanho_bytes FROM `%s`.imagem" % ctl)
        linhas = c.fetchall()
        imgs = {int(i): s for i, s, _a, _t in linhas}
        cache["imagem_servidor"] = any(str(a or "").startswith("servidor:") or not int(tb or 0)
                                       for _i, _s, a, tb in linhas)
        c.execute("SELECT imagem_id, tabela_origem, registros FROM `%s`.imagem_tabela" % ctl)
        por_t = {}
        for i, t, r in c.fetchall():
            por_t.setdefault(t, {})[int(i)] = int(r)
        cache["imagens"] = (imgs, por_t)
    imgs, por_t = cache["imagens"]
    if cache.get("imagem_servidor"):
        return False
    resumos = set(imgs.values())
    if len(resumos) != 1 or not resumos <= aceitos:
        return False
    contadas = por_t.get(tabela, {})
    return all(contadas.get(i) == int(n) for i in imgs)


def _guardadas(c, ctl, cache):
    """I-3 (a): {tabela: assinatura declarada} guardada pela R2c no fim da carga (vazio sem a tabela de controle)."""
    if "assinatura_guardada_r2c" not in cache:
        try:
            c.execute("SELECT tabela_origem, assinatura FROM `%s`.conector_mapa_assinatura" % ctl)
            cache["assinatura_guardada_r2c"] = {x[0]: x[1] for x in c.fetchall()}
        except Exception:  # noqa: BLE001 (controle anterior à R2c: nada guardado, a tabela roda de novo)
            cache["assinatura_guardada_r2c"] = {}
    return cache["assinatura_guardada_r2c"]


def _uma(conn, ctl, anterior, plano, contagens, sha256, cache=None, batimento=None, ja=frozenset(), assinaturas=None):
    """Concluídas pela própria execução `anterior` (marca ou dedução), sem a cadeia. `ja`: tabelas já concluídas por
    um elo mais novo da cadeia (o mais novo vale; não são examinadas de novo). `assinaturas`: {tabela: assinatura
    atual do mapa} (regra 7; None = sem a conferência). Devolve também {tabela: assinatura guardada na marca}."""
    cache = {} if cache is None else cache
    with conn.cursor() as c:
        c.execute("SELECT id, sha256 FROM `%s`.imagem WHERE execucao_id=%%s" % ctl, (anterior,))
        r = c.fetchone()
        if not r:
            raise SemImagem("a execução %d não gravou a imagem: não há o que continuar" % anterior)
        img, sha = r
        if not sha or sha not in _aceitos(sha256):
            raise NaoContinuavel("o arquivo mudou desde a execução %d (sha256 diferente): importe de novo" % anterior)
        c.execute("SELECT tabela_origem, assinatura_mapa FROM `%s`.conector_tabela_concluida WHERE execucao_id=%%s"
                  % ctl, (anterior,))
        # a marca da carga própria (concluidas_propria) não entra aqui: só a da carga pelo mapa decide marca × dedução
        assin = {x[0]: x[1] for x in c.fetchall() if x[0] not in ORDEM}
        marcadas = set(assin)
        c.execute("SELECT tabela_origem, registros FROM `%s`.imagem_tabela WHERE imagem_id=%%s" % ctl, (img,))
        lidas = {t: int(n) for t, n in c.fetchall()}
        aceitos = _aceitos(sha256) | set(cache.get("mesma_base") or ())
        refazer, decl = carga.refazer(), cache.get("assinatura_decl")
        saida = set()
        for i, p in enumerate(plano):
            if batimento is not None:
                batimento(i, len(plano))
            t = p["tabela"]
            if t in ja or (marcadas and t not in marcadas):
                continue
            if t in refazer:  # I-3: o job pedido em CONECTOR_REFAZER nunca é pulado (nem pela marca)
                cache.setdefault("refazer", set()).add(t)
                continue
            n = int(contagens.get(t, -1))
            if marcadas:
                # regra 7 (decisão 121): o mapa da tabela mudou desde a carga marcada; roda de novo pelo hash
                if assinaturas is not None and assin.get(t) and assin[t] != assinaturas.get(t):
                    cache.setdefault("assinatura_mudou", set()).add(t)
                    continue
                # I-3 (a): marca sem assinatura (gravada pelo código anterior à decisão 121): confere a assinatura
                # declarada guardada pela R2c (conector_mapa_assinatura) com a atual; sem ela, não se sabe: roda
                if assinaturas is not None and not assin.get(t) and decl is not None \
                        and _guardadas(c, ctl, cache).get(t) != decl.get(t):
                    cache.setdefault("assinatura_mudou", set()).add(t)
                    continue
                # regra 3: mais chaves principais (de qualquer imagem) que linhas no arquivo = chave antiga que sumiu
                # do arquivo e entraria nas vistas refeitas (a conciliação divergiria); a tabela roda de novo
                if _mesma_base(c, ctl, t, n, aceitos, cache) or _total_principal(c, ctl, t, p["destinos"], cache) <= n:
                    saida.add(t)
                continue
            if lidas.get(t, 0) <= 0 or lidas.get(t, 0) != n:
                continue
            # dedução: as n chaves principais da tabela são todas da imagem de Y (nenhuma de outra imagem e n no total)
            if _outra_imagem(c, ctl, t, p["destinos"], img, cache):
                continue
            if _total_principal(c, ctl, t, p["destinos"], cache) == n:
                saida.add(t)
        cache.setdefault("assinatura_guardada", {}).update({t: assin.get(t) for t in saida})
        return saida, ("marca" if marcadas else "deducao"), img


def concluidas(conn, ctl, anterior, plano, contagens, sha256, contadores_de=None, _heranca=True, _cache=None,
               batimento=None, _ja=frozenset(), assinaturas=None, assinaturas_decl=None):
    """Tabelas do plano concluídas pela execução `anterior` (regra no cabeçalho). Devolve {"tabelas": set,
    "regra": "marca"|"deducao" (com "+cadeia" quando herdou), "imagem_anterior": id, "origem": {tabela: execução
    das pendências}, "duas_fases": tabelas refeitas por terem coluna em duas fases}. Recusa se o arquivo não é o
    mesmo. `contadores_de(id)`: contadores da execução (cadeia de continuações; None = sem cadeia). `batimento(i,
    n)`: chamado a cada tabela examinada (painel: batimento e leitura da pausa no preparo; pode levantar a pausa).
    `assinaturas`: {tabela: assinatura atual do mapa} (regra 7); a saída traz "assinaturas" ({tabela pulada:
    assinatura da marca que a concluiu, ou None}) e "assinatura_mudou" (tabelas marcadas que rodam de novo)."""
    _cache = {} if _cache is None else _cache
    if assinaturas_decl is not None:  # I-3 (a): {tabela: assinatura_tabela atual}, para a marca sem assinatura
        _cache["assinatura_decl"] = assinaturas_decl
    de = None
    if contadores_de is not None:
        de = (contadores_de(anterior) or {}).get("continuar_de")
    base = base_declarada(conn, anterior) if _heranca else None
    # a prova da mesma base (_mesma_base) aceita as imagens da base declarada desde o primeiro elo
    _cache.setdefault("mesma_base", set()).update(_aceitos(sha256))
    if base and base["aceita"]:
        _cache["mesma_base"].update(base["sha256_aceitos"])
    try:
        tabs, regra, img = _uma(conn, ctl, anterior, plano, contagens, sha256, _cache, batimento, _ja, assinaturas)
    except SemImagem:
        if not de:
            raise
        tabs, regra, img = set(), "sem_imagem", None
    origem = {t: anterior for t in tabs}
    if de:  # a continuação `anterior` falhou antes de marcar o que herdou: herda da que ela continuava
        try:
            r = concluidas(conn, ctl, int(de), plano, contagens, sha256, contadores_de, _heranca=False, _cache=_cache,
                           batimento=batimento, _ja=_ja_cadeia(_ja, origem, _cache), assinaturas=assinaturas)
        except SemImagem:  # a ponta da cadeia caiu antes da imagem (e não continua outra): não traz nada
            r = {"origem": {}, "regra": "sem_imagem", "imagem_anterior": None}
            regra = "%s+cadeia(%d:sem_imagem)" % (regra, int(de))
        else:
            regra = "%s+cadeia(%d)" % (regra, int(de))
        for t, e in r["origem"].items():
            origem.setdefault(t, e)
        img = img or r["imagem_anterior"]
    if base and base["aceita"]:  # regra 6: a origem anterior com a mesma base, declarada pelo administrador
        try:
            r = concluidas(conn, ctl, base["execucao_anterior"], plano, contagens,
                           _aceitos(sha256) | set(base["sha256_aceitos"]), contadores_de, _heranca=False,
                           _cache=_cache, batimento=batimento, _ja=_ja_cadeia(_ja, origem, _cache),
                           assinaturas=assinaturas)
            for t, e in r["origem"].items():
                origem.setdefault(t, e)
            regra = "%s+base_declarada(%d:%s)" % (regra, base["origem_anterior"], base["prova"])
            img = img or r["imagem_anterior"]
        except NaoContinuavel:
            regra += "+base_declarada_sem_imagem_igual"
    elif base:
        regra += "+base_declarada_recusada(%s)" % base["prova"]
    refazer = {p["tabela"] for p in plano if p["tabela"] in origem and duas_fases(p)}
    for t in refazer:
        origem.pop(t)
    saida = {"tabelas": set(origem), "regra": regra, "imagem_anterior": img, "origem": origem,
             "duas_fases": sorted(refazer),
             "assinaturas": {t: (_cache.get("assinatura_guardada") or {}).get(t) for t in origem},
             "assinatura_mudou": sorted(set(_cache.get("assinatura_mudou") or ()) - set(origem))}
    if base:
        saida["base_equivalente"] = base
    return saida


def _ja_cadeia(ja, origem, cache):
    """Tabelas que o elo mais velho não examina: as concluídas por um elo mais novo e as que um elo mais novo marcou
    com assinatura do mapa diferente da atual (regra 7: rodam de novo, e um elo velho não as pula)."""
    return frozenset(ja) | set(origem) | set(cache.get("assinatura_mudou") or ())


def base_declarada(conn, anterior):
    """Continuidade declarada da origem da execução `anterior` (plataforma.base_equivalente) ou None."""
    from . import plataforma
    return plataforma.base_equivalente(conn, anterior)


def assinatura_marca(cm, tabela, origem="carregada"):
    """Decisão 121: assinatura do mapa guardada na marca. Carregada: a do mapa desta execução (cm.mapa_exec; a carga
    própria não tem mapa: None). Continuada: a da marca herdada (cm.pular_assinatura; None quando a herdada não tinha)."""
    if origem == "continuada":
        return (getattr(cm, "pular_assinatura", None) or {}).get(tabela)
    me = getattr(cm, "mapa_exec", None)
    if not me:
        return None
    cache = cm.__dict__.setdefault("_assinatura_marca", {})
    if tabela not in cache:
        from . import mapa
        cache[tabela] = mapa.assinatura_pulo(me, tabela)
    return cache[tabela]


def marcar(cm, tabelas, onda=None, origem="carregada"):
    """Marca de tabela concluída (depois do commit da onda): base da continuação, com a assinatura do mapa da
    tabela (decisão 121, regra 7)."""
    tabelas = sorted(set(tabelas))
    if not tabelas:
        return
    with cm._c() as c:
        c.executemany("INSERT INTO %s.conector_tabela_concluida (execucao_id, imagem_id, tabela_origem, onda, origem,"
                      " assinatura_mapa, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%s) ON DUPLICATE KEY UPDATE"
                      " onda=VALUES(onda), origem=VALUES(origem), assinatura_mapa=VALUES(assinatura_mapa),"
                      " alterado_em=%s, versao=versao+1" % (cm.ctl, AGORA, AGORA),
                      [(cm.eid, cm.img, t, onda, origem, assinatura_marca(cm, t, origem)) for t in tabelas])
    cm._commit()
    from . import pendencia_cadastro  # decisão 77: pendências de cadastro no banco do cliente, por tabela concluída
    pendencia_cadastro.ao_fim_das_tabelas(cm, tabelas)



# Carga própria (carga.py): só o grupo do atendimento (a tabela longa e as duas que ele consome) pode ser pulado, e
# só inteiro. O paciente não: as subentidades e o endereço que aguarda a evidência do CEP dependem da linha da origem.
GRUPO_PROPRIA = ("REALTA", "RECADATE", "ATCABECATEND")
# pendências que a conciliação da carga própria gera de novo nesta execução (não são repetidas, senão contariam 2×)
CONCILIACAO_PROPRIA = ("apagada_aguarda_sincronizar", "edicao_no_destino")


def concluidas_propria(conn, ctl, anterior, presentes, contagens, sha256, contadores_de=None):
    """Grupo do atendimento da carga própria concluído por uma execução da cadeia (`anterior`, e as que ela
    continuava): {tabela: execução} ou {} (roda de novo). Exige, na execução E que o concluiu:
    1. marca de TODAS as tabelas do grupo presentes (carga.Carga.executar marca o grupo depois do commit do
       atendimento e das fichas e altas; execução anterior à marca, como a 11 da ProntoCardio, nunca é pulada);
    2. a imagem de E é o mesmo arquivo (sha256);
    3. o conector_origem tem EXATAMENTE a contagem desta execução de chaves de cada tabela (toda linha lida é
       registrada, gravada ou recusada; chave a mais = linha que sumiu do arquivo; a menos = não concluída);
    4. nenhuma linha alterada à espera do Sincronizar (`alteracao_aguarda_sincronizar` em E): a reexecução a poria
       fora da soma, e o estado guardado não distingue. Na dúvida, não pula."""
    grupo = [t for t in GRUPO_PROPRIA if t in presentes]
    if "ATCABECATEND" not in grupo:
        return {}
    r = _propria(conn, ctl, anterior, grupo, contagens, sha256, contadores_de)
    if r:
        return r
    base = base_declarada(conn, anterior)  # regra 6: a cadeia da origem anterior com a mesma base declarada
    if base and base["aceita"]:
        return _propria(conn, ctl, base["execucao_anterior"], grupo, contagens,
                        _aceitos(sha256) | set(base["sha256_aceitos"]), contadores_de)
    return {}


def _propria(conn, ctl, anterior, grupo, contagens, sha256, contadores_de):
    e, vistos = int(anterior), set()
    with conn.cursor() as c:
        while e and e not in vistos:
            vistos.add(e)
            c.execute("SELECT tabela_origem FROM `%s`.conector_tabela_concluida WHERE execucao_id=%%s" % ctl, (e,))
            if set(grupo) <= {x[0] for x in c.fetchall()}:
                break
            de = (contadores_de(e) or {}).get("continuar_de") if contadores_de else None
            e = int(de) if de else None
        if not e or e not in vistos:
            return {}
        c.execute("SELECT sha256 FROM `%s`.imagem WHERE execucao_id=%%s" % ctl, (e,))
        r = c.fetchone()
        if not r or not r[0] or r[0] not in _aceitos(sha256):
            return {}
        for t in grupo:  # M14 (R18): `<REG>/cobertura_*` são registros derivados da ficha, não linhas da origem
            c.execute("SELECT COUNT(*) FROM `%s`.conector_origem WHERE tabela_origem=%%s"
                      " AND INSTR(chave_original, '/')=0" % ctl, (t,))
            if int(c.fetchone()[0]) != int(contagens.get(t, -1)):
                return {}
        marcas = ",".join(["%s"] * len(grupo))
        from . import controle  # a pendência fica onde nasceu: a de E pode estar numa execução anterior da cadeia
        ids = ",".join(str(x) for x in controle.cadeia_cur(c, ctl, e, contadores_de))
        c.execute("SELECT COUNT(*) FROM `%s`.pendencia WHERE execucao_id IN (%s)"
                  " AND regra='alteracao_aguarda_sincronizar' AND tabela_origem IN (%s)" % (ctl, ids, marcas), grupo)
        if int(c.fetchone()[0]):
            return {}
    return {t: e for t in grupo}


def _vigencia(c, ctl, origem):
    """(condição SQL das pendências vigentes das tabelas puladas, sem o filtro de tabela) para `origem` {tabela:
    execução que a concluiu}: a união das cadeias dessas execuções e, de cada tabela, só a pendência da execução que a
    carregou (controle.vigentes_cur), como no relatório L10."""
    from . import controle
    ids = set()
    for e in set(int(x) for x in origem.values()):
        ids.update(controle.cadeia_cur(c, ctl, e))
    cond = controle.pendencias_da_cadeia(ctl, ids, "p", "aberta")
    vig = controle.vigentes_cur(c, ctl, origem)
    return cond, vig


# recusas-fase3 (R3b): teto, em segundos, da contagem exata (cadeia sem a execução que carregou a tabela); passado o
# teto, a contagem cai na aproximada (chaves distintas abertas da cadeia). 0 desliga o teto.
TETO_HERDADAS_S = int(os.environ.get("CONECTOR_HERDADAS_TETO_S", "600"))
ERRO_TETO = 1969  # MariaDB: max_statement_time excedido


def _filtro_herdadas(ctl, excluir_regras):
    """Filtro comum das contagens herdadas: aberta por linha (sem a agregada nem o aviso agregável, que contam por
    agregadas_da_cadeia) e sem as regras que a execução refaz."""
    from . import carga
    agreg = ",".join("'%s'" % r for r in sorted(carga.AGREGADAS))
    regras = [r for r in excluir_regras if r.isidentifier()]
    f = " AND p.amostra IS NULL AND NOT (p.gravidade='baixa' AND p.regra IN (%s))" % agreg
    if regras:
        f += " AND p.regra NOT IN (%s)" % ",".join("'%s'" % r for r in regras)
    return f


def _agregar_tabela(c, ctl, cond, vig, t, excluir_regras=(), aproximadas=None):
    """Contagem agregada (tabela, regra, gravidade, detalhe, n) das pendências vigentes de UMA tabela pulada: uma
    consulta por tabela, com batimento e pausa entre elas.

    recusas-fase3 (R3b, importações 29 e 30): a condição exata da cadeia (NOT EXISTS e situação da ocorrência mais
    recente, por subconsulta correlacionada) levou mais de 43 min sobre 5 execuções, com 322 M linhas examinadas.
    - Tabela com a execução que a CARREGOU (vigentes de uma execução só, o caso de toda execução com a marca): a
      vigente é a pendência aberta dessa execução (a repetição noutra execução da cadeia é a mesma pendência, contada
      uma vez); conta-se direto, agrupado por regra, gravidade e detalhe, sem subconsulta.
    - Sem a marca (vigentes da cadeia inteira): a condição exata de sempre, com teto (TETO_HERDADAS_S); passado o teto,
      as chaves distintas abertas da cadeia por regra, gravidade e detalhe (aproximação só do resumo da execução).
      A aproximada nunca passa por exata: linha no log da execução com a tabela e a palavra "aproximada", e a tabela
      entra em `aproximadas` (o chamador a leva a `cm.herdadas_aproximadas` e ao resumo da execução)."""
    from . import controle
    b, filtro = controle._b(ctl), _filtro_herdadas(ctl, excluir_regras)
    ids = sorted({int(x) for x in vig.get(t) or ()})
    if len(ids) == 1:
        c.execute("SELECT p.tabela_origem, p.regra, p.gravidade, p.detalhe, COUNT(*) FROM %s.pendencia p"
                  " WHERE p.tabela_origem=%%s AND p.execucao_id=%d AND p.situacao='aberta'%s"
                  " GROUP BY p.tabela_origem, p.regra, p.gravidade, p.detalhe" % (b, ids[0], filtro), (t,))
        return [tuple(x[:4]) + (int(x[4]),) for x in c.fetchall()]
    cv = controle.condicao_vigente(ctl, {t: vig[t]}, "p", excluir_regras)
    teto = "SET STATEMENT max_statement_time=%d FOR " % TETO_HERDADAS_S if TETO_HERDADAS_S > 0 else ""
    try:
        c.execute(teto + "SELECT p.tabela_origem, p.regra, p.gravidade, p.detalhe, COUNT(*) FROM %s.pendencia p"
                  " WHERE %s AND p.tabela_origem=%%s%s AND %s GROUP BY p.tabela_origem, p.regra, p.gravidade, p.detalhe"
                  % (b, cond, filtro, cv), (t,))
    except Exception as e:  # noqa: BLE001 - só o teto cai na aproximada; o resto sobe
        if not (getattr(e, "args", None) and e.args[0] == ERRO_TETO) or not ids:
            raise
        print("pendências herdadas de %s: contagem aproximada (passou do teto de %d s)" % (t, TETO_HERDADAS_S),
              file=sys.stderr, flush=True)
        if aproximadas is not None:
            aproximadas.append(t)
        c.execute("SELECT p.tabela_origem, p.regra, p.gravidade, p.detalhe, COUNT(DISTINCT p.chave_original)"
                  " FROM %s.pendencia p WHERE p.tabela_origem=%%s AND p.execucao_id IN (%s) AND p.situacao='aberta'%s"
                  " GROUP BY p.tabela_origem, p.regra, p.gravidade, p.detalhe"
                  % (b, ",".join(str(x) for x in ids), filtro), (t,))
    return [tuple(x[:4]) + (int(x[4]),) for x in c.fetchall()]


def _aproximadas(cm):
    """Lista das tabelas com a contagem herdada aproximada (passou do teto), no `cm`, para o resumo da execução."""
    a = cm.__dict__.get("herdadas_aproximadas")
    if a is None:
        a = cm.__dict__["herdadas_aproximadas"] = []
    return a


def _ids_anteriores(c, cm):
    """Execuções anteriores da cadeia desta continuação: a cadeia da continuada (e das que concluíram as puladas); a
    desta execução pode ainda não ter o elo."""
    from . import controle
    pul = getattr(cm, "pular", None)  # a carga própria guarda {tabela: execução que a concluiu} em `pular`
    raiz = {int(x) for x in [getattr(cm, "continuar_de", None)] + list((getattr(cm, "pular_de", None) or {})
                                                                        .values())
            + list(pul.values() if isinstance(pul, dict) else ()) if x}
    return sorted({int(x) for r in raiz for x in controle.cadeia_cur(c, cm.ctl, r)} - {int(cm.eid)})


def _agregaveis_tabela(c, ctl, ids, t):
    """Decisão 65, uma tabela: (tabela, regra, gravidade, detalhe, n) dos avisos agregáveis abertos das execuções
    `ids`: a soma das linhas agregadas e, do aviso agregável antigo (linha a linha, de antes desta versão), as chaves
    DISTINTAS (as continuações antigas o repetiam por chave). Sem subconsulta correlacionada: faixa do
    ix_pendencia_mesma (tabela, regra)."""
    from . import carga, controle
    regras = sorted(carga.AGREGADAS)
    marcas, lista = ",".join(["%s"] * len(regras)), ",".join(str(int(x)) for x in ids)
    c.execute("SELECT regra, gravidade, detalhe, SUM(quantidade) FROM %s.pendencia WHERE tabela_origem=%%s"
              " AND regra IN (%s) AND chave_original LIKE '*%%%%' AND amostra IS NOT NULL AND gravidade='baixa'"
              " AND execucao_id IN (%s) AND situacao='aberta' GROUP BY regra, gravidade, detalhe"
              % (controle._b(ctl), marcas, lista), [t] + regras)
    saida = [(t, r, g, d, int(n)) for r, g, d, n in c.fetchall()]
    c.execute("SELECT regra, gravidade, detalhe, COUNT(DISTINCT chave_original) FROM %s.pendencia"
              " WHERE tabela_origem=%%s AND regra IN (%s) AND amostra IS NULL AND gravidade='baixa'"
              " AND execucao_id IN (%s) AND situacao='aberta' GROUP BY regra, gravidade, detalhe"
              % (controle._b(ctl), marcas, lista), [t] + regras)
    return saida + [(t, r, g, d, int(n)) for r, g, d, n in c.fetchall()]


def agregadas_da_cadeia(cm, tabelas, cur=None, parar=None):
    """Decisão 65: avisos agregáveis das execuções ANTERIORES da cadeia, de toda tabela do plano (pulada ou refeita),
    em contagem para o resumo. Esta execução nunca os grava de novo (a linha já vista não regrava o agregável; só a
    linha nova agrega), e `_agregar_tabela` os deixa de fora: cada aviso conta uma vez, onde nasceu. A carga parcial
    interrompida (a parte já gravada) e a que a terminou (o resto) somam. Uma consulta por tabela; `parar()` entre
    elas (cancelamento da contagem em segundo plano)."""
    def _rodar(c):
        ids = _ids_anteriores(c, cm)
        saida = []
        for t in sorted(set(tabelas)) if ids else ():
            if parar and parar():
                break
            saida.extend(_agregaveis_tabela(c, cm.ctl, ids, t))
        return saida
    if not tabelas:
        return []
    if cur is not None:
        return _rodar(cur)
    with cm._c() as c:
        return _rodar(c)


def repetir_pendencias(cm, origem, progresso=None, excluir_regras=(), entre_tabelas=None):
    """Pendências abertas nas tabelas puladas, HERDADAS da cadeia sem cópia (rodada pendencia-cadeia, 2026-11-24).

    A pendência fica na execução em que nasceu. Antes, cada pedaço era copiado para a execução nova (`INSERT ...
    SELECT`): a execução 13 da ProntoCardio copiou 35.980.210 linhas da 11 e a 14 levaria mais de um dia copiando as da
    13 (a tabela chegou a 18,5 GB). Agora nada é gravado: todo leitor (relatório L10, resolução, este resumo) segue a
    cadeia de continuações (controle.cadeia) sem dupla contagem (controle.pendencias_da_cadeia). Aqui só sai a
    contagem agregada no servidor para o resumo da execução (`cm.pend_repetidas`: tabela, regra, gravidade, detalhe,
    n), nunca as linhas. `origem` {tabela: execução que a concluiu}: a cadeia lida é a união das cadeias dessas
    execuções (a continuação que só marcou `continuada` não tem as pendências: estão na que carregou), e de cada tabela
    só vale a pendência da execução que a carregou (controle.vigentes_cur), como no relatório L10.

    Uma consulta por tabela (rodada retomada-rapida, 2026-11-25): a agregação única das 41 M pendências herdadas da
    execução 24 da ProntoCardio ficou 17 min sem batimento e sem ler a pausa. `progresso(n)` é chamado depois de cada
    tabela (batimento) e `entre_tabelas()` também (pode levantar a pausa: nada foi gravado, a próxima continuação
    refaz a contagem sem duplicar nada). A carga pelo mapa usa `PendenciasHerdadas` (em segundo plano). Devolve o
    total herdado."""
    tabelas = sorted(origem)
    if not tabelas:
        return 0
    agg = []
    with cm._c() as c:
        cond, vig = _vigencia(c, cm.ctl, origem)
        for t in tabelas:
            agg.extend(_agregar_tabela(c, cm.ctl, cond, vig, t, excluir_regras, _aproximadas(cm)))
            if progresso:
                progresso(sum(x[4] for x in agg))
            if entre_tabelas:
                entre_tabelas()
    cm.pend_repetidas.extend(agg)
    return sum(x[4] for x in agg)


def _conexao_irma(cr):
    """Conexão nova com as mesmas credenciais da conexão `cr` (pymysql) do motor: a contagem em segundo plano nunca
    divide a conexão da carga."""
    import pymysql

    def _s(v):
        return v.decode() if isinstance(v, (bytes, bytearray)) else v
    return pymysql.connect(host=cr.host, port=cr.port, user=_s(cr.user), password=cr.password or b"",
                           database=_s(cr.db), charset="utf8mb4", autocommit=True, connect_timeout=10)


class PendenciasHerdadas:
    """Resumo das pendências herdadas da cadeia (repetir_pendencias) em SEGUNDO PLANO, com conexão própria, para a
    carga começar logo (rodada retomada-rapida): a contagem é só para o resumo da execução e nada a espera até a
    conciliação. Uma consulta por tabela; `esperar` (na conciliação) junta o resultado em `cm.pend_repetidas` e dá
    batimento enquanto espera; `cancelar` (pausa ou falha) para entre as tabelas e mata a consulta em curso. Nada é
    gravado: a execução que pausa no meio não deixa contagem pela metade (a próxima continuação refaz tudo).
    Sem conexão própria (teste com conexão falsa), a contagem roda no `esperar`, na própria conexão."""

    def __init__(self, cm, origem, excluir_regras=(), conectar=None, tabelas=()):
        self.cm, self.origem, self.excluir = cm, dict(origem), tuple(excluir_regras)
        self.tabelas = tuple(tabelas)  # decisão 65: tabelas do plano para agregadas_da_cadeia (depois das puladas)
        self.conectar = conectar or (lambda: _conexao_irma(cm.cr))
        self.agg, self.feitas, self.erro, self.cancelada = [], 0, None, False
        self._linha = self._cn = self._id = None
        self.aproximadas = []  # tabelas cuja contagem passou do teto (aproximada): vão ao resumo no esperar

    def iniciar(self):
        import threading
        if not self.origem:
            return self
        try:
            self._cn = self.conectar()
        except Exception:  # noqa: BLE001 - sem conexão própria: conta no esperar
            self._cn = None
            return self
        self._linha = threading.Thread(target=self._rodar, name="pendencias-herdadas", daemon=True)
        self._linha.start()
        return self

    def _rodar(self):
        try:
            with self._cn.cursor() as c:
                c.execute("SELECT CONNECTION_ID()")
                self._id = int(c.fetchone()[0])
                cond, vig = _vigencia(c, self.cm.ctl, self.origem)
                for t in sorted(self.origem):
                    if self.cancelada:
                        return
                    self.agg.extend(_agregar_tabela(c, self.cm.ctl, cond, vig, t, self.excluir, self.aproximadas))
                    self.feitas += 1
                self.agg.extend(agregadas_da_cadeia(self.cm, self.tabelas, cur=c, parar=lambda: self.cancelada))
                if self.cancelada:
                    return
        except Exception as e:  # noqa: BLE001 - registrada; o esperar refaz na conexão da carga
            self.erro = e
        finally:
            try:
                self._cn.close()
            except Exception:  # noqa: BLE001
                pass

    def esperar(self, progresso=None, intervalo=10.0):
        """Junta o resultado (`cm.pend_repetidas`) e devolve o total. `progresso(feitas, total)` a cada `intervalo`
        enquanto a contagem não acaba (batimento da execução)."""
        tot = len(self.origem)
        if not tot:
            return 0
        if self._linha is not None:
            while self._linha.is_alive():
                self._linha.join(intervalo)
                if self._linha.is_alive() and progresso:
                    progresso(self.feitas, tot)
        if self._linha is None or self.erro is not None or self.cancelada:
            # reserva (sem conexão própria, linha caída ou cancelada): conta na conexão da carga, mas com o mesmo
            # batimento por tabela (a agregação sem batimento das 41 M da execução 24 ficou 17 min parecendo órfã)
            self.agg, feitas = [], [0]

            def _bat(_n):
                feitas[0] += 1
                if progresso:
                    progresso(feitas[0], tot)
            n = repetir_pendencias(self.cm, self.origem, _bat, self.excluir)
            ag = agregadas_da_cadeia(self.cm, self.tabelas)
            self.cm.pend_repetidas.extend(ag)
            return n + sum(x[4] for x in ag)
        self.cm.pend_repetidas.extend(self.agg)
        _aproximadas(self.cm).extend(self.aproximadas)
        return sum(x[4] for x in self.agg)

    def cancelar(self):
        """Pausa ou falha da execução: para entre as tabelas e mata a consulta em curso (pela conexão da carga)."""
        self.cancelada = True
        if self._linha is not None and self._linha.is_alive() and self._id:
            try:
                with self.cm.cr.cursor() as c:
                    c.execute("KILL QUERY %d" % int(self._id))
            except Exception:  # noqa: BLE001 - a linha é daemon: termina sozinha
                pass


def reconstruir(cm, p):
    """Estado da conciliação de uma tabela pulada, do conector_origem (nunca da origem): chaves vistas e soma da
    origem pelo mesmo caminho da linha "igual" de uma reexecução."""
    t, dts = p["tabela"], p["destinos"]
    ents = [cm._nome_ent(t, dt) for dt in dts]
    if t not in cm.existente:
        cm._carregar_existente(t)
    vistas = cm.vistas.setdefault(t, set())
    for chave, ant in list(cm.existente[t].items()):
        if secundaria(chave, dts):
            continue
        vistas.add(chave)
        if ant[0] is not None:
            cm._secundarias_ja_carregadas(p, ents, chave, "igual", ant)
    cm.cont["puladas_continuacao"] = cm.cont.get("puladas_continuacao", 0) + len(vistas)


def medir_preparo(codigo, anterior, sha256=None):
    """Modo de medição (rodada retomada-rapida): o preparo de uma continuação de `anterior` SEM gravar nada (nem na
    plataforma, nem no controle, nem no cliente): tabelas concluídas da cadeia e da base declarada e o grupo da carga
    própria, com o tempo e o número de consultas ao conector_origem. As contagens são as da imagem de `anterior` (a
    continuação conta a origem de novo; mesma base, mesmas contagens) e o resumo aceito é o dela, salvo `sha256`.
    Saída só com contagens e tempos (regra 5)."""
    import os
    import time
    from . import banco, carga_mapa, controle, mapa, motor, plataforma
    conn = banco.conectar(os.environ.get("CONECTOR_PLATAFORMA_BANCO", "plataforma"))
    try:
        ctl = controle.nome_ctl(codigo)
        with conn.cursor() as c:
            c.execute("SELECT id, sha256 FROM `%s`.imagem WHERE execucao_id=%%s" % ctl, (int(anterior),))
            img, sha = c.fetchone()
            c.execute("SELECT tabela_origem, registros FROM `%s`.imagem_tabela WHERE imagem_id=%%s" % ctl, (img,))
            contagens = {t: int(n) for t, n in c.fetchall()}
        _, _, carregar = motor.tabelas_da_passada(contagens)
        with conn.cursor() as c:  # recusas-e2 U1: as FKs do banco do cliente para a trava da referência gerada
            esquema = plataforma._cliente(c, codigo, travar=False)["banco_nome"]
        plano = carga_mapa.planejar(carga_mapa.preparar_fks(mapa.carregar_execucao(), conn, esquema), carregar)
        cad = lambda e: (plataforma.consultar(conn, e) or {}).get("contadores")  # noqa: E731
        cache, batidas = {}, []
        t0 = time.monotonic()
        r = concluidas(conn, ctl, int(anterior), plano, contagens, sha256 or sha, cad, _cache=cache,
                       batimento=lambda i, n: batidas.append(i))
        t1 = time.monotonic()
        rp = concluidas_propria(conn, ctl, int(anterior), carregar, contagens, sha256 or sha, cad)
        t2 = time.monotonic()
        return {"execucao_anterior": int(anterior), "tabelas_plano": len(plano), "tabelas_puladas": len(r["tabelas"]),
                "linhas_puladas": sum(contagens.get(t, 0) for t in r["tabelas"]), "regra": r["regra"],
                "refeitas_duas_fases": len(r["duas_fases"]), "consultas_conector_origem": cache.get("consultas", 0),
                "batimentos": len(batidas), "segundos_concluidas": round(t1 - t0, 2),
                "carga_propria_pulada": sorted(rp), "segundos_carga_propria": round(t2 - t1, 2),
                "segundos_preparo": round(t2 - t0, 2)}
    finally:
        conn.close()


if __name__ == "__main__":  # python -m sante_conector.continuar medir <cliente> <execução anterior>
    import json
    import sys
    if len(sys.argv) != 4 or sys.argv[1] != "medir":
        sys.exit("uso: python -m sante_conector.continuar medir <cliente> <execução anterior>")
    print(json.dumps(medir_preparo(sys.argv[2], int(sys.argv[3])), ensure_ascii=False))
