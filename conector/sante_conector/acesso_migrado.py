"""Usuário migrado: vínculo com o estabelecimento e grupo de acesso da origem (dono, 07/12/2026).

Achado: a carga gravava os usuários (L3, `carga.Carga._usuarios`) sem o vínculo com o estabelecimento
(`usuario_estabelecimento`) e sem o grupo (`usuario_perfil`). A tela Usuários lista só quem tem vínculo vigente com o
estabelecimento e a autorização vem do perfil: os 1.086 usuários do ensaio ficavam invisíveis e sem permissão.

Roda depois da carga do mapa, em toda execução (importar e Sincronizar), no banco do cliente. Os grupos
(TBGRUUSU -> perfil_acesso) entram na L5, depois do usuário; por isso a ligação fica nesta etapa e não no L3.

Regras:
1. **Vínculo.** Todo usuário migrado com linha no destino (`conector_origem` TBUSERS -> usuario) que não tem NENHUMA
   linha em `usuario_estabelecimento` para o estabelecimento principal da carga (o mesmo de `carga._estab_principal`:
   o de menor chave entre os carregados da origem) ganha o vínculo, vigente desde a data do banco, como estabelecimento
   padrão de entrada se o usuário não tiver outro padrão vigente. Vínculo encerrado ou excluído pelo cliente não é
   recriado (a decisão do cliente vence).
2. **Grupo.** A coluna GRUPO do usuário na origem aponta para o grupo pela chave (o nome do grupo, a mesma chave de
   `conector_origem` TBGRUUSU). O perfil é atribuído no estabelecimento principal, vigente desde a data do banco:
   - "da etapa" é a atribuição criada pela conta de migração e nunca alterada nem excluída por outra conta (o produto
     corrige a linha no lugar no modo `corrigir`, mantendo criado_por: quem mexeu por último decide);
   - já tem o perfil do grupo vigente: nada muda (a atribuição da etapa de outro perfil, se houver, sai);
   - o cliente atribuiu, corrigiu, encerrou ou excluiu alguma atribuição do usuário: fica como está
     (`perfil_do_cliente_mantido`);
   - senão (só atribuições da etapa, ou nenhuma): a vigente da etapa de outro perfil é encerrada ontem (ou excluída
     logicamente, se começou hoje) e o perfil do grupo é atribuído (`perfil_trocado`; `perfil_reatribuido` quando o
     grupo volta na origem depois de a etapa encerrar a atribuição);
   - GRUPO vazio, grupo não carregado (recusado ou ausente) ou grupo inativo (o produto recusa atribuir grupo
     inativo e o login o ignora): nada atribuído, a atribuição vigente da etapa é encerrada e fica a pendência média
     `usuario_sem_grupo`, `grupo_nao_carregado` ou `grupo_inativo`, salvo se o cliente já pôs um perfil vigente;
   - origem cuja coluna não pôde ser lida: pendência alta `grupo_origem_ilegivel` (nada decidido sobre o grupo).
3. **Conferência.** Depois de gravar, a etapa conta os usuários migrados sem vínculo vigente com o estabelecimento
   principal, relidos do banco: sem linha nenhuma é falha desta etapa (pendência alta `usuario_sem_vinculo`, o
   esperado é zero); com o vínculo encerrado pelo cliente, só a contagem. Devolve as contagens para o relatório.

Limite conhecido: origem com mais de um estabelecimento liga todos ao principal (a carga já deixa a pendência
`varios_estabelecimentos_atendimento_no_principal`); o vínculo nos demais é do cliente, pela tela.

Só contagens e chaves técnicas saem daqui (a chave da origem vai na pendência, como em todo o conector; nunca nome,
CPF ou e-mail).
"""
from .carga import chave_txt
from .publicar_modelos import conta_migracao

TABELA = "TBUSERS"
TABELAS_DESTINO = ("usuario", "usuario_estabelecimento", "usuario_perfil", "perfil_acesso", "estabelecimento")
ERROS = []


# ---------------------------------------------------------------- origem

def ler_origem(lt):
    """{chave do usuário na origem: chave do grupo ('' sem grupo)}; None se a origem não tem a coluna (só o tipo do
    erro fica em ERROS). Bytes crus (charset NONE, CP1252), como a chave do L3 e a do mapa."""
    try:
        linhas = lt.consultar("SELECT CAST(NOME AS VARCHAR(31) CHARACTER SET OCTETS),"
                              " CAST(GRUPO AS VARCHAR(50) CHARACTER SET OCTETS) FROM TBUSERS")
    except Exception as e:  # noqa: BLE001 - versão da origem sem a coluna: só o tipo do erro
        ERROS.append(type(e).__name__)
        return None
    return {chave_txt(n): (chave_txt(g) if g is not None else "") for n, g in linhas if n is not None}


