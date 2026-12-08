"""Pré-conferência (rodada L0): a "cebola" inteira de cada tabela da cauda ANTES de corrigir (só contagens).

`tools/obra/pre-conferencia.sh --ref ensaio_pc8 --rascunho l0pc --limite 50000` (container do conector, rede interna).

1. Alvo: as tabelas do plano do motor (`carga_mapa.planejar`) com recusa no controle de referência
   (`conector_resumo_tabela.recusadas > 0`) ou ainda não concluídas por ele (sem `conector_resumo_tabela`).
2. Rascunho novo e descartável: `cliente_<rascunho>` e `conector_ctl_<rascunho>`.
   - destino de tabela alvo: cópia do DDL real da referência SEM CHECK, NOT NULL e FK, e com o UNIQUE trocado por
     índice comum (a busca da colisão continua indexada), mais as linhas já gravadas na referência;
   - as demais tabelas do cliente: VIEW `SQL SECURITY INVOKER` sobre a referência (leitura do catálogo e dos pais);
   - controle: o de-para (`conector_origem`) da referência copiado para as tabelas do fecho do alvo, então os pais
     resolvem para os ids da referência, como no motor.
   O motor roda com uma conta própria e descartável que só tem SELECT fora do rascunho: nada é gravado na referência
   (a escrita por uma VIEW sobre ela é recusada pelo privilégio).
3. Conversão: `carga_mapa.CargaMapa` (o mesmo caminho de valores do motor), uma tabela por vez, 1 gravador, com
   CONECTOR_REPROCESSAR_RECUSADAS=1 (a recusada da referência volta a ser tentada). Tabela com mais linhas que
   `--limite`: amostra 1 a cada k tirada NO SERVIDOR Firebird e lida uma vez só (U-l0: `MOD(coluna, k) = 0` na coluna
   inteira da chave de maior cardinalidade, aceita só se as linhas lidas ficam entre metade e o dobro de total/k; senão
   blocos FIRST/SKIP espalhados, na ordem da chave), fração REAL (lidas/origem) e método impressos. As leituras de pai (coluna do pai,
   chave alternativa inteira, chave zero) vão só pelos inteiros que a amostra cita (`IN` em lotes; o passo seguinte da
   referência encadeada soma os valores do pai lido).
4. Avaliação por SQL de cada restrição do DDL real (information_schema da referência) nas linhas novas do rascunho:
   NOT NULL, CHECK, UNIQUE (contra todas as linhas, inclusive as da referência) e FK (pai só amostrado ou não
   carregado na referência: "nao_avaliavel"). As linhas que o próprio motor recusou antes do INSERT entram como
   `motor:<regra>`.
   Metadados que o motor lê do information_schema (nulidade, índices únicos) vêm do DDL REAL da referência, então a
   linha que o motor recusa antes do INSERT (nulidade, colisão) aparece como `motor:<regra>`, a camada de fora.
5. Classe: (a) dado ausente na origem, provado pela coluna-fonte do mapa nula, vazia ou sentinela em TODAS as linhas
   que violam (marcada na leitura, chave nunca impressa); (b) cascata (`pai_*`) com o pai numa raiz (a) ou (c), ou com
   recusa na referência (cascata sem raiz é achado: `b_sem_raiz`); (c) o resto.
6. Reclassificação (L0b): NOT NULL de coluna com FK cujo pai é produzido por origem amostrada -> `b_amostra`, só nas
   linhas com a fonte presente na origem (a FK nula na própria origem segue c); as demais NOT NULL da c seguem c com a
   subclasse (`reclassificar`).
Saída: TSV (tabela, destino, restrição, violações, linhas avaliadas, classe, prova, subclasse), JSON e .md com as somas
por classe e subclasse. O rascunho e a
conta são apagados no fim (também na falha). Regra 5: só nomes, contagens e regras.
"""
import argparse
import datetime
import decimal
import json
import os
import re
import secrets
import sys
import time
import traceback

from . import banco, carga, carga_mapa, controle, mapa, origem
from .leitor import _q as _fbq

CONTA = "sscon_l0_preconf"
REGRA_AUSENTE = re.compile(r"ausente|obrigatori|vazi|sem_valor|nulo")


# ----- funções puras (testadas em testes/test_pre_conferencia.py) -----
def despir_ddl(create, nome):
    """CREATE TABLE da referência -> CREATE TABLE `nome` sem CHECK, NOT NULL e FK; UNIQUE vira índice comum."""
    linhas = create.split("\n")
    saida = []
    for ln in linhas[1:]:
        s = ln.strip()
        if s.startswith("CONSTRAINT ") or s.startswith("FOREIGN KEY") or s.startswith("CHECK ("):
            continue  # CHECK e FK de tabela
        ln = re.sub(r"\s+CHECK \(json_valid\(`[^`]+`\)\)", "", ln)  # CHECK de coluna (JSON)
        ln = ln.replace(" NOT NULL", "")
        ln = re.sub(r"^(\s*)UNIQUE KEY ", r"\1KEY ", ln)
        saida.append(ln)
    corpo = [x for x in saida if not x.startswith(")")]
    fim = [x for x in saida if x.startswith(")")]
    if corpo:
        corpo[-1] = corpo[-1].rstrip().rstrip(",")
    return "CREATE TABLE `%s` (\n%s\n%s" % (nome, "\n".join(corpo), "\n".join(fim))


