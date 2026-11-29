"""Fatia `exemplo_k2` (carga-velocidade K2): gravador reutilizado na fila sem barreira. Mapa e destino próprios
(prefixo EXK2_, fora do mapa real; dados 100% falsos).
- cadeia de NIVEIS tabelas EXK2_C1 -> EXK2_C2 -> ... (destinos exk2_c1 ...): cada nível tem a coluna PAI com a
  referência ao nível anterior (chave estrangeira no destino), e por isso só fica pronta com a anterior juntada; o
  gravador que fez um nível devolve a diferença, se sincroniza e segue com o próximo (o de-para do anterior é relido
  do banco), em vez de um gravador novo por nível;
- EXK2_SOLTA1 -> EXK2_SOLTA2 (destinos próprios): cadeia curta ao lado, noutro gravador; as junções dela chegam ao
  gravador da cadeia longa pela sincronização.
"""
NIVEIS, NC, NS = 10, 30, 20
CADEIA = ["EXK2_C%d" % n for n in range(1, NIVEIS + 1)]
SOLTAS = ["EXK2_SOLTA1", "EXK2_SOLTA2"]
TABS = CADEIA + SOLTAS
_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
_ANT = {t: (CADEIA + [None])[k - 1] if k else None for k, t in enumerate(CADEIA)}
_ANT.update({SOLTAS[0]: None, SOLTAS[1]: SOLTAS[0]})
DDL = "".join("CREATE TABLE %s (ID INTEGER NOT NULL PRIMARY KEY,%s NOME VARCHAR(30));\n"
              % (t, "" if _ANT[t] is None else " PAI INTEGER,") for t in TABS)
DDL_DESTINO = "".join(
    "CREATE TABLE %s (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL%s%s);\n"
    % (t.lower(), "" if _ANT[t] is None else ", pai_id BIGINT UNSIGNED NULL", _A
       + ("" if _ANT[t] is None else ", CONSTRAINT fk_%s_pai FOREIGN KEY (pai_id) REFERENCES %s (id)"
          % (t.lower(), _ANT[t].lower())))
    for t in TABS)


def _g(t, c, regra):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": "", "depara": ""}


def _d(t, c, destino, via=""):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": "", "depara": "", "via": via, "motivo": "exemplo"}


MAPA_TESTE = {
    "tabelas": [{"tabela": t, "tabelas_destino": t.lower(), "ordem": str(k + 1), "chave": "ID",
                 "estrategia": "hash_linha"} for k, t in enumerate(TABS)],
    "colunas": [g for t in TABS for g in [_g(t, "ID", "inteiro"), _g(t, "NOME", "texto")]
                + ([] if _ANT[t] is None else [_g(t, "PAI", "inteiro")])],
    "colunas_decl": [_d(t, "NOME", t.lower() + ".nome") for t in TABS]
                    + [_d(t, "PAI", t.lower() + ".pai_id", via="ref:" + _ANT[t]) for t in TABS if _ANT[t]],
    "valores": [],
    "deps": [{"tabela": t, "depende_de": _ANT[t]} for t in TABS if _ANT[t]],
    "descartes": [],
}


def linhas(r, ins):
    n = {t: (NC if t in CADEIA else NS) for t in TABS}
    for t in TABS:
        for i in range(1, n[t] + 1):
            ins(t, [i, "Item %d" % i] if _ANT[t] is None else [i, (i % n[_ANT[t]]) + 1, "Item %d" % i])
    return {t: {"gravados": n[t], "pendencias": {}} for t in TABS}
