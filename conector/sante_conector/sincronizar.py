"""Sincronizar (F4 L9): o diferencial da carga dirigida pelo mapa, depois da importação.

Plano F4, seções 6 e 6.1 (dono, 2026-11-21). Chamado pela `carga_mapa.CargaMapa` com `sincronizar=True`:
- diferencial por linha: o hash dos bytes crus de cada linha contra o estado guardado em `conector_origem` (nunca
  janela de datas: a alteração SÓ DE COLUNA e a linha ANTIGA alterada aparecem); hash por bloco de 10 mil ids
  (`conector_bloco`) guardado em toda execução, para dizer quais faixas mudaram;
- inclusão (linha nova), atualização (a ORIGEM VENCE: UPDATE do mesmo id no destino, `alterado_em` e `versao`) e
  exclusão LÓGICA (`excluido_em` no destino e em `conector_origem`), com reativação quando a linha volta;
- conflito: a linha mudou na origem E foi editada no destino depois da última execução (resumo do destino diferente
  do gravado). A origem vence e a edição fica GUARDADA em `conflito_sincronizar` (valores antes e depois, só na base de
  controle do cliente), com a pendência `conflito_origem_venceu`; o painel lista os conflitos (sem valores no resumo);
- alerta de exclusão em massa: apagadas acima do limite (fração das ativas E ao menos 5 linhas, também em tabela
  pequena) ou, somadas as tabelas, acima do limite global da execução NÃO são excluídas; ficam com a pendência crítica
  `exclusao_em_massa_aguarda_confirmacao` até o Sincronizar confirmado pelo painel (pedido com a confirmação);
- linha COMPARTILHADA (cabeçalho agrupado, adotada, `complementa` que aponta a linha do pai): só é excluída quando
  nenhuma outra linha ativa do controle aponta o mesmo registro do destino; o `complementa` nunca exclui a linha do pai;
  a adotada que já existia antes da migração nunca é excluída nem reativada pelo conector;
- destino sem `excluido_em`: a linha fica ATIVA e a pendência `exclusao_sem_suporte_no_destino` (média) fica visível a
  cada execução (o controle não é marcado como excluído);
- generators (F4.7): o valor de todos é guardado em `conector_generator` a cada execução; os declarados em
  `declarado/sequencias.tsv` (generator -> `sequencia_negocio.tipo`) avançam a sequência própria (nunca recua).
Nunca grava valor de linha em log nem no resumo: só contagens, nomes de colunas e chaves originais.
"""
import hashlib
import json
import re

from .carga import AGORA
from .leitor import hash_bloco

# (fração das linhas ativas da tabela, mínimo de linhas): acima da fração E com ao menos o mínimo, a exclusão espera
# confirmação (uma tabela pequena esvaziada também alerta: 5 de 5, 25 de 50)
LIMITE_EXCLUSAO = (0.10, 5)
# soma das exclusões das tabelas abaixo do limite, por execução: acima dela, tudo espera confirmação
LIMITE_GLOBAL = 1000
MAX_ITENS_RESUMO = 200


def em_massa(apagar, ativas, limite=LIMITE_EXCLUSAO, confirmado=False):
    """True quando a exclusão de `apagar` linhas de `ativas` precisa de confirmação."""
    frac, minimo = limite
    return not confirmado and apagar > 0 and apagar >= minimo and apagar > frac * max(ativas, 1)


def suporta(cm, p):
    """O Sincronizar reaplica a linha alterada em toda estrutura: principal e secundários pelo mesmo id; o cabeçalho
    AGRUPADO recebe os agregados recalculados do grupo (todas as linhas lidas nesta execução) quando divergem."""
    return True


def criado_pelo_conector(cm, dt, rid):
    """A linha do destino foi criada pela migração (coluna `origem` = 'migracao'); sem a coluna: não se sabe (False)."""
    if "origem" not in cm._info(dt):
        return False
    r = cm._todas("SELECT origem FROM `%s` WHERE id=%%s" % dt, (rid,))
    return bool(r) and r[0][0] == "migracao"


def ligado_ao_espelho(cm, tab, dt, rid):
    """conta-itens-2 (ADR 0006, 3): o destino da linha é o item do ESPELHO a que ela foi ligada (`ligar_espelho:` no
    principal), não um item criado pela migração. O conector não é dono dele: nunca o exclui, reativa nem sobrescreve."""
    p = _plano(cm, tab) or {}
    return (bool(p.get("ligacoes")) and rid is not None and bool(p.get("destinos")) and dt == p["destinos"][0]
            and not criado_pelo_conector(cm, dt, rid))


def _chave_ctl(k, base, dt, principal, desd):
    if principal and not desd:
        return k
    if isinstance(k, tuple):
        return None
    return base + "/" + dt + k[len(base):]


