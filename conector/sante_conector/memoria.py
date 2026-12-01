"""Memória do processo da carga (M1, carga-unica, 2026-11-29): medição por marco e devolução ao sistema.

Ensaio 4 da carga única (ProntoCardio, 29/11/2026): o coordenador já tinha ~5,1 GB de RSS na primeira tabela da fila
(TBMUIBGE, 5,6 mil linhas no de-para) e cada gravador, nascido da matriz criada depois da semente do espelho, chegava a
~2,8 GB privados. A semente lê as fontes de preço inteiras (milhões de linhas: tupla, chave e dicionário de campos) e
devolve as chaves cobertas/recusadas, que são AS MESMAS cadeias criadas na leitura: espalhadas por todas as arenas do
alocador do Python, elas impedem que qualquer arena esvaziada volte ao sistema, e o RSS da leitura fica para sempre
(e é herdado pela matriz e pelos gravadores). `recompactar` refaz essas estruturas em objetos novos (pickle de ida e
volta, com tudo o mais já solto) e `liberar` devolve as arenas e o heap do glibc (`gc.collect` + `malloc_trim(0)`).

`CONECTOR_MEMORIA_DETALHE=1`: `tracemalloc` desde a importação deste módulo e, em cada `marco`, as 15 maiores linhas
de alocação (arquivo:linha e MB) no stderr. Só tamanhos, nunca valores.
"""
import ctypes
import ctypes.util
import gc
import json
import os
import pickle
import sys

_DETALHE = os.environ.get("CONECTOR_MEMORIA_DETALHE") == "1"
if _DETALHE:
    import tracemalloc
    if not tracemalloc.is_tracing():
        tracemalloc.start(1)

_LIBC = []


def _libc():
    if not _LIBC:
        try:
            nome = ctypes.util.find_library("c")
            lib = ctypes.CDLL(nome) if nome else None
            _LIBC.append(lib if lib is not None and hasattr(lib, "malloc_trim") else None)
        except OSError:
            _LIBC.append(None)
    return _LIBC[0]


def medir():
    """{rss_mb, privado_mb} do processo (privado = Private_Clean + Private_Dirty de /proc/self/smaps_rollup)."""
    r = {"rss_mb": None, "privado_mb": None}
    try:
        with open("/proc/self/smaps_rollup") as f:
            kb = {}
            for ln in f:
                p = ln.split()
                if len(p) >= 2 and p[0].endswith(":") and p[1].isdigit():
                    kb[p[0][:-1]] = int(p[1])
        r["rss_mb"] = kb.get("Rss", 0) // 1024
        r["privado_mb"] = (kb.get("Private_Clean", 0) + kb.get("Private_Dirty", 0)) // 1024
    except OSError:
        pass
    return r


def liberar():
    """Coleta e devolve ao sistema o que o glibc guarda livre (as arenas vazias do Python já voltam no `free`)."""
    gc.collect()
    lib = _libc()
    if lib is not None:
        try:
            lib.malloc_trim(0)
        except Exception:  # noqa: BLE001 - nunca derruba a carga
            pass


def recompactar(caixa):
    """O objeto único da lista `caixa` refeito em objetos novos (pickle de ida e volta): `x = recompactar([f()])`. O
    original sai da lista e é solto antes da volta, com as arenas devolvidas, para que o novo ocupe arenas novas."""
    obj = caixa.pop()
    b = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
    del obj
    liberar()
    try:
        return pickle.loads(b)
    finally:
        del b


def marco(rotulo, extra=None):
    """Linha `conector memoria marco <rotulo>: {...}` no stderr (RSS e privado do processo; com o detalhe, as 15
    maiores linhas de alocação). Devolve a medição."""
    m = medir()
    if extra:
        m.update(extra)
    if _DETALHE:
        import tracemalloc
        if tracemalloc.is_tracing():
            top = tracemalloc.take_snapshot().statistics("lineno")[:15]
            m["top"] = ["%s:%d %.1f" % (os.path.basename(s.traceback[0].filename), s.traceback[0].lineno,
                                        s.size / 2 ** 20) for s in top]
            m["rastreado_mb"] = round(tracemalloc.get_traced_memory()[0] / 2 ** 20, 1)
    print("conector memoria marco %s: %s" % (rotulo, json.dumps(m, sort_keys=True)), file=sys.stderr, flush=True)
    return m


def devolver():
    """M6: só o malloc_trim(0) (sem gc.collect): devolve ao sistema o heap livre do glibc depois de um commit grande."""
    lib = _libc()
    if lib is not None:
        try:
            lib.malloc_trim(0)
        except Exception:  # noqa: BLE001 - nunca derruba a carga
            pass
