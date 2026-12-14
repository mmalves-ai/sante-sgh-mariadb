"""D7 (carga-memoria): pai gigante por bloco no gravador (`depara_bloco.DeParaBloco`).

- equivalência bloco (CONECTOR_DEPARA_BLOCO_MIN=1: todo pai do gravador por bloco) x inteiro (=0, desligado) na fatia
  `exemplo_d7` (pai com linhas recusadas, filhos com chaves repetidas, ausentes e de pai recusado, neto) e nas fatias
  da fila: as mesmas linhas, ids e pendências; o rastro prova que o bloco consultou o banco em lote;
- o dicionário: as mesmas respostas que o DePara inteiro em get/in/[]/len/iteração, gravação e desfazer, com o LRU
  pequeno (despejo) e as ausências;
- medida (CONECTOR_SO=d7_medir:<linhas>): linhas/s da carga e memória do de-para (inteiro x bloco) com pai e filho de
  <linhas>.
"""
import gc
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from sante_conector import depara_bloco
from sante_conector.depara_compacto import DePara

from testes.test_d1_depara import _carregar
from testes.test_paralelo_fila import _comparavel


def _modo(bloco, fatia, env_extra=None):
    rastro = tempfile.NamedTemporaryFile(prefix="d7-", suffix=".txt", delete=False).name
    env = dict({"CONECTOR_ESTADO_MIN": "50", "CONECTOR_DEPARA_BLOCO_MIN": "1" if bloco else "0",
                "CONECTOR_D7_RASTRO": rastro}, **(env_extra or {}))
    t0 = time.monotonic()
    r, foto, _pico, _ag = _carregar(False, env, fatia)
    dt = time.monotonic() - t0
    with open(rastro) as f:
        linhas = [x.split() for x in f if x.strip()]
    os.unlink(rastro)
    return r, foto, linhas, dt


