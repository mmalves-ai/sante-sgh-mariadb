"""Base de controle por cliente `conector_ctl_<codigo>` e usuário MariaDB por execução, com GRANT só em
`cliente_<...>` (o banco do cliente) e `conector_ctl_<codigo>`. O motor grava só por esse usuário.

Guarda só metadados: tabela e chave original, entidade e id de destino, hash, imagem, pendência e conciliação.
"""
import ipaddress
import secrets

from .banco import escapar_curinga, nome_conta_motor, nome_seguro

# Privilégios nos bancos de cliente (sem DROP, TRIGGER, EVENT nem rotinas: regra de negócio nunca vai ao banco).
PRIVS_CLIENTE = ("SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, CREATE TEMPORARY TABLES,"
                 " LOCK TABLES, CREATE VIEW, SHOW VIEW")
PADROES_MOTOR = ("cliente_%", "conector_ctl_%")

# Situação da base do painel de carga (situacao_base.py): resumo por tabela gravado no fim de cada tabela lida inteira
DDL_RESUMO_TABELA = """CREATE TABLE IF NOT EXISTS {b}.conector_resumo_tabela (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  tabela_origem VARCHAR(63) NOT NULL,
  registros_origem BIGINT UNSIGNED NOT NULL COMMENT 'Contagem da origem na fotografia em que a tabela foi lida inteira',
  na_base BIGINT UNSIGNED NOT NULL COMMENT 'Linhas da origem registradas no destino (gravadas ou iguais)',
  recusadas BIGINT UNSIGNED NOT NULL COMMENT 'Linhas recusadas abertas',
  execucao_id BIGINT UNSIGNED NOT NULL COMMENT 'conector_execucao.id que leu a tabela inteira',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_conector_resumo_tabela (tabela_origem)
) COMMENT='Situação da base por tabela da origem, no fim de cada tabela lida inteira (painel de carga)'
"""

DDL_COMPLEMENTO_PREENCHIDO = """CREATE TABLE IF NOT EXISTS {b}.complemento_preenchido (
  tabela_destino VARCHAR(64) NOT NULL,
  registro_id BIGINT UNSIGNED NOT NULL,
  coluna VARCHAR(64) NOT NULL COMMENT 'Coluna que a tabela dona também declara e deixou vazia',
  tabela_origem VARCHAR(63) NOT NULL COMMENT 'Tabela do complemento dona do valor (o último que a preencheu)',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  PRIMARY KEY (tabela_destino, registro_id, coluna)
) COMMENT='S15-M: coluna da tabela dona preenchida pelo complemento (o Sincronizar dele a troca e a limpa)'"""