def estado_destino(cm, p, ents):
    """Resumo atual (antes desta execução) das linhas do destino EDITADAS desde a última execução, na mesma forma do
    `hash_destino` guardado.

    Memória (07/12/2026, decisão 151): o dicionário guardava o resumo de TODA linha do destino (~250 B por linha e
    destino), nunca era esvaziado e ia a cada gravador novo; o Sincronizar crescia ~2 GiB por milhão de linhas
    comparadas. Agora:
    - vale só para a tabela em curso (zerado aqui, fora da sincronização entre processos: `_FORA` e `_NAO_ENVIA`);
    - o destino é lido em páginas (X-mem 2: `paginado`), nunca a tabela inteira de uma vez;
    - só fica a linha cujo resumo atual difere do guardado: `conflito` dá False quando o resumo atual falta ou é igual
      ao guardado, então a linha igual não precisa estar aqui (mesmo resultado, sem o custo por linha)."""
    cm._estado = {}
    cm._sem_base = set()
    ex = cm.existente.get(p["tabela"]) or {}
    antes = resumo_anterior(cm, p)
    for i, dt in enumerate(p["destinos"]):
        desd = i == 0 and cm._desdobrado(p, dt)
        alt = antes.get(dt)
        sem_base = alt is SEM_BASE
        if sem_base:
            # S9-B (revisão, achado 1): resumo guardado com outra lista de colunas, desconhecida: a edição não é
            # verificável pelo resumo. A linha que o destino marca como mexida (versao > 1 ou alterado_em) continua
            # indo ao `conflito`, que guarda a edição (`conflito_sincronizar`, L9) com regra própria de gravidade baixa
            # (`REGRA_SEM_BASE_LINHA`); a linha nunca mexida desde a inserção não foi editada por fora
            cm._sem_base.add(dt)
            alt = None
        for k, txt, ed, base, *alt_txt in cm._destino_linhas(p, dt, ents[i], i == 0, paginado=True,
                                                            **({"alt": alt} if alt else {})):
            kx = _chave_ctl(k, base, dt, i == 0, desd)
            if kx is None:
                continue
            guardado = (ex.get(kx) or (None, None, None))[2]
            if guardado is None or (sem_base and not ed):
                cm._estado.pop((dt, kx), None)  # a última linha da mesma chave decide, como no dicionário de antes
                continue
            atual = hashlib.sha256(txt.encode()).digest()
            if atual != guardado and not (alt_txt and hashlib.sha256(alt_txt[0].encode()).digest() == guardado):
                cm._estado[(dt, kx)] = atual
            else:
                cm._estado.pop((dt, kx), None)
    _seq_antes(cm, p, ex)


SEM_BASE = "sem_base"
REGRA_SEM_BASE = "conflito_nao_verificavel_mapa_alterado"
REGRA_SEM_BASE_LINHA = "conflito_possivel_mapa_alterado"


def colunas_resumo(cm, p, dt):
    """S9-B: os nomes das colunas do destino `dt` no resumo (`hash_destino`) que o mapa atual grava."""
    return [c["destino"] for c in cm._cols_resumo(p, dt)]


def garantir_tabela(cm):
    from . import controle
    ddl = next(st for st in controle.DDL.format(b=cm.ctl if str(cm.ctl).startswith("`") else "`%s`" % cm.ctl)
               .split(";\n") if "conector_resumo_colunas (" in st)
    cm._garantir("conector_resumo_colunas", ddl)


def _guardadas(cm, t):
    garantir_tabela(cm)
    return {r[0]: json.loads(r[1]) for r in cm._todas(
        "SELECT tabela_destino, colunas FROM %s.conector_resumo_colunas WHERE tabela_origem=%%s" % cm.ctl, (t,))}


