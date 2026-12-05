"""Pendências acionáveis de cadastro publicadas no banco do cliente (decisão 77, 29/11/2026).

A API do produto não lê o controle da carga (`conector_ctl_<cliente>`). A carga publica as pendências de cadastro que o
hospital pode corrigir (hoje `cns_invalido` e `cpf_invalido`) na tabela `pendencia_cadastro_migracao` do banco do
cliente, uma linha por regra, entidade e registro do destino, com o id do destino pelo de-para (`conector_origem`).
Nada de dado de pessoa: só a regra, o id do destino, a tabela e a chave da origem (AGENTS.md regra 5).

Quando roda: ao fim de cada tabela (`continuar.marcar`) e no fim da execução, Importar ou Sincronizar (`motor`), depois
da resolução das pendências do controle.

Regras da publicação (idempotente; nunca apaga linha):
- a pendência do controle está aberta quando há uma linha `aberta` dela sem linha `resolvida` de execução posterior
  (a situação mais recente da cadeia);
- aberta no controle e ausente no cliente: INSERT `aberta`;
- já no cliente: atualiza só a gravidade e o rastreio. A situação `nao_se_aplica` (decisão do hospital) nunca é
  tocada: situação, motivo e resolução ficam. A `resolvida` só reabre com motivo: uma pendência do controle criada
  DEPOIS da resolução (a origem voltou a trazer o problema); a mesma evidência repetida não reabre;
- `aberta` no cliente cuja pendência não está mais aberta no controle: `resolvida` pela carga (resolvido_por NULL).
"""
import os

AGORA = "UTC_TIMESTAMP(3)"
TABELA = "pendencia_cadastro_migracao"
ENTIDADE = "paciente"  # a tabela do cliente só aceita paciente (CHECK); outras entidades pedem migração antes
REGRAS_PADRAO = ("cns_invalido", "cpf_invalido")
_GRAV = "'baixa','media','alta','critica'"


def regras(env=None):
    """Lista configurável: CONECTOR_REGRAS_PENDENCIA_CADASTRO (separada por vírgula) ou o padrão."""
    env = os.environ if env is None else env
    v = [r.strip() for r in (env.get("CONECTOR_REGRAS_PENDENCIA_CADASTRO") or "").split(",") if r.strip()]
    for r in v:
        if not r.replace("_", "").isalnum() or len(r) > 60:
            raise ValueError("regra inválida na lista de pendências de cadastro")
    return tuple(sorted(set(v))) if v else REGRAS_PADRAO


def _q(nome):
    if not nome or not nome.replace("_", "").isalnum():
        raise ValueError("nome de banco inválido")
    return "`%s`" % nome


def _existe(c, banco):
    c.execute("SELECT 1 FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s", (banco, TABELA))
    return c.fetchone() is not None


def _aberta_ctl(ctl, a):
    """Condição SQL: a linha `a` do controle é aberta e nenhuma execução posterior a resolveu."""
    return ("{a}.situacao='aberta' AND NOT EXISTS (SELECT 1 FROM {b}.pendencia r WHERE r.tabela_origem={a}.tabela_origem"
            " AND r.regra={a}.regra AND r.chave_original={a}.chave_original AND r.execucao_id>{a}.execucao_id"
            " AND r.situacao='resolvida')").format(a=a, b=ctl)


def _de_regras(ctl, ph_r, filtro_q):
    """FROM que parte das pendências das regras (J-11, ensaio_pc14: 13,5 M pendências, 94 mil destas regras): os pares
    (tabela, regra) saem por varredura solta de ix_pendencia_mesma (tabela_origem, regra, ...) e cada par lê `p` pela
    referência às duas primeiras colunas do mesmo índice, sem índice novo. Sem isto o otimizador partia de todos os
    pacientes e do de-para (mais de 90 min). Argumentos: as regras e, com `filtro_q`, as tabelas."""
    return ("(SELECT DISTINCT q.tabela_origem, q.regra FROM {k}.pendencia q WHERE q.regra IN ({r}){fq}) tr"
            " STRAIGHT_JOIN {k}.pendencia p ON p.tabela_origem=tr.tabela_origem AND p.regra=tr.regra").format(
                k=ctl, r=ph_r, fq=filtro_q)


