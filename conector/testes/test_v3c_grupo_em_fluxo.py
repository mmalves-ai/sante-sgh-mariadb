"""V3-c (decisão 117 c): a tabela agrupada fecha cada grupo no laço, quando a chave do grupo muda, em vez de ler a tabela
inteira uma vez a mais só para montar os grupos (`_montar_grupos`) e despejar as listas `#grupo_json` em disco.

Medida (ensaio 14, execução 48): PREVOLPACTMP (7,54 M linhas, `agrupar:ID_CABEVOL` + `#grupo_json` de 16 colunas, chave
ID_CABEVOL,ID_RESPOSTA,SEQ,ORDEM) ficou ~66 min (03:44Z a ~04:50Z) sem gravar a primeira linha: a leitura inteira e
ordenada de `_montar_grupos`, com o despejo de 2,4 GB, e depois a mesma leitura e ordenação do laço.

A leitura do laço (`_linhas_mapa`, chave composta) já sai ordenada pela tupla `_chave` da chave; com as colunas do grupo
no começo da chave e inteiras, as linhas de cada grupo vêm juntas. Prova (dados 100% sintéticos, sem banco, pelo motor:
os métodos reais do CargaMapa):
1. saída antiga (duas leituras) e nova (fluxo) iguais linha a linha: a mesma linha, a mesma ordem, o mesmo grupo e
   posição, os mesmos agregados (`#grupo_json`, contar, somar, min, max) e os mesmos membros (com de-para anterior),
   com as linhas do mesmo grupo espalhadas na origem (ordenadas pela leitura) e contíguas, e a linha sem grupo;
2. uma leitura só, e a primeira linha chega ao laço antes do fim dessa leitura (só o 1º grupo e a linha seguinte lidos);
3. a memória não cresce com o número de grupos (antes: um registro por grupo até o fim da tabela);
4. coluna de grupo em texto ou fora do começo da chave: o caminho de sempre; leitura fora da ordem: erro, nunca grupo
   partido."""
import datetime
import decimal
import os
import random
import tracemalloc
import unittest

from sante_conector import carga_mapa, paralelo

COLS = ["ID_RESPOSTA", "SEQ", "CONTEVOL", "RESPVALOR", "RESPDATA", "RESPALFA"]
REGRAS = {"ID_RESPOSTA": "chave_origem", "SEQ": "inteiro", "CONTEVOL": "texto_longo", "RESPVALOR": "decimal",
          "RESPDATA": "data", "RESPALFA": "texto"}
JSON = "#grupo_json:" + ",".join(COLS)
AGREG = [JSON, "#grupo_somar:RESPVALOR", "#grupo_min:RESPDATA", "#grupo_max:SEQ"]


def _plano(cg=("CAB",), chave=("CAB", "ID_RESPOSTA")):
    return {"tabela": "T", "destinos": ["d"], "opcoes": {"d": {"agrupar": list(cg)}}, "chave": list(chave),
            "colunas": {"d": [{"coluna": n, "regra": ""} for n in AGREG]}, "regras_geradas": REGRAS}


class _Lt:
    def __init__(self, tipos):
        self.tipos = tipos

    def colunas(self, t):
        return [{"nome": n, "codigo_tipo": c} for n, c in self.tipos.items()]


class _Motor:
    """Só os métodos reais do motor que montam e leem os grupos; `_linhas_mapa` faz o que o caminho da chave composta
    faz: a leitura inteira ordenada pela tupla `_chave` (`carga_mapa.ordenar`)."""
    for _m in ("_montar_grupos", "_linhas_tabela", "_grupo_de", "_grupo_linha", "_agregado"):
        locals()[_m] = getattr(carga_mapa.CargaMapa, _m)
    _chave = staticmethod(carga_mapa.CargaMapa._chave)

    def __init__(self, linhas, existente=False, tipo_cab=8, ordenar=True):
        self.linhas, self.ordenar = linhas, ordenar
        self.existente = {"T": {"x": 1}} if existente else {}
        self.subtipo, self.lt = {}, _Lt({"CAB": tipo_cab, "ID_RESPOSTA": 8})
        self._grupos = None
        self.lidas = self.leituras = 0

    def _fonte(self):
        for x in self.linhas:
            self.lidas += 1
            yield x

    def _linhas_mapa(self, p):
        self.leituras += 1
        ix = p["chave"]
        it = carga_mapa.ordenar(self._fonte(), key=lambda x: tuple(self._chave(x[c]) for c in ix)) \
            if self.ordenar else self._fonte()
        for x in it:
            yield dict(x), None


