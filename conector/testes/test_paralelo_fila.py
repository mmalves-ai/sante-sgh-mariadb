"""carga-velocidade W2: fila por dependência, sem barreira de onda (`paralelo._Fila`, `_Agenda`).

1. Grafo sintético (sem banco): a tabela lenta não bloqueia as irmãs independentes nem os filhos delas; o filho só fica
   pronto depois que o pai foi JUNTADO (relatado não basta); a tabela dividida libera o filho só com todas as partes
   juntadas; a liberação do de-para espera a tabela e todas as ligadas a ela.
   K1: o conflito de trava (complemento/adotar x chave estrangeira) é exclusão, não precedência; as pequenas do mesmo
   destino seguem no mesmo gravador (test_paralelo_k1.py tem o grafo).
2. Equivalência na carga sintética (dados falsos, fatias `exemplo`, `exemplo_v2` e `exemplo_w2` com 3 gravadores): fila x
   CONECTOR_FILA_PRECEDENCIA=1 (a fila de antes da K1) x CONECTOR_ONDAS=1 dão o mesmo conector_origem (fora o id), as mesmas pendências e as mesmas marcas de continuação
   (tabela e onda); em toda tarefa entregue pela fila, as tabelas ligadas antes dela já estavam juntadas."""
import os
import time
import unittest
from unittest import mock

from sante_conector import controle, paralelo, sintetica


def _fila(refs, total, puladas=(), grandes=None, partes=None):
    grandes, partes = grandes or {}, partes or {}

    def partes_de(i):
        q = partes.get(i, 1)
        if q == 1:
            return [(grandes.get(i, 1), (i, 0), i)]
        return [(grandes.get(i, 1) / q, (i, j), (i, j, q)) for j in range(q)]
    return paralelo._Fila(refs, total, set(puladas), partes_de)


class GrafoSintetico(unittest.TestCase):
    # 0 lenta (grande, sem ligação); 1 e 2 independentes; 3 filho de 1; 4 filho de 3 e de 2; 5 filho de 0
    REFS = {3: {1}, 4: {3, 2}, 5: {0}}

    def test_lenta_nao_bloqueia_irmas_nem_os_filhos_delas(self):
        f = _fila(self.REFS, 6, grandes={0: 1000})
        self.assertEqual(f.livres, {(0, 0), (1, 0), (2, 0)})
        self.assertEqual(f.pegar(), ((0, 0), 0))  # a maior primeiro
        self.assertEqual(f.pegar()[1], 1)
        self.assertEqual(f.pegar()[1], 2)
        # 1 terminou e foi juntada enquanto 0 segue: 3 fica pronta (na onda antiga esperaria a 0)
        self.assertTrue(f.relatar(1))
        self.assertEqual(f.juntar([1]), ([1], [3]))
        f.preparar([3])
        self.assertEqual(f.pegar()[1], 3)
        self.assertTrue(f.relatar(3))
        self.assertEqual(f.juntar([3]), ([3], []))  # 4 ainda espera a 2
        self.assertTrue(f.relatar(2))
        self.assertEqual(f.juntar([2]), ([2], [4]))
        f.preparar([4])
        self.assertEqual(f.pegar()[1], 4)
        self.assertNotIn(5, f.preparadas)  # filho da lenta: só depois dela
        f.relatar(4)
        f.juntar([4])
        f.relatar(0)
        self.assertEqual(f.juntar([0]), ([0], [5]))
        f.preparar([5])
        f.relatar(f.pegar()[1])
        f.juntar([5])
        self.assertTrue(f.acabou())
        # a onda antiga punha 3 e 5 juntas na onda 1, depois da 0
        self.assertEqual(paralelo.ondas([{"tabela": "T%d" % i, "destinos": ["d%d" % i]} for i in range(6)],
                                        {"deps": [{"tabela": "T%d" % j, "depende_de": "T%d" % i}
                                                  for j, ds in self.REFS.items() for i in ds]}),
                         [[0, 1, 2], [3, 5], [4]])

    def test_filho_so_depois_do_pai_juntado(self):
        f = _fila({1: {0}}, 2)
        f.pegar()
        self.assertTrue(f.relatar(0))  # relatada: o estado ainda está no gravador
        self.assertEqual(f.livres, set())
        self.assertNotIn(1, f.preparadas)
        self.assertTrue(f.espera(0))  # o gravador devolve o estado já
        self.assertEqual(f.juntar([0]), ([0], [1]))

    def test_dividida_libera_o_filho_so_com_todas_as_partes_juntadas(self):
        f = _fila({1: {0}}, 2, grandes={0: 900}, partes={0: 3})
        self.assertEqual(f.livres, {(0, 0), (0, 1), (0, 2)})
        for _ in range(3):
            f.pegar()
        self.assertFalse(f.relatar(0))
        self.assertFalse(f.relatar(0))
        self.assertTrue(f.relatar(0))
        self.assertEqual(f.juntar([0, 0]), ([], []))
        self.assertEqual(f.juntar([0]), ([0], [1]))

    def test_elegiveis_e_puladas(self):
        f = _fila({1: {0}, 2: {1}}, 3, puladas={0})
        self.assertEqual(f.livres, {(1, 0)})  # a pulada conta como concluída
        self.assertIsNone(f.pegar(frozenset({(2, 0)})))  # só pega tarefa pronta quando o gravador nasceu
        self.assertEqual(f.pegar(frozenset({(1, 0)}))[1], 1)

    def test_liberacao_do_depara(self):
        f = _fila({1: {0}, 2: {0}}, 3)
        f.pegar()
        f.relatar(0)
        f.juntar([0])
        self.assertFalse(f.livre(0))  # 1 e 2 ainda usam
        f.preparar([1, 2])
        for _ in range(2):
            i = f.pegar()[1]
            f.relatar(i)
            f.juntar([i])
        self.assertTrue(all(f.livre(j) for j in range(3)))


