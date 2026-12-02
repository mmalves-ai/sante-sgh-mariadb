"""X-2: memória do gravador DURANTE a TBCABTRILHA (evento_auditoria, 32,9 M linhas) pelo caminho REAL.

Ensaio 12 (X-1 ligada): o gravador cresceu ~300 B por linha a partir de ~2 M linhas, como antes da X-1. O teste da X-1
(cursor falso, sem `_tabela`) dava 1 B/linha. Aqui: o plano REAL da TBCABTRILHA (`mapa.carregar_execucao()` +
`carga_mapa.planejar`), o MariaDB do teste (controle e destino), os pais como já carregados (conector_origem) e o
coordenador com gravadores por fork (`paralelo.carregar`), com um leitor sintético no lugar do Firebird (linhas 100%
falsas). Mede o privado do GRAVADOR por linha lida entre 1/3 e o fim, e (X2_RASTRO=1) o tracemalloc por linha de código
dentro do gravador.

CONECTOR_SO=x2_medir:<linhas> roda a medida (sem afirmar); o teste de comportamento usa X2_LINHAS (padrão 600 mil)."""
import json
import os
import threading
import time
import unittest
from unittest import mock

from sante_conector import banco, carga_mapa, conferencia, controle, mapa, memoria, paralelo
from sante_conector.leitor import Leitor

T = "TBCABTRILHA"
NAT, NPAC, NUS = 50000, 20000, 40  # pais sintéticos (atendimentos, pacientes, usuários)
SAIDA = os.environ.get("X2_SAIDA") or "/trabalho/x2-medida.txt"


class _Lt(Leitor):
    """Leitor sintético (Leitor por herança: `paralelo.carregar` só usa gravadores com o leitor real)."""

    def __init__(self, n):  # noqa: super().__init__ abriria o Firebird
        self.n, self._colunas, self.servidas = n, {}, [0]

    def fechar(self):
        pass

    def tabelas(self):
        return [T, "HTPACIENTE", "TBUSERS_TBPAPEL"]

    def colunas(self, t):
        if t == T:
            cs = [("ID", 8), ("DATA_HORA_ACAO", 35), ("ID_TBOPCOES", 8), ("USUARIO", 37), ("ID_TBUSERS_TBPAPEL_LOGADO", 8),
                  ("MAQUINA_USUARIO", 37), ("ID_ATCABECATEND", 8), ("ID_TBNVLCRITICID", 8), ("FUSO_HORARIO_LOCAL", 37),
                  ("ID_TBTPACAOAUDIT", 8), ("ID_HTPACIENTE", 8)]
        elif t == "HTPACIENTE":
            cs = [("ID", 8), ("ID_RICADPAC", 8)]
        else:
            cs = [("ID", 8), ("USUARIO", 37)]
        return [{"nome": n, "tipo": "", "codigo_tipo": k, "bytes": 4 if k == 8 else 40, "subtipo": 0, "escala": 0,
                 "obrigatoria": n == "ID"} for n, k in cs]

    def chave_primaria(self, t):
        return ["ID"]

    def chaves_unicas_de(self, t):
        return [["ID"]]

    def contar(self, t):
        return self.n if t == T else (NPAC if t == "HTPACIENTE" else NUS)

    def generators(self):
        return {}

    def contar_generators(self):
        return 0

    def consultar(self, sql, params=None):
        return []

    def limites(self, t, pk):
        return (1, self.n) if t == T else (1, self.contar(t))

    def _linha(self, i):
        import datetime
        return (i, datetime.datetime(2020, 1, 1) + datetime.timedelta(seconds=i), 1 + i % 30, "U%d" % (1 + i % NUS),
                None if i % 3 else 1 + i % NUS, "MAQ%d" % (i % 500), None if i % 4 == 0 else 1 + (i * 7919) % NAT,
                1 + i % 3, "-03:00", 1 + i % 20, None if i % 2 else 1 + (i * 104729) % NPAC)

    def ler_faixa(self, t, pk, ini, fim, colunas=None):
        nomes = [c["nome"] for c in self.colunas(t)]
        sel = [nomes.index(c) for c in colunas] if colunas else list(range(len(nomes)))
        lo, hi = max(ini, 1), min(fim, self.n + 1)

        def linhas():
            for i in range(lo, hi):
                x = self._linha(i)
                self.servidas[0] = i
                yield tuple(x[k] for k in sel)
        return [nomes[k] for k in sel], linhas()

    def ler_tudo(self, t, colunas=None):
        if t == T:
            return self.ler_faixa(t, "ID", 1, self.n + 1, colunas)
        nomes = [c["nome"] for c in self.colunas(t)]
        sel = [nomes.index(c) for c in colunas] if colunas else list(range(len(nomes)))
        if t == "HTPACIENTE":
            rows = [(i, i) for i in range(1, NPAC + 1)]
        else:
            rows = [(i, "U%d" % i) for i in range(1, NUS + 1)]
        return [nomes[k] for k in sel], iter([tuple(r[k] for k in sel) for r in rows])


