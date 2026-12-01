"""De-para compacto (carga única, T2): a mesma interface do dicionário, sem um objeto Python por linha.

Medida da carga da ProntoCardio (27-28/11/2026): `existente[tabela][chave] = (id, h, hd, regra, gravidade)` custava
~360 B por linha (tupla, inteiro e dois `bytes`), e com `vistas` e `origem` (resumo hex) a linha somava ~650 B; a tabela
maior tem 33 M de linhas.

Aqui cada tabela é uma tabela de espalhamento própria em `array` (endereçamento aberto, sondagem como a do CPython) e
os valores ficam em colunas de tamanho fixo:
- `DePara` (existente): id em `array('q')`, resumo da linha (16 B) e do destino (32 B) em `bytearray`, regra e
  gravidade da recusa por índice num dicionário de textos da tabela;
- `ResumoOrigem` (origem): o resumo hex de 64 caracteres guardado como 32 B.
A chave é o MESMO objeto `str` que a carga já guarda em `vistas` (nenhuma cópia). Valor fora do formato (outro
tamanho, outro tipo, a marca de recusada, um texto) fica guardado como veio, à parte: o comportamento é o do
dicionário para qualquer valor.

As classes herdam de `dict` (vazio por dentro) só para que o código que pergunta `isinstance(x, dict)` (junção dos
gravadores, compactação, medição) as trate como dicionário; toda operação é a desta classe. Iteração na ordem de
inserção, como o dicionário."""
from array import array
from collections.abc import ItemsView, KeysView, Mapping, ValuesView

_VAZIO, _APAGADO = -1, -2
_MORTO = object()  # chave de linha apagada
_U64 = (1 << 64) - 1
_NULO = -(1 << 63)  # id_destino nulo
_W_H, _W_HD, _W_O = 16, 32, 32
_HD_FLAG = 0x8000
_LEVE_FLAG = 0x4000  # M6: linha leve (recusada em cascata, sem id nem resumos)
LEVE_REGRA = "pai_pendente"
RESUMO_LEVE = b"\0" * 16


def e_leve(v):
    """M6b (achado R''-2): o valor é de uma linha leve (recusada em cascata, `pai_pendente`, sem id nem resumos)? Vale
    também para a cópia por pickle (gravador que renasce): compara por valor, nunca por identidade. A linha leve não
    guarda o resumo verdadeiro (`RESUMO_LEVE`): quem a revê (chave repetida, gravador que renasce, execução seguinte)
    a trata como a mesma recusa, nunca como alterada."""
    return v[0] is None and v[2] is None and v[3] == LEVE_REGRA and v[1] == RESUMO_LEVE
_VAGO = object()


def tabela(d, k, cls):
    """`d.setdefault(k, cls())` sem criar um objeto a cada chamada (passa pelo `setdefault` de `d`, que o rastreio
    dos gravadores anota)."""
    v = d.setdefault(k, _VAGO)
    if v is _VAGO:
        v = d[k] = cls()
    return v


class _Itens(ItemsView):
    __slots__ = ()

    def __iter__(self):
        return self._mapping._itens()


class _Valores(ValuesView):
    __slots__ = ()

    def __iter__(self):
        return (v for _, v in self._mapping._itens())