def _foto(cc, ctl, fatia=""):
    foto = {}
    with cc.cursor() as c:
        if fatia == "exemplo_k1":  # L1: a chave estrangeira do filho preenchida (quantas e a soma dos pais)
            c.execute("SELECT COUNT(pai_id), COALESCE(SUM(pai_id), 0) FROM exk_filho")
            foto["exk_filho_pai"] = tuple(int(x) for x in c.fetchone())
        if fatia == "exemplo_v7":  # V7: a chave do filho fica NULL; o complemento do pai, todo
            c.execute("SELECT COUNT(*), COUNT(pai_id) FROM exv_filho")
            foto["exv_filho"] = tuple(int(x) for x in c.fetchone())
            c.execute("SELECT COUNT(*), COUNT(titulo) FROM exv_pai")
            foto["exv_pai"] = tuple(int(x) for x in c.fetchone())
        c.execute("SELECT tabela_origem, chave_original, entidade_destino, id_destino, hash_linha, hash_destino,"
                  " regra_recusa, gravidade_recusa FROM `%s`.conector_origem ORDER BY 1, 2, 3" % ctl)
        foto["conector_origem"] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT tabela_origem, chave_original, regra, gravidade, detalhe FROM `%s`.pendencia"
                  " ORDER BY 1, 2, 3, 4, 5" % ctl)
        foto["pendencia"] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT DISTINCT tabela_origem, onda FROM `%s`.conector_tabela_concluida ORDER BY 1, 2" % ctl)
        foto["marcas"] = [tuple(x) for x in c.fetchall()]
    return foto


def _comparavel(foto, divididas):
    """O id_destino entra na comparação, fora o da tabela dividida (o bloco de ids reservado por parte depende da ordem
    dos gravadores: só nulo ou não); mais a contagem e a soma dos ids por destino, sem as divididas."""
    co, agreg = [], {}
    for x in foto["conector_origem"]:
        div = x[0] in divididas
        co.append(x[:3] + ((x[3] is None) if div else x[3],) + x[4:])
        if not div and x[3] is not None:
            a = agreg.setdefault(x[2], [0, 0])
            a[0] += 1
            a[1] += int(x[3])
    return dict(foto, conector_origem=co, ids_por_destino=agreg)


