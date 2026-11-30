"""Fatia `exemplo_m3`: cascata de recusas pelo caminho real da carga (carga-m M3, decisão 89). Mapa e destino próprios
(prefixo EXM3_, fora do mapa real; dados 100% falsos).

- EXM3_PAI: `RAIZES` pais com NOME nulo (o destino exige o nome: recusa pela restrição, a raiz) e `BONS` pais bons;
- EXM3_FILHA: `FILHAS` filhas de pais recusados (a cascata, `pai_pendente`) e `BONS` filhas de pais bons;
- EXM3_NETA: `NETAS` netas de filhas recusadas (a cascata em dois níveis) e `BONS` netas de filhas boas.

Tamanhos por variável de ambiente (M3_FILHAS, M3_RAIZES), lidos ao gerar a imagem e no teste."""
import os

PAI, FILHA, NETA = "EXM3_PAI", "EXM3_FILHA", "EXM3_NETA"
BONS, NETAS = 10, 50


def tamanhos():
    return int(os.environ.get("M3_FILHAS", "6000")), int(os.environ.get("M3_RAIZES", "100"))


DDL = """
CREATE TABLE EXM3_PAI (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(40));
CREATE TABLE EXM3_FILHA (ID INTEGER NOT NULL PRIMARY KEY, PAI INTEGER, VALOR INTEGER);
CREATE TABLE EXM3_NETA (ID INTEGER NOT NULL PRIMARY KEY, FILHA INTEGER);
"""

_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1, excluido_em DATETIME(3) NULL")
DDL_DESTINO = """
CREATE TABLE exm3_pai (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(60) NOT NULL{a});
CREATE TABLE exm3_filha (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, pai_id BIGINT UNSIGNED NOT NULL,
  valor INT NULL{a});
CREATE TABLE exm3_neta (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, filha_id BIGINT UNSIGNED NOT NULL{a});
""".format(a=_A)


def _g(t, c, regra):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": "", "depara": ""}


def _d(t, c, destino, regra="", via=""):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": regra, "depara": "", "via": via,
            "motivo": "exemplo"}


def _t(t, destinos, ordem):
    return {"tabela": t, "tabelas_destino": destinos, "ordem": str(ordem), "chave": "ID",
            "estrategia": "faixa_id_hash_bloco"}


MAPA_TESTE = {
    "tabelas": [_t(PAI, "exm3_pai", 1), _t(FILHA, "exm3_filha", 2), _t(NETA, "exm3_neta", 3)],
    "colunas": [_g(PAI, "ID", "inteiro"), _g(PAI, "NOME", "texto"), _g(FILHA, "ID", "inteiro"),
                _g(FILHA, "PAI", "inteiro"), _g(FILHA, "VALOR", "inteiro"), _g(NETA, "ID", "inteiro"),
                _g(NETA, "FILHA", "inteiro")],
    "colunas_decl": [_d(PAI, "NOME", "exm3_pai.nome"),
                     _d(FILHA, "PAI", "exm3_filha.pai_id", via="ref:EXM3_PAI"),
                     _d(FILHA, "VALOR", "exm3_filha.valor", regra="inteiro"),
                     _d(NETA, "FILHA", "exm3_neta.filha_id", via="ref:EXM3_FILHA")],
    "valores": [], "deps": [], "descartes": [], "provas": [], "evidencia_origem": [], "sequencias": [],
}


def linhas(r, ins):
    filhas, raizes = tamanhos()
    for i in range(1, raizes + BONS + 1):
        ins(PAI, [i, None if i <= raizes else "PAI TESTE %d" % i])
    for i in range(1, filhas + BONS + 1):
        pai = (i % raizes) + 1 if i <= filhas else raizes + (i - filhas)
        ins(FILHA, [i, pai, i % 1000])
    for i in range(1, NETAS + BONS + 1):
        ins(NETA, [i, i if i <= NETAS else filhas + (i - NETAS)])
    return {PAI: {"gravados": BONS, "pendencias": {"restricao_destino_1048": raizes}},
            FILHA: {"gravados": BONS, "pendencias": {"pai_pendente": filhas}},
            NETA: {"gravados": BONS, "pendencias": {"pai_pendente": NETAS}}}