def _privado(pid):
    try:
        with open("/proc/%d/smaps_rollup" % pid) as f:
            return sum(int(ln.split()[1]) for ln in f if ln.startswith(("Private_Clean:", "Private_Dirty:"))) // 1024
    except OSError:
        return None


def _filhos():
    eu, pais = os.getpid(), {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open("/proc/%s/stat" % d) as f:
                    pais[int(d)] = int(f.read().rsplit(")", 1)[1].split()[1])
            except (OSError, IndexError, ValueError):
                pass
    out = []
    for pid in pais:
        x = pid
        while x in pais and x > 1:
            x = pais[x]
            if x == eu:
                out.append(pid)
                break
    return out


def _estruturas(cm):
    """Tamanhos das estruturas do gravador na tabela em curso (só contagens)."""
    ex = dict.get(cm.existente, T)
    v = cm.vistas.get(T)
    o = next((x for k, x in cm.origem.items() if k.startswith("evento_auditoria")), None)
    r = {"existente": type(ex).__name__, "vistas": type(v).__name__, "origem": type(o).__name__,
         "pend": len(cm.pend), "buf": len(cm._buf), "diario": len(cm._diario), "prop": len(cm.prop._pend),
         "x1": cm.__dict__.get("_x1_grande") is not None}
    if hasattr(ex, "_loc"):
        r.update(loc=dict.__len__(ex._loc), lru=len(ex._lru), apag=len(ex._apag))
    elif isinstance(ex, dict):
        r["existente_n"] = dict.__len__(ex)
    if hasattr(v, "atual"):
        r.update(vistas_atual=len(v.atual), vistas_partes=len(v.partes))
    elif isinstance(v, (set, dict)):
        r["vistas_n"] = len(v)
    for k in ("_origem_pai", "_alt", "_reemitidas", "_reemitidas_fim", "_avisos_ant", "_ad_chaves", "_ad_lote",
              "_lido_cab", "por_tabela"):
        x = cm.__dict__.get(k)
        if isinstance(x, dict):
            r[k] = sum(len(y) if isinstance(y, (dict, set, list)) else 1 for y in x.values())
    return r


def _instrumentar(n, rastro):
    """No gravador (fork): a cada commit da tabela, a marca por 250 mil linhas (privado e estruturas) e, com `rastro`,
    o tracemalloc da linha n/3 a 2n/3 (crescimento por linha de código)."""
    podar0 = carga_mapa.CargaMapa._x1_podar
    est = {"prox": 250000, "ini": None}
    a1, a2 = n // 3, 2 * n // 3

    def podar(self):
        podar0(self)
        if self.__dict__.get("_tab_atual") != T or not paralelo._ATIVO[0]:
            return
        v = self.vistas.get(T)
        k = len(v) if v is not None else 0
        if rastro:
            import tracemalloc
            if est["ini"] is None and k >= a1:
                memoria.liberar()
                tracemalloc.start(3)
                est["ini"] = (k, tracemalloc.take_snapshot())
            elif est["ini"] is not None and est["ini"] != "feito" and k >= a2:
                k0, s0 = est["ini"]
                s1 = tracemalloc.take_snapshot()
                d = s1.compare_to(s0, "traceback")
                with open(SAIDA + ".rastro", "w") as f:
                    f.write("linhas %d -> %d\n" % (k0, k))
                    for s in d[:25]:
                        f.write("%.1f B/linha %d obj | %s\n" % (s.size_diff / (k - k0), s.count_diff, " <- ".join(
                            "%s:%d" % (os.path.basename(fr.filename), fr.lineno) for fr in s.traceback)))
                tracemalloc.stop()
                est["ini"] = "feito"
        if k >= est["prox"]:
            est["prox"] += 250000
            with open(SAIDA + ".grav", "a") as f:
                f.write(json.dumps(dict(_estruturas(self), linhas=k, privado=memoria.medir()["privado_mb"])) + "\n")
    return podar


FASE = ["leitura"]


def _fases():
    """Coordenador: a fase em curso (a amostra a leva) nas funções do fim da tabela; gravador: o tamanho de cada
    operação grande da diferença que vai pelo canal (SAIDA.delta)."""
    import pickle

    def marcar(nome, f0):
        def f(*a, **kw):
            if os.getpid() != COORD[0]:
                return f0(*a, **kw)
            ant, FASE[0] = FASE[0], nome
            MARCAS.setdefault("antes de " + nome, _privado(os.getpid()))
            try:
                return f0(*a, **kw)
            finally:
                FASE[0] = "depois de " + nome if ant == "leitura" else ant
                MARCAS["depois de " + nome] = _privado(os.getpid())
        return f
    partir0 = paralelo._partir

    def partir(ops, n=None):
        if os.getpid() != COORD[0]:
            with open(SAIDA + ".delta", "a") as fh:
                for quem, nome, op, k, x in ops:
                    tam = len(pickle.dumps(x, protocol=pickle.HIGHEST_PROTOCOL))
                    if tam >= 1 << 20:
                        fh.write("%s %s %s %s %s %.1f MB\n" % (quem, nome, op, k, type(x).__name__, tam / 2 ** 20))
        return partir0(ops, n)
    return [mock.patch.object(paralelo, "_juntar", marcar("juntar", paralelo._juntar)),
            mock.patch.object(paralelo, "_partir", partir),
            mock.patch.object(carga_mapa.CargaMapa, "conciliar", marcar("conciliar", carga_mapa.CargaMapa.conciliar)),
            mock.patch.object(carga_mapa.CargaMapa, "_conferir_filho_pai",
                              marcar("filho_pai", carga_mapa.CargaMapa._conferir_filho_pai))]


COORD, MARCAS = [0], {}


def medir(n, rastro=False):
    """Carga da TBCABTRILHA sintética de `n` linhas. Devolve {amostras: [(linhas servidas, {pid: privado MB})],
    erros, coordenador: pid}."""
    COORD[0], FASE[0] = os.getpid(), "leitura"
    MARCAS.clear()
    for sfx in ("", ".grav", ".rastro", ".delta"):
        try:
            os.unlink(SAIDA + sfx)
        except OSError:
            pass
    codigo = "cfx2trilha"
    cliente, ctl = "cliente_" + codigo, controle.nome_ctl(codigo)
    me = mapa.carregar_execucao()
    plan0 = carga_mapa.planejar

    def planejar(m, presentes):
        return [p for p in plan0(m, presentes) if p["tabela"] == T]
    root = banco.conectar(None, multi=True)
    lt = _Lt(n)
    amostras, parar = [], threading.Event()

    def vigiar():
        while not parar.wait(1.0):
            amostras.append((lt.servidas[0], {pid: _privado(pid) for pid in [os.getpid()] + _filhos()}, FASE[0]))
    try:
        with root.cursor() as cur:
            for b in (cliente, ctl):
                cur.execute("DROP DATABASE IF EXISTS `%s`" % b)
            cur.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % cliente)
        controle.preparar(root, codigo, cliente)
        plano = planejar(me, {T})
        root.select_db(cliente)
        banco.aplicar_script(root, conferencia.ddl_destino(plano))
        with root.cursor() as cur:  # os pais como já carregados (outra tabela, outra execução)
            pais = [("ATCABECATEND", NAT), ("RICADPAC", NPAC), ("TBUSERS", NUS), ("TBOPCOES", 30),
                    ("TBNVLCRITICID", 3), ("TBTPACAOAUDIT", 20), ("TBUSERS_TBPAPEL", NUS), ("HTPACIENTE", NPAC)]
            for t, q in pais:
                ks = [("U%d" % i) if t == "TBUSERS" else str(i) for i in range(1, q + 1)]
                for j in range(0, len(ks), 5000):
                    cur.executemany("INSERT INTO `%s`.conector_origem (tabela_origem, chave_original, entidade_destino,"
                                    " id_destino, hash_linha, imagem_id, criado_em) VALUES (%%s,%%s,'externo',%%s,%%s,0,"
                                    "UTC_TIMESTAMP(3))" % ctl, [(t, k, i + 1, b"\0" * 16)
                                                                for i, k in enumerate(ks[j:j + 5000], j)])
        cc = banco.conectar(cliente, autocommit=False)
        th = threading.Thread(target=vigiar, daemon=True)
        th.start()
        env = {"CONECTOR_GRAVADORES": "2", "CONECTOR_SO": "", "CONECTOR_ADIAR": "", "CONECTOR_X2_MIN": "1"}
        try:
            fs = _fases()
            with mock.patch.dict(os.environ, env), mock.patch.object(carga_mapa, "planejar", planejar), \
                    mock.patch.object(carga_mapa.CargaMapa, "_x1_podar", _instrumentar(n, rastro)), \
                    fs[0], fs[1], fs[2], fs[3]:
                c = carga_mapa.CargaMapa(lt, cc, ctl, 1, 1, me)
                res = c.executar({T}, {T: n})
        finally:
            parar.set()
            th.join()
            cc.close()
        ent = res["entidades"].get("evento_auditoria") or {}
        return {"amostras": amostras, "coord": os.getpid(), "destino": ent.get("registros_destino"),
                "marcas": dict(MARCAS), "lidos": ent.get("registros_origem"), "conferido": ent.get("conferido"),
                "filho_pai": res.get("filho_pai"),
                "recusados": ent.get("recusados"), "pend": res["pendencias"]["por_regra"]}
    finally:
        with root.cursor() as cur:
            for b in (cliente, ctl):
                cur.execute("DROP DATABASE IF EXISTS `%s`" % b)
        root.close()


