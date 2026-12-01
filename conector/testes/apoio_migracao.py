"""Apoio dos testes com banco das recusas (rodada L'', L''1, 30/11/2026): a tabela montada como o instalador a deixa.

O instalador (tools/db/criar_cliente.aplicar_migracoes) aplica todos os `*_tabelas.sql` na ordem do caminho e depois
todos os `*_chaves.sql`, uma vez só, num banco novo. O teste de uma migração da cauda (99zv/99zy...) monta as tabelas que
ela toca do mesmo jeito: o CREATE e, na ordem do instalador, cada ALTER dessas tabelas (sem as chaves estrangeiras, que
apontam para tabelas fora do teste); e depois reaplica os ALTER das migrações alvo (a migração da cauda tem de ser
idempotente). Antes, o teste aplicava duas vezes também as migrações de base
(que o instalador aplica uma vez: 'Duplicate column') ou só o CREATE sem as migrações anteriores do domínio
('Unknown column ... in CHECK'), e lia a migração em /db/migracoes (no contêiner ela fica em /app/db/migracoes)."""
import re
from pathlib import Path

_RX_ALTER = re.compile(r"^ALTER TABLE `?(\w+)`?\s((?:[^;']|'[^']*')*?);", re.M | re.S)
_RX_CREATE = r"^CREATE TABLE (?:IF NOT EXISTS )?`?%s`? \("


def raiz():
    """/app no contêiner do conector (db/migracoes montado só leitura); a raiz do repositório no host."""
    aqui = Path(__file__).resolve()  # parents[1]: a pasta do conector (/app), como conferencia.RAIZ_APP
    for r in (aqui.parents[1], aqui.parents[2]):
        if (r / "db" / "migracoes").is_dir():
            return r
    return aqui.parents[1]


def ler(rel):
    """Texto de um arquivo do repositório pelo caminho relativo à raiz (ex. 'db/migracoes/14_FIN/x.sql')."""
    return (raiz() / rel).read_text(encoding="utf-8")


def arquivos_instalador():
    """Os arquivos na ordem do instalador: todos os *_tabelas.sql pelo caminho, depois todos os *_chaves.sql."""
    mig = raiz() / "db" / "migracoes"
    return [p for suf in ("_tabelas.sql", "_chaves.sql") for p in sorted(mig.glob("*/*" + suf))]


def _clausulas(corpo):
    """As cláusulas de um ALTER separadas pelas vírgulas de primeiro nível (fora de parênteses e de aspas)."""
    partes, atual, nivel, aspas = [], [], 0, False
    for ch in corpo:
        if ch == "'":
            aspas = not aspas
        elif not aspas and ch == "(":
            nivel += 1
        elif not aspas and ch == ")":
            nivel -= 1
        elif not aspas and nivel == 0 and ch == ",":
            partes.append("".join(atual))
            atual = []
            continue
        atual.append(ch)
    partes.append("".join(atual))
    return partes


def alter_sem_fk(tabela, corpo):
    """O ALTER sem as cláusulas de chave estrangeira; None quando não sobra nada."""
    corpo = re.sub(r"(?m)^\s*--[^\n]*\n", "", corpo)
    fica = [p.strip() for p in _clausulas(corpo)
            if p.strip() and not re.search(r"\bFOREIGN KEY\b|\bREFERENCES\b", p)]
    return ("ALTER TABLE `%s`\n  %s" % (tabela, ",\n  ".join(fica))) if fica else None


def sequencia(tabelas):
    """[(arquivo relativo, ALTER sem FK)] das tabelas, na ordem do instalador, a partir do CREATE de cada uma."""
    r0 = raiz()
    arqs = arquivos_instalador()
    pos = {str(a.relative_to(r0)): i for i, a in enumerate(arqs)}
    textos = [a.read_text(encoding="utf-8") for a in arqs]
    inicio = {}
    for t in tabelas:  # o último CREATE da tabela (o que vale no instalador)
        for i, txt in enumerate(textos):
            for m in re.finditer(_RX_CREATE % t, txt, re.M):
                inicio[t] = (i, m.start())
    seq = []
    for i, (a, txt) in enumerate(zip(arqs, textos)):
        for m in _RX_ALTER.finditer(txt):
            t = m.group(1)
            if t in tabelas and t in inicio and (i, m.start()) > inicio[t]:
                s = alter_sem_fk(t, m.group(2))
                if s:
                    seq.append((str(a.relative_to(r0)), s))
    assert all(p in pos for p, _ in seq)
    return seq


def montar(cursor, banco_teste, tabelas, alvo=()):
    """Cria o banco de teste com as tabelas (CREATE sem FK e os ALTER na ordem do instalador) e reaplica os ALTER das
    migrações alvo (idempotência). `alvo`: caminhos relativos ('db/migracoes/..')."""
    from sante_conector import conferencia, mapa
    ddl = mapa.ler_ddl(raiz())
    cursor.execute("DROP DATABASE IF EXISTS `%s`" % banco_teste)
    cursor.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % banco_teste)
    cursor.execute("USE `%s`" % banco_teste)
    for t in tabelas:
        cursor.execute(conferencia._sem_fk(ddl[t]["create"]))
    seq = sequencia(tabelas)
    for _, s in seq:
        cursor.execute(s)
    problemas = [x for a in alvo for x in nao_reaplicaveis(a)]
    assert not problemas, "migração da cauda não reaplicável: %s" % problemas
    alvo = set(alvo) & {p for p, _ in seq}  # a migração só de semente (sem ALTER) o próprio teste aplica
    for p, s in seq:  # a migração da cauda de novo (as de base, o instalador aplica uma vez só)
        if p in alvo:
            cursor.execute(s)