def _linhas(n_grupos, espalhar, seed=7):
    """Grupos de 1 a 6 linhas; a cada 13 grupos, uma linha sem grupo (CAB nulo)."""
    out, i = [], 0
    for g in range(n_grupos):
        for _k in range(1 + g % 6):
            out.append({"CAB": None if g % 13 == 0 else g * 3, "ID_RESPOSTA": i, "SEQ": i % 5,
                        "CONTEVOL": None if i % 3 else "evolução sintética nº %d — ação ç" % i,
                        "RESPVALOR": decimal.Decimal("%d.%03d" % (i % 100, i % 1000)) if i % 4 == 0 else None,
                        "RESPDATA": datetime.date(2020, 1 + i % 12, 1 + i % 28) if i % 5 == 0 else None,
                        "RESPALFA": "  x%d " % i if i % 6 == 0 else None})
            i += 1
    if espalhar:
        random.Random(seed).shuffle(out)
    else:  # contíguas e já na ordem da leitura do laço (tupla `_chave` da chave: '12' antes de '3')
        ch = carga_mapa.CargaMapa._chave
        out.sort(key=lambda x: (ch(x["CAB"]), ch(x["ID_RESPOSTA"])))
    return out


def _laco(m, p, fluxo):
    """O laço da tabela (`_tabela`): o grupo e a posição de cada linha e os agregados pedidos, como em `_valores`."""
    antes = os.environ.get("CONECTOR_GRUPO_FLUXO")
    os.environ["CONECTOR_GRUPO_FLUXO"] = "1" if fluxo else "0"
    try:
        m._montar_grupos(p)
        saida, primeira = [], None
        for linha, ch in (m._linhas_tabela(p) if fluxo else m._linhas_mapa(p)):
            if primeira is None:
                primeira = m.lidas
            chave = ch or "|".join(m._chave(linha[c]) for c in p["chave"])
            m._grp = m._grupo_linha(linha, chave)
            g = m._grp[0]
            saida.append((chave, sorted(linha.items(), key=lambda kv: kv[0]), m._grp,
                          [m._agregado(n) for n in AGREG + ["#grupo_contar", "#grupo_seq"]],
                          list(m._grupos[2][g][1])))
        return saida, primeira
    finally:
        if antes is None:
            os.environ.pop("CONECTOR_GRUPO_FLUXO", None)
        else:
            os.environ["CONECTOR_GRUPO_FLUXO"] = antes