def resumo_anterior(cm, p):
    """S9-B (conflito falso da exec 95: FCLANEXT, ~4,32 M `conflito_origem_venceu` depois de o mapa ganhar
    `percentual_reducao_acrescimo` e mudar `percentual_cobranca`): o `hash_destino` guardado é o resumo das colunas que
    o mapa da ÚLTIMA gravação da linha declarava. Mudou o mapa (ou a migração tirou/pôs colunas no resumo), o resumo
    atual pela lista nova difere em toda linha sem edição nenhuma. Conflito é só edição feita por fora desde a última
    gravação do conector: a linha cujo resumo pela lista guardada (`conector_resumo_colunas`, gravada com a assinatura
    do mapa) ainda é o guardado não foi editada. Vale também para a linha já regravada pelo mapa novo numa execução que
    caiu (o resumo pela lista atual bate).

    Devolve {destino: lista guardada (diferente da atual) | SEM_BASE}. SEM_BASE: o mapa mudou desde a assinatura
    guardada e a lista daquela gravação não existe (controle anterior a S9-B) ou cita coluna que o destino não tem mais:
    a edição não é verificável pelo resumo; a tabela leva UMA pendência baixa agregada
    `conflito_nao_verificavel_mapa_alterado` (a regravação deixa o resumo novo e o próximo Sincronizar volta a ver) e a
    linha marcada como mexida no destino (versao > 1 ou alterado_em) que diverge da origem guarda a edição em
    `conflito_sincronizar` com a pendência baixa `conflito_possivel_mapa_alterado` (nunca sobrescrita sem rastro)."""
    t = p["tabela"]
    if "_criadas" not in getattr(cm, "__dict__", {}):
        return {}  # falso de teste sem a base de controle (o motor real sempre a tem)
    guard = _guardadas(cm, t)
    res = {}
    mudou = None
    for dt in p["destinos"]:
        atual = colunas_resumo(cm, p, dt)
        g = guard.get(dt)
        if g is not None:
            if g != atual:
                info = cm._info(dt)
                res[dt] = g if all(c in info for c in g) else SEM_BASE
            continue
        if mudou is None:
            from . import mapa
            ant = cm._todas("SELECT assinatura FROM %s.conector_mapa_assinatura WHERE tabela_origem=%%s" % cm.ctl, (t,))
            mudou = bool(ant) and ant[0][0] != mapa.assinatura_declarada(getattr(cm, "mapa_exec", None), t)
        if mudou:
            res[dt] = SEM_BASE
    if SEM_BASE in res.values():
        cm._pendencia(t, "*", REGRA_SEM_BASE, "baixa")
    return res


def gravar_resumo_colunas(cm, tabelas):
    """S9-B: guarda a lista de colunas do resumo de cada destino das `tabelas` (junto da assinatura do mapa)."""
    if not tabelas:
        return
    garantir_tabela(cm)
    with cm._c() as c:
        for p in cm.plano:
            if p["tabela"] not in tabelas:
                continue
            for dt in p["destinos"]:
                c.execute("INSERT INTO %s.conector_resumo_colunas (tabela_origem, tabela_destino, colunas, execucao_id,"
                          " criado_em) VALUES (%%s,%%s,%%s,%%s,UTC_TIMESTAMP(3)) ON DUPLICATE KEY UPDATE"
                          " colunas=VALUES(colunas), execucao_id=VALUES(execucao_id), alterado_em=UTC_TIMESTAMP(3),"
                          " versao=versao+1" % cm.ctl,
                          (p["tabela"], dt, json.dumps(colunas_resumo(cm, p, dt)), cm.eid))


def _seq_antes(cm, p, ex):
    """DSO-C (2): o valor da coluna `#seq:` de ANTES desta execução, só das linhas editadas no destino (`_estado`, poucas),
    lido antes da numeração temporária (I-3) que o troca. Na regravação no lugar, `conflito` compara esse valor com o da
    origem: a edição feita pelo usuário só na `#seq` vira conflito registrado, nunca sobrescrita sem rastro."""
    cm._seq_antes = {}
    if not cm._estado:  # nenhuma linha editada no destino: nada a guardar
        return
    for dt in p["destinos"]:
        cols = list(dict.fromkeys(c["destino"] for c in (p.get("colunas") or {}).get(dt, ())
                                  if c["coluna"].startswith("#seq:")))
        if not cols:
            continue
        por_id = {}
        for d, kx in cm._estado:
            rid = (ex.get(kx) or (None,))[0] if d == dt else None
            if rid is not None:
                por_id.setdefault(rid, []).append(kx)
        ids = sorted(por_id)
        for i in range(0, len(ids), 1000):
            pd = ids[i:i + 1000]
            for r in cm._todas("SELECT id, %s FROM `%s` WHERE id IN (%s)" % (
                    ", ".join("`%s`" % c for c in cols), dt, ",".join(["%s"] * len(pd))), tuple(pd)):
                for kx in por_id[r[0]]:
                    cm._seq_antes[(dt, kx)] = dict(zip(cols, r[1:]))


def alvo(cm, t, kx, dt, op):
    """Id do destino a reaplicar; None = gravar como hoje. A linha ADOTADA que a própria migração criou segue a origem
    (UPDATE do mesmo id, também quando a chave de adoção muda); a que já existia antes da migração fica na mescla não
    destrutiva. `complementa` e cabeçalho agrupado têm caminho próprio."""
    if op.get("complementa") or op.get("agrupar") or op.get("ultima_vence"):
        return None  # J-14: `ultima_vence:` a versão mais recente decide pela ordem, nunca a última regravada
    ex = cm.existente.get(t, {}).get(kx)
    rid = ex[0] if ex and ex[0] is not None else None
    if rid is not None and op.get("adotar") and not criado_pelo_conector(cm, dt, rid):
        return None
    return rid