class _Compacto(dict):
    __slots__ = ("_t", "_m", "_k", "_usados", "_vivos", "_fora")

    def __init__(self, dados=(), **kw):
        dict.__init__(self)
        self._limpar()
        if dados or kw:
            self.update(dados, **kw)

    # ----- colunas (subclasse) -----
    def _col_limpar(self):
        raise NotImplementedError

    def _novo(self):
        raise NotImplementedError

    def _por(self, r, v):
        raise NotImplementedError

    def _ler(self, r):
        raise NotImplementedError

    def _col_compactar(self, linhas):
        raise NotImplementedError

    def _col_estado(self):
        raise NotImplementedError

    def _col_restaurar(self, est):
        raise NotImplementedError

    # ----- tabela de espalhamento -----
    def _limpar(self, cap=8):
        self._t = array("i", [_VAZIO]) * cap
        self._m = cap - 1
        self._k = []
        self._usados = self._vivos = 0
        self._fora = {}
        self._col_limpar()

    def _slot(self, k):
        h = hash(k)
        t, m, ks = self._t, self._m, self._k
        p = h & _U64
        i = h & m
        while True:
            r = t[i]
            if r == _VAZIO:
                return -1
            if r >= 0:
                x = ks[r]
                if x is k or x == k:
                    return i
            p >>= 5
            i = (i * 5 + p + 1) & m

    def _livre(self, k):
        h = hash(k)
        t, m = self._t, self._m
        p = h & _U64
        i = h & m
        while t[i] >= 0:
            p >>= 5
            i = (i * 5 + p + 1) & m
        return i

    def _refazer(self):
        n = self._vivos
        cap = 8
        while n * 2 >= cap:
            cap *= 2
        if len(self._k) != n:  # linhas apagadas: as colunas são compactadas, na ordem
            linhas = [r for r, x in enumerate(self._k) if x is not _MORTO]
            novo = {r: j for j, r in enumerate(linhas)}
            self._fora = {novo[r]: v for r, v in self._fora.items()}
            self._k = [self._k[r] for r in linhas]
            self._col_compactar(linhas)
        self._t = array("i", [_VAZIO]) * cap
        self._m = cap - 1
        t = self._t
        for r, k in enumerate(self._k):
            t[self._livre(k)] = r
        self._usados = n

    def _valor(self, r):
        if self._fora:
            v = self._fora.get(r, _VAGO)
            if v is not _VAGO:
                return v
        return self._ler(r)

    def _gravar(self, r, v):
        if self._por(r, v):
            if self._fora:
                self._fora.pop(r, None)
        else:
            self._fora[r] = v

    # ----- interface do dicionário -----
    def __len__(self):
        return self._vivos

    def __contains__(self, k):
        return self._slot(k) >= 0

    def __getitem__(self, k):
        i = self._slot(k)
        if i < 0:
            raise KeyError(k)
        return self._valor(self._t[i])

    def get(self, k, d=None):
        i = self._slot(k)
        return d if i < 0 else self._valor(self._t[i])

    def __setitem__(self, k, v):
        i = self._slot(k)
        if i >= 0:
            self._gravar(self._t[i], v)
            return
        if (self._usados + 1) * 3 > len(self._t) * 2:
            self._refazer()
        i = self._livre(k)
        if self._t[i] == _VAZIO:
            self._usados += 1
        r = len(self._k)
        self._k.append(k)
        self._novo()
        self._t[i] = r
        self._vivos += 1
        self._gravar(r, v)

    def __delitem__(self, k):
        i = self._slot(k)
        if i < 0:
            raise KeyError(k)
        r = self._t[i]
        self._t[i] = _APAGADO
        self._k[r] = _MORTO
        if self._fora:
            self._fora.pop(r, None)
        self._vivos -= 1
        if not self._vivos:
            self._limpar()

    def setdefault(self, k, d=None):
        i = self._slot(k)
        if i >= 0:
            return self._valor(self._t[i])
        self[k] = d
        return d

    def pop(self, k, *d):
        i = self._slot(k)
        if i < 0:
            if d:
                return d[0]
            raise KeyError(k)
        v = self._valor(self._t[i])
        del self[k]
        return v

    def popitem(self):
        for r in range(len(self._k) - 1, -1, -1):
            k = self._k[r]
            if k is not _MORTO:
                v = self._valor(r)
                del self[k]
                return k, v
        raise KeyError("popitem(): dictionary is empty")

    def __iter__(self):
        return (k for k in self._k if k is not _MORTO)

    def __reversed__(self):
        return (k for k in reversed(self._k) if k is not _MORTO)

    def _itens(self):
        for r, k in enumerate(self._k):
            if k is not _MORTO:
                yield k, self._valor(r)

    def keys(self):
        return KeysView(self)

    def items(self):
        return _Itens(self)

    def values(self):
        return _Valores(self)

    def update(self, *a, **kw):
        if len(a) > 1:
            raise TypeError("update esperava no máximo 1 argumento")
        if a:
            m = a[0]
            if isinstance(m, _Compacto):
                pares = m._itens()
            elif hasattr(m, "keys"):
                pares = ((k, m[k]) for k in m.keys())
            else:
                pares = m
            if m is self:
                pares = list(pares)
            for k, v in pares:
                self[k] = v
        for k, v in kw.items():
            self[k] = v

    def __ior__(self, o):
        self.update(o)
        return self

    def __or__(self, o):
        if not isinstance(o, Mapping):
            return NotImplemented
        n = self.copy()
        n.update(o)
        return n

    def clear(self):
        self._limpar()

    def copy(self):
        # as colunas (`array`/`bytearray`) são copiadas: o estado do `__reduce__` as reaproveita (o pickle as serializa
        # e não precisa de cópia), e a cópia rasa que as dividisse mudaria o original ao ser alterada
        f, (cls, ks, col, fora) = self.__reduce__()
        return f(cls, ks, tuple(c[:] if isinstance(c, (array, bytearray)) else c for c in col), fora)

    __copy__ = copy

    def __eq__(self, o):
        if not isinstance(o, Mapping):
            return NotImplemented
        if len(o) != len(self):
            return False
        for k, v in self._itens():
            x = o.get(k, _VAGO)
            if x is _VAGO or not (x is v or x == v):
                return False
        return True

    def __ne__(self, o):
        r = self.__eq__(o)
        return r if r is NotImplemented else not r

    __hash__ = None

    def __repr__(self):
        return "%s(%r)" % (type(self).__name__, dict(self._itens()))

    def __reduce__(self):
        if len(self._k) != self._vivos:
            self._refazer()
        return _restaurar, (type(self), self._k, self._col_estado(), self._fora)

    def __reduce_ex__(self, protocolo):
        return self.__reduce__()