_RX_IDEMP_INSTR = re.compile(
    r"^(CREATE\s+(?:OR\s+REPLACE\s+|TABLE\s+IF\s+NOT\s+EXISTS|(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS)"
    r"|DROP\s+\w+\s+IF\s+EXISTS|INSERT\s+IGNORE|REPLACE\s|UPDATE\s|DELETE\s|SET\s)", re.I)
_RX_NOME_ADD = re.compile(r"^ADD\s+(?:CONSTRAINT|(?:UNIQUE\s+)?(?:INDEX|KEY)|FOREIGN\s+KEY)\s+`?(\w+)`?", re.I)
_RX_NOME_DROP = re.compile(r"^DROP\s+(?:CONSTRAINT|INDEX|KEY|FOREIGN\s+KEY|CHECK)\s+IF\s+EXISTS\s+`?(\w+)`?", re.I)


def _instrucoes(texto):
    """As instruções de um arquivo SQL (sem os comentários de linha), separadas pelo ';' fora de aspas."""
    texto = re.sub(r"(?m)^\s*--[^\n]*\n?", "", texto)
    partes, atual, aspas = [], [], False
    for ch in texto:
        if ch == "'":
            aspas = not aspas
        if ch == ";" and not aspas:
            partes.append("".join(atual).strip())
            atual = []
            continue
        atual.append(ch)
    partes.append("".join(atual).strip())
    return [p for p in partes if p]


def nao_reaplicaveis(rel, texto=None):
    """R''-8 (L'''1): o que da migração da cauda NÃO se reaplica sem erro, pelo texto, para as partes que o teste não
    executa duas vezes (as cláusulas de chave estrangeira, cujo pai fica fora do teste, os ALTER de tabelas fora do
    teste e as instruções que não são ALTER). Cláusula de ALTER reaplicável: MODIFY/CHANGE/ALTER COLUMN/COMMENT,
    qualquer uma com IF [NOT] EXISTS, e o ADD de uma restrição ou índice com nome que a mesma migração apagou antes com
    DROP ... IF EXISTS. Instrução reaplicável: CREATE ... IF NOT EXISTS ou OR REPLACE, DROP ... IF EXISTS, INSERT IGNORE,
    REPLACE, UPDATE, DELETE, SET e o INSERT com ON DUPLICATE KEY UPDATE ou WHERE NOT EXISTS. Devolve [(arquivo,
    trecho)] do que falta; `texto` no lugar do arquivo (teste do próprio conferidor)."""
    falta, apagados = [], set()
    for ins in _instrucoes(ler(rel) if texto is None else texto):
        m = re.match(r"ALTER\s+TABLE\s+`?(\w+)`?\s(.*)$", ins, re.I | re.S)
        if not m:
            if not (_RX_IDEMP_INSTR.match(ins) or re.match(r"INSERT\s", ins, re.I) and re.search(
                    r"\bON\s+DUPLICATE\s+KEY\s+UPDATE\b|\bWHERE\s+NOT\s+EXISTS\b", ins, re.I)):
                falta.append((rel, ins[:80]))
            continue
        for c in (x.strip() for x in _clausulas(m.group(2))):
            if not c:
                continue
            d = _RX_NOME_DROP.match(c)
            if d:
                apagados.add(d.group(1).lower())
                continue
            if re.search(r"\bIF\s+(NOT\s+)?EXISTS\b", c, re.I) or re.match(
                    r"(MODIFY|CHANGE|ALTER\s+(COLUMN\s+)?\w+\s+(SET|DROP)\s+DEFAULT|COMMENT|ENGINE|"
                    r"(DEFAULT\s+)?(CHARACTER\s+SET|CHARSET|COLLATE)|CONVERT\s+TO)\b", c, re.I):
                continue
            a = _RX_NOME_ADD.match(c)
            if a and a.group(1).lower() in apagados:
                continue
            falta.append((rel, "%s: %s" % (m.group(1), c[:80])))
    return falta


def travas_de_tabela(cursor, banco_teste, tabela):
    """Nomes das CHECK de tabela (as de coluna, como o json_valid de uma coluna JSON, levam o nome da coluna e o
    MariaDB não as apaga com DROP CONSTRAINT: 'Can't DROP CONSTRAINT `dados`')."""
    cursor.execute("SELECT CONSTRAINT_NAME FROM information_schema.CHECK_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=%s"
                   " AND TABLE_NAME=%s AND LEVEL='Table'", (banco_teste, tabela))
    return [n for (n,) in cursor.fetchall()]
