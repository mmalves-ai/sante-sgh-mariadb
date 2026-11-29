"""Fatia `exemplo_w2` (carga-velocidade W2): perfil da fila sem barreira de onda. Mapa e destino próprios (prefixo
EXW_, fora do mapa real; dados 100% falsos).

- EXW_LENTA -> exw_lenta: tabela grande (NL linhas) sem ligação com as outras;
- duas cadeias independentes de NIVEIS tabelas pequenas (NC linhas cada), EXW_A1 -> EXW_A2 -> ... e EXW_B1 -> ...,
  ligadas por dependência declarada (cada nível depende do anterior).
Na barreira de onda (CONECTOR_ONDAS=1) a onda 1 espera a lenta e os níveis seguintes rodam depois dela; na fila os
níveis das cadeias correm ao lado da lenta.
"""
import os

NL = int(os.environ.get("EXW_LENTA") or 300)
NC = int(os.environ.get("EXW_CADEIA") or 60)
NIVEIS = 4
L = "EXW_LENTA"
CADEIAS = ["EXW_%s%d" % (c, n) for c in "AB" for n in range(1, NIVEIS + 1)]
TABS = [L] + CADEIAS

DDL = "".join("CREATE TABLE %s (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30));\n" % t for t in TABS)
_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = "".join("CREATE TABLE %s (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL%s);\n"
                      % (t.lower(), _A) for t in TABS)


def _g(t, c, regra):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": "", "depara": ""}


MAPA_TESTE = {
    "tabelas": [{"tabela": t, "tabelas_destino": t.lower(), "ordem": str(k + 1), "chave": "ID",
                 "estrategia": "hash_linha"} for k, t in enumerate(TABS)],
    "colunas": [g for t in TABS for g in (_g(t, "ID", "inteiro"), _g(t, "NOME", "texto"))],
    "colunas_decl": [{"tabela": t, "coluna": "NOME", "destino": t.lower() + ".nome", "regra": "", "depara": "",
                      "via": "", "motivo": "exemplo"} for t in TABS],
    "valores": [],
    "deps": [{"tabela": "EXW_%s%d" % (c, n), "depende_de": "EXW_%s%d" % (c, n - 1)}
             for c in "AB" for n in range(2, NIVEIS + 1)],
    "descartes": [],
}


def linhas(r, ins):
    for t in TABS:
        for i in range(1, (NL if t == L else NC) + 1):
            ins(t, [i, "Item %d" % i])
    return {t: {"gravados": NL if t == L else NC, "pendencias": {}} for t in TABS}
