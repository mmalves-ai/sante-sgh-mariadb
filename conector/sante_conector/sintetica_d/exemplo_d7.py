"""Fatia `exemplo_d7` (carga-memoria D7): pai gigante por bloco (`depara_bloco`). Mapa e destino próprios (prefixo
EXE_, fora do mapa real; dados 100% falsos).

- EXE_PAI -> exe_pai: tabela-pai (NP linhas, EXE_PAI; por bloco com CONECTOR_DEPARA_BLOCO_MIN baixo); 1 em cada 40
  sem nome (NOT NULL no destino: a linha é recusada pela restrição e o filho dela fica com `pai_pendente`);
- EXE_F1 -> exe_f1 e EXE_F2 -> exe_f2: filhos (NF, EXE_FILHO) que traduzem o pai pelo de-para de EXE_PAI, com chaves
  repetidas (muitos filhos por pai), ausentes (`pai_inexistente`) e de pai recusado;
- EXE_NETO -> exe_neto: neto que lê o de-para de EXE_F1.
"""
import os

NP = int(os.environ.get("EXE_PAI") or 400)
NF = int(os.environ.get("EXE_FILHO") or 600)
NN = 150
PAI, F1, F2, NETO = "EXE_PAI", "EXE_F1", "EXE_F2", "EXE_NETO"
TABS = [PAI, F1, F2, NETO]
_PAIDE = {F1: PAI, F2: PAI, NETO: F1}

DDL = "".join("CREATE TABLE %s (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30)%s);\n"
              % (t, ", PAI INTEGER" if t in _PAIDE else "") for t in TABS)
_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = (
    "CREATE TABLE exe_pai (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL%s);\n" % _A
    + "".join("CREATE TABLE %s (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,"
              " pai_id BIGINT UNSIGNED NULL%s, CONSTRAINT fk_%s_pai FOREIGN KEY (pai_id) REFERENCES %s (id));\n"
              % (t.lower(), _A, t.lower(), "exe_pai" if p == PAI else p.lower()) for t, p in _PAIDE.items()))
_DEST = {PAI: "exe_pai", F1: "exe_f1", F2: "exe_f2", NETO: "exe_neto"}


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
    n = {PAI: NP, F1: NF, F2: NF, NETO: NN}
    orfaos = {F1: 3, F2: 1, NETO: 2}
    for t in TABS:
        for i in range(1, n[t] + 1):
            if t == PAI:
                ins(t, [i, None if i % 40 == 0 else "Item %d" % i])
                continue
            np_ = n[_PAIDE[t]]
            pai = np_ + 1000 + i if i <= orfaos[t] else 1 + (i * 7) % (np_ // 2 if t != NETO else np_)
            ins(t, [i, "Item %d" % i, pai])
    esp = {PAI: {"gravados": NP - NP // 40, "pendencias": {"restricao_destino_1048": NP // 40}}}
    for t in (F1, F2, NETO):
        np_ = n[_PAIDE[t]]
        pend = sum(1 for i in range(orfaos[t] + 1, n[t] + 1)
                   if t != NETO and (1 + (i * 7) % (np_ // 2)) % 40 == 0)
        esp[t] = {"gravados": n[t], "pendencias": dict({"pai_inexistente": orfaos[t]},
                                                        **({"pai_pendente": pend} if pend else {}))}
    return esp
