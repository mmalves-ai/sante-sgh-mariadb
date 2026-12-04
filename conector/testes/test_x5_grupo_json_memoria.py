"""X-5: `#grupo_json` da tabela agrupada sem um dicionário por linha na memória do gravador.

Ensaio 14 (execução 47): o gravador da PREVOLPACTMP (7,5 M linhas, `agrupar:ID_CABEVOL` + `#grupo_json` de 16 colunas)
saltou de 3,3 GB a 21 GB (~75 MB/s) em `_montar_grupos`, que guardava a lista de dicionários de TODAS as linhas da tabela
até o fim da leitura. Agora cada linha vira o seu JSON no despejo (`_JsonGrupo`) e o grupo guarda só as faixas. Prova:
1. o valor de `#grupo_json` de cada grupo é IGUAL ao do caminho antigo (`json.dumps` da lista de dicionários), com texto
   acentuado, decimal, data, binário, nulo, grupos intercalados (faixas não contíguas) e a linha sem grupo;
2. a memória retida (tracemalloc) não cresce por linha: < 40 B por linha (antes ~3 KB por linha no x4_medir);
3. `_json_ultimo` é do processo (não volta do gravador ao coordenador). Dados 100% sintéticos, sem banco."""
import datetime
import decimal
import json
import os
import shutil
import tempfile
import tracemalloc
import unittest

from sante_conector import carga_mapa, paralelo, sentinela

COLS = ["ID_RESPOSTA", "SEQ", "ORDEM", "CONTEVOL", "RESPVALOR", "RESPDATA", "RESPALFA", "BIN"]
REGRAS = {"ID_RESPOSTA": "chave_origem", "SEQ": "inteiro", "ORDEM": "texto", "CONTEVOL": "texto_longo",
          "RESPVALOR": "decimal", "RESPDATA": "data", "RESPALFA": "texto", "BIN": "texto"}
NOME = "#grupo_json:" + ",".join(COLS)
P = {"tabela": "T", "destinos": ["d"], "opcoes": {"d": {"agrupar": ["CAB"]}}, "chave": ["CAB", "ID_RESPOSTA"],
     "colunas": {"d": [{"coluna": NOME, "regra": ""}]}, "regras_geradas": REGRAS}


class _Grp:
    _montar_grupos = carga_mapa.CargaMapa._montar_grupos
    _grupo_de = carga_mapa.CargaMapa._grupo_de
    _grupo_linha = carga_mapa.CargaMapa._grupo_linha
    _agregado = carga_mapa.CargaMapa._agregado
    _chave = staticmethod(carga_mapa.CargaMapa._chave)

    def __init__(self, n, intercalar=False):
        self.n, self.intercalar, self.existente, self.subtipo = n, intercalar, {}, {}

    def _linhas(self):
        for i in range(self.n):
            cab = None if i % 997 == 0 else ((i % 7) if self.intercalar else i // 31)
            yield {"CAB": cab, "ID_RESPOSTA": i, "SEQ": i % 5, "ORDEM": "%03d" % (i % 40),
                   "CONTEVOL": None if i % 3 else "evolução sintética nº %d — ação ç" % i,
                   "RESPVALOR": decimal.Decimal("%d.%03d" % (i % 100, i % 1000)) if i % 4 == 0 else None,
                   "RESPDATA": datetime.date(2020, 1 + i % 12, 1 + i % 28) if i % 5 == 0 else None,
                   "RESPALFA": "  x%d " % i if i % 6 == 0 else None,
                   "BIN": b"\x00\x01" if i % 11 == 0 else None}, None

    _linhas_mapa = lambda self, p: self._linhas()  # noqa: E731


def _antigo(g):
    """O caminho antigo: lista de dicionários por grupo e `json.dumps` da lista."""
    vals = {}
    for linha, ch in g._linhas():
        chave = "|".join(g._chave(linha[c]) for c in P["chave"])
        grp = g._grupo_de(P["opcoes"]["d"]["agrupar"], linha, chave)
        d = {}
        for col in COLS:
            r = REGRAS[col]
            r = "texto" if r in ("chave_origem", "codigo_maiusculo") else r
            d[col] = carga_mapa._valor_json(sentinela.aplicar(sentinela.regra_efetiva(r, 0), linha[col])[0])
        vals.setdefault(grp, []).append(d)
    return {k: json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for k, v in vals.items()}


class X5GrupoJson(unittest.TestCase):
    def setUp(self):
        aqui = os.path.dirname(os.path.abspath(__file__))  # em disco, como no V-1 (nunca o /tmp em tmpfs)
        self.dir = tempfile.mkdtemp(prefix="x5-despejo-", dir=os.environ.get("CONECTOR_TRABALHO_DIR")
                                    if not os.access(aqui, os.W_OK) else aqui)
        self.env = os.environ.get("CONECTOR_TRABALHO_DIR")
        os.environ["CONECTOR_TRABALHO_DIR"] = self.dir

    def tearDown(self):
        if self.env is None:
            os.environ.pop("CONECTOR_TRABALHO_DIR", None)
        else:
            os.environ["CONECTOR_TRABALHO_DIR"] = self.env
        shutil.rmtree(self.dir, ignore_errors=True)

    def _conferir(self, g):
        esperado = _antigo(g)
        g._montar_grupos(P)
        vistos = 0
        for linha, ch in g._linhas():  # o laço da tabela: o agregado pedido linha a linha, como em _valores
            chave = "|".join(g._chave(linha[c]) for c in P["chave"])
            g._grp = g._grupo_linha(linha, chave)
            self.assertEqual(g._agregado(NOME), esperado[g._grp[0]])
            self.assertEqual(g._agregado("#grupo_contar"), len(json.loads(esperado[g._grp[0]])))
            vistos += 1
        self.assertEqual(vistos, g.n)
        self.assertEqual(set(g._grupos[2]), set(esperado))

    def test_igual_ao_antigo_contiguo(self):
        self._conferir(_Grp(20000))

    def test_igual_ao_antigo_intercalado(self):
        self._conferir(_Grp(5000, intercalar=True))

    def _retido(self, n):
        g = _Grp(n)
        tracemalloc.start()
        a = tracemalloc.get_traced_memory()[0]
        g._montar_grupos(P)
        r, pico = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return r - a, pico - a

    def test_memoria_nao_cresce_por_linha(self):
        (r1, p1), (r3, p3) = self._retido(100000), self._retido(300000)
        por_linha, pico_linha = (r3 - r1) / 200000, (p3 - p1) / 200000
        print("\nX-5 grupos (B): retido 100 mil %d, 300 mil %d (%.1f B/linha); pico 100 mil %d, 300 mil %d (%.1f B/linha)"
              % (r1, r3, por_linha, p1, p3, pico_linha))
        # o que resta por linha é só o grupo (contagem, faixa, agregado): 1 grupo a cada 31 linhas
        self.assertLess(por_linha, 40)
        self.assertLess(pico_linha, 40)

    def test_ultimo_json_e_do_processo(self):
        self.assertIn("_json_ultimo", paralelo._FORA)


if __name__ == "__main__":
    unittest.main()
