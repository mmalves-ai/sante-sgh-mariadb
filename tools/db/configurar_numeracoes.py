"""Numerações de negócio de um cliente (F2.4): configura em sequencia_negocio, para cada estabelecimento ativo, as
numerações que as operações pedem com proximoNumero sem criá-las (registro do ato cirúrgico, agendamento cirúrgico,
internação, prontuário, laudo, guias e protocolos da operadora...). Sem a linha, a gravação recusa com
"sequencia-nao-configurada".

Roda no "criar novo cliente" (tools/db/criar_cliente.py, depois das sementes) e de novo sempre que entra
estabelecimento novo (importação do conector ou cadastro): é idempotente e nunca altera a numeração que já existe (o
próximo número de quem já gravou fica como está); só inclui a que falta, começando depois do maior número gravado. A numeração importada de outro
sistema começa depois do maior número importado: isso é do conector, que grava a linha antes desta carga.

uso: python3 -I tools/db/configurar_numeracoes.py <codigo-cliente> [--conferir]
     (--conferir só confere: devolve as numerações que faltam, sem gravar)
"""
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SQL = RAIZ / "tools/db/sql.sh"

# Numerações por estabelecimento que as operações usam, com a tabela e a coluna onde o número é gravado: a que falta começa
# depois do maior número que já está lá. As que nascem com prefixo próprio na primeira gravação (pedido de acesso,
# chamado de ambulância, laudo do SUS, material esterilizado...) ficam de fora. Ordem alfabética.
NUMERACOES = {
    "agendamento_cirurgico": ("agendamento_cirurgico", "numero"),
    "agendamento_internacao": ("agendamento_internacao", "numero"),
    "atendimento": ("atendimento", "numero"),
    "ato_cirurgico": ("ato_cirurgico", "numero"),
    "caso_infeccao": ("caso_infeccao", "numero"),
    "comissao_venda": ("comissao_venda", "numero"),
    "devolucao_dispensacao": ("devolucao_dispensacao", "numero"),
    "dispensacao": ("dispensacao", "numero"),
    "documento_estoque": ("documento_estoque", "numero"),
    "emprestimo_prontuario": ("emprestimo_prontuario", "numero"),
    "fatura_plano": ("fatura_plano", "numero"),
    "guia_autorizacao": ("pedido_autorizacao_plano", "numero_guia"),
    "internacao": ("internacao", "numero"),
    "inventario_estoque": ("inventario_estoque", "numero"),
    "junta": ("junta_divergencia_tecnica", "numero"),
    "laudo_exame": ("emissao_laudo", "numero"),
    "nota_entrada": ("nota_entrada", "numero"),
    "nova_coleta": ("nova_coleta", "numero"),
    "ordem_manipulacao": ("ordem_manipulacao", "numero"),
    "ordem_servico_manutencao": ("ordem_servico_manutencao", "numero"),
    "pedido_compra": ("pedido_compra", "numero"),
    "pedido_leito": ("pedido_leito", "numero"),
    "plano_preventivo": ("plano_preventivo", "codigo"),
    "prescricao": ("prescricao", "numero"),
    "prontuario": ("paciente", "numero_prontuario"),
    "proposta_adesao": ("proposta_adesao", "numero"),
    "protocolo_atendimento": ("protocolo_beneficiario", "numero_protocolo"),
    "protocolo_autorizacao": ("pedido_autorizacao_plano", "protocolo"),
    "protocolo_conta": ("lote_conta_recebida", "numero_protocolo"),
    "protocolo_tramite": ("protocolo_tramite", "numero"),
    "reacao_transfusional": ("reacao_transfusional", "numero"),
    "receita_medica": ("receita_medica", "numero"),
    "recurso_glosa": ("recurso_glosa_recebido", "numero_protocolo"),
    "remessa_consignada": ("remessa_consignada", "numero"),
    "reposicao_consignada": ("reposicao_consignada", "numero"),
    "requisicao_exame": ("requisicao_exame", "numero"),
    "requisicao_material": ("requisicao_material", "numero"),
    "requisicao_transfusao": ("requisicao_transfusao", "numero"),
    "senha_autorizacao": ("pedido_autorizacao_plano", "senha"),
    "sessao_caixa": ("sessao_caixa", "numero"),
    "solicitacao_compra": ("solicitacao_compra", "numero"),
    "solicitacao_limpeza": ("solicitacao_limpeza", "numero"),
    "solicitacao_opme": ("solicitacao_opme", "numero"),
    "solicitacao_prontuario": ("solicitacao_prontuario", "numero"),
    "surto_infeccao": ("surto_infeccao", "numero"),
    "transferencia_conta": ("transferencia_conta", "numero"),
}
# Números que não contam no maior: os planos da prescrição têm faixa própria (de 90 milhões em diante).
LIMITES = {"prescricao": 90_000_000}