class V3cGrupoEmFluxo(unittest.TestCase):
    def _comparar(self, linhas, existente=False):
        p = _plano()
        velho, novo = _Motor(linhas, existente), _Motor(linhas, existente)
        sv, _ = _laco(velho, p, False)
        sn, prim = _laco(novo, p, True)
        self.assertIsNone(velho.__dict__.get("_grupos_fluxo"))
        self.assertIsNotNone(novo.__dict__.get("_grupos_fluxo"))
        self.assertEqual(len(sv), len(linhas))
        for a, b in zip(sv, sn):  # linha a linha
            self.assertEqual(a, b)
        self.assertEqual(len(sv), len(sn))
        self.assertEqual((velho.leituras, novo.leituras), (2, 1))  # uma leitura inteira a menos
        return novo, prim

    def test_espalhadas_igual_ao_antigo(self):
        self._comparar(_linhas(3000, espalhar=True))

    def test_contiguas_igual_ao_antigo(self):
        self._comparar(_linhas(3000, espalhar=False))

    def test_membros_com_de_para_anterior(self):
        self._comparar(_linhas(800, espalhar=True), existente=True)

    def test_primeira_linha_antes_do_fim_da_leitura(self):
        linhas = _linhas(5000, espalhar=False)
        p = _plano()
        m = _Motor(linhas, ordenar=False)  # a leitura que já vem na ordem do grupo (o fim do `ordenar`)
        _s, prim = _laco(m, p, True)
        self.assertEqual(prim, 2)  # o 1º grupo (1 linha) e a 1ª do grupo seguinte: nada além
        self.assertEqual(m.lidas, len(linhas))
        mv = _Motor(linhas, ordenar=False)
        _s, prim_v = _laco(mv, p, False)
        self.assertGreater(prim_v, len(linhas))  # antes: a tabela inteira lida antes da 1ª linha

    def test_memoria_nao_cresce_com_n(self):
        lst = {n: _linhas(n, espalhar=False) for n in (20000, 60000)}
        # I-1: uma passada de aquecimento antes das medidas: no container (Python 3.10) a 1ª passada do processo retinha
        # ~100 KB que não são por grupo (104.026 B com 20 mil grupos e 2.589 B com 60 mil, a medida seguinte); as caches
        # de uma vez por processo ficam fora, e a comparação 20 mil x 60 mil segue a mesma
        self._pico_lista(_linhas(2000, espalhar=False))
        (r1, p1), (r3, p3) = self._pico_lista(lst[20000]), self._pico_lista(lst[60000])
        print("\nV3-c fluxo (B): retido 20 mil grupos %d, 60 mil %d; pico 20 mil %d, 60 mil %d" % (r1, r3, p1, p3))
        self.assertLess(abs(r3 - r1), 20000)  # nada por grupo fica
        self.assertLess(p3 - p1, 20000)  # o pico é o do maior grupo (6 linhas), não o da tabela

    def _pico_lista(self, linhas):
        m = _Motor(linhas, ordenar=False)
        p = _plano()
        os.environ["CONECTOR_GRUPO_FLUXO"] = "1"
        try:
            m._montar_grupos(p)
            it = m._linhas_tabela(p)
            tracemalloc.start()
            a = tracemalloc.get_traced_memory()[0]
            for linha, ch in it:
                chave = "|".join(m._chave(linha[c]) for c in p["chave"])
                m._grp = m._grupo_linha(linha, chave)
                m._agregado(JSON)
                linha = None
            m.__dict__.pop("_json_ultimo", None)
            r, pico = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            return r - a, pico - a
        finally:
            os.environ.pop("CONECTOR_GRUPO_FLUXO", None)

    def test_caminho_de_sempre_fora_das_condicoes(self):
        ls = _linhas(50, espalhar=True)
        for m, p in ((_Motor(ls, tipo_cab=37), _plano()),  # grupo em texto (VARCHAR): sentinela de texto no grupo
                     (_Motor(ls), _plano(cg=("SEQ",), chave=("CAB", "ID_RESPOSTA"))),  # fora do começo da chave
                     (_Motor(ls), _plano(chave=("CAB",)))):  # chave de uma coluna (salto e faixa por bloco)
            m.lt.tipos["SEQ"] = 7
            m._montar_grupos(p)
            self.assertIsNone(m.__dict__.get("_grupos_fluxo"))
            self.assertEqual(m.leituras, 1)  # a leitura de `_montar_grupos`, como antes

    def test_leitura_fora_da_ordem_e_erro(self):
        m = _Motor(_linhas(50, espalhar=True), ordenar=False)
        p = _plano()
        m._montar_grupos(p)
        with self.assertRaises(carga_mapa.ErroCarga):
            for _x in m._linhas_tabela(p):
                pass

    def test_estado_do_fluxo_e_do_processo(self):
        self.assertIn("_grupos_fluxo", paralelo._FORA)


if __name__ == "__main__":
    unittest.main()