def _legivel(v):
    from .carga_mapa import _valor_legivel
    return None if v is None else _valor_legivel(v)


def conflito(cm, t, kx, dt, rid, nomes, v):
    """Edição no destino desde a última execução (resumo atual != resumo gravado) numa linha que mudou na origem:
    guarda a edição (valores antes) e o que veio da origem; a origem vence em seguida."""
    from .carga_mapa import canon
    guardado = (cm.existente.get(t, {}).get(kx) or (None, None, None))[2]
    atual = cm._estado.get((dt, kx))
    if guardado is None or atual is None or atual == guardado:
        return False
    cols = [c for c in v if c not in ("id", "origem", "criado_em")]
    if not cols:
        return False
    linha = cm._todas("SELECT %s FROM `%s` WHERE id=%%s" % (", ".join("`%s`" % c for c in cols), dt), (rid,))
    if not linha:
        return False
    antes = dict(zip(cols, linha[0]))
    # PAR-E: a coluna `#seq:` que esta execução pôs na faixa temporária (I-3) não é edição do destino: o valor lido é
    # o temporário da própria renumeração, que a regravação troca pelo 1..n final; a edição de outra coluna segue
    # DSO-C (2): o temporário dá lugar ao valor de ANTES da renumeração (`_seq_antes`, lido com o resumo): a edição do
    # usuário só na `#seq` é conflito; sem esse valor (ou ele mesmo temporário de execução pausada), a coluna sai
    pre = (getattr(cm, "__dict__", {}).get("_seq_antes") or {}).get((dt, kx)) or {}
    temp = []
    for (_t, d, c, _l, _e, piso) in (getattr(cm, "__dict__", {}).get("_seq_temp_fim") or ()):
        if d == dt and c in antes and isinstance(antes[c], int) and antes[c] >= piso and c not in temp:
            if isinstance(pre.get(c), int) and pre[c] < piso:
                antes[c] = pre[c]
            else:
                temp.append(c)
    for c in temp:
        antes.pop(c)
    cols = [c for c in cols if c not in temp]
    difs = [c for c in cols if canon(antes[c]) != canon(v[c])]
    if not difs:  # PAR-D: nenhuma coluna declarada difere da origem: não há edição a guardar nem conflito
        return False
    with cm._c() as c:
        c.execute("INSERT INTO %s.conflito_sincronizar (execucao_id, tabela_origem, chave_original, tabela_destino,"
                  " id_destino, colunas, edicao_destino, valor_origem, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%%s,"
                  "%%s,%s)" % (cm.ctl, AGORA),
                  (cm.eid, t, kx, dt, rid, json.dumps(difs),
                   json.dumps({c: _legivel(antes[c]) for c in cols}, ensure_ascii=False),
                   json.dumps({c: _legivel(v[c]) for c in difs}, ensure_ascii=False)))
    r = cm.sinc_res
    if dt in (getattr(cm, "__dict__", {}).get("_sem_base") or ()):
        # S9-B: mapa mudado sem a lista do resumo anterior: a edição fica guardada, mas pode ser só a mudança do mapa
        cm._pendencia(t, kx, REGRA_SEM_BASE_LINHA, "baixa")
        r["conflitos_possiveis"] = r.get("conflitos_possiveis", 0) + 1
        return True
    cm._pendencia(t, kx, "conflito_origem_venceu", "media")
    r["conflitos"] += 1
    if len(r["conflitos_itens"]) < MAX_ITENS_RESUMO:
        r["conflitos_itens"].append({"tabela_origem": t, "chave_original": kx, "tabela_destino": dt,
                                     "id_destino": rid, "colunas": difs})
    return True