def ausente(v):
    """Valor ausente na origem: nulo, texto/bytes vazio ou só brancos, ou data sentinela."""
    if v is None:
        return True
    if isinstance(v, (bytes, bytearray)):
        return not bytes(v).strip(b" \x00\t\r\n")
    if isinstance(v, str):
        return not v.strip()
    if isinstance(v, (datetime.date, datetime.datetime)):
        return carga_mapa._data_sentinela(v)
    return False


def classificar(restricao, violacoes, com_fonte_ausente, sem_fonte, raiz_pai, pai_nao_avaliavel):
    """(classe, prova) de uma (tabela, restrição) com violação."""
    if pai_nao_avaliavel:
        return "nao_avaliavel", "pai sem carga completa na referência (só amostrado ou não carregado)"
    if restricao.startswith("motor:pai_"):
        if raiz_pai:
            return "b", "cascata: pai %s com raiz" % raiz_pai
        return "b_sem_raiz", "cascata sem raiz (achado)"
    nn = restricao.startswith("not_null:") or (restricao.startswith("motor:") and REGRA_AUSENTE.search(restricao))
    if nn and not sem_fonte and violacoes and com_fonte_ausente == violacoes:
        return "a", "fonte ausente (nula, vazia ou sentinela) em %d de %d linhas que violam" % (
            com_fonte_ausente, violacoes)
    if nn and sem_fonte:
        return "c", "sem coluna-fonte direta no mapa"
    if nn:
        return "c", "fonte ausente em %d de %d linhas que violam" % (com_fonte_ausente, violacoes)
    return "c", "valor presente fora da restrição (domínio, unicidade ou referência)"


def valores_int(linha):
    """Inteiros citados por uma linha (inteiro, decimal ou texto só de dígitos): o filtro das leituras de pai."""
    s = set()
    for v in linha:
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, int):
            s.add(v)
        elif isinstance(v, (float, decimal.Decimal)):
            if v == v and v not in (float("inf"), float("-inf")) and v == int(v):
                s.add(int(v))
        elif isinstance(v, (str, bytes, bytearray)):
            x = v.decode("latin-1") if isinstance(v, (bytes, bytearray)) else v
            x = x.strip()
            if x and len(x) <= 18 and (x.isdigit() or (x[0] == "-" and x[1:].isdigit())):
                s.add(int(x))
    return s


LIMITES_INT = {7: 1 << 15, 8: 1 << 31, 16: 1 << 63}


def sql_mod(sel, tab, col, passo, ordem=()):
    """Linhas com MOD(col, passo) = 0, na ordem da chave (a do laço do motor)."""
    o = " ORDER BY %s" % ", ".join(ordem) if ordem else ""
    return "SELECT %s FROM %s WHERE MOD(%s, %d) = 0%s" % (sel, tab, col, int(passo), o)


