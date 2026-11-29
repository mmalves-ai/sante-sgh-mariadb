"""Fatia `exemplo_l2` (carga-velocidade L2): tabela SEM chave dividida pela faixa do pai. Mapa e destino próprios
(prefixo EXL2_, fora do mapa real; dados 100% falsos).

- EXL2_CAB -> exl2_cab: cabeçalho de chave inteira (ids em 6 faixas de 10 mil);
- EXL2_LAN -> exl2_lan: lançamentos sem chave (chave `h:<hash>#n`), `#seq:ID_CAB` por cabeçalho e índice único
  (cab_id, sequencia). Cada cabeçalho tem linhas idênticas repetidas (ocorrências #1, #2, #3), há linhas sem
  cabeçalho (pai nulo, vão à 1ª parte) e linhas de cabeçalho inexistente (gravadas com o pai nulo e pendência `pai_inexistente`).
"""
DDL = """
CREATE TABLE EXL2_CAB (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(30));
CREATE TABLE EXL2_LAN (ID_CAB INTEGER, CAMPO VARCHAR(30), VALOR INTEGER);
"""

_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = """
CREATE TABLE exl2_cab (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(30) NOT NULL{a});
CREATE TABLE exl2_lan (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, cab_id BIGINT UNSIGNED NULL,
  sequencia INT NOT NULL, campo VARCHAR(30) NOT NULL, valor INT NULL,
  UNIQUE KEY uq_exl2_lan_sequencia (cab_id, sequencia){a});
""".format(a=_A)

N = 60           # cabeçalhos; id = i * PASSO (6 faixas de 10 mil)
PASSO = 1000


def _g(t, c, regra, ref=""):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": ref, "depara": ""}


def _d(t, c, destino, regra="", via=""):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": regra, "depara": "", "via": via,
            "motivo": "exemplo"}


C, L = "EXL2_CAB", "EXL2_LAN"
MAPA_TESTE = {
    "tabelas": [
        {"tabela": C, "tabelas_destino": "exl2_cab", "ordem": "1", "chave": "ID", "estrategia": "hash_linha"},
        {"tabela": L, "tabelas_destino": "exl2_lan", "ordem": "2", "chave": "", "estrategia": "hash_linha"}],
    "colunas": [_g(C, "ID", "inteiro"), _g(C, "NOME", "texto"),
                _g(L, "ID_CAB", "chave_origem", C), _g(L, "CAMPO", "texto"), _g(L, "VALOR", "inteiro")],
    "colunas_decl": [
        _d(C, "NOME", "exl2_cab.nome"),
        _d(L, "ID_CAB", "exl2_lan.cab_id"), _d(L, "#seq:ID_CAB", "exl2_lan.sequencia"),
        _d(L, "CAMPO", "exl2_lan.campo"), _d(L, "VALOR", "exl2_lan.valor", regra="inteiro")],
    "valores": [], "deps": [], "descartes": [],
}


def linhas(r, ins):
    n = 0
    for i in range(1, N + 1):
        ins(C, [i * PASSO, "Cabeçalho %d" % i])
        for k in range(i % 4 + 1):  # 1 a 4 campos distintos por cabeçalho
            ins(L, [i * PASSO, "campo%d" % k, i * 10 + k])
            n += 1
        for _ in range(i % 3 + 1):  # 1 a 3 linhas idênticas: ocorrências #1, #2, #3 do mesmo hash
            ins(L, [i * PASSO, "repetida", 7])
            n += 1
    for _ in range(2):
        ins(L, [None, "sem cabeçalho", 1])  # pai nulo: 1ª parte, sequência no grupo do nulo
        ins(L, [N * PASSO + 999, "pai inexistente", 2])  # pai fora da origem: pendência
        n += 2
    ins(L, [None, "sem cabeçalho", 3])
    n += 1
    return {C: {"gravados": N}, L: {"gravados": n, "pendencias": {"pai_inexistente": 2}}}