def atualizar(cm, dt, rid, v, padrao=()):
    """A origem vence: UPDATE do mesmo id com as colunas declaradas; `alterado_em` e `versao` contam a reaplicação.
    Coluna NOT NULL com padrão que ficou sem valor na origem (`padrao`) volta ao padrão do destino, como no INSERT."""
    # revisão M3 (achado 1): a linha atualizada não vale mais no cabeçalho relido em cache (V6/M2): a linha seguinte do
    # bloco julgaria a mescla nula com o valor velho e perderia o conflito e o histórico
    (getattr(cm, "__dict__", {}).get("_lido_cab") or {}).pop((dt, rid), None)
    info = cm._info(dt)
    cols = [c for c in v if c not in ("id", "origem", "criado_em")]
    padrao = [c for c in padrao if c not in v]
    if not cols and not padrao:
        # ESC-A2 (08/12/2026): nada da origem a reaplicar (ex.: complemento só pelo id, FCDIAINT -> conta_hospitalar):
        # sem UPDATE, sem `versao`/`alterado_em` e sem contar; senão a conta viraria "editada" sem mudar nada
        return rid
    sets = ["`%s`=%%s" % c for c in cols] + ["`%s`=DEFAULT(`%s`)" % (c, c) for c in padrao]
    if "alterado_em" in info:
        sets.append("`alterado_em`=%s" % AGORA)
    if "versao" in info:
        sets.append("`versao`=`versao`+1")
    d = getattr(cm, "__dict__", {})
    if d.get("_rl_bloco") and d.get("_adiando") and sets:
        if padrao:  # `_rl_secundarios` só manda ao bloco a linha sem padrão do destino
            raise RuntimeError("regravação em bloco com padrão do destino em %s" % dt)
        # ESC-C: linha regravada em bloco: o mesmo UPDATE vai ao bloco (`_rl_executar`), em lote por colunas
        extra = ", ".join(sets[len(cols):])
        d["_fila"][-1].setdefault("upd", []).append(("us", dt, tuple(cols), tuple(v[c] for c in cols), rid, extra))
        cm.sinc_res["atualizadas"] += 1
        return rid
    if sets:
        with cm._c() as c:
            c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join(sets)), [v[c] for c in cols] + [rid])
    cm.sinc_res["atualizadas"] += 1
    return rid


def _destinos_da_tabela(cm, tab):
    for p in cm.plano:
        if p["tabela"] == tab:
            return {cm._nome_ent(tab, dt) if i == 0 else dt: dt for i, dt in enumerate(p["destinos"])}
    return {}


def _plano(cm, tab):
    return next((p for p in cm.plano if p["tabela"] == tab), None)


def _dt_da_entidade(ent):
    return ent.split("#", 1)[0]


def _compartilhada(cm, dt, rid, cids):
    """Outra linha ATIVA do controle (de qualquer tabela da origem, fora `cids`) aponta o mesmo registro do destino."""
    marca = ",".join(str(int(x)) for x in cids) or "0"
    return cm._todas("SELECT COUNT(*) FROM %s.conector_origem WHERE id_destino=%%s AND excluido_em IS NULL AND"
                     " (entidade_destino=%%s OR entidade_destino LIKE %%s) AND id NOT IN (%s)" % (cm.ctl, marca),
                     (rid, dt, dt.replace("_", "\\_") + "#%"))[0][0] > 0


