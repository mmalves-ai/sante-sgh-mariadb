"""X-4: varredura de memória pelo caminho REAL do X-2 (test_x2_memoria_trilha), para QUALQUER tabela do mapa.

A tabela de origem vem de X4_TABELA ou de CONECTOR_SO=x4_medir:<N>:<TABELA>[:rastro] (o conector.sh só repassa o
CONECTOR_SO ao contêiner). Como no X-2: plano REAL do mapa (`carregar_execucao` + `planejar`), MariaDB do teste,
coordenador e gravadores por fork (`paralelo.carregar`), leitor sintético (linhas 100% falsas). Diferenças:
- as linhas saem dos metadados do mapa (colunas.tsv: tipo, NOT NULL; plano: regra, referência, de-para por valores),
  com valores plausíveis por tipo; a coluna de chave (ou a 1ª inteira sem referência da composta) é a sequência 1..N;
- os pais (toda tabela citada na referência, inclusive os passos da cadeia) entram como já carregados no
  conector_origem (NPAI chaves; o pai da divisão da tabela sem chave, N/2); os passos intermediários são servidos
  pelo leitor (ler_tudo) com as colunas da cadeia;
- SEM CONECTOR_X2_MIN=1: valem os limites reais do serviço (x2_min 10 M, estado_min, faixa_min);
- a decisão da divisão (e da X-1, `paralelo.divisivel`) vê a contagem REAL da tabela (tabelas.tsv ou X4_REAIS),
  mesmo servindo N linhas, para sair igual à da carga real; o resto da carga recebe N. Passar a real à carga inteira
  quebra a conciliação: na tabela dividida, registros_origem É a contagem (carga_mapa.executar), e o destino (N) não
  confere com ela.
Grava o resultado em /saida/x4-<TABELA>.json (uma linha JSON) e imprime o resumo."""
import bisect
import datetime
import decimal
import json
import os
import re
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_x2_memoria_trilha as x2  # noqa: E402
from sante_conector import banco, carga_mapa, conferencia, controle, mapa, paralelo  # noqa: E402
from sante_conector.leitor import Leitor  # noqa: E402

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NPAI = int(os.environ.get("X4_NPAI") or 20000)  # linhas de cada pai sintético
SAIDA_DIR = os.environ.get("X4_SAIDA_DIR") or "/saida"


def _tsv(nome):
    for d in (os.path.join(AQUI, "mapa"), "/app/mapa"):
        f = os.path.join(d, nome)
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh:
                cab = fh.readline().rstrip("\n").split("\t")
                return [dict(zip(cab, ln.rstrip("\n").split("\t"))) for ln in fh if ln.strip()]
    return []


COLS, TABS = {}, {}
for _r in _tsv("colunas.tsv"):
    COLS.setdefault(_r["tabela"], []).append(_r)
for _r in _tsv("tabelas.tsv"):
    TABS[_r["tabela"]] = _r

_FORMA = re.compile(r"^([A-Z ]+?)\s*(?:\((\d+)(?:,\s*(\d+))?\))?$")
_CODIGO = {"INTEGER": 8, "SMALLINT": 7, "BIGINT": 16, "VARCHAR": 37, "CHAR": 14, "DATE": 12, "TIMESTAMP": 35,
           "TIME": 13, "DOUBLE": 27, "DOUBLE PRECISION": 27, "FLOAT": 10, "BLOB": 261, "BOOLEAN": 23,
           "NUMERIC": 16, "DECIMAL": 16}
_TEXTO = (14, 37)


def _meta(forma):
    """(codigo_tipo, bytes, escala) da forma do colunas.tsv."""
    m = _FORMA.match((forma or "INTEGER").strip().upper())
    tipo, a, b = (m.group(1).strip(), m.group(2), m.group(3)) if m else ("INTEGER", None, None)
    cod = _CODIGO.get(tipo, 8)
    if tipo in ("NUMERIC", "DECIMAL"):
        return cod, 8, -int(b or 0)
    return cod, (int(a) if a else 40) if cod in _TEXTO else 8, 0


def _ref_tabelas(c):
    """Tabelas citadas na referência da coluna do plano (1ª e passos), com o destino pedido (`/destino`)."""
    out = []
    m = re.match(r"^([A-Z0-9_$]+)(?:/([a-z0-9_]+))?", c.get("referencia") or "")
    if m:
        out.append((m.group(1), m.group(2)))
    for ps in (c.get("passos") or []):
        if ps.get("tabela"):
            out.append((ps["tabela"], ps.get("destino")))
        for cad in (ps.get("cadeias") or {}).values():
            out += [(x["tabela"], x.get("destino")) for x in cad if x.get("tabela")]
    return out


