"""Fatia `exemplo_d7` (carga-memoria D7): pai gigante por bloco (`depara_bloco`). Mapa e destino próprios (prefixo
EXE_, fora do mapa real; dados 100% falsos).

- EXE_PAI -> exe_pai: tabela-pai (NP linhas, EXE_PAI; por bloco com CONECTOR_DEPARA_BLOCO_MIN baixo); 1 em cada 40
  sem nome (NOT NULL no destino: a linha é recusada pela restrição e o filho dela fica com `pai_pendente`);
- EXE_F1 -> exe_f1 e EXE_F2 -> exe_f2: filhos (NF, EXE_FILHO) que traduzem o pai pelo de-para de EXE_PAI, com chaves
  repetidas (muitos filhos por pai), ausentes (`pai_inexistente`) e de pai recusado;
- EXE_NETO -> exe_neto: neto que lê o de-para de EXE_F1;
- D10: EXE_F3 -> exe_f3: filho com referências com passos ao pai por bloco (chave alternativa `ref:EXE_PAI.NOME` e
  encadeada `ref:EXE_F1>PAI>EXE_PAI`); EXE_SC -> exe_sc: filho sem chave (hash + ocorrência, com linhas repetidas).
"""
import os

NP = int(os.environ.get("EXE_PAI") or 400)
NF = int(os.environ.get("EXE_FILHO") or 600)
NN = 150
PAI, F1, F2, NETO, F3, SC = "EXE_PAI", "EXE_F1", "EXE_F2", "EXE_NETO", "EXE_F3", "EXE_SC"
TABS = [PAI, F1, F2, NETO, F3, SC]
_PAIDE = {F1: PAI, F2: PAI, NETO: F1}

DDL = "".join("CREATE TABLE %s (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30)%s);\n"
              % (t, ", PAI INTEGER" if t in _PAIDE else "") for t in TABS[:4]) \
    + "CREATE TABLE EXE_F3 (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30), NOMEPAI VARCHAR(30), F1REF INTEGER);\n" \
    + "CREATE TABLE EXE_SC (NOME VARCHAR(30), PAI INTEGER);\n"
_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = (
    "CREATE TABLE exe_pai (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL%s);\n" % _A
    + "".join("CREATE TABLE %s (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,"
              " pai_id BIGINT UNSIGNED NULL%s, CONSTRAINT fk_%s_pai FOREIGN KEY (pai_id) REFERENCES %s (id));\n"
              % (t.lower(), _A, t.lower(), "exe_pai" if p == PAI else p.lower()) for t, p in _PAIDE.items())
    + "CREATE TABLE exe_f3 (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL, pai_a_id BIGINT"
      " UNSIGNED NULL, pai_e_id BIGINT UNSIGNED NULL%s, CONSTRAINT fk_exe_f3_a FOREIGN KEY (pai_a_id) REFERENCES exe_pai"
      " (id), CONSTRAINT fk_exe_f3_e FOREIGN KEY (pai_e_id) REFERENCES exe_pai (id));\n" % _A
    + "CREATE TABLE exe_sc (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,"
      " pai_id BIGINT UNSIGNED NULL%s, CONSTRAINT fk_exe_sc_pai FOREIGN KEY (pai_id) REFERENCES exe_pai (id));\n" % _A)
_DEST = {PAI: "exe_pai", F1: "exe_f1", F2: "exe_f2", NETO: "exe_neto", F3: "exe_f3", SC: "exe_sc"}


def _g(t, c, regra, ref=""):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": ref, "depara": ""}


def _d(t, c, destino):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": "", "depara": "", "via": "", "motivo": "exemplo"}


MAPA_TESTE = {
    "tabelas": [{"tabela": t, "tabelas_destino": _DEST[t], "ordem": str(k + 1), "chave": "" if t == SC else "ID",
                 "estrategia": "hash_linha"} for k, t in enumerate(TABS)],
    "colunas": [g for t in TABS for g in ((_g(t, "ID", "inteiro"),) if t != SC else ()) + (_g(t, "NOME", "texto"),)]
    + [_g(t, "PAI", "chave_origem", p) for t, p in _PAIDE.items()] + [_g(SC, "PAI", "chave_origem", PAI)]
    + [_g(F3, "NOMEPAI", "texto"), _g(F3, "F1REF", "inteiro")],
    "colunas_decl": [_d(t, "NOME", _DEST[t] + ".nome") for t in TABS]
    + [_d(t, "PAI", _DEST[t] + ".pai_id") for t in _PAIDE] + [_d(SC, "PAI", "exe_sc.pai_id")]
    + [dict(_d(F3, "NOMEPAI", "exe_f3.pai_a_id"), via="ref:EXE_PAI.NOME"),
       dict(_d(F3, "F1REF", "exe_f3.pai_e_id"), via="ref:EXE_F1>PAI>EXE_PAI")],
    "valores": [], "deps": [], "descartes": [],
}


def linhas(r, ins):
    n = {PAI: NP, F1: NF, F2: NF, NETO: NN}
    orfaos = {F1: 3, F2: 1, NETO: 2}
    _pai = lambda f: 1 + (f * 7) % (NP // 2)  # o PAI da linha f de EXE_F1
    for i in range(1, NF + 1):
        j = 1 + (i * 11) % NP
        j -= 1 if j % 40 == 0 else 0  # o pai de nome vazio não está na chave alternativa
        f = 4 + i % (NF - 8)
        while _pai(f) % 40 == 0:  # o pai da linha de EXE_F1 gravado (encadeada sem pendência)
            f += 1
        ins(F3, [i, "Item %d" % i, "Item %d" % j, f])
        k = 1 + (i * 13) % (NP - 1)
        k -= 1 if k % 40 == 0 else 0
        for _r in range(2 if i % 50 == 0 else 1):  # repetidas: o mesmo hash, ocorrências 1 e 2
            ins(SC, ["Item %d" % i, k])
    for t in TABS[:4]:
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
    esp[F3] = {"gravados": NF, "pendencias": {}}
    esp[SC] = {"gravados": NF + NF // 50, "pendencias": {}}
    return esp