def _marcar(cm, tab, chave, excluir):
    """Exclusão lógica (excluir=True) ou reativação da linha e das secundárias dela, no destino e no controle.
    Devolve (marcadas no destino, sem suporte no destino). Linha compartilhada, `complementa` (linha do pai) e adotada
    que já existia antes da migração não são tocadas no destino; destino sem `excluido_em`: o controle NÃO é marcado."""
    por_ent = _destinos_da_tabela(cm, tab)
    ops = (_plano(cm, tab) or {}).get("opcoes") or {}
    like = chave.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "/%"
    rs = cm._todas("SELECT id, entidade_destino, id_destino, chave_original FROM %s.conector_origem WHERE"
                   " tabela_origem=%%s AND (chave_original=%%s OR chave_original LIKE %%s) AND id_destino IS NOT NULL"
                   % cm.ctl, (tab, chave, like))
    dt0 = ((_plano(cm, tab) or {}).get("destinos") or [None])[0]
    if not excluir:  # ESC-B2: o principal retirado pela condição (`<chave>/<principal>`) não volta com a chave
        rs = [r for r in rs if not (len(r) > 3 and r[3] != chave and (por_ent.get(r[1]) or _dt_da_entidade(r[1])) == dt0)]
    rs = [r[:3] for r in rs]
    cids = [r[0] for r in rs]
    marcadas = sem_suporte = 0
    with cm._c() as c:
        for cid, ent, rid in rs:
            dt = por_ent.get(ent) or _dt_da_entidade(ent)
            op = ops.get(dt) or {}
            if "excluido_em" not in cm._info(dt):
                sem_suporte += 1
                continue  # a linha fica ativa no destino e no controle: pendência visível a cada execução
            tocar = not op.get("complementa")
            if tocar and op.get("adotar") and not criado_pelo_conector(cm, dt, rid):
                tocar = False
            if tocar and ligado_ao_espelho(cm, tab, dt, rid):  # item do espelho: só o controle é marcado
                tocar = False
                cm.sinc_res["mantidas_espelho"] = cm.sinc_res.get("mantidas_espelho", 0) + 1
            # agrupado e adotado são compartilhados por natureza (a linha `complementa` de um filho nunca prende o pai)
            if tocar and excluir and (op.get("agrupar") or op.get("adotar")) and _compartilhada(cm, dt, rid, cids):
                tocar = False
                cm.sinc_res["mantidas_compartilhadas"] = cm.sinc_res.get("mantidas_compartilhadas", 0) + 1
            if op.get("somar_compl") and op.get("complementa"):
                # S8-C2: parcela que complementa o registro do pai com a soma (`somar_no_complemento`): a apagada sai
                # da soma (refeita com as restantes, relidas da origem) e a reativada volta; o registro é do pai
                restantes = [r[0] for r in cm._todas(
                    "SELECT chave_original FROM %s.conector_origem WHERE entidade_destino=%%s AND id_destino=%%s AND"
                    " tabela_origem=%%s AND excluido_em IS NULL AND id<>%%s" % cm.ctl, (ent, rid, tab, cid))]
                # S8-CC (4): sem parcela restante, a líquida volta a NULL (sem parcela não há quantidade líquida)
                cm._refazer_soma(tab, dt, op, rid, restantes + ([] if excluir else [chave]))
                cm.sinc_res["parcelas_resomadas"] = cm.sinc_res.get("parcelas_resomadas", 0) + 1
                if not excluir:  # S8-CC (1): a reativada conta como registro com parcela (pré-filtro em cache)
                    cm.__dict__.setdefault("_parcelas_novas", {}).setdefault(tab, set()).add(rid)
            if op.get("somar_chave") and dt == ((_plano(cm, tab) or {}).get("destinos") or [None])[0]:
                # ESC-D2 (4): parcela do registro que soma (principal `somar_na_adocao:`): o registro é das parcelas
                # da mesma tabela; a apagada sai da soma (refeita com as restantes, relidas da origem) e o registro só
                # é marcado excluído quando não resta parcela; a reativada volta à soma
                restantes = [r[0] for r in cm._todas(
                    "SELECT chave_original FROM %s.conector_origem WHERE entidade_destino=%%s AND id_destino=%%s AND"
                    " tabela_origem=%%s AND excluido_em IS NULL AND id<>%%s" % cm.ctl, (ent, rid, tab, cid))]
                if restantes or not excluir:  # PAR-A (1): a reativada sem parcela restante também refaz (a soma
                    # guardada ainda era a das apagadas): o registro volta a ser só ela
                    cm._refazer_soma(tab, dt, op, rid, restantes + ([] if excluir else [chave]))
                    cm.sinc_res["parcelas_resomadas"] = cm.sinc_res.get("parcelas_resomadas", 0) + 1
                    if excluir:
                        tocar = False
                    else:  # PAR-A2 (2): a reativada conta como registro com parcela, mesmo com o GROUP BY em cache
                        cm.__dict__.setdefault("_parcelas_novas", {}).setdefault(tab, set()).add(rid)
            if tocar:
                c.execute("UPDATE `%s` SET excluido_em=%s WHERE id=%%s" % (dt, AGORA if excluir else "NULL")
                          + (" AND excluido_em IS NULL" if excluir else ""), (rid,))
                marcadas += 1
            c.execute("UPDATE %s.conector_origem SET excluido_em=%s, alterado_em=%s, versao=versao+1 WHERE id=%%s"
                      % (cm.ctl, AGORA if excluir else "NULL", AGORA), (cid,))
    return marcadas, sem_suporte


def reativar(cm, tab, chave):
    _marcar(cm, tab, chave, False)
    cm._excluidas[tab].discard(chave)
    cm.sinc_res["reativadas"] += 1


def carregar_excluidas(cm):
    for p in cm.plano:
        rs = cm._todas("SELECT chave_original FROM %s.conector_origem WHERE tabela_origem=%%s AND excluido_em IS NOT"
                       " NULL" % cm.ctl, (p["tabela"],))
        cm._excluidas[p["tabela"]] = {r[0] for r in rs}


def _e_base(k, destinos):
    return not any(k.endswith("/" + dt) or ("/" + dt + "/") in k for dt in destinos)