def _cadeias(c):
    """[(tabela, coluna lida dela, tabela seguinte ou None)] dos passos da referência."""
    out = []
    for seq in [c.get("passos") or []] + [cad for ps in (c.get("passos") or []) for cad in
                                          (ps.get("cadeias") or {}).values()]:
        for k, ps in enumerate(seq):
            if ps.get("tabela") and k + 1 < len(seq) and seq[k + 1].get("coluna"):
                nx = seq[k + 2]["tabela"] if k + 2 < len(seq) and seq[k + 2].get("tabela") else None
                out.append((ps["tabela"], seq[k + 1]["coluna"], nx))
    return out


def chave_texto(k, nb):
    """Chave de texto sintética de k (base 36, cabe em nb caracteres): a mesma no filho e na semente do pai."""
    k, out = k % (36 ** max(1, min(nb, 6))), ""
    while True:
        k, r = divmod(k, 36)
        out = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[r] + out
        if not k:
            return out


class Gerador:
    """Valores sintéticos por coluna (tipo e regra), determinísticos em i."""

    def __init__(self, tabela, n, plano=None, monot=None, nmonot=None, extras=None, valores_pai=None, unicas=()):
        self.t, self.n = tabela, n
        regras, refs, valores, self.catalogo = {}, {}, dict(valores_pai or {}), set()
        self.lidas = set((plano or {}).get("lidas") or ())
        for cs in ((plano or {}).get("colunas") or {}).values():
            for c in cs:
                col = c["coluna"]
                if not re.match(r"^[A-Z0-9_$]+$", col):
                    continue
                regras.setdefault(col, c.get("regra") or "")
                rt = _ref_tabelas(c)
                if c.get("regra") == "chave_origem" and rt:
                    refs.setdefault(col, rt[0][0])
                if c.get("cod") or (c.get("depara") or "").startswith("tiss"):
                    self.catalogo.add(col)  # código de catálogo oficial: o destino do teste não tem o catálogo
                if isinstance(c.get("valores"), dict) and c["valores"]:
                    valores.setdefault(col, [k for k in c["valores"] if k not in (None, "")] or list(c["valores"]))
        refs.update({k: v for k, v in (extras or {}).items() if v and k not in refs})
        self.meta = []
        for r in COLS.get(tabela, []):
            cod, nb, esc = _meta(r["forma"])
            self.meta.append({"nome": r["coluna"], "codigo_tipo": cod, "bytes": nb, "escala": esc,
                              "obrigatoria": r["obrigatoria"] == "S", "regra": regras.get(r["coluna"]) or r["regra"],
                              "ref": refs.get(r["coluna"]) or ((r["referencia"] or None) if r["regra"] == "chave_origem"
                                                               else None),
                              "valores": valores.get(r["coluna"])})
        tb = TABS.get(tabela) or {}
        ch = [x for x in (tb.get("chave") or "").split(",") if x] or (
            [] if tb.get("estrategia", "").startswith("sem_chave") else ["ID"])
        self.chave = ch
        for k in ch + ([monot] if monot else []) + list(extras or {}):
            if k not in [m["nome"] for m in self.meta]:
                self.meta.insert(0, {"nome": k, "codigo_tipo": 8, "bytes": 8, "escala": 0, "obrigatoria": True,
                                     "regra": "inteiro", "ref": refs.get(k), "valores": None})
        # coluna da sequência 1..n: a chave de uma coluna ou a 1ª inteira sem referência da composta
        self.seq = next((k for k in ch if self._m(k)["codigo_tipo"] in (7, 8, 16) and not self._m(k)["ref"]),
                        ch[0] if ch else None)
        self.monot, self.nmonot = monot, nmonot or NPAI
        # B3 (X-4: a TBVLRMEM teve 92% recusadas por 1062: item = h % NPAI e a data h % 2000 andam juntas, só NPAI
        # pares (item, vigência) distintos): as colunas da origem que vão a um índice único do destino viram dígitos
        # de i (a 1ª, i % base; a seguinte, i // base...), e a combinação não se repete em nenhuma linha
        self.uq = {}
        for cols in unicas or ():
            cols = [c for c in cols if c in [m["nome"] for m in self.meta] and not self._m(c)["valores"]]
            if not cols or self.seq in cols or any(c in self.uq for c in cols):
                continue
            div = 1
            for j, c in enumerate(cols):
                m = self._m(c)
                base = 0 if j == len(cols) - 1 else (NPAI if m["ref"] else 36 ** max(1, min(m["bytes"], 6))
                                                       if m["codigo_tipo"] in _TEXTO else 3000)
                self.uq[c] = (div, base)
                div *= base or 1

    def _m(self, nome):
        return next(m for m in self.meta if m["nome"] == nome)

    def colunas(self):
        return [{"nome": m["nome"], "tipo": "", "codigo_tipo": m["codigo_tipo"], "bytes": m["bytes"], "subtipo":
                 1 if m["codigo_tipo"] == 261 else 0, "escala": m["escala"], "obrigatoria": m["obrigatoria"]}
                for m in self.meta]

    def pai(self, i):
        """Valor monotônico da coluna do pai da divisão (tabela sem chave): 1..nmonot em ordem de i."""
        return 1 + (i - 1) * self.nmonot // max(1, self.n)

    def valor(self, m, i, j):
        nome, cod, nb, rg = m["nome"], m["codigo_tipo"], m["bytes"], m["regra"] or ""
        texto = cod in _TEXTO
        if nome == self.seq:
            return chave_texto(i, nb) if texto else i
        if nome == self.monot:
            return self.pai(i)
        if nome in self.uq:  # B3: dígito de i (índice único do destino sem repetição)
            div, base = self.uq[nome]
            d = (i // div) % base if base else i // div
            if m["ref"]:
                k = 1 + d % NPAI
                return chave_texto(k, nb) if texto else k
            if texto:
                return chave_texto(d + 1, nb)
            if cod == 12:
                return datetime.date(2020, 1, 1) + datetime.timedelta(days=d)
            if cod == 35:
                return datetime.datetime(2020, 1, 1) + datetime.timedelta(days=d)
            if cod == 16 and m["escala"]:
                return decimal.Decimal(d).scaleb(m["escala"])
            if cod in (10, 27):
                return float(d)
            return 1 + d
        livre = not m["obrigatoria"] and nome not in self.chave
        if livre and (nome in self.catalogo or (not m["ref"] and nome not in self.lidas and (i * 31 + j * 7) % 5 == 0)):
            return None  # nulo só fora do que o plano lê (o destino exige o resto) e no código de catálogo
        h = (i * 2654435761 + j * 40503) & 0x7fffffff
        if m["valores"] and texto:
            return m["valores"][h % len(m["valores"])]
        if m["ref"]:
            k = 1 + h % NPAI
            return chave_texto(k, nb) if texto else k
        if rg == "hora_hhmm" or (texto and nb == 4 and "HORA" in nome):
            return "%02d%02d" % (h % 24, h % 60)
        if rg.startswith("booleano"):
            return "SN"[h % 2]
        if cod in (7, 8, 16) and m["escala"] == 0:
            return 1 + h % (30000 if cod == 7 else 100000)
        if cod == 16:
            return decimal.Decimal(h % 100000).scaleb(m["escala"])
        if cod in (10, 27):
            return (h % 100000) / 100.0
        if cod == 12:
            return datetime.date(2020, 1, 1) + datetime.timedelta(days=h % 2000)
        if cod == 35:
            return datetime.datetime(2020, 1, 1) + datetime.timedelta(seconds=h % 150000000)
        if cod == 13:
            return datetime.time(h % 24, h % 60)
        if cod == 23:
            return bool(h % 2)
        if cod == 261:
            return "texto sintetico %d " % h * (1 + h % 4)
        if nb <= 2:
            return "SNA"[h % 3][:nb]
        return ("T%d" % h)[:nb]

    def linha(self, i):
        return tuple(self.valor(m, i, j) for j, m in enumerate(self.meta))


class _Pais:
    """Sequência virtual g.pai(1..n) para o bisect."""

    def __init__(self, g):
        self.g = g

    def __len__(self):
        return self.g.n

    def __getitem__(self, k):
        return self.g.pai(k + 1)


def _unicas_origem(plano):
    """B3: [[colunas da origem]] de cada índice único dos destinos (DDL do modelo), pelas colunas declaradas direto
    (o que vem de `@id`, `#`, `=` ou passos não entra: não se gera)."""
    try:
        ddl = conferencia.ddl_destino([plano])
    except Exception:  # noqa: sem o DDL, o gerador fica como antes
        return []
    out = []
    for bloco in re.split(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?", ddl, flags=re.I)[1:]:
        dt = re.match(r"`?(\w+)`?", bloco).group(1)
        if dt not in plano["destinos"]:
            continue
        for cols in re.findall(r"UNIQUE\s+(?:KEY|INDEX)?\s*`?\w*`?\s*\(([^)]*)\)", bloco.split(";")[0], flags=re.I):
            orig = []
            for col in [x.strip(" `") for x in cols.split(",")]:
                orig += [c["coluna"] for c in plano["colunas"].get(dt, []) if c.get("destino") == col
                         and re.match(r"^[A-Z0-9_$]+$", c["coluna"]) and not c.get("passos")]
            if orig:
                out.append(list(dict.fromkeys(orig)))
    return out


class _Lt(Leitor):
    """Leitor sintético genérico: a tabela T com n linhas e os pais da cadeia com NPAI linhas."""

    def __init__(self, t, n, plano):  # noqa: super().__init__ abriria o Firebird
        self.t, self.n, self._colunas, self.servidas = t, n, {}, [0]
        monot = paralelo.coluna_pai(plano)
        self.g = {t: Gerador(t, n, plano, monot, max(1, n // 2) if monot else None, unicas=_unicas_origem(plano))}
        self.pais, extras = {}, {}
        for cs in plano["colunas"].values():
            for c in cs:
                for pt, dst in _ref_tabelas(c):
                    if pt != t and (pt not in self.pais or dst):
                        self.pais[pt] = dst
                for pt, col, nx in _cadeias(c):
                    extras.setdefault(pt, {})[col] = nx
        vp = {}  # filtro do plano por coluna do pai (ex.: licença): os valores que passam
        for fl in plano.get("filtros") or []:
            ps = fl.get("passos") or []
            if len(ps) >= 2 and ps[0].get("tabela") and ps[1].get("coluna") and fl.get("valores"):
                vp.setdefault(ps[0]["tabela"], {})[ps[1]["coluna"]] = [v for v in fl["valores"] if v] or fl["valores"]
        for pt in list(self.pais) + [x for x in vp if x not in self.pais]:
            self.pais.setdefault(pt, None)
            self.g[pt] = Gerador(pt, NPAI, extras=extras.get(pt), valores_pai=vp.get(pt))
        self.monot_ref = self.g[t]._m(monot)["ref"] if monot else None
        self.nmonot = self.g[t].nmonot if monot else 0

    def fechar(self):
        pass

    def _gen(self, t):
        if t not in self.g:
            self.g[t] = Gerador(t, NPAI)
        return self.g[t]

    def tabelas(self):
        return [self.t] + list(self.pais)

    def colunas(self, t):
        return self._gen(t).colunas()

    def chave_primaria(self, t):
        return self._gen(t).chave

    def chaves_unicas_de(self, t):
        ch = self._gen(t).chave
        return [ch] if ch else []

    def contar(self, t):
        return self.n if t == self.t else NPAI

    def generators(self):
        return {}

    def contar_generators(self):
        return 0

    def consultar(self, sql, params=None):
        return [(0,)] if "COUNT" in sql.upper() else []

    def limites(self, t, pk):
        g = self._gen(t)
        if t == self.t and pk == g.monot:
            return (1, g.nmonot)
        return (1, self.n) if t == self.t else (1, NPAI)

    def _ler(self, t, faixa, colunas, filtro=None):
        g = self._gen(t)
        nomes = [m["nome"] for m in g.meta]
        sel = [nomes.index(c) for c in colunas] if colunas else list(range(len(nomes)))

        def linhas():
            for i in faixa:
                x = g.linha(i)
                if t == self.t:
                    self.servidas[0] = max(self.servidas[0], i)
                if filtro and not filtro(x):
                    continue
                yield tuple(x[k] for k in sel)
        return [nomes[k] for k in sel], linhas()

    def ler_faixa(self, t, pk, ini, fim, colunas=None):
        g, tot = self._gen(t), (self.n if t == self.t else NPAI)
        if pk == g.seq:
            return self._ler(t, range(max(ini, 1), min(fim, tot + 1)), colunas)
        k = [m["nome"] for m in g.meta].index(pk)
        return self._ler(t, range(1, tot + 1), colunas, lambda x: x[k] is not None and ini <= x[k] < fim)

    def ler_faixa_pai(self, t, coluna, ini, fim, colunas=None):
        g = self._gen(t)
        if coluna == g.monot:
            ps = _Pais(g)
            lo = 1 if ini is None else bisect.bisect_left(ps, ini) + 1
            hi = self.n + 1 if fim is None else bisect.bisect_left(ps, fim) + 1
            return self._ler(t, range(lo, hi), colunas)
        k = [m["nome"] for m in g.meta].index(coluna)
        return self._ler(t, range(1, self.n + 1), colunas, lambda x: (x[k] is None and ini is None) or (
            x[k] is not None and (ini is None or x[k] >= ini) and (fim is None or x[k] < fim)))

    def ler_tudo(self, t, colunas=None):
        return self._ler(t, range(1, (self.n if t == self.t else NPAI) + 1), colunas)


def _estruturas_de(dest):
    def est(cm):
        r = _EST0(cm)
        o = next((x for k, x in cm.origem.items() if k.startswith(dest)), None)
        r["origem"], r["origem_n"] = type(o).__name__, (len(o) if hasattr(o, "__len__") else None)
        return r
    return est


_EST0 = x2._estruturas


PEND_DET = []


def _x1_fora_antigo(p, _orig=carga_mapa.CargaMapa._x1_fora):
    """B3: a exclusão de antes (X-1b: mais de um destino ou qualquer opção fora da poda), para medir o antes."""
    return len(p["destinos"]) != 1 or any(v for o in (p.get("opcoes") or {}).values() for v in (o or {}).values()) \
        or _orig(p)


def medir(t, n, reais, rastro=False, env_extra=None, retrato=None, antigo=False):
    x2.T = t
    x2.SAIDA = "/trabalho/x4-medida.txt"
    x2.COORD[0], x2.FASE[0] = os.getpid(), "leitura"
    x2.MARCAS.clear()
    for sfx in ("", ".grav", ".rastro", ".delta"):
        try:
            os.unlink(x2.SAIDA + sfx)
        except OSError:
            pass
    codigo = "cfx4%s%d" % (re.sub(r"[^a-z0-9]", "", t.lower())[:14], int(time.time()) % 100000)  # único por medida
    cliente, ctl = "cliente_" + codigo, controle.nome_ctl(codigo)
    me = mapa.carregar_execucao()
    plan0 = carga_mapa.planejar

    def planejar(m, presentes):
        return [p for p in plan0(m, presentes) if p["tabela"] == t]
    plano = planejar(me, {t})
    assert plano, "sem plano para %s" % t
    p = plano[0]
    lt = _Lt(t, n, p)
    root = banco.conectar(None, multi=True)
    amostras, parar, ts = [], threading.Event(), []

    def vigiar():
        while not parar.wait(1.0):
            amostras.append((lt.servidas[0], {pid: x2._privado(pid) for pid in [os.getpid()] + x2._filhos()},
                             x2.FASE[0]))
            ts.append(time.monotonic())
    erro, sem = None, 0
    try:
        with root.cursor() as cur:
            for b in (cliente, ctl):
                cur.execute("DROP DATABASE IF EXISTS `%s`" % b)
            cur.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % cliente)
        controle.preparar(root, codigo, cliente)
        root.select_db(cliente)
        # o destino da tabela e o dos pais (a referência pode ler coluna do destino do pai: `@coluna`), sem linhas
        tudo = plan0(me, {t} | set(lt.pais))
        banco.aplicar_script(root, conferencia.ddl_destino(tudo))
        with root.cursor() as cur:  # um estabelecimento só no cliente (`_estabelecimento`): `@estabelecimento` resolve
            cur.execute("CREATE TABLE IF NOT EXISTS estabelecimento (id BIGINT UNSIGNED NOT NULL PRIMARY KEY)")
            try:
                cur.execute("SET SESSION sql_mode=''")
                cur.execute("SET FOREIGN_KEY_CHECKS=0")
                cur.execute("INSERT IGNORE INTO estabelecimento (id) VALUES (1)")
            finally:
                cur.execute("SET FOREIGN_KEY_CHECKS=1")
        with root.cursor() as cur:  # os pais como já carregados (outra tabela, outra execução)
            for pt, dst in lt.pais.items():
                q = lt.nmonot if pt == lt.monot_ref else NPAI
                gp = lt._gen(pt)
                texto = bool(gp.seq) and gp._m(gp.seq)["codigo_tipo"] in _TEXTO
                ks = list(dict.fromkeys(chave_texto(i, gp._m(gp.seq)["bytes"]) if texto else str(i)
                                        for i in range(1, q + 1)))
                for j in range(0, len(ks), 10000):
                    cur.executemany("INSERT IGNORE INTO `%s`.conector_origem (tabela_origem, chave_original, "
                                    "entidade_destino, id_destino, hash_linha, imagem_id, criado_em) VALUES (%%s,%%s,"
                                    "%%s,%%s,%%s,0,UTC_TIMESTAMP(3))" % ctl,
                                    [(pt, k, dst or "externo", i + 1, b"\0" * 16)
                                     for i, k in enumerate(ks[j:j + 10000], j)])
                sem += q
        cc = banco.conectar(cliente, autocommit=False)
        th = threading.Thread(target=vigiar, daemon=True)
        th.start()
        env = dict({"CONECTOR_GRAVADORES": os.environ.get("X4_GRAVADORES") or "2", "CONECTOR_SO": "",
                    "CONECTOR_ADIAR": ""}, **(env_extra or {}))
        div, res = {}, {"entidades": {}, "pendencias": {}}
        t0 = time.monotonic()
        div0 = paralelo.divisivel

        def divisivel(cm, p_, contagens):
            return div0(cm, p_, dict(contagens, **{t: reais}) if p_["tabela"] == t else contagens)
        try:
            fs = x2._fases()
            with mock.patch.dict(os.environ, env), mock.patch.object(carga_mapa, "planejar", planejar), \
                    mock.patch.object(paralelo, "divisivel", divisivel), \
                    mock.patch.object(x2, "_estruturas", _estruturas_de(p["destinos"][0])), \
                    mock.patch.object(carga_mapa.CargaMapa, "_x1_podar", x2._instrumentar(n, rastro)), \
                    mock.patch.object(carga_mapa.CargaMapa, "_x1_fora", staticmethod(
                        _x1_fora_antigo if antigo else carga_mapa.CargaMapa._x1_fora)), \
                    fs[0], fs[1], fs[2], fs[3]:
                c = carga_mapa.CargaMapa(lt, cc, ctl, 1, 1, me)
                try:
                    res = c.executar({t}, {t: n})
                finally:
                    div = dict(c.__dict__.get("divisao") or {})
        except Exception as e:  # registra e segue para a próxima tabela
            erro = "%s: %s" % (type(e).__name__, str(e)[:300])
        finally:
            parar.set()
            th.join()
            cc.close()
        ent = res["entidades"].get(p["destinos"][0]) or {}
        lei = [(k, s) for (k, _, f), s in zip(amostras, ts) if f == "leitura" and k]
        lps = (lei[-1][0] - lei[0][0]) / (lei[-1][1] - lei[0][1]) if len(lei) >= 2 and lei[-1][1] > lei[0][1] else None
        return {"amostras": amostras, "coord": os.getpid(), "destino": ent.get("registros_destino"),
                "marcas": dict(x2.MARCAS), "lidos": ent.get("registros_origem"), "conferido": ent.get("conferido"),
                "filho_pai": res.get("filho_pai"), "recusados": ent.get("recusados"),
                "pend": (res.get("pendencias") or {}).get("por_regra"), "divisao": div, "erro": erro,
                "segundos": time.monotonic() - t0, "linhas_s": lps, "pais_semeados": sem}
    finally:
        if retrato is not None:  # B3: o destino e o de-para, para comparar com outra carga (antes de apagar)
            retrato.update(_retrato(root, cliente, ctl, p["destinos"]))
        with root.cursor() as cur:
            try:  # as regras das pendências (sem valores): por que a linha sintética foi recusada
                cur.execute("SELECT regra, COALESCE(detalhe,''), COUNT(*) FROM `%s`.pendencia GROUP BY 1, 2 ORDER BY 3 DESC"
                            " LIMIT 6" % ctl)
                PEND_DET[:] = [list(x) for x in cur.fetchall()]
            except Exception:  # noqa: a medida segue sem o detalhe
                PEND_DET[:] = []
            for b in (cliente, ctl):
                cur.execute("DROP DATABASE IF EXISTS `%s`" % b)
        root.close()


def _retrato(root, cliente, ctl, destinos):
    """{destino: (linhas, resumo)} sem as colunas de data e hora da gravação, e o de-para (chave, entidade, id)."""
    import hashlib
    out = {}
    with root.cursor() as cur:
        for dt in list(destinos) + ["conector_origem"]:
            b = ctl if dt == "conector_origem" else cliente
            cur.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND"
                        " DATA_TYPE NOT IN ('datetime', 'timestamp') AND COLUMN_NAME NOT IN ('criado_em', 'imagem_id')"
                        " ORDER BY ORDINAL_POSITION", (b, dt))
            cols = [r[0] for r in cur.fetchall()]
            if dt == "conector_origem":
                cols = [c for c in cols if c in ("tabela_origem", "chave_original", "entidade_destino", "id_destino",
                                                 "hash_linha")]
            cur.execute("SELECT %s FROM `%s`.`%s` ORDER BY %s" % (", ".join("`%s`" % c for c in cols), b, dt,
                                                               ", ".join("`%s`" % c for c in cols)))
            h, k = hashlib.sha256(), 0
            for r in cur.fetchall():
                h.update(repr(r).encode())
                k += 1
            out[dt] = (k, h.hexdigest())
    return out


class X4Varredura(unittest.TestCase):
    @unittest.skipUnless((os.environ.get("CONECTOR_SO") or "").startswith("x4_medir:"),
                         "CONECTOR_SO=x4_medir:<N>:<TABELA>[:rastro]")
    def test_medir(self):
        partes = os.environ["CONECTOR_SO"].split(":")
        for t in (os.environ.get("X4_TABELA") or partes[2]).split(","):
            self._medir(int(partes[1]), t, "rastro" in partes[3:], "antigo" in partes[3:])

    def _medir(self, n, t, rastro, antigo=False):
        reais = int(os.environ.get("X4_REAIS") or (TABS.get(t) or {}).get("registros") or n)
        r = medir(t, n, reais, rastro, antigo=antigo)
        g, cfim, _ = x2.por_linha(r, n)
        cc, cpico = x2.conc_por_linha(r, n)
        vals = [(p_, v) for _, m, _ in r["amostras"] for p_, v in m.items() if v is not None]
        grav = []
        if os.path.exists(x2.SAIDA + ".grav"):
            with open(x2.SAIDA + ".grav") as f:
                grav = [json.loads(ln) for ln in f if ln.strip()]
        gb = (lambda b: None if b is None else round(b * reais / 2 ** 30, 2))
        out = {"tabela": t, "reais": reais, "n": n, "antigo": antigo, "divisao": r["divisao"].get(t), "x1": any(x.get("x1") for x in grav),
               "grav_B_linha": g, "coord_B_linha": cfim, "conc_B_linha": cc, "conc_pico_MB": cpico,
               "pico_coord_MB": max((v for p_, v in vals if p_ == r["coord"]), default=None),
               "pico_grav_MB": max((v for p_, v in vals if p_ != r["coord"]), default=None),
               "linhas_s": r["linhas_s"], "segundos": r["segundos"],
               "proj_GB": {"gravador": gb(g), "coordenador": gb(cfim), "conciliacao": gb(cc)},
               "destino": r["destino"], "lidos": r["lidos"], "conferido": r["conferido"], "recusados": r["recusados"],
               "pend": r["pend"], "erro": r["erro"], "coord_fases": x2.fim_coord(r), "grav_ultima": grav[-1:],
               "pais_semeados": r["pais_semeados"], "pend_detalhe": list(PEND_DET)}
        print("\nX-4 " + json.dumps(out, default=str))
        for k, m, f in r["amostras"][::max(1, len(r["amostras"]) // 10)]:
            print("  %d linhas: %s %s" % (k, m, f))
        for sfx in (".rastro", ".delta"):
            if os.path.exists(x2.SAIDA + sfx):
                with open(x2.SAIDA + sfx) as f:
                    print(f.read()[:4000])
        try:
            with open(os.path.join(SAIDA_DIR, "x4-%s%s.json" % (t, "-antigo" if antigo else "")), "w") as f:
                f.write(json.dumps(out, default=str) + "\n")
        except OSError:
            pass


if __name__ == "__main__":
    unittest.main()