def blocos_first_skip(total, passo, max_blocos=10):
    """Tabela sem coluna inteira útil na chave: [(FIRST, SKIP)] espalhados pela tabela, somando ~total/passo linhas
    (o SKIP corre no servidor, sem trazer a linha). Sempre `max_blocos` blocos (ou um por linha do alvo, se menor):
    alvo pequeno também sai espalhado, nunca um bloco só do início da tabela."""
    alvo = -(-int(total) // max(1, int(passo)))
    if alvo <= 0:
        return []
    n = max(1, min(max_blocos, alvo))
    first, intervalo = -(-alvo // n), int(total) // n
    return [(first, i * intervalo) for i in range(n)]


def fracao_ok(lidas, total, passo):
    """A amostra entregou a fração prometida (1/passo de `total`) dentro de metade a o dobro?"""
    alvo = -(-int(total) // max(1, int(passo)))
    return alvo // 2 <= lidas <= 2 * alvo


class _LeitorAmostra:
    """Leitor do servidor com a amostra da tabela alvo tirada NO SERVIDOR (L0b), lida UMA vez (U-l0): a mesma lista
    dá os valores do filtro dos pais e é servida ao laço do motor (faixas/ler_faixa ou ler_tudo, uma vez). Fora dela,
    delega ao leitor."""

    def __init__(self, lt, total=0):
        self._lt, self.total, self.passo = lt, total, 1
        self.servida = None   # (tabela, nomes, linhas): a amostra já lida, entregue à próxima leitura da tabela

    def __getattr__(self, n):
        return getattr(self._lt, n)

    def _ler(self, sql, args=()):
        def linhas():
            with self._lt._cur() as c:
                c.execute(sql, args)
                yield from c
        return linhas()

    def _servir(self, tabela):
        if self.servida and self.servida[0] == tabela:
            _t, nomes, ls = self.servida
            self.servida = None  # uma vez: leitura aninhada da própria tabela (pai de si) é a do leitor
            return nomes, iter(ls)
        return None

    def faixas(self, tabela, pk, bloco=10000):
        if self.servida and self.servida[0] == tabela:
            return iter([(None, None)])  # uma faixa só: a amostra inteira
        return self._lt.faixas(tabela, pk, bloco)

    def ler_faixa(self, tabela, pk, inicio, fim, colunas=None):
        return self._servir(tabela) or self._lt.ler_faixa(tabela, pk, inicio, fim, colunas=colunas)

    def ler_tudo(self, tabela, colunas=None):
        return self._servir(tabela) or self._lt.ler_tudo(tabela, colunas=colunas)

    def _first_skip(self, tabela, sel, ordem):
        o = " ORDER BY %s" % ", ".join(ordem) if ordem else ""
        ls = []
        for f, s in blocos_first_skip(self.total, self.passo):
            ls.extend(self._ler("SELECT FIRST %d SKIP %d %s FROM %s%s" % (f, s, sel, _fbq(tabela), o)))
        return ls

    def amostra(self, tabela, chave, colunas=None):
        """(nomes, linhas, método): 1 a cada `passo`, lida uma vez. MOD na coluna inteira da chave de MAIOR
        cardinalidade (posta à prova: as linhas lidas têm de ficar entre metade e o dobro de total/passo; a leitura
        para no dobro); sem coluna que passe, blocos FIRST/SKIP na ordem da chave. Com mais de uma coluna inteira, a
        cardinalidade é medida nos blocos FIRST/SKIP (que viram o recurso, sem ler de novo)."""
        nomes, sel = self._lt._select(tabela, colunas)
        if self.passo <= 1:
            return nomes, list(self._ler("SELECT %s FROM %s" % (sel, _fbq(tabela)))), "inteira"
        tipos = {c["nome"]: c["codigo_tipo"] for c in self._lt.colunas(tabela)}
        ordem = [_fbq(c) for c in chave or []]
        cands = [c for c in chave or [] if tipos.get(c) in carga_mapa.TIPOS_INT]
        recurso = None
        if len(cands) > 1:
            recurso = self._first_skip(tabela, sel, ordem)
            card = {c: len({x[nomes.index(c)] for x in recurso}) if c in nomes else 0 for c in cands}
            cands.sort(key=lambda c: -card[c])  # estável: empate fica na ordem da chave
        alvo = -(-int(self.total) // self.passo)
        for col in cands:
            ls, it = [], self._ler(sql_mod(sel, _fbq(tabela), _fbq(col), self.passo, ordem))
            for x in it:
                ls.append(x)
                if len(ls) > 2 * alvo:
                    break
            it.close()
            if fracao_ok(len(ls), self.total, self.passo):
                return nomes, ls, "MOD(%s)" % col
        if recurso is None:
            recurso = self._first_skip(tabela, sel, ordem)
        return nomes, recurso, "FIRST/SKIP"

    def ler_por_valores(self, tabela, coluna, valores, colunas=None, lote=1000):
        """Linhas de `tabela` com `coluna` (inteira) IN valores, em lotes (pai lido só pelo que a amostra cita)."""
        nomes, sel = self._lt._select(tabela, colunas)
        if isinstance(coluna, tuple):  # PAR-A2 (3): combinação exata de colunas (parcelas do motor), em blocos
            um = "(%s)" % " AND ".join("%s = ?" % _fbq(c) for c in coluna)
            ts, passo = sorted(set(valores)), max(1, lote // len(coluna))

            def combinacoes():
                for i in range(0, len(ts), passo):
                    parte = ts[i:i + passo]
                    yield from self._ler("SELECT %s FROM %s WHERE %s" % (sel, _fbq(tabela), " OR ".join(
                        [um] * len(parte))), tuple(x for t in parte for x in t))
            return nomes, combinacoes()
        tipo = next(c["codigo_tipo"] for c in self._lt.colunas(tabela) if c["nome"] == coluna)
        lim = LIMITES_INT.get(tipo, 1 << 63)
        vs = sorted(v for v in valores if -lim <= v < lim)

        def linhas():
            for i in range(0, len(vs), lote):
                parte = vs[i:i + lote]
                yield from self._ler("SELECT %s FROM %s WHERE %s IN (%s)" % (
                    sel, _fbq(tabela), _fbq(coluna), ", ".join("?" * len(parte))), tuple(parte))
        return nomes, linhas()


def fks_do_ddl(cons):
    """{(destino, coluna): tabela pai} das FKs do DDL real (saída de `_ddl_ref`)."""
    r = {}
    for t, lista in cons.items():
        for _nome, x in lista:
            if x[0] == "fk":
                for col, _pc in x[2]:
                    r[(t, col)] = x[1]
    return r


def reclassificar(linhas, tabelas, fks, fonte=None):
    """L0b (classificação que o orquestrador fez à mão): NOT NULL de coluna com FK cujo pai é produzido por origem
    AMOSTRADA nesta pré-conferência -> `b_amostra` (o pai fora da amostra não existe no rascunho: artefato), MAS só as
    linhas cuja coluna-fonte veio PRESENTE da origem (U-l0): as que vieram nulas, vazias ou sentinela na própria
    origem (`fonte[(tabela, destino, restrição)] = (com fonte ausente, sem fonte)`, marcada na leitura) são c reais
    (`c_fk_nula_na_origem`) e a linha se divide; sem coluna-fonte direta não há prova, e fica c
    (`c_pai_amostrado_sem_fonte`). As demais NOT NULL da classe c continuam c, com a subclasse (8ª coluna):
    c_pai_recusado (pai com violação aqui), c_pai_na_cauda, c_fk_pai_fora_da_cauda, c_not_null_sem_fk. Devolve as
    linhas (listas) com a coluna nova."""
    fonte = fonte or {}
    prod = {}
    for o, v in tabelas.items():
        for de in (v.get("avaliadas") or {}):
            prod.setdefault(de, set()).add(o)
    viol = {}
    for ln in linhas:
        viol[ln[1]] = viol.get(ln[1], 0) + max(0, int(ln[3]))
    saida = []
    for ln in linhas:
        ln = list(ln)[:7]
        sub = ""
        if ln[5] == "c" and str(ln[2]).startswith("not_null:"):
            pai = fks.get((ln[1], ln[2].split(":", 1)[1]))
            if pai and prod.get(pai):
                am = sorted(o for o in prod[pai] if (tabelas[o].get("passo") or 1) > 1)
                n = int(ln[3])
                com, sem = fonte.get((ln[0], ln[1], ln[2]), (0, True))
                if am and n > 0 and sem:
                    sub = "c_pai_amostrado_sem_fonte"
                elif am and n > 0:
                    real = min(max(0, int(com)), n)
                    if real:
                        saida.append(ln[:3] + [real] + ln[4:5] + [
                            "c", "FK nula, vazia ou sentinela na própria origem em %d de %d linhas que violam"
                            % (real, n), "c_fk_nula_na_origem"])
                    if real == n:
                        continue
                    ln[3], ln[5], sub = n - real, "b_amostra", "b_amostra"
                    ln[6] = "pai %s produzido por origem amostrada (%s): filho com a fonte presente sem o pai fora " \
                            "da amostra" % (pai, ", ".join("%s %s" % (o, tabelas[o].get("fracao_real") or
                                                                       tabelas[o].get("fracao", "")) for o in am))
                else:
                    sub = "c_pai_recusado" if viol.get(pai) else "c_pai_na_cauda"
            else:
                sub = "c_fk_pai_fora_da_cauda" if pai else "c_not_null_sem_fk"
        saida.append(ln + [sub])
    return saida


def somas(linhas, idx):
    tot = {}
    for ln in linhas:
        if ln[idx]:
            x = tot.setdefault(ln[idx], [0, 0])
            x[0] += 1
            x[1] += max(0, int(ln[3]))
    return dict(sorted(tot.items()))


def resumo_md(resumo, linhas):
    """Saída .md: somas por classe e por subclasse (só nomes e contagens)."""
    out = ["# Pré-conferência %s (limite %s)" % (resumo.get("ref"), resumo.get("limite")), "",
           "Tabelas: %d; amostradas: %d; %s s." % (
               len(resumo["tabelas"]), sum(1 for v in resumo["tabelas"].values() if (v.get("passo") or 1) > 1),
               resumo.get("segundos")), "", "| classe | restrições | violações |", "|---|---:|---:|"]
    for k, (r, v) in somas(linhas, 5).items():
        out.append("| %s | %d | %d |" % (k, r, v))
    out += ["", "| subclasse (NOT NULL da c) | restrições | violações |", "|---|---:|---:|"]
    for k, (r, v) in somas(linhas, 7).items():
        out.append("| %s | %d | %d |" % (k, r, v))
    return "\n".join(out) + "\n"


# ----- motor no rascunho -----
class _PreConf(carga_mapa.CargaMapa):
    _pc_alvo = None        # tabela da origem em conversão
    _pc_passo = 1          # amostra sistemática: 1 a cada `passo` linhas
    _pc_lidas = 0
    _pc_aus = None         # chave -> frozenset das colunas lidas ausentes (só linhas com alguma ausente)
    _pc_vistas = None      # chaves lidas da tabela alvo
    _pc_valores = None     # L0b: inteiros que a amostra cita (e os pais lidos por eles): filtro das leituras de pai
    _pc_filtro = None      # (tabela, coluna, valores) do pai em leitura filtrada
    _pc_pais = 0           # linhas de pai lidas pelo filtro
    _pc_metodo = ""        # U-l0: como a amostra saiu (MOD(coluna), FIRST/SKIP)

    def _linhas_mapa(self, p):
        if p["tabela"] != self._pc_alvo:  # leitura aninhada (grupo): inteira, como no motor
            return super()._linhas_mapa(p)
        return self._marcar(p, self._laco_amostra(p))

    def _laco_amostra(self, p):
        """L0b: a amostra 1 a cada `passo` sai do SERVIDOR (`_LeitorAmostra`), nunca da tabela inteira lida. U-l0: lida
        uma vez só; os valores do filtro dos pais e as linhas do laço são a mesma lista."""
        lt = self.lt
        if self._pc_passo <= 1 or not isinstance(lt, _LeitorAmostra):
            yield from super()._linhas_mapa(p)
            return
        t = p["tabela"]
        lt.passo = self._pc_passo
        nomes, ls, self._pc_metodo = lt.amostra(t, list(p["chave"]), p["lidas"])
        vals = {0}
        for x in ls:
            vals |= valores_int(x)
        self._pc_valores = vals
        lt.servida = (t, nomes, ls)
        try:
            yield from super()._linhas_mapa(p)
        finally:
            lt.servida = None

    # leituras aninhadas de pai (chave, coluna do pai, chave alternativa) só pelos valores da amostra
    def _filtra(self, tab, col):
        if self._pc_valores is None or not isinstance(self.lt, _LeitorAmostra) or not isinstance(col, str):
            return False
        return any(c["nome"] == col and c["codigo_tipo"] in carga_mapa.TIPOS_INT for c in self.lt.colunas(tab))

    def _com_filtro(self, tab, col, f, valores=None):
        if not self._filtra(tab, col):
            return f()
        self._pc_filtro = (tab, col, set(self._pc_valores) if valores is None else valores)
        try:
            return f()
        finally:
            self._pc_filtro = None

    def _por_delta(self, caches, k, tab, col, f):
        """Pai filtrado guardado no cache do motor (`_origem_pai`, `_alt`): a 1ª leitura vai pelos valores de agora;
        quando a referência encadeada soma valores depois, só os novos são lidos e juntados ao que já está no cache
        (o filtro é a própria coluna: as linhas novas nunca repetem as antigas)."""
        usados = self.__dict__.setdefault("_pc_usados", {})
        ja = usados.get((id(caches[0]),) + k)
        novos = set(self._pc_valores) - (ja or set())
        if ja is not None and not novos:
            return caches[0][k]
        antigos = [c.pop(k, None) for c in caches]
        usados[(id(caches[0]),) + k] = (ja or set()) | novos
        r = self._com_filtro(tab, col, f, novos)
        for c, a in zip(caches, antigos):
            if a:
                c[k] = {**a, **c.get(k, {})}
        return caches[0][k] if k in caches[0] else r

    def _ler_pai(self, tab, colunas):
        f = self._pc_filtro
        ch = self.chaves.get(tab) or []
        if not f or f[0] != tab or not ch:
            return super()._ler_pai(tab, colunas)
        if tab not in set(self.lt.tabelas()):
            return []
        nomes, it = self.lt.ler_por_valores(tab, f[1], f[2], colunas=list(dict.fromkeys(ch + list(colunas))))
        saida, novos = [], set()
        for x in it:
            d = dict(zip(nomes, x))
            saida.append(("|".join(self._chave(d[c]) for c in ch), d))
            novos |= valores_int(x)
        self._pc_valores |= novos  # referência encadeada (T>X>U): o passo seguinte filtra pelos valores do pai lido
        self._pc_pais += len(saida)
        return saida

    def _coluna_pai(self, tab, col):
        ch = self.chaves.get(tab) or []
        fcol = ch[0] if len(ch) == 1 else None
        if not self._filtra(tab, fcol):
            return super()._coluna_pai(tab, col)
        return self._por_delta([self._origem_pai], (tab, col), tab, fcol,
                               lambda: super(_PreConf, self)._coluna_pai(tab, col))

    def _chave_alternativa(self, tab, col):
        if not self._filtra(tab, col):
            return super()._chave_alternativa(tab, col)
        return self._por_delta([self._alt, self._alt_lista], (tab, col), tab, col,
                               lambda: super(_PreConf, self)._chave_alternativa(tab, col))

    def _chave_zero(self, tab, alt=None):
        if alt:
            return super()._chave_zero(tab, alt)
        ch = self.chaves.get(tab) or []
        return self._com_filtro(tab, ch[0] if len(ch) == 1 else None,
                                lambda: super(_PreConf, self)._chave_zero(tab), {0})

    def _marcar(self, p, it):
        for linha, ch_sem in it:
            self._pc_lidas += 1
            chave = ch_sem or "|".join(self._chave(linha[c]) for c in p["chave"])
            self._pc_vistas.add(chave)
            a = frozenset(c for c in p["lidas"] if c in linha and ausente(linha[c]))
            if a:
                self._pc_aus[chave] = a
            yield linha, ch_sem

    _pc_ref = None     # banco de referência: metadados (colunas, nulidade, índices únicos) do DDL real

    def _todas(self, sql, args=()):
        # o caminho de valores do motor depende do DDL (nulidade, sufixo de colisão pelo índice único): lido da
        # referência, como no motor real. O CHECK (lido por outro caminho, `_cabe_check`) fica o do rascunho (nenhum):
        # a linha chega ao INSERT e o CHECK é avaliado por SQL, com as outras camadas
        if self._pc_ref and "information_schema" in sql and "DATABASE()" in sql:
            sql = sql.replace("DATABASE()", "'%s'" % self._pc_ref)
        return super()._todas(sql, args)

    def _faixas_divisao(self, p):
        return []  # sem divisão por faixa: a amostra lê a tabela uma vez


def _q(c, sql, args=()):
    c.execute(sql, args)
    return c.fetchall()


def _alvo(root, ref_ctl, plano):
    with root.cursor() as c:
        res = {t: int(r) for t, r in _q(c, "SELECT tabela_origem, recusadas FROM `%s`.conector_resumo_tabela" % ref_ctl)}
    return [p for p in plano if p["tabela"] not in res or res[p["tabela"]] > 0], res


def _ddl_ref(c, ref):
    """Restrições do DDL real da referência, por tabela de destino."""
    r = {}
    for t, col in _q(c, "SELECT c.table_name, c.column_name FROM information_schema.columns c JOIN "
                        "information_schema.tables t ON t.table_schema=c.table_schema AND t.table_name=c.table_name "
                        "AND t.table_type='BASE TABLE' WHERE c.table_schema=%s AND c.is_nullable='NO' "
                        "AND c.extra NOT LIKE '%%auto_increment%%' "
                        "AND c.column_key<>'PRI'", (ref,)):
        r.setdefault(t, []).append(("not_null:" + col, ("nn", col)))
    for t, n, cl in _q(c, "SELECT table_name, constraint_name, check_clause FROM information_schema.check_constraints "
                          "WHERE constraint_schema=%s", (ref,)):
        r.setdefault(t, []).append(("check:" + n, ("ck", cl)))
    uq = {}
    for t, n, col in _q(c, "SELECT table_name, index_name, column_name FROM information_schema.statistics WHERE "
                           "table_schema=%s AND non_unique=0 AND index_name<>'PRIMARY' ORDER BY table_name, "
                           "index_name, seq_in_index", (ref,)):
        uq.setdefault((t, n), []).append(col)
    for (t, n), cols in uq.items():
        r.setdefault(t, []).append(("unique:" + n, ("uq", cols)))
    fk = {}
    for t, n, col, pt, pc in _q(c, "SELECT table_name, constraint_name, column_name, referenced_table_name, "
                                   "referenced_column_name FROM information_schema.key_column_usage WHERE "
                                   "table_schema=%s AND referenced_table_name IS NOT NULL ORDER BY table_name, "
                                   "constraint_name, ordinal_position", (ref,)):
        fk.setdefault((t, n, pt), []).append((col, pc))
    for (t, n, pt), cols in fk.items():
        r.setdefault(t, []).append(("fk:" + n, ("fk", pt, cols)))
    return r


def _preparar_rascunho(root, ref, ref_ctl, rasc, rasc_ctl, destinos, fecho_ctl, senha, log):
    with root.cursor() as c:
        for b in (rasc, rasc_ctl):
            c.execute("DROP DATABASE IF EXISTS `%s`" % b)
        c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % rasc)
        c.execute("SET SESSION foreign_key_checks=0")
        base = {}
        for t, tipo in _q(c, "SELECT table_name, table_type FROM information_schema.tables WHERE table_schema=%s",
                          (ref,)):
            if t in destinos and tipo == "BASE TABLE":
                cr = _q(c, "SHOW CREATE TABLE `%s`.`%s`" % (ref, t))[0][1]
                c.execute("USE `%s`" % rasc)
                c.execute(despir_ddl(cr, t))
                cols = ", ".join("`%s`" % x for (x,) in _q(
                    c, "SELECT column_name FROM information_schema.columns WHERE table_schema=%s AND table_name=%s "
                       "AND extra NOT LIKE '%%GENERATED%%' ORDER BY ordinal_position", (ref, t)))
                c.execute("INSERT INTO `%s`.`%s` (%s) SELECT %s FROM `%s`.`%s`" % (rasc, t, cols, cols, ref, t))
                tem_id = _q(c, "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=%s AND "
                               "table_name=%s AND column_name='id'", (rasc, t))[0][0]
                base[t] = (_q(c, "SELECT COALESCE(MAX(id), 0) FROM `%s`.`%s`" % (rasc, t))[0][0]) if tem_id else None
            elif tipo == "BASE TABLE":
                c.execute("CREATE ALGORITHM=MERGE SQL SECURITY INVOKER VIEW `%s`.`%s` AS SELECT * FROM `%s`.`%s`"
                          % (rasc, t, ref, t))
        # VIEW da referência: a mesma definição sobre o rascunho (as que dependem de outra VIEW esperam a vez)
        vs = dict(_q(c, "SELECT table_name, view_definition FROM information_schema.views WHERE table_schema=%s",
                     (ref,)))
        for _ in range(len(vs) + 1):
            for t, d in list(vs.items()):
                try:
                    c.execute("CREATE SQL SECURITY INVOKER VIEW `%s`.`%s` AS %s"
                              % (rasc, t, d.replace("`%s`." % ref, "`%s`." % rasc)))
                    del vs[t]
                except Exception:  # noqa: BLE001 - depende de outra VIEW ainda não criada
                    pass
        if vs:
            log("VIEW da referência não recriada: %s" % ", ".join(sorted(vs)))
        log("rascunho do cliente: %d destinos copiados sem restrições" % len(base))
        ctl = controle.preparar(root, rasc[len("cliente_"):], rasc)
        assert ctl == rasc_ctl
        for t in sorted(fecho_ctl):
            c.execute("INSERT INTO `%s`.conector_origem SELECT * FROM `%s`.conector_origem WHERE tabela_origem=%%s"
                      % (rasc_ctl, ref_ctl), (t,))
        log("rascunho do controle: de-para de %d tabelas copiado" % len(fecho_ctl))
        c.execute("DROP USER IF EXISTS '%s'@'%%'" % CONTA)
        c.execute("CREATE USER '%s'@'%%%%' IDENTIFIED BY %%s" % CONTA, (senha,))
        c.execute("GRANT SELECT, SHOW VIEW ON *.* TO '%s'@'%%'" % CONTA)
        for b in (rasc, rasc_ctl):
            c.execute("GRANT ALL PRIVILEGES ON `%s`.* TO '%s'@'%%'" % (b, CONTA))
    return base


def _avaliar(c, rasc, rasc_ctl, t, p, dt, b, cons, cm, nao_carregados_dt):
    """[(restrição, violações, avaliadas, com fonte ausente, sem fonte, pai não avaliável)] das linhas novas de dt."""
    onde = "n.id > %d" % b if b is not None else "1"
    aval = _q(c, "SELECT COUNT(*) FROM `%s`.`%s` n WHERE %s" % (rasc, dt, onde))[0][0]
    if not aval:
        return [], 0
    fonte = {}
    for col in p["colunas"].get(dt) or []:
        if col["coluna"] in p["lidas"]:
            fonte.setdefault(col["destino"], set()).add(col["coluna"])
    ent = cm.ent.get((t, dt), dt)
    out = []
    for nome, d in cons:
        k = d[0]
        try:
            if k == "nn":
                cond = "n.`%s` IS NULL" % d[1]
            elif k == "ck":
                cond = "NOT (%s)" % d[1]
            elif k == "uq":
                ig = " AND ".join("o.`%s`=n.`%s`" % (x, x) for x in d[1])
                cond = "%s AND EXISTS (SELECT 1 FROM `%s`.`%s` o WHERE %s AND o.id<>n.id)" % (
                    " AND ".join("n.`%s` IS NOT NULL" % x for x in d[1]), rasc, dt, ig)
            else:
                ig = " AND ".join("x.`%s`=n.`%s`" % (pc, col) for col, pc in d[2])
                cond = "%s AND NOT EXISTS (SELECT 1 FROM `%s`.`%s` x WHERE %s)" % (
                    " AND ".join("n.`%s` IS NOT NULL" % col for col, _ in d[2]), rasc, d[1], ig)
            n = _q(c, "SELECT COUNT(*) FROM `%s`.`%s` n WHERE %s AND %s" % (rasc, dt, onde, cond))[0][0]
        except Exception as e:  # noqa: BLE001 - cláusula que não avalia: visível, nunca silenciosa
            out.append((nome, -1, aval, 0, True, False, "erro_avaliacao:" + type(e).__name__))
            continue
        if not n:
            continue
        com, sem = 0, True
        if k == "nn":
            fs = fonte.get(d[1]) or set()
            sem = not fs
            if fs:
                chaves = _q(c, "SELECT co.chave_original FROM `%s`.`%s` n JOIN `%s`.conector_origem co ON "
                               "co.tabela_origem=%%s AND co.entidade_destino=%%s AND co.id_destino=n.id WHERE %s AND %s"
                               % (rasc, dt, rasc_ctl, onde, cond), (t, ent))
                com = sum(1 for (ch,) in chaves if fs & cm._pc_aus.get(ch.split("/")[0], frozenset()))
        out.append((nome, n, aval, com, sem, k == "fk" and d[1] in nao_carregados_dt, None))
    return out, aval


def executar(ref_cod, rasc_cod, limite, saida, so=None):
    ref, ref_ctl = "cliente_" + ref_cod, controle.nome_ctl(ref_cod)
    rasc, rasc_ctl = "cliente_" + rasc_cod, controle.nome_ctl(rasc_cod)
    if rasc == ref or not rasc_cod.startswith("l0"):
        raise SystemExit("rascunho tem de ser novo e começar por l0")
    t0 = time.monotonic()
    logf = open(saida + ".log", "a")

    def log(m):
        logf.write("%s %s\n" % (time.strftime("%H:%M:%S"), m))
        logf.flush()

    mapa_exec = mapa.carregar_execucao()
    srv = origem.OrigemServidor(host=os.environ.get("PRE_FB_HOST", "fb-prontocardio"), porta=3050,
                                banco=os.environ.get("PRE_FB_BANCO", "prontocardio"),
                                usuario=os.environ["FB_SIM_LEITOR_USUARIO"],
                                senha_referencia="env:FB_SIM_LEITOR_SENHA")
    root = banco.conectar()
    senha = secrets.token_urlsafe(24)
    linhas, resumo = [], {"ref": ref_cod, "limite": limite, "tabelas": {}}
    try:
        refc = banco.conectar(ref)
        carga_mapa.preparar_fks(mapa_exec, refc)  # a trava da referência gerada pelas FKs REAIS da referência
        refc.close()
        carga_mapa.preparar_fks = lambda *a, **k: None  # o rascunho não tem FK: mantém as da referência
        # pós-passo do motor que ATUALIZA a cobertura do atendimento (tabela fora do alvo, VIEW da referência sem
        # escrita): não muda restrição de tabela alvo; no rascunho não roda
        carga.ligar_titular_cobertura = lambda cur: 0
        with origem.abrir_leitor_servidor(srv) as lt:
            presentes = set(lt.tabelas())
            plano = carga_mapa.planejar(mapa_exec, presentes)
            alvo, res = _alvo(root, ref_ctl, plano)
            if so:
                alvo = [p for p in alvo if p["tabela"] in so]
            nao_carregadas = {p["tabela"] for p in alvo if p["tabela"] not in res}
            destinos = {dt for p in alvo for dt in p["destinos"]}
            nao_carregados_dt = {dt for p in plano if p["tabela"] in nao_carregadas for dt in p["destinos"]}
            from .medir_carga import fecho
            fecho_ctl = fecho(mapa_exec, [p["tabela"] for p in alvo]) - nao_carregadas
            log("alvo: %d tabelas (%d com recusa, %d não concluídas); fecho do de-para: %d"
                % (len(alvo), len(alvo) - len(nao_carregadas), len(nao_carregadas), len(fecho_ctl)))
            base = _preparar_rascunho(root, ref, ref_ctl, rasc, rasc_ctl, destinos, fecho_ctl, senha, log)
            with root.cursor() as c:
                cons = _ddl_ref(c, ref)
                eid = 990000000 + int(time.time()) % 1000000
                c.execute("INSERT INTO `%s`.imagem (execucao_id, arquivo, tamanho_bytes, sha256, corte_em, ods_versao,"
                          " pagina_bytes, tabelas, registros_total, generators, somente_leitura, criado_em) VALUES "
                          "(%%s,'pre-conferencia',0,NULL,UTC_TIMESTAMP(),0,0,%%s,0,0,1,UTC_TIMESTAMP(3))" % rasc_ctl,
                          (eid, len(alvo)))
                iid = c.lastrowid
                # os pais concluídos na referência valem como concluídos aqui (de-para por bloco, `_pai_concluido`)
                c.execute("INSERT INTO `%s`.conector_tabela_concluida (execucao_id, imagem_id, tabela_origem, origem,"
                          " criado_em) SELECT %%s, %%s, tabela_origem, 'continuada', UTC_TIMESTAMP(3) FROM "
                          "`%s`.conector_resumo_tabela" % (rasc_ctl, ref_ctl), (eid, iid))
            raizes, fonte = {}, {}
            for i, p in enumerate(alvo):
                t = p["tabela"]
                tot = lt.contar(t)
                passo = max(1, -(-tot // limite)) if limite and tot > limite else 1
                cc = banco.conectar(rasc, usuario=CONTA, senha=senha, autocommit=False)
                cm = _PreConf(_LeitorAmostra(lt, tot), cc, rasc_ctl, eid, iid, mapa_exec)
                cm._pc_alvo, cm._pc_passo, cm._pc_lidas, cm._pc_aus, cm._pc_vistas = t, passo, 0, {}, set()
                cm._pc_ref = ref
                info = {"origem": tot, "passo": passo, "fracao": "1/%d" % passo}
                t1 = time.monotonic()
                try:
                    cm.executar({t}, {t: tot})
                    cc.commit()
                except Exception as e:  # noqa: BLE001 - falha do motor na tabela: achado visível, segue
                    cc.rollback()
                    linhas.append((t, "-", "falha_motor:" + type(e).__name__, -1, cm._pc_lidas, "c",
                                   (traceback.format_exception_only(type(e), e)[-1].strip()[:160]
                                    .replace("\t", " ").replace("\n", " "))))
                info.update(lidas=cm._pc_lidas, pais_lidos_pela_amostra=cm._pc_pais,
                            segundos=round(time.monotonic() - t1, 1))
                if passo > 1:  # U-l0: a fração REAL (lidas/origem) e o método, conferidos contra a prometida
                    info.update(fracao_real="%d/%d" % (cm._pc_lidas, tot), metodo=cm._pc_metodo,
                                fracao_ok=fracao_ok(cm._pc_lidas, tot, passo))
                with root.cursor() as c:
                    reg = {}
                    for ch, r in _q(c, "SELECT chave_original, regra_recusa FROM `%s`.conector_origem WHERE "
                                       "tabela_origem=%%s AND id_destino IS NULL AND regra_recusa IS NOT NULL"
                                       % rasc_ctl, (t,)):
                        if ch in cm._pc_vistas:
                            x = reg.setdefault(r, [0, 0])
                            x[0] += 1
                            x[1] += 1 if cm._pc_aus.get(ch) else 0
                    for r, (n, com) in sorted(reg.items()):
                        linhas.append([t, p["destinos"][0], "motor:" + r, n, cm._pc_lidas, None, (com, r)])
                    for dt in p["destinos"]:
                        out, aval = _avaliar(c, rasc, rasc_ctl, t, p, dt, base.get(dt), cons.get(dt, []), cm,
                                             nao_carregados_dt)
                        info.setdefault("avaliadas", {})[dt] = aval
                        for nome, n, av, com, sem, nav, erro in out:
                            if erro:
                                linhas.append((t, dt, nome, n, av, "c", erro))
                                continue
                            fonte[(t, dt, nome)] = (com, sem)
                            cl, pr = classificar(nome, n, com, sem, None, nav)
                            linhas.append((t, dt, nome, n, av, cl, pr))
                            if cl in ("a", "c"):
                                raizes.setdefault(t, cl)
                cc.close()
                resumo["tabelas"][t] = info
                log("%d/%d %s: %d lidas de %d (prometida 1/%d, %s), %.0f s" % (
                    i + 1, len(alvo), t, cm._pc_lidas, tot, passo, cm._pc_metodo or "inteira",
                    time.monotonic() - t1))
                del cm
            # motor: classe com as raízes conhecidas (as do pai na referência contam como raiz)
            dep = {r["tabela"]: [d for d in (r.get("depende_de") or "").split(",") if d] for r in mapa_exec["tabelas"]}
            for ln in linhas:
                if ln[5] is None:
                    com, regra = ln[6]
                    pais = dep.get(ln[0], [])
                    raiz = next((x for x in pais if x in raizes or res.get(x, 0) > 0), None)
                    nav = regra.startswith("pai_") and not raiz and any(x in nao_carregadas for x in pais)
                    if regra.startswith("pai_") and raiz:
                        raiz = "%s (%s)" % (raiz, raizes.get(raiz, "recusa na referência"))
                    ln[5], ln[6] = classificar(ln[2], ln[3], com, False, raiz, nav)
                    if ln[5] in ("a", "c"):
                        raizes.setdefault(ln[0], ln[5])
            linhas = reclassificar(linhas, resumo["tabelas"], fks_do_ddl(cons), fonte)
    finally:
        with root.cursor() as c:
            for b in (rasc, rasc_ctl):
                c.execute("DROP DATABASE IF EXISTS `%s`" % b)
            c.execute("DROP USER IF EXISTS '%s'@'%%'" % CONTA)
        root.close()
        log("rascunho apagado")
    with open(saida + ".tsv", "w") as f:
        f.write("tabela\tdestino\trestricao\tviolacoes\tlinhas_avaliadas\tclasse\tprova\tsubclasse\n")
        for ln in linhas:
            f.write("\t".join(str(x) for x in ln) + "\n")
    resumo.update(segundos=round(time.monotonic() - t0),
                  por_classe={k: {"restricoes": v[0], "violacoes": v[1]} for k, v in somas(linhas, 5).items()},
                  por_subclasse={k: {"restricoes": v[0], "violacoes": v[1]} for k, v in somas(linhas, 7).items()})
    with open(saida + ".md", "w") as f:
        f.write(resumo_md(resumo, linhas))
    with open(saida + ".json", "w") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=1, default=str)
    return resumo


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--ref", required=True)
    a.add_argument("--rascunho", required=True)
    a.add_argument("--limite", type=int, default=50000)
    a.add_argument("--saida", required=True)
    a.add_argument("--so", default="")
    x = a.parse_args(argv)
    r = executar(banco.nome_seguro(x.ref), banco.nome_seguro(x.rascunho), x.limite, x.saida,
                 {t for t in x.so.split(",") if t} or None)
    print(json.dumps(r["por_classe"], ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