class Equivalencia(unittest.TestCase):
    def _rodar(self, fatia, env_extra=None, divide=False, encadeia=False, forcadas=()):
        """`forcadas`: modos a mais da fila, (nome, (tabela A, tabela B)), em que B só é pegada com A relatada."""
        from sante_conector import conferencia
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo(fatia))
        fotos, tempos, entregues, divididas = {}, {}, [], set()
        pegar0, divisivel0, seguir0 = paralelo._Fila.pegar, paralelo.divisivel, paralelo._Fila.seguir
        relatar0, bloqueada0 = paralelo._Fila.relatar, paralelo._Fila.bloqueada
        proxima0, sinc0, init0 = paralelo._Agenda.proxima, paralelo._Agenda.sincronizar, paralelo._Agenda.__init__
        seguidas, gravs = {}, {}
        gravador0 = paralelo._Matriz.gravador
        # L1: intervalos pegar -> relatar por fila ({id da fila: {tabela: [início, fim]}}) e pares em conflito
        relogio, intervalos, pares = [0], {}, {}
        # L1: conferência independente do `seguir`: o que o gravador tinha (fila.feitas no nascimento/sincronização,
        # observado aqui) mais o que ele relatou (observado no `proxima`), nunca o `base`/`feitas_aqui` do código
        ag, snap, rel, cur, forca = [None], {}, {}, [None], [None]
        logs, linha_log0 = {}, paralelo._linha_log

        def linha_log(cm, texto):  # L1: o preparo da fila medido no log da execução
            logs.setdefault(modo, []).append(texto)
            return linha_log0(cm, texto)

        def marca(fila, i, k):
            relogio[0] += 1
            iv = intervalos.setdefault((modo, id(fila)), {}).setdefault(i, [None, None])
            iv[k] = relogio[0] if k == 1 or iv[0] is None else iv[0]
            pares.setdefault((modo, id(fila)), {k_: set(v) for k_, v in fila.conf.items()})

        def init(self_, *a, **k):
            init0(self_, *a, **k)
            ag[0] = self_

        def proxima(self_, con, feito, rid=None):
            cur[0] = con
            if feito is not None:
                rel.setdefault(con, []).append(feito if isinstance(feito, int) else feito[0])
            return proxima0(self_, con, feito, rid)

        def sincronizar(self_, con):
            r = sinc0(self_, con)
            snap[con], rel[con] = frozenset(self_.fila.feitas), []
            return r

        def relatar(self_, i):
            marca(self_, i, 1)
            return relatar0(self_, i)

        def bloqueada(self_, i):  # L1: ordem forçada do par em conflito (B só com A relatada)
            if forca[0] and ag[0] is not None:
                nomes = [p["tabela"] for p in ag[0].cm.plano]
                a, b = (nomes.index(x) if x in nomes else -1 for x in forca[0])
                if i == b and a >= 0 and a not in self_.feitas and \
                        self_.relatadas.get(a, 0) < max(self_.nparte.get(a, 1), 1):
                    return True
            return bloqueada0(self_, i)

        def gravador(self_):  # K2: gravadores criados por modo
            gravs[modo] = gravs.get(modo, 0) + 1
            r = gravador0(self_)
            if ag[0] is not None:
                snap[r[0]], rel[r[0]] = frozenset(ag[0].fila.feitas), []
            return r

        def divisivel(cm, p, contagens):
            r = divisivel0(cm, p, contagens)
            if r:
                divididas.add(p["tabela"])
            return r

        def pegar(self_, elegiveis=None, cabe=None, pais_mb=None, ocupado=False):  # toda tarefa entregue: as tabelas ligadas antes já juntadas
            r = pegar0(self_, elegiveis, cabe, pais_mb, ocupado)
            if r is not None:
                entregues.append((r[0][0], self_.refs[r[0][0]] <= self_.feitas))
                marca(self_, r[0][0], 0)
            return r

        def seguir(self_, i, base, feitas_aqui, m=None):  # K1: a seguida dependia só do juntado ou do feito ali
            s = seguir0(self_, i, base, feitas_aqui)
            if s is not None:
                pl = ag[0].cm.plano
                tem = snap.get(cur[0], frozenset()) | set(rel.get(cur[0], ()))
                ok = i in rel.get(cur[0], ()) and self_.refs[s] <= tem and pl[s]["destinos"][0] == pl[i]["destinos"][0]
                entregues.append((s, ok))
                seguidas[modo] = seguidas.get(modo, 0) + 1
                marca(self_, s, 0)
            return s
        fila_env = {"CONECTOR_ONDAS": "", "CONECTOR_FILA_PRECEDENCIA": ""}
        for modo, env in (("ondas", {"CONECTOR_ONDAS": "1"}),
                          ("precedencia", {"CONECTOR_ONDAS": "", "CONECTOR_FILA_PRECEDENCIA": "1"}),
                          ("fila", {"CONECTOR_ONDAS": "", "CONECTOR_FILA_PRECEDENCIA": ""}),
                          # K2: o caminho anterior (um gravador novo a cada devolução do estado)
                          ("por_tabela", {"CONECTOR_ONDAS": "", "CONECTOR_FILA_PRECEDENCIA": "",
                                          "CONECTOR_GRAVADOR_POR_TABELA": "1"})) + \
                tuple((m, fila_env) for m, _ab in forcadas):
            forca[0], ag[0] = dict(forcadas).get(modo), None
            with mock.patch.dict(os.environ, dict(env, CONECTOR_GRAVADORES="3", **(env_extra or {}))), \
                    mock.patch.object(paralelo._Fila, "pegar", pegar), \
                    mock.patch.object(paralelo._Fila, "seguir", seguir), \
                    mock.patch.object(paralelo, "divisivel", divisivel), \
                    mock.patch.object(paralelo._Matriz, "gravador", gravador), \
                    mock.patch.object(paralelo._Fila, "relatar", relatar), \
                    mock.patch.object(paralelo._Fila, "bloqueada", bloqueada), \
                    mock.patch.object(paralelo._Agenda, "__init__", init), \
                    mock.patch.object(paralelo._Agenda, "proxima", proxima), \
                    mock.patch.object(paralelo._Agenda, "sincronizar", sincronizar), \
                    mock.patch.object(paralelo, "_linha_log", linha_log):
                t0 = time.monotonic()
                r = conferencia.conferir(fatia, depois_da_primeira=lambda cc, m=modo: fotos.__setitem__(
                    m, _foto(cc, ctl, fatia)))
                tempos[modo] = round(time.monotonic() - t0, 2)
            self.assertEqual(r["erros"], [], modo)
        self.assertTrue(entregues)
        for m in tempos:  # L1: uma linha de preparo por carga (a conferência carrega duas vezes)
            prep = [x for x in logs.get(m, ()) if x.startswith("preparo da fila:")]
            self.assertEqual(len(prep), 2, m)
            for x in prep:
                self.assertRegex(x, r"^preparo da fila: matriz \d+\.\d s, fks_banco \d+\.\d s, ondas \d+\.\d s$")
        self.assertEqual([i for i, ok in entregues if not ok], [])
        self.assertEqual(bool(divididas), divide)
        fotos = {m: _comparavel(f, divididas) for m, f in fotos.items()}
        self._k1_pai = fotos["ondas"].get("exk_filho_pai")
        self.assertTrue(fotos["ondas"]["ids_por_destino"])
        for k in fotos["ondas"]:
            self.assertEqual(fotos["fila"][k], fotos["ondas"][k], k)
            self.assertEqual(fotos["precedencia"][k], fotos["ondas"][k], k)
            self.assertEqual(fotos["por_tabela"][k], fotos["ondas"][k], k)
            for m, _ab in forcadas:  # L1: as duas ordens do par em conflito, a mesma foto
                self.assertEqual(fotos[m][k], fotos["ondas"][k], (m, k))
        for (m, _f), ivs in intervalos.items():  # L1: o par em conflito nunca se sobrepõe (pegar -> relatar)
            for i, js in pares[(m, _f)].items():
                for j in js:
                    if i in ivs and j in ivs:
                        a, b = ivs[i], ivs[j]
                        self.assertTrue(a[1] < b[0] or b[1] < a[0], (m, i, j, a, b))
        self.assertNotIn("precedencia", seguidas)
        if encadeia is not None:  # None (V7): o encadeamento PAI -> COMP depende do tempo; não se confere
            self.assertEqual("fila" in seguidas, encadeia)  # CONECTOR_FILA_PRECEDENCIA=1: nada encadeado
        self.assertLessEqual(gravs["fila"], gravs["por_tabela"])
        ls = {m: round(len(fotos["fila"]["conector_origem"]) / t) for m, t in tempos.items()}
        print("fila x precedencia x ondas %s: %d linhas no conector_origem, %d divididas, %d seguidas, segundos %s, "
              "linhas/s %s, gravadores criados %s" % (fatia, len(fotos["fila"]["conector_origem"]), len(divididas),
                                                         seguidas.get("fila", 0), tempos, ls, gravs))
        return gravs, intervalos, pares

    def test_exemplo(self):
        self._rodar("exemplo")

    def test_exemplo_v2(self):
        self._rodar("exemplo_v2")

    def test_exemplo_w2(self):  # tabela lenta e duas cadeias independentes (perfil da W2)
        self._rodar("exemplo_w2")

    def test_exemplo_k1(self):  # K1: conflito de trava (complemento x chave estrangeira) e pequenas do mesmo destino
        # L1: a chave estrangeira do filho preenchida pelo de-para do pai; as duas ordens do par forçadas, a mesma foto
        from sante_conector.sintetica_d import exemplo_k1 as k1
        _g, ivs, pares = self._rodar("exemplo_k1", encadeia=True, forcadas=(("comp_primeiro", (k1.COMP, k1.FILHO)),
                                                                          ("filho_primeiro", (k1.FILHO, k1.COMP))))
        comp, filho = k1.TABS.index(k1.COMP), k1.TABS.index(k1.FILHO)
        self.assertEqual(self._k1_pai[0], k1.NF)  # todo filho com o pai achado pelo de-para
        for m in ("fila", "comp_primeiro", "filho_primeiro"):
            cargas = [f for (mm, f) in pares if mm == m and filho in pares[(mm, f)].get(comp, ())]
            self.assertTrue(cargas, m)  # o par é conflito (exclusão), não precedência
            for f in cargas:
                a, b = ivs[(m, f)].get(comp), ivs[(m, f)].get(filho)
                if a and b and m != "fila":
                    self.assertTrue(a[1] < b[0] if m == "comp_primeiro" else b[1] < a[0], (m, a, b))

    def test_exemplo_v7(self):  # V7 (L1+): filho sem coluna para o pai; as duas ordens forçadas e a fila, a mesma foto
        from sante_conector.sintetica_d import exemplo_v7 as v7
        _g, ivs, pares = self._rodar("exemplo_v7", encadeia=None, forcadas=(("comp_primeiro", (v7.COMP, v7.FILHO)),
                                                                          ("filho_primeiro", (v7.FILHO, v7.COMP))))
        comp, filho = v7.TABS.index(v7.COMP), v7.TABS.index(v7.FILHO)
        for m in ("fila", "comp_primeiro", "filho_primeiro"):
            cargas = [f for (mm, f) in pares if mm == m and filho in pares[(mm, f)].get(comp, ())]
            self.assertTrue(cargas, m)  # o par é conflito (exclusão), não precedência
            for f in cargas:
                a, b = ivs[(m, f)].get(comp), ivs[(m, f)].get(filho)
                if a and b and m != "fila":
                    self.assertTrue(a[1] < b[0] if m == "comp_primeiro" else b[1] < a[0], (m, a, b))
        with mock.patch.dict(os.environ, {"CONECTOR_L1_SEM_COLUNA": "0"}):  # a regra anterior: precedência
            _g, ivs, pares = self._rodar("exemplo_v7", encadeia=None)
        self.assertFalse([f for (mm, f) in pares if mm == "fila" and filho in pares[(mm, f)].get(comp, ())])

    def test_exemplo_k2(self):  # K2: cadeia de 10 e cadeia de 2 ao lado; um gravador por vaga, não um por tabela
        gravs = self._rodar("exemplo_k2")[0]
        # a conferência carrega duas vezes (a primeira carga e a reexecução): por carga, as duas cadeias ocupam duas
        # vagas e cada gravador segue a sua cadeia (2, não 12); antes, um gravador novo por tabela (12 ou mais)
        self.assertEqual(gravs["fila"], 2 * 2)
        self.assertGreaterEqual(gravs["por_tabela"], 2 * 12)

    def test_exemplo_w2_ocioso_encerra(self):  # E1: o ocioso termina já (0 s) e nasce outro da matriz: a mesma foto
        self._rodar("exemplo_w2", {"CONECTOR_GRAVADOR_OCIOSO_S": "0"})

    def test_exemplo_k2_ocioso_encerra(self):  # E1: com as duas cadeias e a junção do reutilizado
        self._rodar("exemplo_k2", {"CONECTOR_GRAVADOR_OCIOSO_S": "0"}, encadeia=None)

    def test_exemplo_w2_com_a_lenta_dividida(self):  # a lenta (300 linhas) dividida entre os gravadores
        self._rodar("exemplo_w2", {"CONECTOR_FAIXA_MIN": "100"}, divide=True)