# ---------------------------------------------------------------- decisão (pura)

def estab_principal(estabs):
    """estabs: [(chave da origem, id)] -> id do principal (menor chave por tamanho e texto) ou None."""
    ids = [(k, v) for k, v in estabs if v]
    if not ids:
        return None
    return sorted(ids, key=lambda kv: (len(kv[0]), kv[0]))[0][1]


def da_etapa(x, conta):
    """A atribuição é desta etapa: criada pela conta de migração e nunca alterada nem excluída por outra conta (o
    produto corrige a linha no lugar no modo `corrigir` e mantém criado_por; quem mexeu por último é quem decide)."""
    return x[3] == conta and x[4] in (None, conta) and x[5] in (None, conta)


def decidir(usuarios, grupo_de, perfil_do_grupo, vinculos, perfis, conta):
    """Ações da etapa, sem banco.

    usuarios: {chave: usuario_id}; grupo_de: {chave: chave do grupo ('' sem grupo)} (None: origem sem a coluna);
    perfil_do_grupo: {chave do grupo: (perfil_acesso_id, ativo)}; vinculos: {usuario_id: [(vigente, padrao_vigente)]}
    com TODAS as linhas do usuário no estabelecimento principal, e as dos outros estabelecimentos com vigente=None (só
    o padrão conta); perfis: {usuario_id: [(id, perfil_acesso_id, vigente, criado_por, alterado_por, excluido_por)]}
    com TODAS as atribuições do usuário no estabelecimento principal.

    Devolve dict com listas: vincular [(usuario_id, padrao)], atribuir [(usuario_id, perfil_id)], encerrar [id da
    atribuição], pendencias [(chave, regra, gravidade)] e contagens."""
    a = {"vincular": [], "atribuir": [], "encerrar": [], "pendencias": [],
         "cont": {"usuarios_migrados": len(usuarios), "vinculo_existente": 0, "vinculo_encerrado_pelo_cliente": 0,
                  "perfil_ja_atribuido": 0, "perfil_do_cliente_mantido": 0, "perfil_trocado": 0,
                  "perfil_reatribuido": 0, "perfil_encerrado_sem_grupo": 0, "sem_grupo": 0,
                  "grupo_nao_carregado": 0, "grupo_inativo": 0, "fora_da_origem": 0}}
    c = a["cont"]
    for chave in sorted(usuarios):
        uid = usuarios[chave]
        linhas = vinculos.get(uid, [])
        aqui = [x for x in linhas if x[0] is not None]
        if not aqui:
            padrao_outro = any(p for _, p in linhas)
            a["vincular"].append((uid, not padrao_outro))
        elif any(v for v, _ in aqui):
            c["vinculo_existente"] += 1
        else:
            c["vinculo_encerrado_pelo_cliente"] += 1
        if grupo_de is None:
            continue  # origem sem a coluna GRUPO: o grupo não é decidido (contado fora, origem_ausente)
        if chave not in grupo_de:
            c["fora_da_origem"] += 1  # apagado na origem: o Sincronizar trata o usuário; o grupo fica
            continue
        g = grupo_de[chave]
        atuais = perfis.get(uid, [])
        vig = [x for x in atuais if x[2]]
        etapa_vig = [x for x in vig if da_etapa(x, conta)]
        do_cliente = [x for x in atuais if not da_etapa(x, conta)]
        item = perfil_do_grupo.get(g) if g else None
        if not g or not item or not item[1]:
            # sem grupo, grupo não carregado ou inativo na origem: nada atribuído (o produto também recusa grupo
            # inativo) e a atribuição desta etapa ainda vigente sai (a origem não a sustenta mais)
            if not g:
                c["sem_grupo"] += 1
                regra = "usuario_sem_grupo"
            elif not item:
                c["grupo_nao_carregado"] += 1
                regra = "grupo_nao_carregado"
            else:
                c["grupo_inativo"] += 1
                regra = "grupo_inativo"
            for x in etapa_vig:
                a["encerrar"].append(x[0])
                c["perfil_encerrado_sem_grupo"] += 1
            if not [x for x in vig if not da_etapa(x, conta)]:  # o cliente já pôs um perfil: nada a pedir
                a["pendencias"].append((chave, regra, "media"))
            continue
        pid = item[0]
        if any(x[1] == pid for x in vig):
            c["perfil_ja_atribuido"] += 1
            for x in etapa_vig:  # o grupo antigo que esta etapa atribuiu sai (o novo já estava, posto pelo cliente)
                if x[1] != pid:
                    a["encerrar"].append(x[0])
            continue
        if do_cliente:
            c["perfil_do_cliente_mantido"] += 1  # o cliente atribuiu, corrigiu, encerrou ou excluiu: ele decide
            continue
        for x in etapa_vig:
            a["encerrar"].append(x[0])
        a["atribuir"].append((uid, pid))
        if etapa_vig:
            c["perfil_trocado"] += 1  # o grupo mudou na origem
        elif atuais:
            c["perfil_reatribuido"] += 1  # o grupo voltou na origem depois de a etapa encerrar a atribuição
    return a


