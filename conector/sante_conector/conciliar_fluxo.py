"""X-3: conciliação em fluxo da tabela grande, com memória limitada por balde e não por tabela.

O caminho antigo (`CargaMapa.conciliar`) abria todo o estado da tabela (vistas, origem e aguardam como set/dict) e
montava o destino inteiro na memória (`_destino` com `fetchall`, mais o resumo de cada linha), e a soma de controle
ordenava todas as linhas: ~1,4 KB por linha no coordenador (2.142 MB com 1,5 M linhas; ~46 GB na TBCABTRILHA, 32,9 M).

Aqui cada estrutura é lida uma vez, em fluxo (parte a parte do `CompactoPartes`, o destino por cursor sem buffer), e
repartida em BALDES num arquivo temporário anônimo, pela chave: a fase A pela chave de base (pertença às vistas), a fase
B pela chave da linha (origem x destino, editados e as somas). Cada balde (~POR_BALDE chaves) é conferido na memória com
a MESMA lógica do caminho antigo (conjuntos e dicionários exatos, sem resumo truncado): os mesmos `conferido`, contagens,
pendências e editados. Só a soma de controle muda: soma, módulo 2^256, do sha256 de cada "chave|resumo" (independente
da ordem, calculada pela mesma função na origem e no destino). A `soma_controle` gravada na conciliação não é comparada
entre execuções (só gravada); a tabela pequena segue o caminho antigo (soma ordenada de sempre)."""
import hashlib
import os
import pickle
import tempfile
import zlib

from . import paralelo

_M = 1 << 256
LOTE = 512           # itens por trecho gravado de um balde
POR_BALDE = 20000    # chaves por balde (memória da conferência de um balde, não da tabela)


def ligado():
    """CONECTOR_X3=0 volta a tabela grande ao caminho antigo (estado inteiro na memória)."""
    return os.environ.get("CONECTOR_X3") != "0"


def elemento(k, v):
    return int.from_bytes(hashlib.sha256(("%s|%s" % (k, v)).encode()).digest(), "big")


def hexa(s):
    return "%064x" % (s % _M)


class Baldes:
    """Itens repartidos pela chave em `n` baldes, num único arquivo temporário anônimo (ordem de entrada preservada
    dentro do balde). Na memória: até LOTE itens por balde ainda não gravados e a posição de cada trecho."""

    def __init__(self, linhas):
        self.n = max(1, -(-int(linhas) // POR_BALDE))
        self.f = tempfile.TemporaryFile(dir=os.environ.get("CONECTOR_TRABALHO_DIR") or None)
        self.fim = 0
        self.buf = [[] for _ in range(self.n)]
        self.trechos = [[] for _ in range(self.n)]

    def por(self, chave, item):
        i = hash(chave) % self.n
        b = self.buf[i]
        b.append(item)
        if len(b) >= LOTE:
            self._gravar(i)

    def _gravar(self, i):
        d = memoryview(zlib.compress(pickle.dumps(self.buf[i], protocol=pickle.HIGHEST_PROTOCOL), 1))
        feito = 0
        while feito < len(d):
            feito += os.pwrite(self.f.fileno(), d[feito:], self.fim + feito)
        self.trechos[i].append((self.fim, len(d)))
        self.fim += len(d)
        self.buf[i] = []

    def balde(self, i):
        """Os itens do balde `i`, na ordem de entrada; depois de lido, o balde é solto."""
        fd = self.f.fileno()
        trechos, buf = self.trechos[i], self.buf[i]
        self.trechos[i], self.buf[i] = [], []
        for pos, n in trechos:
            b, partes = 0, []
            while b < n:
                x = os.pread(fd, n - b, pos + b)
                if not x:
                    raise OSError("balde da conciliação truncado")
                partes.append(x)
                b += len(x)
            yield from pickle.loads(zlib.decompress(b"".join(partes)))
        yield from buf

    def fechar(self):
        self.f.close()


def eventos(v):
    """('+', chave, valor) e ('-', chave, None) do estado `v` na ordem em que `abrir()` o montaria (a última escrita
    vale), sem abrir tudo: o `CompactoPartes` parte a parte (com as chaves tiradas pelo desfazer, `apags`/`apag`), o
    `Compacto` inteiro aberto uma vez (a estrutura só, solta logo depois), o set/dict direto."""
    if isinstance(v, paralelo.CompactoPartes):
        for i, c in enumerate(v.partes):
            for k in v.apags.get(i) or ():
                yield "-", k, None
            yield from _itens(c.abrir())
        for k in v.apags.get(len(v.partes)) or ():
            yield "-", k, None
        for k in v.apag or ():
            yield "-", k, None
        yield from _itens(v.atual)
    elif isinstance(v, paralelo.Compacto):
        yield from _itens(v.abrir())
    else:
        yield from _itens(v or ())


def _itens(o):
    if isinstance(o, dict):
        for k, x in o.items():
            yield "+", k, x
    else:
        for k in o:
            yield "+", k, None


def aplicar(alvo, op, k, x):
    """Repete um evento de `eventos` num set ou dict."""
    if isinstance(alvo, dict):
        if op == "+":
            alvo[k] = x
        else:
            alvo.pop(k, None)
    elif op == "+":
        alvo.add(k)
    else:
        alvo.discard(k)
