"""Fatia `exemplo_v2` (carga-velocidade V2-a): tabela grande cujo único impedimento à divisão por faixa é o índice
único do destino. Mapa e destino próprios (prefixo EXV_, fora do mapa real; dados 100% falsos).

- EXV_GRANDE -> exv_grande: `codigo` (inteiro da origem) com índice único. Duas linhas da MESMA faixa de 10 mil
  chaves repetem o código (a segunda recusada pela restrição do destino, igual em série e dividida);
- EXV_TRILHA -> exv_trilha: índice único (nome, elo) com `elo` sempre nulo na carga (fora do mapa): nunca colide.
`DUPLICATA_ENTRE_FAIXAS = True` (teste) repete o código numa faixa distante: a contagem prévia acha a repetição e a
tabela vai inteira.
"""
DDL = """
CREATE TABLE EXV_GRANDE (ID INTEGER NOT NULL PRIMARY KEY, CODIGO INTEGER, NOME VARCHAR(30));
CREATE TABLE EXV_TRILHA (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30));
"""

_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = """
CREATE TABLE exv_grande (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, codigo INT NULL, nome VARCHAR(30) NOT NULL,
  UNIQUE KEY uq_exv_grande_codigo (codigo){a});
CREATE TABLE exv_trilha (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL,
  elo CHAR(64) NULL, UNIQUE KEY uq_exv_trilha_elo (nome, elo){a});
""".format(a=_A)

N = 200          # linhas de cada tabela; chave = i * PASSO (20 faixas de 10 mil chaves)
PASSO = 1000
DUPLICATA_ENTRE_FAIXAS = False


def _g(t, c, regra):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": "", "depara": ""}


def _d(t, c, destino, regra="", via=""):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": regra, "depara": "", "via": via,
            "motivo": "exemplo"}


G, T = "EXV_GRANDE", "EXV_TRILHA"
MAPA_TESTE = {
    "tabelas": [
        {"tabela": G, "tabelas_destino": "exv_grande", "ordem": "1", "chave": "ID", "estrategia": "hash_linha"},
        {"tabela": T, "tabelas_destino": "exv_trilha", "ordem": "2", "chave": "ID", "estrategia": "hash_linha"}],
    "colunas": [_g(G, "ID", "inteiro"), _g(G, "CODIGO", "inteiro"), _g(G, "NOME", "texto"),
                _g(T, "ID", "inteiro"), _g(T, "NOME", "texto")],
    "colunas_decl": [
        _d(G, "CODIGO", "exv_grande.codigo", regra="inteiro"),
        _d(G, "NOME", "exv_grande.nome"),
        _d(T, "NOME", "exv_trilha.nome")],
    "valores": [], "deps": [], "descartes": [],
}


def linhas(r, ins):
    for i in range(1, N + 1):
        ins(G, [i * PASSO, 70000 + i, "Item %d" % i])
        ins(T, [i * PASSO, "Evento"])  # o mesmo nome em todas: o elo nulo não colide
    ins(G, [PASSO + 1, 70001, "Repete na faixa"])  # mesma faixa da chave PASSO: recusada, igual em série
    rec = 1
    if DUPLICATA_ENTRE_FAIXAS:
        ins(G, [(N - 5) * PASSO + 7, 70002, "Repete longe"])  # outra faixa: a tabela vai inteira
        rec += 1
    return {
        G: {"gravados": N, "pendencias": {"restricao_destino_1062": rec}},
        T: {"gravados": N, "pendencias": {}},
    }