# ---------------------------------------------------------------- banco do cliente

def _q(c, sql, args=()):
    c.execute(sql, args)
    return c.fetchall()


def _id(v):
    return int(v) if v is not None else None


def _tem(c, tabelas):
    n = _q(c, "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN (%s)"
           % ",".join(["%s"] * len(tabelas)), tabelas)[0][0]
    return n == len(tabelas)


def _pend(c, ctl, eid, chave, regra, gravidade, cont):
    k = "usuario:%s:%s" % (regra, gravidade)  # mesmo formato do resumo da carga: entidade:regra:gravidade
    cont["pendencias"][k] = cont["pendencias"].get(k, 0) + 1
    if ctl and eid:
        c.execute("INSERT INTO `%s`.pendencia (execucao_id, tabela_origem, chave_original, regra, gravidade, criado_em)"
                  " VALUES (%%s,%%s,%%s,%%s,%%s,CURRENT_TIMESTAMP(3))" % ctl, (eid, TABELA, chave, regra, gravidade))


VIGENTE = ("x.excluido_em IS NULL AND x.vigencia_inicio <= CURRENT_DATE"
           " AND (x.vigencia_fim IS NULL OR x.vigencia_fim >= CURRENT_DATE)")


def executar(conn, ctl, origem=None, execucao_id=None, commit=True, origem_falhou=False):
    """Toda a etapa; devolve só contagens. `ctl`: banco de controle do conector (de-para da origem). `origem` vem de
    `ler_origem` (None: só o vínculo; o grupo fica para uma execução com a origem). `origem_falhou`: a leitura foi
    tentada e falhou (pendência alta, nunca silêncio)."""
    cont = {"pendencias": {}}
    if origem is None:
        cont["origem_ausente"] = ["TBUSERS.GRUPO"]
    with conn.cursor() as c:
        if not _tem(c, TABELAS_DESTINO):
            return {"pulado": "banco sem as tabelas de acesso"}
        estab = estab_principal([(k, i) for k, i in _q(
            c, "SELECT co.chave_original, e.id FROM `%s`.conector_origem co JOIN estabelecimento e ON e.id ="
               " co.id_destino AND e.excluido_em IS NULL WHERE co.tabela_origem = 'TBHOSPIT' AND co.entidade_destino ="
               " 'estabelecimento' AND co.excluido_em IS NULL" % ctl)])
        usuarios = {k: int(i) for k, i in _q(
            c, "SELECT co.chave_original, u.id FROM `%s`.conector_origem co JOIN usuario u ON u.id = co.id_destino"
               " AND u.excluido_em IS NULL WHERE co.tabela_origem = 'TBUSERS' AND co.entidade_destino = 'usuario'"
               " AND co.excluido_em IS NULL" % ctl)}
        if not usuarios:
            return dict(cont, usuarios_migrados=0)
        if estab is None:
            _pend(c, ctl, execucao_id, None, "estabelecimento_indefinido", "critica", cont)
            if commit:
                conn.commit()
            return dict(cont, usuarios_migrados=len(usuarios), sem_estabelecimento=True)
        conta, _ = conta_migracao(c)
        grupos = {k: (int(i), bool(at)) for k, i, at in _q(
            c, "SELECT co.chave_original, p.id, p.ativo FROM `%s`.conector_origem co JOIN perfil_acesso p ON p.id ="
               " co.id_destino AND p.excluido_em IS NULL WHERE co.tabela_origem = 'TBGRUUSU' AND co.entidade_destino ="
               " 'perfil_acesso' AND co.excluido_em IS NULL" % ctl)}
        vinculos = {}
        for uid, eid_, vig, padrao in _q(
                c, "SELECT x.usuario_id, x.estabelecimento_id, (%s), (x.padrao AND %s) FROM usuario_estabelecimento x"
                   % (VIGENTE, VIGENTE)):
            vinculos.setdefault(int(uid), []).append(
                (bool(vig) if int(eid_) == estab else None, bool(padrao)))
        perfis = {}
        for aid, uid, pid, vig, por, alt, exc in _q(
                c, "SELECT x.id, x.usuario_id, x.perfil_acesso_id, (%s), x.criado_por, x.alterado_por,"
                   " x.excluido_por FROM usuario_perfil x WHERE x.estabelecimento_id = %%s" % VIGENTE, (estab,)):
            perfis.setdefault(int(uid), []).append((int(aid), int(pid), bool(vig), _id(por), _id(alt), _id(exc)))
        if origem is None and origem_falhou:
            _pend(c, ctl, execucao_id, None, "grupo_origem_ilegivel", "alta", cont)
        a = decidir(usuarios, origem, grupos, vinculos, perfis, conta)
        for uid, padrao in a["vincular"]:
            c.execute("INSERT INTO usuario_estabelecimento (usuario_id, estabelecimento_id, padrao, vigencia_inicio,"
                      " criado_em, criado_por) VALUES (%s,%s,%s,CURRENT_DATE,CURRENT_TIMESTAMP(3),%s)",
                      (uid, estab, 1 if padrao else 0, conta))
        for aid in a["encerrar"]:
            # começou antes de hoje: encerra ontem (histórico preservado); começou hoje: exclusão lógica
            c.execute("UPDATE usuario_perfil SET vigencia_fim = CURRENT_DATE - INTERVAL 1 DAY, alterado_em ="
                      " CURRENT_TIMESTAMP(3), alterado_por = %s, versao = versao + 1 WHERE id = %s"
                      " AND vigencia_inicio < CURRENT_DATE", (conta, aid))
            c.execute("UPDATE usuario_perfil SET excluido_em = CURRENT_TIMESTAMP(3), excluido_por = %s, versao ="
                      " versao + 1 WHERE id = %s AND vigencia_inicio >= CURRENT_DATE AND excluido_em IS NULL",
                      (conta, aid))
        for uid, pid in a["atribuir"]:
            # a linha de hoje excluída (troca e volta no mesmo dia) é reativada: a chave única inclui o início
            c.execute("UPDATE usuario_perfil SET excluido_em = NULL, excluido_por = NULL, vigencia_fim = NULL,"
                      " alterado_em = CURRENT_TIMESTAMP(3), alterado_por = %s, versao = versao + 1 WHERE usuario_id"
                      " = %s AND perfil_acesso_id = %s AND estabelecimento_id = %s AND vigencia_inicio = CURRENT_DATE",
                      (conta, uid, pid, estab))
            if not c.rowcount:
                c.execute("INSERT INTO usuario_perfil (usuario_id, perfil_acesso_id, estabelecimento_id,"
                          " vigencia_inicio, criado_em, criado_por) VALUES (%s,%s,%s,CURRENT_DATE,"
                          "CURRENT_TIMESTAMP(3),%s)", (uid, pid, estab, conta))
        for chave, regra, grav in a["pendencias"]:
            _pend(c, ctl, execucao_id, chave, regra, grav, cont)
        # conferência relida do banco: migrado sem vínculo vigente no estabelecimento principal. O que o cliente
        # encerrou é contado (decisão dele); o que não tem linha nenhuma é falha desta etapa: pendência alta.
        sem = _q(c, "SELECT co.chave_original, EXISTS (SELECT 1 FROM usuario_estabelecimento x WHERE x.usuario_id ="
                    " u.id AND x.estabelecimento_id = %%s) FROM `%s`.conector_origem co JOIN usuario u ON u.id ="
                    " co.id_destino AND u.excluido_em IS NULL WHERE co.tabela_origem = 'TBUSERS' AND"
                    " co.entidade_destino = 'usuario' AND co.excluido_em IS NULL AND NOT EXISTS (SELECT 1 FROM"
                    " usuario_estabelecimento x WHERE x.usuario_id = u.id AND x.estabelecimento_id = %%s AND %s)"
                    % (ctl, VIGENTE), (estab, estab))
        for chave, tem_linha in sem:
            if not tem_linha:
                _pend(c, ctl, execucao_id, chave, "usuario_sem_vinculo", "alta", cont)
    if commit:
        conn.commit()
    cont.update(a["cont"])
    cont.update(vinculos_criados=len(a["vincular"]), perfis_atribuidos=len(a["atribuir"]),
                perfis_encerrados=len(a["encerrar"]), sem_vinculo_vigente=len(sem),
                sem_vinculo_falha=sum(1 for _, t in sem if not t))
    return cont