def sql(banco: str, entrada: str | None = None, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([str(SQL), banco, *args], input=entrada, capture_output=True, text=True)


def _tipos_sql() -> str:
    return " UNION ALL ".join(f"SELECT '{t}' AS tipo" for t in NUMERACOES)


def _faltam_sql() -> str:
    return (
        f"SELECT e.id AS estabelecimento_id, t.tipo FROM estabelecimento e CROSS JOIN ({_tipos_sql()}) t "
        "WHERE e.excluido_em IS NULL AND NOT EXISTS (SELECT 1 FROM sequencia_negocio s "
        "WHERE s.estabelecimento_id = e.id AND s.tipo = t.tipo)"
    )


def conferir(banco: str) -> list[tuple[int, str]]:
    r = sql(banco, None, "-N", "-e", _faltam_sql() + " ORDER BY e.id, t.tipo")
    if r.returncode:
        raise SystemExit(f"numerações: leitura falhou: {r.stderr[:400]}")
    return [(int(a), b) for a, b in (l.split("\t") for l in r.stdout.splitlines() if l.strip())]


def _proximo_sql(estabelecimento: int, tipo: str) -> str:
    """O número seguinte ao maior já gravado (o do fim do texto, quando a coluna tem prefixo)."""
    tabela, coluna = NUMERACOES[tipo]
    # O prontuário é do cliente inteiro: a tabela não tem estabelecimento.
    onde = "" if tabela == "paciente" else f" AND estabelecimento_id = {int(estabelecimento)}"
    limite = f" AND {coluna} < {LIMITES[tipo]}" if tipo in LIMITES else ""
    return (
        f"(SELECT COALESCE(MAX(CAST(REGEXP_SUBSTR({coluna}, '[0-9]+$') AS UNSIGNED)), 0) + 1 FROM {tabela} "
        f"WHERE {coluna} REGEXP '^[^0-9]*[0-9]{{1,15}}$'{onde}{limite})"
    )


def carregar(banco: str) -> dict:
    """Inclui as numerações que faltam, numa transação. Devolve as contagens."""
    faltam = conferir(banco)
    if faltam:
        linhas = "\n".join(
            "INSERT INTO sequencia_negocio (estabelecimento_id, tipo, proximo_valor, incremento, ativo, criado_em) "
            f"VALUES ({e}, '{t}', {_proximo_sql(e, t)}, 1, TRUE, UTC_TIMESTAMP(3));"
            for e, t in faltam
        )
        r = sql(banco, f"START TRANSACTION;\n{linhas}\nCOMMIT;\n")
        if r.returncode:
            raise SystemExit(f"numerações: gravação falhou: {r.stderr[:400]}")
    estabs = sql(banco, None, "-N", "-e", "SELECT COUNT(*) FROM estabelecimento WHERE excluido_em IS NULL").stdout.strip()
    return {"numeracoes": len(faltam), "estabelecimentos": int(estabs or 0), "tipos": len(NUMERACOES)}


def main():
    pos = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(pos) != 1:
        raise SystemExit(__doc__)
    banco = f"cliente_{pos[0]}"
    if "--conferir" in sys.argv:
        faltam = conferir(banco)
        print(json.dumps({"faltam": len(faltam), "tipos": sorted({t for _, t in faltam})}, ensure_ascii=False))
        raise SystemExit(1 if faltam else 0)
    print(json.dumps(carregar(banco), ensure_ascii=False))


if __name__ == "__main__":
    main()