def _restaurar(cls, ks, col, fora):
    o = cls.__new__(cls)
    dict.__init__(o)
    o._limpar()
    o._k = list(ks)
    o._vivos = len(o._k)
    o._fora = dict(fora)
    o._col_restaurar(col)
    o._refazer()
    return o


class DePara(_Compacto):
    """existente[tabela]: {chave: (id_destino, hash_linha, hash_destino, regra_recusa, gravidade_recusa)}.

    Carga-m M6 (decisão 89): a linha recusada em cascata (`pai_pendente`, sem destino: id e resumo do destino nulos) é
    LEVE: só a regra e a gravidade (índice de 2 B) e a marca de leve, sem id, resumo da linha nem do destino (~25 B
    por filha com a chave e a tabela de espalhamento, contra ~80 B). O resumo da linha dela volta como `RESUMO_LEVE`
    (16 B zero): a base de controle (conector_origem) tem o resumo verdadeiro, gravado por linha no `_registrar`, e a
    execução seguinte o relê de lá (e o guarda leve de novo). M6b: quem revê a linha leve (`e_leve`) a trata como a
    mesma recusa em cascata (reemite a regra, conta como igual), nunca como alterada. As colunas completas (id, resumos) ficam num índice à parte
    (`_ix`, -1 na leve)."""
    __slots__ = ("_id", "_h", "_hd", "_rg", "_ix", "_pares", "_ipar")

    def _col_limpar(self):
        self._id, self._h, self._hd, self._rg = array("q"), bytearray(), bytearray(), array("H")
        self._ix = array("i")
        self._pares, self._ipar = [(None, None)], {(None, None): 0}

    def _novo(self):
        self._rg.append(0)
        self._ix.append(-1)

    def _cheia(self, r):
        j = self._ix[r]
        if j < 0:
            j = self._ix[r] = len(self._id)
            self._id.append(0)
            self._h.extend(b"\0" * _W_H)
            self._hd.extend(b"\0" * _W_HD)
        return j

    def _por(self, r, v):
        if type(v) is not tuple or len(v) != 5:
            return False
        i, h, hd, re, g = v
        if not (i is None or (type(i) is int and _NULO < i < (1 << 63))):
            return False
        if type(h) is not bytes or len(h) != _W_H:
            return False
        if hd is not None and (type(hd) is not bytes or len(hd) != _W_HD):
            return False
        if not ((re is None or type(re) is str) and (g is None or type(g) is str)):
            return False
        c = self._ipar.get((re, g))
        if c is None:  # texto igual a um já guardado devolve o guardado (igual por valor)
            if len(self._pares) >= 0x3FFF:
                return False
            c = self._ipar[(re, g)] = len(self._pares)
            self._pares.append((re, g))
        if i is None and hd is None and re == LEVE_REGRA:  # M6: a filha da cascata, sem colunas completas
            self._ix[r] = -1  # a linha completa anterior (se havia) sai na próxima compactação
            self._rg[r] = c | _LEVE_FLAG
            return True
        j = self._cheia(r)
        self._id[j] = _NULO if i is None else i
        self._h[j * _W_H:(j + 1) * _W_H] = h
        if hd is None:
            self._rg[r] = c
        else:
            self._hd[j * _W_HD:(j + 1) * _W_HD] = hd
            self._rg[r] = c | _HD_FLAG
        return True

    def _ler(self, r):
        f = self._rg[r]
        re, g = self._pares[f & 0x3FFF]
        if f & _LEVE_FLAG:
            return (None, RESUMO_LEVE, None, re, g)
        j = self._ix[r]
        i = self._id[j]
        return (None if i == _NULO else i, bytes(self._h[j * _W_H:(j + 1) * _W_H]),
                bytes(self._hd[j * _W_HD:(j + 1) * _W_HD]) if f & _HD_FLAG else None, re, g)

    def _col_compactar(self, linhas):
        h, hd, ids, ix = self._h, self._hd, self._id, self._ix
        cheias = [ix[r] for r in linhas if ix[r] >= 0 and not self._rg[r] & _LEVE_FLAG]
        self._id = array("q", (ids[j] for j in cheias))
        self._h = bytearray().join(h[j * _W_H:(j + 1) * _W_H] for j in cheias)
        self._hd = bytearray().join(hd[j * _W_HD:(j + 1) * _W_HD] for j in cheias)
        novo, n = array("i"), 0
        for r in linhas:
            if ix[r] >= 0 and not self._rg[r] & _LEVE_FLAG:
                novo.append(n)
                n += 1
            else:
                novo.append(-1)
        self._rg = array("H", (self._rg[r] for r in linhas))
        self._ix = novo

    def _col_estado(self):
        return self._id, self._h, self._hd, self._rg, self._pares, self._ix

    def _col_restaurar(self, est):
        if len(est) == 5:  # estado de antes da M6 (uma linha completa por linha, na ordem)
            self._id, self._h, self._hd, self._rg, pares = est
            self._ix = array("i", range(len(self._id)))
        else:
            self._id, self._h, self._hd, self._rg, pares, self._ix = est
        self._pares = list(pares)
        self._ipar = {p: j for j, p in enumerate(self._pares)}


class ResumoOrigem(_Compacto):
    """origem[entidade]: {chave: resumo hex da linha}; o hex de 64 caracteres fica em 32 B."""
    __slots__ = ("_v",)

    def _col_limpar(self):
        self._v = bytearray()

    def _novo(self):
        self._v.extend(b"\0" * _W_O)

    def _por(self, r, v):
        if type(v) is not str or len(v) != 2 * _W_O:
            return False
        try:
            b = bytes.fromhex(v)
        except ValueError:
            return False
        if b.hex() != v:
            return False
        self._v[r * _W_O:(r + 1) * _W_O] = b
        return True

    def _ler(self, r):
        return self._v[r * _W_O:(r + 1) * _W_O].hex()

    def _col_compactar(self, linhas):
        v = self._v
        self._v = bytearray().join(v[r * _W_O:(r + 1) * _W_O] for r in linhas)

    def _col_estado(self):
        return (self._v,)

    def _col_restaurar(self, est):
        self._v = est[0]