# a resolvida só reabre com motivo: a pendência do controle foi vista depois da resolução (a mesma evidência, não)
_REABRE = "({t}.situacao='resolvida' AND x.visto>{t}.resolvido_em)".format(t=TABELA)


def _mudou():
    # revisão W4R (nit 5): a linha nao_se_aplica é do hospital: a carga não a toca (nem versão, nem rastreio)
    return ("({t}.situacao<>'nao_se_aplica' AND (NOT ({t}.gravidade<=>VALUES(gravidade)"
            " AND {t}.tabela_origem<=>VALUES(tabela_origem) AND {t}.chave_original<=>VALUES(chave_original)) OR {re}))"
            ).format(t=TABELA, re=_REABRE)


def publicar(cr, banco, ctl, tabelas=None, lista=None):
    """Grava/atualiza as pendências de cadastro de `tabelas` da origem (None = todas) no banco do cliente. Devolve
    {"inseridas_ou_atualizadas": n, "resolvidas": n} ou {"ausente": True} quando o cliente não tem a tabela. Não faz
    commit: quem chama decide a transação."""
    lista = tuple(lista) if lista is not None else regras()
    tabs = sorted(set(tabelas)) if tabelas is not None else None
    if not lista or tabs == []:
        return {"inseridas_ou_atualizadas": 0, "resolvidas": 0}
    b, k = _q(banco), _q(ctl)
    ph_r = ",".join(["%s"] * len(lista))
    filtro_t, filtro_t2, args_t = "", "", []
    if tabs is not None:
        filtro_t = " AND q.tabela_origem IN (%s)" % ",".join(["%s"] * len(tabs))
        filtro_t2 = " AND t.tabela_origem IN (%s)" % ",".join(["%s"] * len(tabs))
        args_t = list(tabs)
    with cr.cursor() as c:
        if not _existe(c, banco):
            return {"ausente": True}
        # uma linha por (regra, id do destino): a gravidade mais alta; o rastreio da menor chave (determinístico)
        sql_ins = (
            "INSERT INTO {b}.{t} (regra, entidade, id_destino, gravidade, tabela_origem, chave_original, situacao,"
            " criado_em) SELECT x.regra, %s, x.id_destino, ELT(x.g, {gv}), x.tabela_origem, x.chave_original, 'aberta',"
            # J-11: a ordem é fixa (STRAIGHT_JOIN): pendências das regras, depois o de-para e só então o paciente
            " {agora} FROM (SELECT STRAIGHT_JOIN p.regra, o.id_destino, MAX(FIELD(p.gravidade, {gv})) g,"
            " MIN(p.tabela_origem) tabela_origem, MIN(LEFT(p.chave_original, 200)) chave_original, MAX(p.criado_em) visto"
            " FROM {de} JOIN {k}.conector_origem o ON o.tabela_origem=p.tabela_origem"
            " AND o.chave_original=p.chave_original"
            # revisão W4R (2): só paciente que existe no destino (a chave estrangeira da coluna gerada derrubaria o INSERT inteiro)
            " JOIN {b}.paciente pa ON pa.id=o.id_destino"
            " WHERE p.chave_original IS NOT NULL AND {ab}"
            " AND o.entidade_destino=%s AND o.id_destino IS NOT NULL AND o.excluido_em IS NULL"
            " GROUP BY p.regra, o.id_destino) x"
            " ON DUPLICATE KEY UPDATE"
            # avaliadas da esquerda para a direita: a marca de alteração e a reabertura olham os valores antigos
            " alterado_em=IF({m}, {agora}, {t}.alterado_em), versao=IF({m}, {t}.versao+1, {t}.versao),"
            " resolvido_por=IF({re}, NULL, {t}.resolvido_por), situacao=IF({re}, 'aberta', {t}.situacao),"
            " resolvido_em=IF({t}.situacao='aberta', NULL, {t}.resolvido_em),"
            " gravidade=IF({t}.situacao='nao_se_aplica', {t}.gravidade, VALUES(gravidade)),"
            " tabela_origem=IF({t}.situacao='nao_se_aplica', {t}.tabela_origem, VALUES(tabela_origem)),"
            " chave_original=IF({t}.situacao='nao_se_aplica', {t}.chave_original, VALUES(chave_original))"
        ).format(b=b, t=TABELA, k=k, gv=_GRAV, agora=AGORA, de=_de_regras(k, ph_r, filtro_t), ab=_aberta_ctl(k, "p"),
                 m=_mudou(), re=_REABRE)
        c.execute(sql_ins, [ENTIDADE] + list(lista) + args_t + [ENTIDADE])  # a ordem dos %s não muda
        n_ins = c.rowcount
        # aberta no cliente sem pendência aberta no controle: resolvida pela carga
        c.execute(
            ("UPDATE {b}.{t} t SET t.situacao='resolvida', t.resolvido_em={agora}, t.resolvido_por=NULL,"
             " t.alterado_em={agora}, t.versao=t.versao+1"
             " WHERE t.situacao='aberta' AND t.entidade=%s AND t.regra IN ({r}){ft2} AND NOT EXISTS ("
             # J-11: parte do de-para do paciente da linha (ix_conector_origem_destino) e lê a pendência pela chave
             # (ix_pendencia_mesma), nunca a varredura das pendências da regra por linha do cliente
             "SELECT 1 FROM {k}.conector_origem o STRAIGHT_JOIN {k}.pendencia p ON p.tabela_origem=o.tabela_origem"
             " AND p.regra=t.regra AND p.chave_original=o.chave_original WHERE o.entidade_destino=t.entidade"
             " AND o.id_destino=t.id_destino AND o.excluido_em IS NULL AND {ab})").format(
                b=b, t=TABELA, k=k, agora=AGORA, r=ph_r, ft2=filtro_t2, ab=_aberta_ctl(k, "p")),
            [ENTIDADE] + list(lista) + args_t)
        n_res = c.rowcount
    return {"inseridas_ou_atualizadas": n_ins, "resolvidas": n_res}