class Equivalencia(unittest.TestCase):
    def test_exemplo_d7(self):
        res = {m: _modo(m == "bloco", "exemplo_d7") for m in ("inteiro", "bloco")}
        for m, (r, _f, _l, _t) in res.items():
            self.assertEqual(r["erros"], [], m)
        fi, fb = (_comparavel(res[m][1], set()) for m in ("inteiro", "bloco"))
        self.assertTrue(fi["conector_origem"])
        regras = {}
        for x in fi["pendencia"]:
            regras[x[2]] = regras.get(x[2], 0) + 1
        self.assertGreater(regras.get("pai_inexistente", 0), 0, regras)
        self.assertGreater(regras.get("pai_pendente", 0), 0, regras)
        self.assertTrue(any(x[6] for x in fi["conector_origem"] if x[0] == "EXE_PAI"))  # pai recusado
        for k in fi:
            self.assertEqual(fb[k], fi[k], k)
        lb, li = res["bloco"][2], res["inteiro"][2]
        self.assertEqual(li, [])
        pai = [x for x in lb if x[0] == "EXE_PAI"]
        self.assertTrue(pai)
        pedidas = sum(int(x[1]) for x in pai)
        print("D7 exemplo_d7: %d consultas em lote ao pai (%d chaves pedidas, %d achadas); regras %s" % (
            len(pai), pedidas, sum(int(x[2]) for x in pai), sorted(regras.items())))
        self.assertLess(len(pai), 20)  # por bloco de linhas, nunca uma consulta por linha (1.200 filhos)
        # D10: por caminho (tabela em curso que pediu), as consultas ao pai: por bloco de 2.000 linhas (600 a 612
        # linhas por filho: 1 bloco), nunca por linha: simples (F1, F2), passos com chave alternativa e encadeada (F3,
        # coletor), sem chave (SC, hash + ocorrência); o neto pelo pai EXE_F1. Nenhuma leitura inteira (-1).
        self.assertFalse([x for x in lb if int(x[1]) < 0], "leitura inteira de pai por bloco")
        por = {}
        for x in lb:
            por[(x[0], x[3])] = por.get((x[0], x[3]), 0) + 1
        print("D10 consultas por (pai, caminho): %s" % sorted(por.items()))
        for cam in ("EXE_F1", "EXE_F2", "EXE_F3", "EXE_SC"):
            self.assertIn(("EXE_PAI", cam), por, cam)
            self.assertLessEqual(por[("EXE_PAI", cam)], 2, cam)
        self.assertLessEqual(por.get(("EXE_F1", "EXE_NETO"), 0), 2)
        self.assertLessEqual(len(pai), 10)
        # E2: nenhuma ida ao banco fora do lote do bloco (a pontual do caminho com passos agora é contada)
        self.assertFalse([x for x in lb if len(x) > 4 and x[4] != "lote"], "consulta pontual ao pai por bloco")

    def test_pai_nao_concluido_le_inteiro(self):
        """E2 (revisão D11): sem a marca de tabela concluída nesta execução, o pai não vai por bloco (a leitura viva
        não seria uma foto): lê inteiro, com o mesmo resultado."""
        from sante_conector import continuar
        with mock.patch.object(continuar, "marcar", lambda *a, **k: None):
            rb = _modo(True, "exemplo_d7")
        ri = _modo(False, "exemplo_d7")
        self.assertEqual(rb[0]["erros"], [])
        self.assertEqual(rb[2], [], "pai por bloco sem a marca de concluída")
        fi, fb = (_comparavel(x[1], set()) for x in (ri, rb))
        self.assertEqual(fb["marcas"], [])  # a marca desligada (o resto igual)
        for k in fi:
            if k != "marcas":
                self.assertEqual(fb[k], fi[k], k)

    def test_padrao_so_pai_gigante(self):
        # S15-P: o padrão está no código (10 M), sem depender do ambiente do serviço; o 0 explícito desliga
        with mock.patch.dict(os.environ, {"CONECTOR_DEPARA_BLOCO_MIN": ""}):
            self.assertEqual(depara_bloco.minimo(), 10_000_000)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CONECTOR_DEPARA_BLOCO_MIN", None)
            self.assertEqual(depara_bloco.minimo(), 10_000_000)
        for valor, esperado in (("0", 0), (" 0 ", 0), ("5000000", 5_000_000), ("abc", 10_000_000), ("-3", 0)):
            with mock.patch.dict(os.environ, {"CONECTOR_DEPARA_BLOCO_MIN": valor}):
                self.assertEqual(depara_bloco.minimo(), esperado, valor)

    def test_outras_fatias(self):
        for fatia in ("exemplo_d1", "exemplo", "exemplo_w2", "exemplo_k1", "exemplo_v7"):
            res = {m: _modo(m == "bloco", fatia) for m in ("inteiro", "bloco")}
            for m, (r, _f, _l, _t) in res.items():
                self.assertEqual(r["erros"], [], (fatia, m))
            fi, fb = (_comparavel(res[m][1], set()) for m in ("inteiro", "bloco"))
            self.assertTrue(fi["conector_origem"], fatia)
            for k in fi:
                self.assertEqual(fb[k], fi[k], (fatia, k))
            print("D7 %s: bloco com %d consultas em lote" % (fatia, len(res["bloco"][2])))

    @unittest.skipUnless((os.environ.get("CONECTOR_SO") or "").startswith("d7_medir:"),
                         "medição: CONECTOR_SO=d7_medir:<linhas do pai e de cada filho>")
    def test_medir(self):
        from sante_conector.sintetica_d import exemplo_d7
        # E2: d7_medir:<linhas>[:<LRU MB>[:<modo>]]: um modo por processo (o outro não deixa páginas no seguinte)
        arg = os.environ["CONECTOR_SO"].split(":")[1:]
        n = int(arg[0])
        lru = arg[1] if len(arg) > 1 and arg[1] else "256"
        modos = [arg[2]] if len(arg) > 2 and arg[2] else ["inteiro", "bloco"]
        out = {}
        with mock.patch.object(exemplo_d7, "NP", n), mock.patch.object(exemplo_d7, "NF", n):
            for m in modos:
                # D10: a foto do modo anterior (centenas de MB de tuplas no processo do teste) ficava viva durante o
                # seguinte; os gravadores nascem por fork e o VmHWM conta as páginas herdadas (443 x 304 MB a 100 mil
                # era isso: o bloco corria depois). Solta antes e mede também o privado (smaps_rollup), por processo.
                r = l = None
                gc.collect()
                pico, priv, parar = {}, {}, threading.Event()
                th = threading.Thread(target=_vigiar_filhos, args=(pico, parar, priv), daemon=True)
                th.start()
                try:
                    r, foto, l, dt = _modo(m == "bloco", "exemplo_d7", {"CONECTOR_SO": "", "CONECTOR_GRAVADORES": "2",
                                                                       "CONECTOR_DEPARA_LRU_MB": lru})
                    del foto
                finally:
                    parar.set()
                    th.join()
                print("\nD7 medida %s erros: %s; picos dos filhos (MB) VmHWM %s, privado %s" % (
                    m, r["erros"], sorted((v // 1024 for v in pico.values()), reverse=True)[:6],
                    sorted((v // 1024 for v in priv.values()), reverse=True)[:6]))
                out[m] = (dt, len(l), max(pico.values() or [0]) // 1024, max(priv.values() or [0]) // 1024)
                if m == "bloco":  # D10: leituras inteiras (-1) e consultas por (pai, caminho)
                    por = {}
                    for x in l:
                        k = (x[0], x[3] if len(x) > 3 else "-", "inteira" if int(x[1]) < 0 else
                             (x[4] if len(x) > 4 else "lote"))
                        por[k] = por.get(k, 0) + 1
                    print("D10 medida bloco, consultas por (pai, caminho, tipo): %s" % sorted(por.items()))
                    # E2: em escala, só lotes do bloco: por (pai, caminho) no máximo 2 por bloco de LOTE linhas
                    # (a encadeada lê o pai intermediário numa volta e o último na seguinte), nenhuma pontual
                    teto = 2 * (-(-n // depara_bloco.LOTE)) + 2
                    self.assertFalse([k for k in por if k[2] != "lote"], por)
                    self.assertFalse([(k, v) for k, v in por.items() if v > teto], (teto, por))
        total = n * 5 + n // 50 + exemplo_d7.NN  # pai, F1, F2, F3, SC (+ repetidas), neto
        for m in out:
            print("E2 medida %s (pai %d, LRU %s MB): %.1f s, %.0f linhas/s, privado %d MB, VmHWM %d MB, %d lotes" % (
                m, n, lru, out[m][0], total / out[m][0], out[m][3], out[m][2], out[m][1]))
        if len(out) < 2:
            return
        print("D7 medida pai %d, filhos 4 x %d: inteiro %.1f s (%.0f linhas/s, pico do maior filho %d MB, privado %d MB)"
              " x bloco %.1f s (%.0f linhas/s, pico %d MB, privado %d MB, %d lotes)" % (
                  n, n, out["inteiro"][0], total / out["inteiro"][0], out["inteiro"][2], out["inteiro"][3],
                  out["bloco"][0], total / out["bloco"][0], out["bloco"][2], out["bloco"][3], out["bloco"][1]))


def _vigiar_filhos(pico, parar, priv=None):
    """Pico de memória (VmHWM, kB) de cada processo descendente deste (matriz e gravadores), a cada 0,5 s."""
    eu = os.getpid()
    while not parar.wait(0.5):
        pais = {}
        for d in os.listdir("/proc"):
            if d.isdigit():
                try:
                    with open("/proc/%s/stat" % d) as f:
                        pais[int(d)] = int(f.read().rsplit(")", 1)[1].split()[1])
                except (OSError, IndexError, ValueError):
                    pass
        for pid in pais:
            x, ok = pid, False
            while x in pais and x > 1:
                x = pais[x]
                if x == eu:
                    ok = True
                    break
            if not ok:
                continue
            try:
                with open("/proc/%d/status" % pid) as f:
                    for ln in f:
                        if ln.startswith("VmHWM:"):
                            pico[pid] = max(pico.get(pid, 0), int(ln.split()[1]))
                if priv is not None:  # D10: privado (Private_Clean + Private_Dirty), sem as páginas herdadas do fork
                    with open("/proc/%d/smaps_rollup" % pid) as f:
                        kb = sum(int(ln.split()[1]) for ln in f if ln.startswith(("Private_Clean:", "Private_Dirty:")))
                    priv[pid] = max(priv.get(pid, 0), kb)
            except (OSError, ValueError, IndexError):
                pass


class _Banco:
    """O conector_origem de uma tabela num dict (as respostas que a consulta em lote daria)."""

    def __init__(self, d):
        self.d, self.consultas = d, 0

    def ler(self, ks):
        self.consultas += 1
        return [(k, self.d[k]) for k in ks if k in self.d]


def _v(i, recusa=False):
    return (None if recusa else i, bytes([i % 256]) * 16, None, "r" if recusa else None, "alta" if recusa else None)


class Dicionario(unittest.TestCase):
    def test_mesmas_respostas(self):
        base = {str(i): _v(i, i % 9 == 0) for i in range(1, 3001)}
        b = _Banco(base)

        def tudo():
            return DePara(dict(b.d))
        d = depara_bloco.DeParaBloco("T", b.ler, tudo, lambda: len(b.d), mb=1)  # ~2.900 entradas no LRU: despejo
        ref = DePara(dict(base))
        ks = [str(i) for i in range(0, 4000, 3)] * 2
        d.prefetch(ks)
        for k in ks + ["x", "0"]:
            self.assertEqual(d.get(k), ref.get(k), k)
            self.assertEqual(k in d, k in ref, k)
        # gravação por cima do banco (como o _registrar: o banco também recebe) e desfazer (diário)
        for k, v in (("7", _v(70)), ("5000", _v(50))):
            ant = d.get(k)
            d[k] = v
            b.d[k] = v
            ref[k] = v
            self.assertEqual(d[k], v)
            if ant is None:
                d.pop(k, None)
                del b.d[k]
                ref.pop(k, None)
            else:
                d[k] = ant
                b.d[k] = ant
                ref[k] = ant
        del d["8"]
        del b.d["8"]
        del ref["8"]
        self.assertNotIn("8", d)
        self.assertEqual(len(d), len(ref))
        self.assertIsNone(d._cheio)  # len sem ler a tabela inteira
        self.assertTrue(d)
        self.assertEqual(dict(d.items()), dict(ref.items()))  # iteração: a tabela inteira, uma vez
        self.assertIsNotNone(d._cheio)
        self.assertEqual(d, ref)


if __name__ == "__main__":
    unittest.main()
