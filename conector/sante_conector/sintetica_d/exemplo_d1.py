"""Fatia `exemplo_d1` (carga-memoria D1): de-para do coordenador pelo leitor real. Mapa e destino próprios (prefixo
EXD_, fora do mapa real; dados 100% falsos).

- EXD_PAI -> exd_pai: tabela-pai (NP linhas; grande com CONECTOR_ESTADO_MIN baixo ou EXD_PAI alto);
- EXD_PAI2 -> exd_pai: o mesmo destino, sem ler o de-para do pai (aresta só de ordem no grafo);
- EXD_F1 -> exd_f1 e EXD_F2 -> exd_f2: filhos que traduzem o pai pelo de-para de EXD_PAI (referência `chave_origem`,
  chave estrangeira), com filhos de pai inexistente (pendência `pai_inexistente`);
- EXD_NETO -> exd_neto: neto que lê o de-para de EXD_F1.
"""
import os

NP = int(os.environ.get("EXD_PAI") or 300)
N2, NF1, NF2, NN = 20, 200, 100, 150
PAI, PAI2, F1, F2, NETO = "EXD_PAI", "EXD_PAI2", "EXD_F1", "EXD_F2", "EXD_NETO"
TABS = [PAI, PAI2, F1, F2, NETO]
_PAIDE = {F1: PAI, F2: PAI, NETO: F1}

DDL = "".join("CREATE TABLE %s (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30)%s);\n"
              % (t, ", PAI INTEGER" if t in _PAIDE else "") for t in TABS)
_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = (
    "CREATE TABLE exd_pai (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL%s);\n" % _A
    + "".join("CREATE TABLE %s (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,"
              " pai_id BIGINT UNSIGNED NULL%s, CONSTRAINT fk_%s_pai FOREIGN KEY (pai_id) REFERENCES %s (id));\n"
              % (t.lower(), _A, t.lower(), "exd_pai" if p == PAI else p.lower()) for t, p in _PAIDE.items()))
_DEST = {PAI: "exd_pai", PAI2: "exd_pai", F1: "exd_f1", F2: "exd_f2", NETO: "exd_neto"}


def _g(t, c, regra, ref=""):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": ref, "depara": ""}


def _d(t, c, destino):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": "", "depara": "", "via": "", "motivo": "exemplo"}


MAPA_TESTE = {
    "tabelas": [{"tabela": t, "tabelas_destino": _DEST[t], "ordem": str(k + 1), "chave": "ID",
                 "estrategia": "hash_linha"} for k, t in enumerate(TABS)],
    "colunas": [g for t in TABS for g in (_g(t, "ID", "inteiro"), _g(t, "NOME", "texto"))]
    + [_g(t, "PAI", "chave_origem", p) for t, p in _PAIDE.items()],
    "colunas_decl": [_d(t, "NOME", _DEST[t] + ".nome") for t in TABS]
    + [_d(t, "PAI", _DEST[t] + ".pai_id") for t in _PAIDE],
    "valores": [], "deps": [], "descartes": [],
}


def linhas(r, ins):
    n = {PAI: NP, PAI2: N2, F1: NF1, F2: NF2, NETO: NN}
    orfaos = {F1: 3, F2: 1, NETO: 2}
    for t in TABS:
        for i in range(1, n[t] + 1):
            pai = []
            if t in _PAIDE:
                np_ = n[_PAIDE[t]]
                pai = [np_ + 1000 + i if i <= orfaos[t] else 1 + (i * 7) % np_]
            ins(t, [i, "Item %d" % i] + pai)
    return {t: dict({"gravados": n[t]}, **({"pendencias": {"pai_inexistente": orfaos[t]}} if t in orfaos else {}))
            for t in TABS}
