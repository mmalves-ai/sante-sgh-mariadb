"""D7 (carga-memoria): de-para de pai gigante resolvido por bloco, sem ler a tabela inteira.

No gravador, o de-para de um pai com CONECTOR_DEPARA_BLOCO_MIN entradas ou mais no conector_origem (padrão 10.000.000)
não é relido inteiro: `DeParaBloco` responde chave a chave pelo banco (consulta por lote de até 5 mil chaves, pelo
índice único `uq_conector_origem_chave`), com um LRU limitado em MB (CONECTOR_DEPARA_LRU_MB, padrão 256) que guarda
também as ausências. O laço das linhas junta antes as chaves do bloco (`prefetch`), para não virar uma consulta por
linha.

Coerência com o dicionário inteiro (`DePara` lido em fluxo):
- `in`, `get`, `[]`: a mesma resposta (o banco, pela mesma conexão, é o que a leitura inteira leria);
- gravação (`[k] = v`, `del`, `pop`, `setdefault`): fica em `_loc` / `_fora`, por cima do banco, nunca sai do LRU;
- `len`: COUNT no banco, corrigido pelas gravações locais que o banco não tem (sem ler a tabela);
- `bool`: verdadeiro (o banco tem ao menos o mínimo de entradas);
- iteração, `keys`, `items`, `values`, `copy`, `==`, pickle: leem a tabela inteira uma vez (`_cheio`) e daí em diante
  tudo vai ao dicionário inteiro, como antes. Os chamadores que iteram (normalizar, somar na adoção, contar as
  recusadas da tabela em curso) são raros e não acontecem no pai de uma filha comum.
"""
import os
from collections import OrderedDict

from .depara_compacto import DePara

LOTE = 5000
_AUSENTE = object()
_POR_ENTRADA = 360  # bytes por entrada do LRU (nó do OrderedDict, chave, tupla, hashes), medido por tracemalloc
ROTULO = ["-"]  # D10 (rastro): a tabela em curso que pediu (ou "fase2")


def _rastro(tab, pedidas, achadas, tipo="lote"):
    """Teste (CONECTOR_D7_RASTRO=<arquivo>): uma linha por consulta ao banco, só tabelas e contagens (pai, chaves
    pedidas, achadas, tabela em curso, tipo); `pedidas` = -1 marca a leitura inteira (`_encher`). E2: o tipo separa a
    consulta em lote (`lote`, o prefetch do bloco) da pontual (`pontual`, a chave que o prefetch não trouxe) e da
    conferência do `len` (`len`): toda ida ao banco entra na contagem."""
    p = os.environ.get("CONECTOR_D7_RASTRO")
    if p:
        with open(p, "a") as f:
            f.write("%s %d %d %s %s\n" % (tab, pedidas, achadas, ROTULO[0], tipo))


PADRAO_MINIMO = 10_000_000  # S15-P: só o pai gigante (desenho do E2)


def minimo():
    """Entradas a partir das quais o pai vai por bloco (0 desliga). Até a s14 o padrão era DESLIGADO (30/11, revisão
    E4): o ganho de memória a 5 M ou mais não foi medido (a medida prendia a foto do teste, ~15 GB), e a regra D11 só
    liga com a prova. Com CONECTOR_DEPARA_BLOCO_MIN=10000000 vale o desenho do E2 (29/11): só o pai gigante (na
    ProntoCardio, a TBCABTRILHA, 32,9 M, lida pela TBLANTRILHASGH; o de-para inteiro dela custa ~11,8 GB no gravador).
    A 1 M (D11) o LRU de 256 MB guardava ~75% do pai e não havia ganho. As duas garantias da revisão D11: o bloco só vale
    com o pai CONCLUÍDO nesta execução (`carga._pai_concluido`: a leitura viva é uma foto estável) e sem consulta
    pontual escondida no caminho com passos (`_d7_coletar` até o ponto fixo; toda ida ao banco contada aqui).

    S15-P (14/12): o padrão passa a PADRAO_MINIMO (10.000.000) no código. O ensaio do zero 111 rodou sem a variável
    no ambiente do serviço e o gravador chegou a 27,6 GiB na leitura da TBLANTRILHASGH (o de-para
    inteiro da TBCABTRILHA).
    Variável ausente, vazia ou inválida: o padrão; "0" explícito continua desligando."""
    valor = (os.environ.get("CONECTOR_DEPARA_BLOCO_MIN") or "").strip()
    if not valor:
        return PADRAO_MINIMO
    try:
        return max(0, int(valor))
    except ValueError:
        return PADRAO_MINIMO