DDL = """
CREATE TABLE IF NOT EXISTS {b}.imagem (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  execucao_id BIGINT UNSIGNED NOT NULL COMMENT 'conector_execucao.id na plataforma',
  arquivo VARCHAR(255) NOT NULL COMMENT 'Caminho relativo à pasta autorizada',
  tamanho_bytes BIGINT UNSIGNED NOT NULL,
  sha256 CHAR(64) NULL,
  corte_em DATETIME(6) NOT NULL COMMENT 'mtime do arquivo = horário de corte',
  ods_versao SMALLINT UNSIGNED NOT NULL,
  pagina_bytes INT UNSIGNED NOT NULL,
  tabelas INT UNSIGNED NOT NULL,
  registros_total BIGINT UNSIGNED NOT NULL,
  generators INT UNSIGNED NOT NULL,
  somente_leitura BOOLEAN NOT NULL COMMENT 'Banco aberto em modo somente leitura (no snapshot)',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_imagem_execucao (execucao_id)
) COMMENT='Imagem da origem lida em cada execução (só metadados e contagens)';
CREATE TABLE IF NOT EXISTS {b}.imagem_tabela (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  imagem_id BIGINT UNSIGNED NOT NULL,
  tabela_origem VARCHAR(63) NOT NULL,
  registros BIGINT UNSIGNED NOT NULL,
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_imagem_tabela (imagem_id, tabela_origem),
  CONSTRAINT fk_imagem_tabela_imagem_id FOREIGN KEY (imagem_id) REFERENCES {b}.imagem (id) ON DELETE RESTRICT
) COMMENT='Contagem por tabela da imagem';
CREATE TABLE IF NOT EXISTS {b}.conector_origem (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  tabela_origem VARCHAR(63) NOT NULL,
  chave_original VARCHAR(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL
                 COMMENT 'Chave da linha na origem (identificador técnico; binária: a origem diferencia maiúsculas)',
  entidade_destino VARCHAR(64) NOT NULL,
  id_destino BIGINT UNSIGNED NULL,
  hash_linha BINARY(16) NOT NULL COMMENT 'BLAKE2b-128 dos bytes crus da linha',
  imagem_id BIGINT UNSIGNED NOT NULL COMMENT 'Última imagem em que a linha foi vista',
  excluido_em DATETIME(3) NULL COMMENT 'Apagada na origem: exclusão lógica',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_conector_origem_chave (tabela_origem, chave_original),
  KEY ix_conector_origem_destino (entidade_destino, id_destino)
) COMMENT='De-para linha da origem -> registro de destino, com o hash para o diferencial';
ALTER TABLE {b}.conector_origem MODIFY chave_original VARCHAR(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL
  COMMENT 'Chave da linha na origem (identificador técnico; binária: a origem diferencia maiúsculas)';
ALTER TABLE {b}.conector_origem
  ADD COLUMN IF NOT EXISTS hash_destino BINARY(32) NULL
    COMMENT 'sha256 do resumo dos campos gravados no destino (texto em bytes CP1252): base da conciliação e do L9',
  ADD COLUMN IF NOT EXISTS regra_recusa VARCHAR(80) NULL COMMENT 'Regra que recusou a linha (nunca o valor)',
  ADD COLUMN IF NOT EXISTS gravidade_recusa VARCHAR(10) NULL;
""" + DDL_COMPLEMENTO_PREENCHIDO + """;
CREATE TABLE IF NOT EXISTS {b}.conflito_sincronizar (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  execucao_id BIGINT UNSIGNED NOT NULL,
  tabela_origem VARCHAR(63) NOT NULL,
  chave_original VARCHAR(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
  tabela_destino VARCHAR(64) NOT NULL,
  id_destino BIGINT UNSIGNED NOT NULL,
  colunas JSON NOT NULL COMMENT 'Colunas em que a edição do destino diverge da origem',
  edicao_destino JSON NOT NULL COMMENT 'Valores do destino ANTES do Sincronizar (a edição guardada)',
  valor_origem JSON NOT NULL COMMENT 'Valores da origem que venceram',
  decisao VARCHAR(20) NOT NULL DEFAULT 'origem_venceu',
  reaplicado_em DATETIME(3) NULL, reaplicado_por BIGINT UNSIGNED NULL,
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  KEY ix_conflito_sincronizar_execucao (execucao_id),
  KEY ix_conflito_sincronizar_destino (tabela_destino, id_destino),
  CONSTRAINT ck_conflito_sincronizar_decisao CHECK (decisao IN ('origem_venceu', 'destino_reaplicado'))
) COMMENT='Linha editada no destino E alterada na origem: a origem vence, a edição fica guardada (L9)';
CREATE TABLE IF NOT EXISTS {b}.conector_bloco (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  tabela_origem VARCHAR(63) NOT NULL,
  bloco BIGINT NOT NULL COMMENT 'Início da faixa de 10 mil ids',
  hash_bloco BINARY(16) NOT NULL COMMENT 'BLAKE2b-128 dos hashes das linhas do bloco, na ordem da chave',
  linhas INT UNSIGNED NOT NULL,
  imagem_id BIGINT UNSIGNED NOT NULL,
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_conector_bloco (tabela_origem, bloco)
) COMMENT='Hash por bloco de ids do diferencial (estado da última execução)';
CREATE TABLE IF NOT EXISTS {b}.conector_mapa_assinatura (
  tabela_origem VARCHAR(63) NOT NULL PRIMARY KEY,
  assinatura CHAR(64) NOT NULL COMMENT 'sha256 das linhas declaradas do mapa da tabela (mapa.assinatura_tabela)',
  execucao_id BIGINT UNSIGNED NULL COMMENT 'Execução que regravou (ou registrou) a tabela com esta assinatura',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1
) COMMENT='Assinatura do mapa por tabela da origem: mudou, a passada com reprocessar regrava as linhas carregadas';
CREATE TABLE IF NOT EXISTS {b}.conector_resumo_colunas (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  tabela_origem VARCHAR(63) NOT NULL,
  tabela_destino VARCHAR(64) NOT NULL,
  colunas TEXT NOT NULL COMMENT 'JSON: colunas do destino no resumo (hash_destino), na ordem, pelo mapa da assinatura',
  execucao_id BIGINT UNSIGNED NULL COMMENT 'Execução que gravou a lista (com a assinatura do mapa)',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_conector_resumo_colunas (tabela_origem, tabela_destino)
) COMMENT='S9-B: colunas do resumo do destino na assinatura guardada; mapa mudado sem edição por fora não é conflito';
CREATE TABLE IF NOT EXISTS {b}.conector_mapa_assinatura_parcial (
  tabela_origem VARCHAR(63) NOT NULL PRIMARY KEY,
  assinatura CHAR(64) NOT NULL COMMENT 'Assinatura do mapa com que as linhas até ate_chave já foram regravadas',
  ate_chave BIGINT NOT NULL COMMENT 'Maior chave (inteira, lida em ordem) já regravada e confirmada no mesmo commit',
  execucao_id BIGINT UNSIGNED NULL COMMENT 'Execução que regravou a faixa',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1
) COMMENT='S9-C: progresso da regravação pelo mapa, por faixa de chave; o Sincronizar seguinte a uma queda retoma dela';
CREATE TABLE IF NOT EXISTS {b}.conector_generator (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  nome VARCHAR(63) NOT NULL,
  valor BIGINT NOT NULL,
  execucao_id BIGINT UNSIGNED NOT NULL,
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_conector_generator (nome)
) COMMENT='Último valor lido de cada generator da origem (F4.7)';
CREATE TABLE IF NOT EXISTS {b}.pendencia (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  execucao_id BIGINT UNSIGNED NOT NULL,
  tabela_origem VARCHAR(63) NOT NULL,
  chave_original VARCHAR(500) NULL,
  regra VARCHAR(80) NOT NULL COMMENT 'Regra violada; nunca o valor',
  gravidade VARCHAR(10) NOT NULL,
  situacao VARCHAR(10) NOT NULL DEFAULT 'aberta',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  KEY ix_pendencia_execucao (execucao_id, situacao),
  CONSTRAINT ck_pendencia_gravidade CHECK (gravidade IN ('critica','alta','media','baixa')),
  CONSTRAINT ck_pendencia_situacao CHECK (situacao IN ('aberta','resolvida'))
) COMMENT='Pendências do conector: tabela, chave original e regra, sem valores';
ALTER TABLE {b}.pendencia
  ADD COLUMN IF NOT EXISTS detalhe VARCHAR(80) NULL
    COMMENT 'C7: metadado da recusa pelo destino (coluna, restrição ou chave); nunca o valor',
  ADD COLUMN IF NOT EXISTS resolvida_execucao_id BIGINT UNSIGNED NULL
    COMMENT 'Execução que não repetiu a pendência (origem corrigida ou destino decidido)',
  ADD INDEX IF NOT EXISTS ix_pendencia_resolvida (resolvida_execucao_id);
-- decisão 65 (27/11/2026): aviso baixo sem ação do hospital numa linha agregada por tabela, regra e execução (chave
-- '*<execução>'); as colunas novas entram sem reescrever a tabela (INSTANT)
ALTER TABLE {b}.pendencia
  ADD COLUMN IF NOT EXISTS quantidade INT UNSIGNED NOT NULL DEFAULT 1
    COMMENT 'Linhas da origem que a pendência representa: 1 na pendência por linha; a contagem na agregada',
  ADD COLUMN IF NOT EXISTS amostra TEXT NULL
    COMMENT 'Agregada (decisão 65): até 20 chaves originais de amostra, em JSON; NULL na pendência por linha';
-- rodada pendencia-cadeia (2026-11-24): a mesma pendência noutra execução da cadeia (dupla contagem, situação mais
-- recente, resolução, descarte) por ix_pendencia_mesma, que contém o antigo ix_pendencia_regra (sai depois de o novo
-- existir). A leitura por execução e situação em janelas de id (resolução da cadeia, descarte) usa o
-- ix_pendencia_execucao (execucao_id, situacao), que no InnoDB já termina pela chave primária (id); o
-- ix_pendencia_execucao_tabela de um preparar intermediário desta rodada não servia a nenhuma consulta e sai
ALTER TABLE {b}.pendencia
  ADD INDEX IF NOT EXISTS ix_pendencia_execucao (execucao_id, situacao),
  ADD INDEX IF NOT EXISTS ix_pendencia_mesma (tabela_origem, regra, chave_original(190), execucao_id);
ALTER TABLE {b}.pendencia DROP INDEX IF EXISTS ix_pendencia_regra, DROP INDEX IF EXISTS ix_pendencia_execucao_tabela;
CREATE TABLE IF NOT EXISTS {b}.conector_execucao_cadeia (
  execucao_id BIGINT UNSIGNED NOT NULL PRIMARY KEY COMMENT 'conector_execucao.id da continuação',
  continuar_de BIGINT UNSIGNED NOT NULL COMMENT 'Execução interrompida que ela continua',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1
) COMMENT='Cadeia de continuações: a pendência fica na execução em que nasceu e a continuação lê a cadeia';
CREATE TABLE IF NOT EXISTS {b}.conector_tabela_concluida (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  execucao_id BIGINT UNSIGNED NOT NULL COMMENT 'conector_execucao.id na plataforma',
  imagem_id BIGINT UNSIGNED NOT NULL,
  tabela_origem VARCHAR(63) NOT NULL,
  onda INT UNSIGNED NULL COMMENT 'Onda da carga paralela (índice a partir de 0); NULL na herdada',
  origem VARCHAR(12) NOT NULL COMMENT 'carregada nesta execução ou continuada (concluída pela execução continuada)',
  assinatura_mapa CHAR(64) NULL COMMENT 'Assinatura do mapa da tabela na carga (mapa.assinatura_pulo); nula = marca anterior à decisão 121',
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_conector_tabela_concluida (execucao_id, tabela_origem),
  CONSTRAINT ck_conector_tabela_concluida_origem CHECK (origem IN ('carregada', 'continuada'))
) COMMENT='Tabela da carga pelo mapa concluída e commitada em cada execução: base da continuação (continuar.py)';
ALTER TABLE {b}.conector_tabela_concluida
  ADD COLUMN IF NOT EXISTS assinatura_mapa CHAR(64) NULL COMMENT 'Assinatura do mapa da tabela na carga (mapa.assinatura_pulo); nula = marca anterior à decisão 121' AFTER origem;
CREATE TABLE IF NOT EXISTS {b}.conciliacao (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  execucao_id BIGINT UNSIGNED NOT NULL,
  entidade VARCHAR(64) NOT NULL,
  registros_origem BIGINT UNSIGNED NOT NULL,
  registros_destino BIGINT UNSIGNED NOT NULL,
  pendencias BIGINT UNSIGNED NOT NULL DEFAULT 0,
  soma_controle VARCHAR(64) NULL,
  conferido BOOLEAN NOT NULL,
  criado_em DATETIME(3) NOT NULL, criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL, alterado_por BIGINT UNSIGNED NULL, versao INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_conciliacao (execucao_id, entidade)
) COMMENT='Conciliação por entidade em cada execução (contagens e soma de controle)';
""" + DDL_RESUMO_TABELA


