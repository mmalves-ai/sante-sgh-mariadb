"""Fatia `exemplo_i3`: refazer de um job já carregado SEM apagar (I-3, técnica de jobs, decisão 113). Mapa e destino
próprios (tabelas inventadas, prefixo EXI_, fora do mapa real; dados 100% falsos).

O mapa inicial (MAPA_TESTE) é o ANTIGO: a numeração do item vem crua da origem (SEQ), repetida dentro da requisição,
e a repetida colide na chave única (requisição, sequência). A correção (`corrigir`, como a J-5) numera 1..n dentro da
requisição na ordem da chave (`#seq:REQ`) e guarda a numeração da origem em `sequencia_origem`. O teste refaz o job
por CONECTOR_REFAZER e confere ids iguais, 1..n sem colisão e o mesmo destino de uma carga do zero com o mapa novo.
"""
import copy

DDL = """
CREATE TABLE EXI_REQ (ID INTEGER NOT NULL PRIMARY KEY, NOME VARCHAR(20));
CREATE TABLE EXI_ITE (ID INTEGER NOT NULL PRIMARY KEY, REQ INTEGER, SEQ SMALLINT, NOME VARCHAR(20));
"""
_A = (", origem VARCHAR(20) NOT NULL, criado_em DATETIME(3) NOT NULL, alterado_em DATETIME(3) NULL,"
      " versao INT UNSIGNED NOT NULL DEFAULT 1")
DDL_DESTINO = """
CREATE TABLE exi_requisicao (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(20) NOT NULL{a});
CREATE TABLE exi_item (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, requisicao_id BIGINT UNSIGNED NOT NULL,
  sequencia SMALLINT UNSIGNED NOT NULL, sequencia_origem INT NULL, nome VARCHAR(20) NOT NULL{a},
  UNIQUE KEY uq_exi_item_requisicao_sequencia (requisicao_id, sequencia),
  CONSTRAINT fk_exi_item_requisicao FOREIGN KEY (requisicao_id) REFERENCES exi_requisicao (id));
""".format(a=_A)

REQ, ITE = "EXI_REQ", "EXI_ITE"


def _g(t, c, regra, ref=""):
    return {"tabela": t, "coluna": c, "regra": regra, "referencia": ref, "depara": ""}


def _d(t, c, destino):
    return {"tabela": t, "coluna": c, "destino": destino, "regra": "", "depara": "", "via": "", "motivo": "exemplo"}


MAPA_TESTE = {
    "tabelas": [{"tabela": REQ, "tabelas_destino": "exi_requisicao", "ordem": "1", "chave": "ID",
                 "estrategia": "hash_linha"},
                {"tabela": ITE, "tabelas_destino": "exi_item", "ordem": "2", "chave": "ID", "estrategia": "hash_linha"}],
    "colunas": [_g(REQ, "ID", "inteiro"), _g(REQ, "NOME", "texto"), _g(ITE, "ID", "inteiro"),
                _g(ITE, "REQ", "chave_origem", REQ), _g(ITE, "SEQ", "inteiro"), _g(ITE, "NOME", "texto")],
    "colunas_decl": [_d(REQ, "NOME", "exi_requisicao.nome"), _d(ITE, "REQ", "exi_item.requisicao_id"),
                     _d(ITE, "SEQ", "exi_item.sequencia"), _d(ITE, "NOME", "exi_item.nome")],
    "valores": [], "deps": [], "descartes": [],
}
ANTIGO = copy.deepcopy(MAPA_TESTE)


def corrigir(m):
    """A correção do mapa (como a J-5): 1..n na requisição, a numeração da origem em `sequencia_origem`."""
    m["colunas_decl"] = [c for c in m["colunas_decl"] if c["coluna"] != "SEQ"] + [
        _d(ITE, "#seq:REQ", "exi_item.sequencia"), _d(ITE, "SEQ", "exi_item.sequencia_origem")]


def linhas(r, ins):
    ins(REQ, [1, "R1"])
    ins(REQ, [2, "R2"])
    # requisição 1: a numeração da origem repete o 1 (o item 12 colide com o 11 no mapa antigo) e começa no 2
    ins(ITE, [10, 1, 2, "A"])
    ins(ITE, [11, 1, 1, "B"])
    ins(ITE, [12, 1, 1, "C"])
    ins(ITE, [13, 1, 3, "D"])
    ins(ITE, [20, 2, 1, "E"])
    ins(ITE, [21, 2, 5, "F"])
    return {REQ: {"gravados": 2, "pendencias": {}},
            ITE: {"gravados": 5, "pendencias": {}}}