def excluir_apagadas(cm):
    """Linha que estava ativa e sumiu da origem: exclusão lógica, salvo exclusão em massa (por tabela ou somada na
    execução: alerta crítico, espera a confirmação) e destino sem `excluido_em` (pendência visível)."""
    plano = []
    for p in cm.plano:
        t, vistas = p["tabela"], cm.vistas.get(p["tabela"], set())
        if hasattr(vistas, "abrir"):  # estado compactado ao fim da onda (paralelo.Compacto): aberto só aqui
            vistas = vistas.abrir()
        excl = cm._excluidas.setdefault(t, set())
        # o de-para grande é liberado depois da última onda que o usa (paralelo._fim_onda): relido aqui sob demanda,
        # senão a tabela grande ficaria sem exclusão lógica e sem alerta de exclusão em massa, em silêncio
        lido = t not in cm.existente
        if lido:
            cm._carregar_existente(t)
        ativas = [k for k, a in cm.existente.get(t, {}).items()
                  if a[0] is not None and k not in excl and _e_base(k, p["destinos"])]
        if lido:
            cm.existente.pop(t, None)
        apagar = [k for k in ativas if k not in vistas]
        if apagar:
            plano.append((p, t, ativas, apagar))

    def alertar(t, ent, apagadas, ativas):
        cm._pendencia(t, None, "exclusao_em_massa_aguarda_confirmacao", "critica")
        cm.sinc_res["alertas_exclusao_em_massa"].append({"tabela_origem": t, "entidade": ent, "apagadas": apagadas,
                                                         "ativas": ativas})
    abaixo = []
    for p, t, ativas, apagar in plano:
        if em_massa(len(apagar), len(ativas), cm.limite_exclusao, cm.confirmar_massa):
            alertar(t, cm._nome_ent(t, p["destinos"][0]), len(apagar), len(ativas))
        else:
            abaixo.append((p, t, ativas, apagar))
    total = sum(len(x[3]) for x in abaixo)
    if not cm.confirmar_massa and total > cm.limite_global:  # muitas tabelas pequenas somam uma exclusão grande
        for p, t, ativas, apagar in abaixo:
            alertar(t, cm._nome_ent(t, p["destinos"][0]), len(apagar), len(ativas))
        cm.sinc_res["alerta_exclusao_global"] = {"apagadas": total, "limite": cm.limite_global}
        abaixo = []
    r = cm.sinc_res
    # S8-CC (5): a parcela que complementa com soma (`somar_no_complemento`, a líquida) sai antes da parcela do pai
    # (a bruta): pai e complemento apagados juntos nunca deixam a líquida antiga acima da bruta já reduzida (CHECK)
    abaixo.sort(key=lambda x: 0 if any(o.get("somar_compl") for o in (x[0].get("opcoes") or {}).values()) else 1)
    for p, t, ativas, apagar in abaixo:
        excl = cm._excluidas[t]
        for k in apagar:
            marcadas, sem = _marcar(cm, t, k, True)
            if sem:
                cm._pendencia(t, k, "exclusao_sem_suporte_no_destino", "media")
                r["exclusoes_sem_suporte"] = r.get("exclusoes_sem_suporte", 0) + 1
            if not sem:
                excl.add(k)
                r["excluidas"] += 1
    cm._commit()


class HashBloco:
    """X-2: o hash do bloco em fluxo (blake2b na ordem de chegada, igual a `hash_bloco` da lista inteira) e a contagem,
    sem guardar o hash de 16 B de cada linha até o fim da tabela (~64 B por linha na TBCABTRILHA, 32,9 M linhas)."""
    __slots__ = ("_h", "n")

    def __init__(self):
        self._h, self.n = hashlib.blake2b(digest_size=16), 0

    def add(self, h):
        self._h.update(h)
        self.n += 1

    def digest(self):
        return self._h.digest()

    def __len__(self):
        return self.n


def _resumo_bloco(hs):
    return hs.digest() if isinstance(hs, HashBloco) else bytes.fromhex(hash_bloco([h.hex() for h in hs]))


def blocos(cm, t, por_bloco):
    """Hash por bloco de ids contra o guardado: quantos blocos mudaram (e quais sumiram)."""
    antes = {int(b): bytes(h) for b, h in cm._todas(
        "SELECT bloco, hash_bloco FROM %s.conector_bloco WHERE tabela_origem=%%s" % cm.ctl, (t,))}
    iguais = alterados = 0
    with cm._c() as c:
        for b, hs in sorted(por_bloco.items()):
            hb = _resumo_bloco(hs)
            if antes.get(b) == hb:
                iguais += 1
                continue
            alterados += 1
            c.execute("INSERT INTO %s.conector_bloco (tabela_origem, bloco, hash_bloco, linhas, imagem_id, criado_em)"
                      " VALUES (%%s,%%s,%%s,%%s,%%s,%s) ON DUPLICATE KEY UPDATE hash_bloco=VALUES(hash_bloco),"
                      " linhas=VALUES(linhas), imagem_id=VALUES(imagem_id), alterado_em=%s, versao=versao+1"
                      % (cm.ctl, AGORA, AGORA), (t, b, hb, len(hs), cm.img))
        lim = getattr(cm, "_faixa_lim", None)  # tabela dividida por faixa: só os blocos da faixa deste gravador
        sumiram = [b for b in antes if b not in por_bloco and (lim is None or (
            (lim[0] is None or b >= lim[0]) and (lim[1] is None or b < lim[1])))]
        for b in sumiram:
            c.execute("DELETE FROM %s.conector_bloco WHERE tabela_origem=%%s AND bloco=%%s" % cm.ctl, (t, b))
    r = {"total": len(por_bloco), "iguais": iguais, "alterados": alterados + len(sumiram)}
    ant = cm.sinc_res["blocos"].get(t) if lim is not None else None
    cm.sinc_res["blocos"][t] = {k: v + ant[k] for k, v in r.items()} if ant else r


