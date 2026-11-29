"""Fatia `exemplo_k1` (carga-velocidade K1): exclusão mútua em vez de precedência na fila. Mapa e destino próprios
(prefixo EXK_, fora do mapa real; dados 100% falsos).

- EXK_PAI -> exk_pai; EXK_COMP complementa exk_pai (`complementa`, UPDATE da linha do pai);
- EXK_FILHO -> exk_filho, com chave estrangeira para exk_pai (L1: `pai_id` pelo de-para de EXK_PAI, `ref:EXK_PAI`):
  a regra de trava liga EXK_COMP e EXK_FILHO, que na fila são CONFLITO (nunca juntas, qualquer uma primeiro) e não
  precedência, porque o filho acha o pai só pelo de-para e o complemento não toca nele;
- EXK_P1 ... EXK_P8 -> exk_param (o mesmo destino, pequenas): seguem no mesmo gravador, na ordem do plano (mesmos ids).
"""
import os

NF = int(os.environ.get("EXK_FILHO") or 200)
NP, NC, NPAR = 20, 10, 8
PAI, COMP, FILHO = "EXK_PAI", "EXK_COMP", "EXK_FILHO"
PARAM = ["EXK_P%d" % k for k in range(1, NPAR + 1)]
TABS = [PAI, COMP, FILHO] + PARAM

DDL = "".join("CREATE TABLE %s (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30)%s);\n"
              % (t, ", PAI INTEGER" if t == FILHO else "") for t in TABS)
_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = (
    "CREATE TABLE exk_pai (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,"
    " titulo VARCHAR(30) NULL%s);\n" % _A
    + "CREATE TABLE exk_filho (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,"
    " pai_id BIGINT UNSIGNED NULL%s, CONSTRAINT fk_exk_filho_pai FOREIGN KEY (pai_id) REFERENCES exk_pai (id));\n" % _A
    + "CREATE TABLE exk_param (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL%s);\n" % _A)


def _g(t, c, regra):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": "", "depara": ""}


def _d(t, c, destino, via=""):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": "", "depara": "", "via": via, "motivo": "exemplo"}


_DEST = dict({PAI: "exk_pai", COMP: "exk_pai", FILHO: "exk_filho"}, **{t: "exk_param" for t in PARAM})
MAPA_TESTE = {
    "tabelas": [{"tabela": t, "tabelas_destino": _DEST[t], "ordem": str(k + 1), "chave": "ID",
                 "estrategia": "hash_linha"} for k, t in enumerate(TABS)],
    "colunas": [g for t in TABS for g in (_g(t, "ID", "inteiro"), _g(t, "NOME", "texto"))]
    + [_g(FILHO, "PAI", "inteiro")],
    "colunas_decl": ([_d(t, "NOME", _DEST[t] + ".nome") for t in TABS if t != COMP]
                     + [_d(COMP, "ID", "exk_pai.id", via="ref:%s;complementa" % PAI),
                        _d(COMP, "NOME", "exk_pai.titulo"),
                        _d(FILHO, "PAI", "exk_filho.pai_id", via="ref:%s" % PAI)]),
    "valores": [], "deps": [], "descartes": [],
}


def linhas(r, ins):
    n = {PAI: NP, COMP: NP, FILHO: NF, **{t: NC for t in PARAM}}
    for t in TABS:
        for i in range(1, n[t] + 1):
            ins(t, [i, "Item %d" % i] + ([1 + i % NP] if t == FILHO else []))
    return {t: {"gravados": n[t], "pendencias": {}} for t in TABS}