def por_linha(r, n):
    """B por linha: o gravador (o filho que mais cresce, inclinação por mínimos quadrados do privado entre n/3 e 0,95 n
    linhas servidas: a poda faz o privado oscilar) e o coordenador no fim (privado antes da conciliação, já com a junção
    da tabela, menos a última amostra da leitura, sobre as n linhas)."""
    am = [(k, m) for k, m, f in r["amostras"] if k and f == "leitura"]
    jan = [(k, m) for k, m in am if n // 3 <= k <= int(n * 0.95)]
    incl = {}
    for pid in {p for _, m in jan for p in m} - {r["coord"]}:
        xs = [(k, m[pid]) for k, m in jan if m.get(pid) is not None]
        if len(xs) >= 5:
            mx, my = sum(x for x, _ in xs) / len(xs), sum(y for _, y in xs) / len(xs)
            sxx = sum((x - mx) ** 2 for x, _ in xs)
            incl[pid] = sum((x - mx) * (y - my) for x, y in xs) / sxx * 2 ** 20 if sxx else 0.0
    grav = max(incl.values()) if incl else None
    c0 = am[-1][1].get(r["coord"]) if am else None
    c1 = r["marcas"].get("antes de conciliar")
    coord = max(0, c1 - c0 - FIXO_COORD_MB) * 2 ** 20 / n if c0 is not None and c1 is not None else None
    return grav, coord, (n // 3, int(n * 0.95))


# o coordenador cresce ~26 MB do fim da leitura até a conciliação, IGUAL com 600 mil e 1,5 M linhas (medido: +27 MB nas
# duas): custo fixo do fim da carga (fase 2, assinaturas, sequências), não por linha; a meta de B por linha vale acima
FIXO_COORD_MB = 32


def fim_coord(r):
    """Coordenador: o privado no fim da leitura e o pico e o último valor de cada fase do fim (MB)."""
    out, base = {}, None
    for k, m, f in r["amostras"]:
        x = m.get(r["coord"])
        if x is None:
            continue
        if f == "leitura":
            base = x
            continue
        a = out.setdefault(f, [x, x])
        a[0], a[1] = max(a[0], x), x
    return {"leitura": base, **{f: {"pico": a[0], "fim": a[1]} for f, a in out.items()}}


# X-3: a conciliação em fluxo tem custo fixo (baldes de ~50 mil chaves conferidos um a um, lote do cursor do destino),
# não por linha; a meta de B por linha (50) vale acima dele
FIXO_CONC_MB = 32


def conc_por_linha(r, n):
    """X-3: B por linha do coordenador DURANTE a conciliação (pico amostrado na fase `conciliar` menos o privado antes
    dela, acima do fixo FIXO_CONC_MB) e o pico em MB."""
    c0 = r["marcas"].get("antes de conciliar")
    pk = [m.get(r["coord"]) for _, m, f in r["amostras"] if f == "conciliar" and m.get(r["coord"]) is not None]
    pk.append(r["marcas"].get("depois de conciliar") or 0)
    if c0 is None:
        return None, None
    return max(0, max(pk) - c0 - FIXO_CONC_MB) * 2 ** 20 / n, max(pk) - c0


def _rastrear_conc(f0):
    """X-3 (CONECTOR_SO=x2_medir:<N>:x3rastro): tracemalloc da conciliação em fluxo (pico e o que fica, por linha)."""
    def f(self, *a, **kw):
        import tracemalloc
        tracemalloc.start(4)
        s0 = tracemalloc.take_snapshot()
        try:
            return f0(self, *a, **kw)
        finally:
            atual, pico = tracemalloc.get_traced_memory()
            s1 = tracemalloc.take_snapshot()
            tracemalloc.stop()
            print("\nX-3 rastro: pico %.1f MB, fica %.1f MB" % (pico / 2 ** 20, atual / 2 ** 20))
            for st in s1.compare_to(s0, "traceback")[:6]:
                print("  %+.1f MB %s" % (st.size_diff / 2 ** 20, " <- ".join(str(x) for x in st.traceback[:4])))
    return f


class X2Trilha(unittest.TestCase):
    @unittest.skipUnless((os.environ.get("CONECTOR_SO") or "").startswith("x2_medir:"), "CONECTOR_SO=x2_medir:<N>")
    def test_medir(self):
        n = int(os.environ["CONECTOR_SO"].split(":")[1])
        rastro = os.environ.get("X2_RASTRO") == "1" or (os.environ["CONECTOR_SO"].split(":") + [""])[2] == "rastro"
        t0 = time.monotonic()
        # X-3: CONECTOR_SO=x2_medir:<N>:antigo mede a conciliação pelo caminho antigo (CONECTOR_X3=0), para comparar
        with mock.patch.dict(os.environ, {"CONECTOR_X3": "0" if "antigo" in os.environ["CONECTOR_SO"].split(":")[2:]
                                          else os.environ.get("CONECTOR_X3", "")}):
            if "x3rastro" in os.environ["CONECTOR_SO"].split(":")[2:]:
                with mock.patch.object(carga_mapa.CargaMapa, "conciliar", _rastrear_conc(carga_mapa.CargaMapa.conciliar)):
                    r = medir(n, rastro)
            else:
                r = medir(n, rastro)
        g, c, ab = por_linha(r, n)
        print("\nX-2 medida %d linhas em %.0f s: gravador %s B/linha, coordenador %s B/linha no fim (linhas %s); destino "
              "%s, lidos %s, conferido %s, recusados %s, pendências %s, filho_pai %s, marcas %s" % (
                  n, time.monotonic() - t0, g, c, ab, r["destino"], r["lidos"], r["conferido"], r["recusados"],
                  r["pend"], r["filho_pai"], r["marcas"]))
        for k, m, f in r["amostras"][::max(1, len(r["amostras"]) // 12)]:
            print("  %d linhas: %s %s" % (k, m, f))
        print("coordenador por fase (MB): %s" % fim_coord(r))
        print("X-3 conciliação: %s B/linha acima de %d MB (pico %s MB acima do antes)" % (
            conc_por_linha(r, n)[0], FIXO_CONC_MB, conc_por_linha(r, n)[1]))
        for sfx in (".grav", ".rastro", ".delta"):
            if os.path.exists(SAIDA + sfx):
                with open(SAIDA + sfx) as f:
                    print(f.read())

    @unittest.skipIf((os.environ.get("CONECTOR_SO") or "").startswith("x2_medir:"), "só a medida")
    def test_regressao(self):
        """X-2: TBCABTRILHA sintética (X2_LINHAS, padrão 600 mil) inteira num gravador com a X-1: o gravador cresce no
        máximo 15 B por linha durante a tabela; o coordenador, no máximo 15 B por linha no fim (junção da tabela, antes
        da conciliação); o destino tem as linhas lidas e a conciliação e o filho -> pai conferem."""
        n = int(os.environ.get("X2_LINHAS") or 600000)
        r = medir(n)
        g, c, _ = por_linha(r, n)
        self.assertEqual(r["destino"], n)
        self.assertEqual(r["lidos"], n)
        self.assertTrue(r["conferido"])
        fp = [x for x in (r["filho_pai"] or {}).values() if x["verificados"]]
        self.assertTrue(fp and all(x["conferido"] for x in fp), r["filho_pai"])
        self.assertIsNotNone(g)
        self.assertLessEqual(g, 15.0, "gravador %.1f B/linha" % g)
        self.assertIsNotNone(c)
        self.assertLessEqual(c, 15.0, "coordenador %.1f B/linha no fim" % c)
        cc, pico = conc_por_linha(r, n)  # X-3: conciliação em fluxo
        self.assertIsNotNone(cc)
        self.assertLessEqual(cc, 50.0, "conciliação %.1f B/linha (pico %.0f MB acima do antes)" % (cc, pico))


if __name__ == "__main__":
    unittest.main()