MAXIMO = "#max:"
_ALVO_MAXIMO = re.compile(r"([a-z][a-z0-9_]*)\.([a-z][a-z0-9_]*)(?:<([1-9][0-9]{0,17}))?")


def proximo_pelo_maximo(cm, alvo):
    """`<tabela>.<coluna>[<limite>]` (numérica) do destino: MAX(coluna) + 1 (tabela vazia: 1); com `<limite`, só os
    números abaixo dele contam (a faixa derivada por prefixo fica fora). None se o alvo não é uma coluna inteira
    existente."""
    m = _ALVO_MAXIMO.fullmatch(alvo or "")
    if not m:
        return None
    t, c, limite = m.groups()
    ok = cm._todas("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s"
                   " AND COLUMN_NAME=%s AND DATA_TYPE IN ('tinyint','smallint','mediumint','int','bigint')", (t, c))
    if not ok[0][0]:
        return None
    return int(cm._todas("SELECT COALESCE(MAX(`%s`), 0) FROM `%s`%s" % (
        c, t, " WHERE `%s` < %d" % (c, int(limite)) if limite else ""))[0][0]) + 1


def sequencias(cm):
    """F4.7: guarda o valor de todos os generators; avança a sequência própria declarada (nunca recua)."""
    try:
        gens = cm.lt.generators()
    except Exception as e:  # noqa: BLE001 (leitor sem dicionário de generators: visível, nunca silencioso)
        cm._pendencia("*", None, "generators_ilegiveis_%s" % type(e).__name__.lower()[:30], "media")
        cm._commit()
        return
    with cm._c() as c:
        for nome, valor in gens.items():
            c.execute("INSERT INTO %s.conector_generator (nome, valor, execucao_id, criado_em) VALUES (%%s,%%s,%%s,%s)"
                      " ON DUPLICATE KEY UPDATE valor=VALUES(valor), execucao_id=VALUES(execucao_id), alterado_em=%s,"
                      " versao=versao+1" % (cm.ctl, AGORA, AGORA), (nome, int(valor or 0), cm.eid))
    decl = cm.mapa_exec.get("sequencias") or []
    if not decl:
        cm._commit()
        return
    tem = cm._todas("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND"
                    " TABLE_NAME='sequencia_negocio'")[0][0]
    for d in decl:
        g, tipo = d["generator"], d["tipo"]
        if g.startswith(MAXIMO) and tem:
            # recusas fase 2 (A05, substitui o M9): sem generator na origem, o mínimo é o maior número já gravado no
            # destino (o migrado), mais um; nunca recua
            prox = proximo_pelo_maximo(cm, g[len(MAXIMO):])
            if prox is None:
                cm._pendencia(g, None, "sequencia_maximo_invalido", "media")
                continue
        elif g not in gens or not tem:
            cm._pendencia(g, None, "sequencia_sem_generator" if tem else "sequencia_sem_tabela", "media")
            continue
        else:
            prox = int(gens[g] or 0) + 1
        # o generator da origem é único para o hospital: TODA sequência do tipo (global, por estabelecimento ou por
        # prefixo) avança até o próximo número (nunca recua); sem nenhuma, nasce a global
        rs = cm._todas("SELECT id FROM sequencia_negocio WHERE tipo=%s", (tipo,))
        with cm._c() as c:
            if rs:
                c.execute("UPDATE sequencia_negocio SET proximo_valor=%%s, alterado_em=%s, versao=versao+1 WHERE"
                          " tipo=%%s AND proximo_valor < %%s" % AGORA, (prox, tipo, prox))
            else:
                c.execute("INSERT INTO sequencia_negocio (tipo, proximo_valor, criado_em) VALUES (%%s,%%s,%s)"
                          % AGORA, (tipo, prox))
        cm.sinc_res["sequencias"][tipo] = cm._todas(
            "SELECT MIN(proximo_valor) FROM sequencia_negocio WHERE tipo=%s", (tipo,))[0][0]
    cm._commit()


def resumo(cm):
    r = dict(cm.sinc_res, modo="sincronizar" if cm.sinc else "importar")
    r["alteradas_aguardam"] = cm.cont.get("alteradas_aguardam", 0)
    return r
