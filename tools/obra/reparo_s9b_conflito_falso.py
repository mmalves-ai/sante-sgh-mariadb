#!/usr/bin/env python3
"""S9-B: reparo (gera SQL, NÃO executa) do conflito falso `conflito_origem_venceu` por mudança do mapa.

Na exec 95 do ensaio (Sincronizar com reprocessar e o mapa do item da conta mudado: coluna nova
`percentual_reducao_acrescimo` e `percentual_cobranca` = 100), o resumo do destino foi calculado pela lista nova de
colunas e toda linha pareceu editada no destino (~4,32 M pendências de FCLANEXT). A causa foi corrigida no motor
(sincronizar.resumo_anterior). Este script marca como RESOLVIDAS, com o motivo próprio no `detalhe`, as pendências
desse tipo cujo conflito guardado (`conflito_sincronizar`) só diverge nas colunas que o MAPA mudou: a diferença é
explicada inteira pela mudança do mapa, não por edição feita por fora. Conflito com qualquer outra coluna fica ABERTO.

Idempotente: a tabela de trabalho é refeita, e só pendência 'aberta' muda; rodar de novo não altera nada. Em lotes de
50 mil (uma transação por lote). Imprime as contagens antes e depois (só agregados).

Uso: python3 -I tools/obra/reparo_s9b_conflito_falso.py --ctl conector_ctl_ensaio_pc14 --execucoes 95 \\
       --resolvida-em <execução que registra a resolução> [--tabela FCLANEXT] \\
       [--colunas percentual_reducao_acrescimo,percentual_cobranca] > reparo.sql
"""
import argparse
import re
import sys

MOTIVO = "S9-B: conflito falso por mudança do mapa (decisão 160)"
LOTE = 50000


def _nome(x):
    if not re.fullmatch(r"[A-Za-z0-9_]+", x):
        sys.exit("nome inválido: %r" % x)
    return x


def gerar(ctl, tabela, execucoes, colunas, resolvida_em, maximo=5000000):
    ctl, tabela = _nome(ctl), _nome(tabela)
    colunas = [_nome(c) for c in colunas]
    eids = ",".join(str(int(e)) for e in execucoes)
    soma = " + ".join("JSON_CONTAINS(c.colunas, '\"%s\"')" % c for c in colunas)
    w = "`%s`.s9b_conflito_falso" % ctl
    filtro_p = ("p.tabela_origem='%s' AND p.regra='conflito_origem_venceu' AND p.execucao_id IN (%s)" % (tabela, eids))
    contar = ("SELECT 'pendencias', p.execucao_id, p.situacao, COUNT(*) FROM `%s`.pendencia p WHERE %s"
              " GROUP BY p.execucao_id, p.situacao;" % (ctl, filtro_p))
    maximo = max(LOTE, -(-int(maximo) // LOTE) * LOTE)
    return "\n".join([
        "-- S9-B reparo gerado: tabela %s, execuções %s, colunas do mapa %s" % (tabela, eids, ",".join(colunas)),
        contar,
        "CREATE TABLE IF NOT EXISTS %s (id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,"
        " execucao_id BIGINT UNSIGNED NOT NULL, chave_original VARCHAR(500) NOT NULL, KEY ix_s9b (execucao_id, chave_original(190)));" % w,
        "TRUNCATE TABLE %s;" % w,
        # o conflito cuja lista de colunas divergentes está toda dentro das colunas que o mapa mudou
        # (todos os conflitos da mesma linha na execução, um por destino: TODOS só nas colunas do mapa)
        "INSERT INTO %s (execucao_id, chave_original) SELECT c.execucao_id, c.chave_original"
        " FROM `%s`.conflito_sincronizar c WHERE c.execucao_id IN (%s) AND c.tabela_origem='%s'"
        " GROUP BY c.execucao_id, c.chave_original"
        " HAVING MIN(JSON_LENGTH(c.colunas) > 0 AND JSON_LENGTH(c.colunas) = (%s)) = 1;"
        % (w, ctl, eids, tabela, soma),
        "SELECT 'conflitos_so_do_mapa', COUNT(*) FROM %s;" % w,
    ] + [
        # revisão S9-RB, achado 2: sem bloco BEGIN NOT ATOMIC (o cliente `mariadb` sem DELIMITER corta o bloco nos `;`
        # internos): um UPDATE por faixa de id da tabela de trabalho, cada um a sua transação (autocommit); a última
        # faixa é aberta, então nada passa do limite; faixa vazia custa só a leitura da chave primária
        "UPDATE %s f STRAIGHT_JOIN `%s`.pendencia p ON p.tabela_origem='%s' AND p.regra='conflito_origem_venceu'"
        " AND p.chave_original=f.chave_original AND BINARY p.chave_original=BINARY f.chave_original"
        " AND p.execucao_id=f.execucao_id"
        " SET p.situacao='resolvida', p.resolvida_execucao_id=%d, p.detalhe='%s',"
        " p.alterado_em=UTC_TIMESTAMP(3), p.versao=p.versao+1"
        " WHERE f.id > %d%s AND p.situacao='aberta';"
        % (w, ctl, tabela, int(resolvida_em), MOTIVO, i, (" AND f.id <= %d" % (i + LOTE)) if i + LOTE < maximo else "")
        for i in range(0, maximo, LOTE)
    ] + [
        contar,
        "DROP TABLE %s;" % w,
        ""])


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--ctl", required=True)
    a.add_argument("--tabela", default="FCLANEXT")
    a.add_argument("--execucoes", required=True, help="ids separados por vírgula (ex.: 95)")
    a.add_argument("--colunas", default="percentual_reducao_acrescimo,percentual_cobranca",
                   help="colunas do destino que a mudança do mapa alterou")
    a.add_argument("--resolvida-em", required=True, type=int)
    a.add_argument("--maximo", type=int, default=5000000,
                   help="faixa de ids coberta em lotes de %d (a última faixa é aberta: acima disso vai num UPDATE só)" % LOTE)
    x = a.parse_args()
    sys.stdout.write(gerar(x.ctl, x.tabela, [e for e in x.execucoes.split(",") if e],
                           [c for c in x.colunas.split(",") if c], x.resolvida_em, x.maximo))


if __name__ == "__main__":
    main()
