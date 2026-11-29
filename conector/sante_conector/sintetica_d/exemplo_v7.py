"""Fatia `exemplo_v7` (carga-velocidade V7, L1+): o filho sem coluna para o pai é indiferente à ordem. Mapa e destino
próprios (prefixo EXV_, fora do mapa real; dados 100% falsos).

- EXV_PAI -> exv_pai; EXV_COMP complementa exv_pai (`complementa`, UPDATE da linha do pai);
- EXV_FILHO -> exv_filho, com chave estrangeira para exv_pai (`pai_id`), mas NENHUMA coluna do filho aponta para o pai
  (a chave fica NULL, como TBPROCTO/TBTABDTH em item_faturavel x item_referencia_matmed): a regra de trava liga
  EXV_COMP e EXV_FILHO, que na fila passam a ser CONFLITO (qualquer uma primeiro), não precedência.
"""
import os

NF = int(os.environ.get("EXV_FILHO") or 200)
NP = 20
PAI, COMP, FILHO = "EXV_PAI", "EXV_COMP", "EXV_FILHO"
TABS = [PAI, COMP, FILHO]

DDL = "".join("CREATE TABLE %s (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30));\n" % t for t in TABS)
_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = (
    "CREATE TABLE exv_pai (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,"
    " titulo VARCHAR(30) NULL%s);\n" % _A
    + "CREATE TABLE exv_filho (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,"
    " pai_id BIGINT UNSIGNED NULL%s, CONSTRAINT fk_exv_filho_pai FOREIGN KEY (pai_id) REFERENCES exv_pai (id));\n" % _A
)


def _g(t, c, regra):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": "", "depara": ""}


def _d(t, c, destino, via=""):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": "", "depara": "", "via": via, "motivo": "exemplo"}


_DEST = {PAI: "exv_pai", COMP: "exv_pai", FILHO: "exv_filho"}
MAPA_TESTE = {
    "tabelas": [{"tabela": t, "tabelas_destino": _DEST[t], "ordem": str(k + 1), "chave": "ID",
                 "estrategia": "hash_linha"} for k, t in enumerate(TABS)],
    "colunas": [g for t in TABS for g in (_g(t, "ID", "inteiro"), _g(t, "NOME", "texto"))],
    "colunas_decl": ([_d(t, "NOME", _DEST[t] + ".nome") for t in TABS if t != COMP]
                     + [_d(COMP, "ID", "exv_pai.id", via="ref:%s;complementa" % PAI),
                        _d(COMP, "NOME", "exv_pai.titulo")]),
    "valores": [], "deps": [], "descartes": [],
}


def linhas(r, ins):
    n = {PAI: NP, COMP: NP, FILHO: NF}
    for t in TABS:
        for i in range(1, n[t] + 1):
            ins(t, [i, "Item %d" % i])
    return {t: {"gravados": n[t], "pendencias": {}} for t in TABS}