class PausaNaFila(unittest.TestCase):
    def test_pausa_no_meio_de_exemplo_w2_continua_igual_as_ondas(self):
        """Pausa no meio de um nível da cadeia (a lenta correndo ao lado, modo fila) e continuação: o resultado fica
        igual à carga inteira na barreira de onda (CONECTOR_ONDAS=1)."""
        import shutil
        from sante_conector import abridor, banco, carga, carga_mapa, continuar
        from sante_conector.leitor import Leitor
        from sante_conector.sintetica_d import exemplo_w2 as ex
        self.maxDiff = None
        d = os.path.join(os.environ.get("CONECTOR_TRABALHO_DIR", "/trabalho"), "fila-pausa")
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        arq = os.path.join(d, "v1.fdb")
        sintetica.gerar(arq, versao=1, fatias=["exemplo_w2"])
        root = banco.conectar(None, multi=True)
        sha = "e" * 64

        def um(sql, args=()):
            with root.cursor() as c:
                c.execute(sql, args)
                return c.fetchall()

        def preparar(cod):
            cli = "cliente_" + cod
            with root.cursor() as c:
                for b in (cli, controle.nome_ctl(cod)):
                    c.execute("DROP DATABASE IF EXISTS `%s`" % b)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % cli)
            controle.preparar(root, cod, cli)
            root.select_db(cli)
            banco.aplicar_script(root, ex.DDL_DESTINO)

        def rodar(cod, eid, ondas, pausar=None, continuar_de=None):
            cli, ctl = "cliente_" + cod, controle.nome_ctl(cod)
            pl = carga.Placar()
            env = {"CONECTOR_GRAVADORES": "3", "CONECTOR_ONDAS": "1" if ondas else ""}
            with mock.patch.dict(os.environ, env), abridor.abrir(arq, modo="snapshot", cow_mb=64) as ab, \
                    Leitor(ab.dispositivo) as lt:
                presentes = set(lt.tabelas())
                contagens = {t: lt.contar(t) for t in presentes}
                with root.cursor() as c:
                    c.execute("INSERT INTO `%s`.imagem (execucao_id, arquivo, tamanho_bytes, sha256, corte_em,"
                              " ods_versao, pagina_bytes, tabelas, registros_total, generators, somente_leitura,"
                              " criado_em) VALUES (%%s, 'v1.fdb', 1, %%s, UTC_TIMESTAMP(), 12, 8192, %%s, %%s, 0, 1,"
                              " UTC_TIMESTAMP(3))" % ctl, (eid, sha, len(contagens), sum(contagens.values())))
                    img = c.lastrowid
                    c.executemany("INSERT INTO `%s`.imagem_tabela (imagem_id, tabela_origem, registros, criado_em)"
                                  " VALUES (%%s, %%s, %%s, UTC_TIMESTAMP(3))" % ctl,
                                  [(img, t, n) for t, n in contagens.items()])
                root.commit()
                plano = carga_mapa.planejar(ex.MAPA_TESTE, presentes)
                pl.planejar({p["tabela"]: contagens.get(p["tabela"], 0) for p in plano},
                            {p["tabela"]: p["destinos"][0] for p in plano})
                kw = {}
                if continuar_de:
                    kw["pular"] = continuar.concluidas(root, ctl, continuar_de, plano, contagens, sha)["tabelas"]
                    kw["continuar_de"] = continuar_de
                    for t in kw["pular"]:
                        pl.fim(t, evento=False)
                cc = banco.conectar(cli, autocommit=False)
                try:
                    cm = carga_mapa.CargaMapa(lt, cc, ctl, eid, img, ex.MAPA_TESTE, placar=pl, **kw)
                    if not pausar:
                        res = cm.executar(presentes, contagens)
                        return cm, res, ctl
                    orig = carga_mapa.CargaMapa._linhas_mapa

                    def linhas(self_, p):
                        for n, x in enumerate(orig(self_, p)):
                            if p["tabela"] == pausar[0] and n == pausar[1]:
                                self_.placar.pedir_pausa()  # memória compartilhada: vale em todo gravador
                            yield x
                    with mock.patch.object(carga_mapa.CargaMapa, "_linhas_mapa", linhas):
                        with self.assertRaises(carga.PausaPedida):
                            cm.executar(presentes, contagens)
                    return cm, None, ctl
                finally:
                    cc.close()

        def destino(cli):
            return {t: um("SELECT COUNT(*) FROM `%s`.`%s`" % (cli, t))[0][0]
                    for (t,) in um("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s", (cli,))}

        def origem(ctl):  # conector_origem sem o id (os blocos reservados antes da pausa não se repetem)
            return [x[:3] + (x[3] is None,) + x[4:] for x in _foto(root, ctl)["conector_origem"]]

        def ids_por_destino(ctl):  # contagem de ids (total e distintos) por destino, fora as tabelas divididas
            r = {}
            for t, e, i in um("SELECT tabela_origem, entidade_destino, id_destino FROM `%s`.conector_origem WHERE"
                              " id_destino IS NOT NULL" % ctl):
                if t not in divididas:
                    r.setdefault(e, [0, set()])
                    r[e][0] += 1
                    r[e][1].add(int(i))
            return {e: (n, len(v)) for e, (n, v) in r.items()}
        divididas, divisivel0 = set(), paralelo.divisivel

        def divisivel(cm, p, contagens):
            r = divisivel0(cm, p, contagens)
            if r:
                divididas.add(p["tabela"])
            return r
        cods = ("fw_ondas", "fw_pausa")
        mock.patch.object(paralelo, "divisivel", divisivel).start()
        self.addCleanup(mock.patch.stopall)
        try:
            preparar(cods[0])
            _, res_o, ctl_o = rodar(cods[0], 1, True)
            preparar(cods[1])
            alvo = "EXW_A3"
            cm_p, _, ctl_p = rodar(cods[1], 1, False, pausar=(alvo, ex.NC // 2))
            marcadas = {r[0] for r in um("SELECT tabela_origem FROM `%s`.conector_tabela_concluida WHERE"
                                         " execucao_id=1" % ctl_p)}
            self.assertNotIn(alvo, marcadas)
            self.assertIn("EXW_A2", marcadas)  # o pai juntado antes do filho começar
            self.assertLess(len(marcadas), len(ex.TABS))
            cm_c, res_c, _ = rodar(cods[1], 2, False, continuar_de=1)
            self.assertTrue(cm_c.pular)
            self.assertEqual([k for k, r in res_c["entidades"].items() if not r["conferido"]], [])
            chave = ("registros_origem", "registros_destino", "recusados", "soma_destino")
            self.assertEqual({k: [r[x] for x in chave] for k, r in res_c["entidades"].items()},
                             {k: [r[x] for x in chave] for k, r in res_o["entidades"].items()})
            self.assertEqual(destino("cliente_" + cods[1]), destino("cliente_" + cods[0]))
            self.assertEqual(origem(ctl_p), origem(ctl_o))
            self.assertEqual(_foto(root, ctl_p)["pendencia"], _foto(root, ctl_o)["pendencia"])
            ids_o = ids_por_destino(ctl_o)
            self.assertTrue(ids_o)
            self.assertEqual(ids_por_destino(ctl_p), ids_o)
            print("\nPAUSA NA FILA: %d de %d tabelas marcadas antes da pausa" % (len(marcadas), len(ex.TABS)))
        finally:
            with root.cursor() as c:
                for cod in cods:
                    for b in ("cliente_" + cod, controle.nome_ctl(cod)):
                        c.execute("DROP DATABASE IF EXISTS `%s`" % b)
            root.close()
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