def ao_fim_das_tabelas(cm, tabelas):
    """Gancho da carga (`continuar.marcar`, depois do commit da marca): publica as pendências das tabelas concluídas.
    A falha não derruba a carga: fica só o tipo do erro em `cm.pend_cadastro` (o fim da execução publica de novo)."""
    tot = cm.__dict__.setdefault("pend_cadastro", {"inseridas_ou_atualizadas": 0, "resolvidas": 0})
    try:
        lista = regras()
        tabs = sorted(set(tabelas or ()))
        if not lista or not tabs:
            return tot
        with cm.cr.cursor() as c:
            # revisão W4R (4): só publica quando uma das tabelas concluídas emitiu alguma regra da lista (a maioria
            # das ~1.185 tabelas não emite); (1) leitura confirmada nesta transação: sem trava de intervalo no controle
            # enquanto os gravadores das outras tabelas inserem nele
            c.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            c.execute(("SELECT 1 FROM {k}.pendencia WHERE tabela_origem IN ({t}) AND regra IN ({r}) LIMIT 1").format(
                k=_q(cm.ctl), t=",".join(["%s"] * len(tabs)), r=",".join(["%s"] * len(lista))), tabs + list(lista))
            if c.fetchone() is None:
                cm.cr.commit()
                return tot
            c.execute("SELECT DATABASE()")
            banco = c.fetchone()[0]
        r = publicar(cm.cr, banco, cm.ctl, tabs, lista)
        cm.cr.commit()
    except Exception as e:  # noqa: BLE001 - só o tipo do erro (a mensagem pode citar valores)
        try:  # revisão W4R (3): com a conexão caída o rollback também falha, e o gancho não pode derrubar a carga
            cm.cr.rollback()
        except Exception:  # noqa: BLE001
            pass
        tot["falhou"] = type(e).__name__
        return tot
    for k in ("inseridas_ou_atualizadas", "resolvidas"):
        tot[k] += int(r.get(k) or 0)
    return tot


def no_fim_da_execucao(cr, banco, ctl):
    """Gancho do fim da execução (Importar e Sincronizar), depois da resolução das pendências do controle: publica
    todas as tabelas. Faz o commit; a falha devolve só o tipo do erro."""
    try:
        r = publicar(cr, banco, ctl)
        cr.commit()
        return r
    except Exception as e:  # noqa: BLE001 - só o tipo do erro
        try:
            cr.rollback()
        except Exception:  # noqa: BLE001
            pass
        return {"falhou": type(e).__name__}
