"""carga-m M1: medida por atributo do estado do gravador (tabela não dividida com pai) e do coordenador (cascata de
filhas recusadas por `pai_pendente`), sem banco e sem a foto: os métodos reais da carga (`_referencia_chave`,
`_pendencia`, `_situacao` em memória) num objeto sem conexão; o `_registrar` só faz a parte de memória (a linha do
conector_origem vai ao banco no real). Medida por tracemalloc, agrupada pela linha de código que alocou (o atributo).
Só tamanhos e contagens sintéticas.

M1_LINHAS (padrão 20 mil) e M1_FILHAS (padrão 30 mil) sobem para a medida real (1 M e 3 M); M1_RAIZES (padrão 100)."""
import os
import sys
import tracemalloc
import unittest

from sante_conector import carga, carga_mapa
from sante_conector.depara_compacto import DePara, ResumoOrigem
from sante_conector.pendencia import Propagador

LINHAS = int(os.environ.get("M1_LINHAS", "20000"))
FILHAS = int(os.environ.get("M1_FILHAS", "30000"))
RAIZES = int(os.environ.get("M1_RAIZES", "100"))
H, HD = bytes(16), bytes(32)


class _Estado:
    """Estado de uma CargaMapa (os atributos que a linha toca), sem conexão."""
    _referencia_chave = carga_mapa.CargaMapa._referencia_chave
    _pendencia = carga.Carga._pendencia
    _contar_cascata = getattr(carga.Carga, "_contar_cascata", lambda self: None)

    def __init__(self):
        self.existente, self.vistas, self.origem, self.aguardam = {}, {}, {}, {}
        self.pend, self._buf, self._diario = [], [], []
        self.pend_dobradas, self._reemitidas, self._reemitidas_fim = {}, {}, {}
        self.prop = Propagador()

    def _carregar_existente(self, t):
        self.existente.setdefault(t, DePara())

    def _registrar(self, tab, chave, entidade, id_destino, h, hd=None, recusa=None):  # parte de memória do real
        regra, grav = recusa or (None, None)
        t = carga.tabela(self.existente, tab, DePara)
        self._diario.append((tab, chave, t.get(chave)))
        t[chave] = (id_destino, h, hd, regra, grav)

    def _recusar(self, tab, chave, entidade, h, regra, grav, detalhe=None):
        self._pendencia(tab, chave, regra, grav, detalhe, recusa=True)
        self._registrar(tab, chave, entidade, None, h, recusa=(regra, grav))

    def _commit(self):  # a linha do banco já foi; o buffer e o diário saem (como no real)
        self._contar_cascata()
        self.__dict__.pop("_cascata_commit", None)  # o placar do commit a consome
        self._buf, self._diario = [], []


def _medir(fazer, n):
    """MB por linha de código (rótulo) do que `fazer` deixou alocado."""
    tracemalloc.start(1)
    try:
        a = tracemalloc.take_snapshot()
        obj = fazer()
        b = tracemalloc.take_snapshot()
    finally:
        tracemalloc.stop()
    por = {}
    for s in b.compare_to(a, "lineno"):
        f = s.traceback[0]
        nome = "%s:%d" % (os.path.basename(f.filename), f.lineno)
        if s.size_diff > 0:
            por[nome] = por.get(nome, 0) + s.size_diff
    return obj, por


def _rotulos(por, mapa):
    out = {}
    for nome, b in por.items():
        r = next((v for k, v in mapa if nome.startswith(k)), "outro(" + nome + ")")
        out[r] = out.get(r, 0) + b
    return out


def _imprimir(titulo, out, n):
    tot = sum(out.values())
    print("\n%s (%d linhas): total %.1f MB, %.0f B/linha" % (titulo, n, tot / 1e6, tot / n), file=sys.stderr)
    for r, b in sorted(out.items(), key=lambda x: -x[1])[:10]:
        print("  %-34s %9.1f MB %6.0f B/linha" % (r, b / 1e6, b / n), file=sys.stderr)


def gravador(n):
    """Tabela não dividida com pai carregado: de-para, vistas, resumo da origem (as linhas são novas: aguardam vazio)."""
    e = _Estado()
    pai = e.existente.setdefault("PAI", DePara())
    for i in range(1000):
        pai[str(i)] = (i + 1, H, HD, None, None)
    vi, ex, og = e.vistas.setdefault("T", set()), e.existente.setdefault("T", DePara()), \
        e.origem.setdefault("T", ResumoOrigem())
    for i in range(n):
        k = "%d|%d" % (i, 20240000 + i % 997)
        vi.add(k)
        og[k] = "ab" * 32
        x = e._referencia_chave("T", k, "c", "PAI", str(i % 1000))
        e._registrar("T", k, "t", i + 1, H, HD)
        if i % 1000 == 999:
            e._commit()
    return e


def cascata(n, raizes):
    """Filhas recusadas por pai_pendente: os pais (raízes) recusados por regra própria."""
    e = _Estado()
    pai = e.existente.setdefault("PAI", DePara())
    for i in range(raizes):
        pai[str(i)] = (None, H, HD, "restricao_destino_x", "alta")
    vi = e.vistas.setdefault("FILHA", set())
    for i in range(n):
        k = "%d|%d" % (i, 20240000 + i % 997)
        vi.add(k)
        _, pr, g = e._referencia_chave("FILHA", k, "c", "PAI", str(i % raizes))
        assert pr == "pai_pendente"
        e._recusar("FILHA", k, "filha", H, pr, g)
        if i % 1000 == 999:
            e._commit()
    return e


MAPA = [("pendencia.py", "prop._pend/_filhos"), ("depara_compacto.py", "existente (de-para)"),
        ("carga.py:7", "pend (lista)"), ("carga.py", "pend/_buf (carga.py)"),
        ("test_m1_estado_atributo.py", "chaves+vistas+origem (harness)"), ("carga_mapa.py", "carga_mapa")]


class Medida(unittest.TestCase):
    def test_gravador_por_atributo(self):
        e, por = _medir(lambda: gravador(LINHAS), LINHAS)
        _imprimir("M1 gravador, tabela não dividida com pai", _rotulos(por, MAPA), LINHAS)
        assert len(e.vistas["T"]) == LINHAS

    def test_cascata_cresce_so_com_as_raizes(self):
        """Decisão 89: o estado do propagador e a lista de pendências não crescem com o número de filhas."""
        e, por = _medir(lambda: cascata(FILHAS, RAIZES), FILHAS)
        out = _rotulos(por, MAPA)
        _imprimir("M1 coordenador, cascata pai_pendente", out, FILHAS)
        print("  prop._pend %d, prop._filhos %d, pend %d, pend_dobradas %s" % (
            len(e.prop._pend), len(e.prop._filhos), len(e.pend), sum(e.pend_dobradas.values())), file=sys.stderr)
        assert len(e.prop._pend) <= RAIZES and len(e.prop._filhos) <= RAIZES
        assert len(e.pend) == 0
        assert sum(e.pend_dobradas.values()) == FILHAS  # a contagem por (tabela, regra, gravidade, raiz) fecha
        # conciliação pela contagem: toda filha vista está recusada no de-para
        assert carga.contar_recusadas(e.existente["FILHA"], e.vistas["FILHA"]) == (FILHAS, 0)


if __name__ == "__main__":
    unittest.main()