def nome_ctl(codigo):
    return nome_seguro("conector_ctl_" + codigo)


def preparar(conn, codigo, banco_cliente):
    """Garante a base de controle do cliente. Recusa se o banco do cliente não existir."""
    nome_seguro(banco_cliente)
    if banco_cliente != "cliente_" + codigo:
        raise RuntimeError("banco do cliente fora do padrão cliente_<codigo>")
    ctl = nome_ctl(codigo)
    with conn.cursor() as c:
        c.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (banco_cliente,))
        if not c.fetchone()[0]:
            raise RuntimeError("banco do cliente inexistente")
        c.execute("CREATE DATABASE IF NOT EXISTS `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % ctl)
        for st in DDL.format(b="`%s`" % ctl).split(";\n"):
            if st.strip():
                c.execute(st)
    return ctl


# ---------------- cadeia de continuações (rodada pendencia-cadeia, 2026-11-24) ----------------
def _b(ctl):
    return "`%s`" % nome_seguro(str(ctl).strip("`"))


def gravar_cadeia(conn, ctl, eid, continuar_de):
    """Registra no controle que a execução `eid` continua `continuar_de` (idempotente)."""
    with conn.cursor() as c:
        c.execute("INSERT INTO %s.conector_execucao_cadeia (execucao_id, continuar_de, criado_em) VALUES (%%s, %%s,"
                  " UTC_TIMESTAMP(3)) ON DUPLICATE KEY UPDATE continuar_de=VALUES(continuar_de),"
                  " alterado_em=UTC_TIMESTAMP(3), versao=versao+1" % _b(ctl), (int(eid), int(continuar_de)))


def cadeia_cur(cur, ctl, eid, contadores_de=None):
    """Cadeia de execuções de `eid`: [eid, a que ela continua, a que esta continua, ...] (da mais nova para a mais
    antiga). Fonte: `conector_execucao_cadeia` do controle; `contadores_de(id)` (contadores da plataforma) completa o
    elo que o controle ainda não tem. Ciclo é cortado."""
    ids, e = [], int(eid)
    while e and e not in ids:
        ids.append(e)
        cur.execute("SELECT continuar_de FROM %s.conector_execucao_cadeia WHERE execucao_id=%%s" % _b(ctl), (e,))
        r = cur.fetchone()
        de = r[0] if r else None
        if de is None and contadores_de is not None:
            de = (contadores_de(e) or {}).get("continuar_de")
        e = int(de) if de else None
    return ids


def cadeia(conn, ctl, eid, contadores_de=None):
    """A função única da cadeia (ver `cadeia_cur`), com uma conexão."""
    with conn.cursor() as c:
        return cadeia_cur(c, ctl, eid, contadores_de)


def vigentes_cur(cur, ctl, origem):
    """Execuções cujas pendências valem para cada tabela pulada por uma continuação. `origem` {tabela: execução que
    a concluiu (carga.pular / continuar.concluidas)}: na cadeia dessa execução, a pendência da tabela é a da execução
    que a CARREGOU (marca `carregada` em conector_tabela_concluida; as `continuada` não têm pendências dela). As
    linhas da mesma tabela gravadas por uma execução mais antiga da cadeia (carga parcial, refeita depois) não valem,
    salvo a repetida pela que carregou. Sem marca (dedução), vale a cadeia inteira. Devolve {tabela: [ids]}."""
    origem = {t: int(e) for t, e in (origem or {}).items() if e}
    cad = {e: cadeia_cur(cur, ctl, e) for e in set(origem.values())}
    todas = sorted({x for c in cad.values() for x in c})
    carregou = set()
    if todas and origem:
        tabs = sorted(origem)
        cur.execute("SELECT execucao_id, tabela_origem FROM %s.conector_tabela_concluida WHERE origem='carregada'"
                    " AND execucao_id IN (%s) AND tabela_origem IN (%s)"
                    % (_b(ctl), ",".join(str(x) for x in todas), ",".join(["%s"] * len(tabs))), tabs)
        carregou = {(int(e), t) for e, t in cur.fetchall()}
    saida = {}
    for t, e in origem.items():
        c = cad[e]
        quem = next((x for x in c if (x, t) in carregou), None)
        saida[t] = [quem] if quem is not None else list(c)
    return saida


def condicao_vigente(ctl, vigentes, alias="p", excluir_regras=()):
    """Condição SQL: a linha `alias` é pendência vigente de uma tabela pulada (ver `vigentes_cur`) ou a repetição,
    noutra execução da cadeia, de uma vigente (mesma tabela, chave, regra e detalhe). `excluir_regras`: regras que a
    execução refaz (continuar.CONCILIACAO_PROPRIA) nunca são herdadas. Sem tabela pulada: FALSE."""
    grupos = {}
    for t, ids in (vigentes or {}).items():
        grupos.setdefault(tuple(sorted(int(x) for x in ids)), []).append(t)
    partes = []
    for ids, tabs in sorted(grupos.items()):
        lista = ",".join(str(x) for x in ids)
        tl = ",".join("'%s'" % t.replace("'", "''") for t in sorted(tabs))
        partes.append("(%s.tabela_origem IN (%s) AND (%s.execucao_id IN (%s) OR EXISTS (SELECT 1 FROM %s.pendencia v"
                      " WHERE v.execucao_id IN (%s) AND %s)))"
                      % (alias, tl, alias, lista, _b(ctl), lista, _MESMA.format(q="v", a=alias)))
    if not partes:
        return "FALSE"
    cond = "(%s)" % " OR ".join(partes)
    regras = [r for r in excluir_regras if r.isidentifier()]
    if regras:
        cond = "(%s AND %s.regra NOT IN (%s))" % (cond, alias, ",".join("'%s'" % r for r in regras))
    return cond


_MESMA = ("{q}.tabela_origem={a}.tabela_origem AND {q}.regra={a}.regra AND {q}.chave_original <=> {a}.chave_original"
          " AND {q}.detalhe <=> {a}.detalhe")


def pendencias_da_cadeia(ctl, ids, alias="p", situacao=None):
    """Condição SQL (sem parâmetros: os ids são inteiros) das pendências de uma cadeia sem dupla contagem: a mesma
    pendência (tabela_origem, chave_original, regra, detalhe) conta uma vez, nas linhas da execução MAIS ANTIGA da
    cadeia em que aparece; `situacao` filtra pela situação da ocorrência MAIS RECENTE. Cadeia de uma execução só: a
    condição simples de sempre (`execucao_id=?`)."""
    ids = sorted({int(x) for x in ids})
    if not ids:
        raise ValueError("cadeia vazia")
    if situacao not in (None, "aberta", "resolvida"):
        raise ValueError("situação inválida")
    a, b = alias, _b(ctl)
    if len(ids) == 1:
        cond, sit = "%s.execucao_id=%d" % (a, ids[0]), "%s.situacao" % a
    else:
        lista = ",".join(str(x) for x in ids)
        cond = ("%s.execucao_id IN (%s) AND NOT EXISTS (SELECT 1 FROM %s.pendencia q WHERE q.execucao_id IN (%s)"
                " AND q.execucao_id < %s.execucao_id AND %s)" % (a, lista, b, lista, a, _MESMA.format(q="q", a=a)))
        sit = ("COALESCE((SELECT r.situacao FROM %s.pendencia r WHERE r.execucao_id IN (%s) AND r.execucao_id >"
               " %s.execucao_id AND %s ORDER BY r.execucao_id DESC, r.id DESC LIMIT 1), %s.situacao)"
               % (b, lista, a, _MESMA.format(q="r", a=a), a))
    if situacao:
        cond += " AND %s='%s'" % (sit, situacao)
    return cond


def migrar(conn, conn_plataforma, codigo):
    """Migração do controle de um cliente já existente (idempotente): o DDL de `preparar` (índices da leitura pela
    cadeia) e os elos da cadeia das continuações já feitas, lidos da plataforma (`contadores.continuar_de`; só
    leitura lá). Devolve contagens."""
    import json
    with conn_plataforma.cursor() as c:
        c.execute("SELECT id, banco_nome FROM cliente WHERE codigo=%s", (codigo,))
        r = c.fetchone()
        if not r:
            raise RuntimeError("cliente inexistente")
        c.execute("SELECT id, contadores FROM conector_execucao WHERE cliente_id=%s ORDER BY id", (r[0],))
        elos = []
        for eid, cont in c.fetchall():
            de = (json.loads(cont) if isinstance(cont, (str, bytes)) else (cont or {})) if cont else {}
            if isinstance(de, dict) and de.get("continuar_de"):
                elos.append((int(eid), int(de["continuar_de"])))
    ctl = preparar(conn, codigo, r[1])
    for eid, de in elos:
        gravar_cadeia(conn, ctl, eid, de)
    conn.commit()
    with conn.cursor() as c:
        c.execute("SELECT INDEX_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=%s AND TABLE_NAME='pendencia'"
                  " GROUP BY INDEX_NAME ORDER BY INDEX_NAME", (ctl,))
        indices = [x[0] for x in c.fetchall()]
    return {"ctl": ctl, "elos_cadeia": len(elos), "cadeias": {e: cadeia(conn, ctl, e) for e, _ in elos},
            "indices_pendencia": indices}


def host_do_motor(conn):
    """Endereço do motor como o servidor o vê: o usuário da execução só entra dali."""
    with conn.cursor() as c:
        c.execute("SELECT SUBSTRING_INDEX(USER(), '@', -1)")
        return c.fetchone()[0]


def criar_usuario(conn, nome, banco_cliente, ctl, host):
    """Usuário só desta execução, senha aleatória em memória, GRANT só nos dois bancos do cliente."""
    nome_seguro(banco_cliente); nome_seguro(ctl)
    if not nome.startswith("sscon_") or not nome.replace("_", "").isalnum() or len(nome) > 80:
        raise ValueError("nome de usuário inválido")
    senha = secrets.token_urlsafe(24)
    with conn.cursor() as c:
        c.execute("DROP USER IF EXISTS %s@%s", (nome, host))
        c.execute("CREATE USER %s@%s IDENTIFIED BY %s", (nome, host, senha))
        for b in (banco_cliente, ctl):  # `_` escapado: o GRANT vale só para este banco, não por curinga
            c.execute("GRANT %s ON `%s`.* TO %%s@%%s" % (PRIVS_CLIENTE, escapar_curinga(b)), (nome, host))
    return senha


def host_da_rede(cidr):
    """Sub-rede Docker interna (`172.20.0.0/16`) no formato de host do MariaDB (`172.20.0.0/255.255.0.0`)."""
    r = ipaddress.ip_network(cidr, strict=False)
    if r.version != 4:
        raise ValueError("sub-rede IPv4 esperada")
    return "%s/%s" % (r.network_address, r.netmask)


def criar_conta_motor(conn, plat, senha, host):
    """Conta restrita do motor (feita pela root, fora do trabalhador): DML na plataforma, CREATE USER, e os
    privilégios de cliente com GRANT OPTION só nos padrões `cliente\\_%` e `conector\\_ctl\\_%`."""
    nome = nome_conta_motor(plat)
    if not senha or len(senha) < 20:
        raise ValueError("senha da conta do motor fraca ou ausente")
    with conn.cursor() as c:
        c.execute("CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s", (nome, host, senha))
        c.execute("ALTER USER %s@%s IDENTIFIED BY %s", (nome, host, senha))
        c.execute("REVOKE ALL PRIVILEGES, GRANT OPTION FROM %s@%s", (nome, host))
        c.execute("GRANT CREATE USER ON *.* TO %s@%s", (nome, host))
        c.execute("GRANT SELECT, INSERT, UPDATE ON `%s`.* TO %%s@%%s" % escapar_curinga(plat), (nome, host))
        for p in PADROES_MOTOR:
            esc = p.replace("_", "\\_").replace("%", "%%")  # %% = % literal para o pymysql
            c.execute("GRANT %s ON `%s`.* TO %%s@%%s WITH GRANT OPTION" % (PRIVS_CLIENTE, esc), (nome, host))
    return nome


def remover_usuario(conn, nome, host):
    with conn.cursor() as c:
        c.execute("DROP USER IF EXISTS %s@%s", (nome, host))
