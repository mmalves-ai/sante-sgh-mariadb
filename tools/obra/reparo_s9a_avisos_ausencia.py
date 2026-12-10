#!/usr/bin/env python3
"""S9-A (10/12/2026): gera o SQL (idempotente) que reabre os avisos dados como resolvidos "por ausência" por uma
execução PARCIAL que nem releu a tabela deles (antes do achado 148, CPE-E, 08/12: `relatorio._fora_da_passada`).

Medido no controle do ensaio (conector_tabela_concluida, origem 'carregada'): a exec 53 carregou 4 tabelas, a 61, 12 e
a 63, 3; mesmo assim resolveram os avisos abertos das outras (ex.: PRITENSESQ quantidade e componente principal,
PRVELOCINFUSAO volume e velocidade, 48 -> 53, 60 -> 61, 62 -> 63). O S8-F (`reabrir_com_causa_presente`) só reabre a
RECUSA com a causa viva; o aviso de valor não tem marca no conector_origem e ficou fechado sem a causa resolvida.

Reabre só a linha que:
  - foi resolvida por uma das execuções dadas, e essa execução NÃO carregou a tabela da linha;
  - não é a agregada de gravidade baixa (decisão 65) nem amostra;
  - não é de regra que passou a agregada (S9-A2C: `excluir`, as de carga_mapa.GRAVIDADE_PSN, quantidade, velocidade e
    volume não informados): os avisos antigos delas (~229 mil, 'media' por linha) NÃO se reabrem; a tabela refeita
    (PRITENSESQ, PRVELOCINFUSAO, PRITENSGERAL) emite o aviso agregado baixo com a contagem, e o protocolo, o médio por
    linha (o resolvedor fecha o antigo por ausência na mesma execução);
  - nenhuma execução POSTERIOR à resolvedora carregou a tabela (S9-RA: se releu a tabela e o aviso não voltou, a causa
    sumiu de verdade, e reabrir seria um aviso falso que nenhum resolvedor fecharia de novo);
  - não tem ocorrência posterior da mesma tabela, chave e regra (casada sem o detalhe, como o resolvedor em
    relatorio.py; a posterior, aberta ou resolvida por uma execução que releu a tabela, é a que vale; casar pelo detalhe
    deixaria abertas as duas, contadas em dobro).
Rodar de novo não muda nada (a reaberta deixa de ser 'resolvida'). NÃO executa: imprime o SQL.

Uso: python3 -I tools/obra/reparo_s9a_avisos_ausencia.py <banco_controle> [execuções resolvedoras, padrão 53,61,63]
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "conector"))


def gerar(ctl, execucoes, agregadas, excluir=()):
    if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", ctl):
        raise ValueError("banco de controle inválido")
    ids = sorted({int(x) for x in execucoes})
    if not ids:
        raise ValueError("sem execução")
    agreg = ",".join("'%s'" % r for r in sorted(agregadas) if re.fullmatch(r"[a-z0-9_]+", r))
    nao_agreg = (" AND NOT (p.gravidade='baixa' AND p.regra IN (%s))" % agreg) if agreg else ""
    exc = ",".join("'%s'" % r for r in sorted(excluir) if re.fullmatch(r"[a-z0-9_]+", r))
    if exc:
        nao_agreg += " AND p.regra NOT IN (%s)" % exc
    out = ["-- S9-A: reabre avisos resolvidos por ausência por execução que não releu a tabela (gerado; idempotente)"]
    for e in ids:  # uma execução por comando: a busca é pelo índice ix_pendencia_resolvida
        out.append(
            "UPDATE `{b}`.pendencia p SET p.situacao='aberta', p.resolvida_execucao_id=NULL,"
            " p.alterado_em=UTC_TIMESTAMP(3), p.versao=p.versao+1"
            " WHERE p.resolvida_execucao_id={e} AND p.situacao='resolvida' AND p.amostra IS NULL{na}"
            " AND NOT EXISTS (SELECT 1 FROM `{b}`.conector_tabela_concluida t WHERE t.execucao_id={e}"
            " AND t.tabela_origem=p.tabela_origem AND t.origem='carregada')"
            " AND NOT EXISTS (SELECT 1 FROM `{b}`.conector_tabela_concluida t WHERE t.execucao_id>{e}"
            " AND t.tabela_origem=p.tabela_origem AND t.origem='carregada')"
            " AND NOT EXISTS (SELECT 1 FROM `{b}`.pendencia n WHERE n.tabela_origem=p.tabela_origem"
            " AND n.regra=p.regra AND n.chave_original <=> p.chave_original"
            " AND n.execucao_id > p.execucao_id);".format(b=ctl, e=e, na=nao_agreg))
    return "\n".join(out) + "\n"


def main(argv):
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    from sante_conector import carga, carga_mapa
    execs = argv[2].split(",") if len(argv) > 2 else ("53", "61", "63")
    sys.stdout.write(gerar(argv[1], execs, carga.AGREGADAS, carga_mapa.GRAVIDADE_PSN))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