def lru_mb():
    try:
        return max(1, int(os.environ.get("CONECTOR_DEPARA_LRU_MB") or 256))
    except ValueError:
        return 256


class DeParaBloco(DePara):
    """existente[pai] no gravador, para pai gigante. `ler(chaves)` -> [(chave, valor)] do banco;
    `tudo()` -> DePara inteiro; `contar()` -> COUNT do banco."""
    __slots__ = ("tab", "ler", "tudo", "contar", "_lru", "_lru_b", "_lim_b", "_loc", "_apag", "_cheio", "consultas",
                 "lidas", "_coleta")

    def __init__(self, tab, ler, tudo, contar, mb=None):
        super().__init__()
        self.tab, self.ler, self.tudo, self.contar = tab, ler, tudo, contar
        self._lru, self._lru_b, self._lim_b = OrderedDict(), 0, (mb or lru_mb()) * 1024 * 1024
        self._loc, self._apag, self._cheio = DePara(), set(), None
        self.consultas = self.lidas = 0
        self._coleta = None  # D10: lista = modo coleta (a chave que faltaria é anotada, sem ir ao banco)

    # ----- banco + LRU -----
    def _guardar(self, k, v):
        lru = self._lru
        if k in lru:
            lru.move_to_end(k)
            lru[k] = v
            return
        lru[k] = v
        self._lru_b += _POR_ENTRADA + len(k)
        while self._lru_b > self._lim_b and lru:
            kk, _ = lru.popitem(last=False)
            self._lru_b -= _POR_ENTRADA + len(kk)

    def _esquecer(self, k):
        if self._lru.pop(k, None) is not None:
            self._lru_b -= _POR_ENTRADA + len(k)

    def prefetch(self, chaves):
        """Lê do banco, em lotes de LOTE, as chaves que ainda não estão no LRU nem gravadas aqui."""
        if self._cheio is not None:
            return
        lru, loc, fora = self._lru, self._loc, self._apag
        # E2: a chave do bloco que já está no LRU é renovada (vai ao fim): sem isso, com o pai maior que o LRU, as
        # chaves novas deste lote (e do seguinte, no mesmo bloco) despejavam a antiga antes de a linha usá-la, e ela
        # voltava pontual (EXE_F3 a 1 M com LRU de 256 MB: 3.562 consultas pontuais, ~18 por bloco)
        faltam = []
        for k in dict.fromkeys(chaves):
            if k in lru:
                lru.move_to_end(k)
            elif k not in fora and not DePara.__contains__(loc, k):
                faltam.append(k)
        for i in range(0, len(faltam), LOTE):
            parte = faltam[i:i + LOTE]
            achou = dict(self.ler(parte))
            self.consultas += 1
            self.lidas += len(parte)
            _rastro(self.tab, len(parte), len(achou))
            for k in parte:
                self._guardar(k, achou.get(k, _AUSENTE))

    def _base(self, k):
        """Valor do banco (pelo LRU) ou _AUSENTE."""
        lru = self._lru
        v = lru.get(k, None)
        if v is None and self._coleta is not None:
            self._coleta.append(k)
            return _AUSENTE
        if v is None:  # E2: a chave que o prefetch do bloco não trouxe: uma consulta, contada como pontual
            achou = dict(self.ler([k]))
            self.consultas += 1
            self.lidas += 1
            _rastro(self.tab, 1, len(achou), "pontual")
            v = achou.get(k, _AUSENTE)
            self._guardar(k, v)
        else:
            lru.move_to_end(k)
        return v

    def _valor_de(self, k):
        if k in self._apag:
            return _AUSENTE
        v = DePara.get(self._loc, k, _AUSENTE)
        return v if v is not _AUSENTE else self._base(k)

    def _encher(self):
        if self._cheio is None:
            d = self.tudo()
            _rastro(self.tab, -1, len(d))
            for k in self._apag:
                d.pop(k, None)
            for k, v in DePara._itens(self._loc):
                d[k] = v
            self._cheio = d
            self._lru.clear()
            self._lru_b, self._loc, self._apag = 0, DePara(), set()
        return self._cheio

    # ----- interface do dicionário -----
    def __contains__(self, k):
        if self._cheio is not None:
            return k in self._cheio
        return self._valor_de(k) is not _AUSENTE

    def __getitem__(self, k):
        if self._cheio is not None:
            return self._cheio[k]
        v = self._valor_de(k)
        if v is _AUSENTE:
            raise KeyError(k)
        return v

    def get(self, k, d=None):
        if self._cheio is not None:
            return self._cheio.get(k, d)
        v = self._valor_de(k)
        return d if v is _AUSENTE else v

    def __setitem__(self, k, v):
        if self._cheio is not None:
            self._cheio[k] = v
            return
        self._apag.discard(k)
        self._esquecer(k)
        self._loc[k] = v

    def __delitem__(self, k):
        if self._cheio is not None:
            del self._cheio[k]
            return
        if self._valor_de(k) is _AUSENTE:
            raise KeyError(k)
        self._loc.pop(k, None)
        self._esquecer(k)
        self._apag.add(k)

    def setdefault(self, k, d=None):
        v = self.get(k, _AUSENTE)
        if v is _AUSENTE:
            self[k] = d
            return d
        return v

    def pop(self, k, *d):
        v = self.get(k, _AUSENTE)
        if v is _AUSENTE:
            if d:
                return d[0]
            raise KeyError(k)
        del self[k]
        return v

    def __len__(self):
        if self._cheio is not None:
            return len(self._cheio)
        n = self.contar()
        ks = list(self._loc) + list(self._apag)
        no_banco = set()
        for i in range(0, len(ks), LOTE):
            ach = [k for k, _v in self.ler(ks[i:i + LOTE])]
            self.consultas += 1
            _rastro(self.tab, len(ks[i:i + LOTE]), len(ach), "len")
            no_banco.update(ach)
        return n + sum(1 for k in self._loc if k not in no_banco) - sum(1 for k in self._apag if k in no_banco)

    def __bool__(self):
        return True if self._cheio is None else bool(self._cheio)

    def __iter__(self):
        return iter(self._encher())

    def __reversed__(self):
        return reversed(self._encher())

    def _itens(self):
        return self._encher()._itens()

    def keys(self):
        return self._encher().keys()

    def items(self):
        return self._encher().items()

    def values(self):
        return self._encher().values()

    def popitem(self):
        return self._encher().popitem()

    def clear(self):
        self._cheio = DePara()
        self._lru.clear()
        self._lru_b, self._loc, self._apag = 0, DePara(), set()

    def copy(self):
        return self._encher().copy()

    __copy__ = copy

    def __eq__(self, o):
        return self._encher().__eq__(o)

    def __ne__(self, o):
        return self._encher().__ne__(o)

    __hash__ = None

    def __repr__(self):
        return "DeParaBloco(%r)" % self.tab

    def __reduce__(self):
        return self._encher().__reduce__()

    def __reduce_ex__(self, protocolo):
        return self.__reduce__()
