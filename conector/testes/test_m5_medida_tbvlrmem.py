"""carga-m M5: medida REAL da memória do gravador da TBVLRMEM pelo motor real (motor.executar), com a origem simulada
do servidor Firebird (fb-prontocardio, só leitura) e um gravador. Não é teste da esteira: só roda quando existe
/saida/m5.ligar (uma linha: o código do cliente de rascunho, criado antes por tools/db/criar_cliente.py).

- a execução é gravada direto como `abrindo` (nunca `fila`), com a trava do trabalhador deste processo: o serviço
  sempre ligado nunca a retira da fila nem a recupera como órfã;
- `tracemalloc` desde antes do fork (a matriz e o gravador herdam o rastreio: o total é o dos objetos Python vivos);
- um vigia (linha de execução) lê RSS e privado (smaps_rollup) de todos os processos descendentes a cada 2 s; a cada
  1 GB novo de privado de um gravador manda SIGUSR2, e o gravador, no mesmo instante, grava tracemalloc, RSS e
  privado, depois de malloc_trim(0) e depois de gc.collect()+malloc_trim(0) (/saida/m5/sinal.jsonl);
- só tamanhos e contagens, nunca valores de linha (regra 5)."""
import ctypes
import gc
import json
import os
import signal
import sys
import threading
import time
import tracemalloc
import unittest

LIGAR = "/saida/m5.ligar"
SAIDA = "/saida/m5"


def _mem(pid="self"):
    rss = priv = 0
    try:
        with open("/proc/%s/smaps_rollup" % pid) as f:
            for ln in f:
                p = ln.split()
                if p[0] == "Rss:":
                    rss = int(p[1])
                elif p[0] in ("Private_Clean:", "Private_Dirty:"):
                    priv += int(p[1])
    except (OSError, IndexError):
        return None
    return rss // 1024, priv // 1024


def _trim():
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except OSError:
        pass


def _gravar(nome, d):
    with open(os.path.join(SAIDA, nome), "a") as f:
        f.write(json.dumps(d, sort_keys=True) + "\n")


_SNAP = []


def _ao_sinal(_s, _f):
    try:
        t0 = time.time()
        cur, pico = tracemalloc.get_traced_memory() if tracemalloc.is_tracing() else (0, 0)
        a = _mem()
        d = {"pid": os.getpid(), "t": round(t0, 1), "py_vivo_mb": cur >> 20, "py_pico_mb": pico >> 20,
             "blocos": sys.getallocatedblocks(), "rss_mb": a[0], "privado_mb": a[1]}
        _trim()
        b = _mem()
        d.update(rss_trim_mb=b[0], privado_trim_mb=b[1])
        gc.collect()
        _trim()
        c = _mem()
        d.update(py_vivo_gc_mb=tracemalloc.get_traced_memory()[0] >> 20, rss_gc_trim_mb=c[0], privado_gc_trim_mb=c[1])
        if a[1] >= 5000 and not _SNAP and tracemalloc.is_tracing():
            _SNAP.append(1)
            st = tracemalloc.take_snapshot().statistics("lineno")[:12]
            d["topo"] = ["%s:%d %d MB %d" % (s.traceback[0].filename.rsplit("/", 1)[-1], s.traceback[0].lineno,
                                             s.size >> 20, s.count) for s in st]
        d["dur_s"] = round(time.time() - t0, 1)
        _gravar("sinal.jsonl", d)
    except Exception as e:  # noqa: BLE001
        _gravar("sinal.jsonl", {"pid": os.getpid(), "erro": type(e).__name__})


def _descendentes(raiz):
    filhos = {}
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                with open("/proc/%s/stat" % p) as f:
                    pp = int(f.read().rsplit(")", 1)[1].split()[1])
                filhos.setdefault(pp, []).append(int(p))
            except (OSError, IndexError, ValueError):
                pass
    out, pilha = {}, [(raiz, 0)]
    while pilha:
        p, n = pilha.pop()
        for q in filhos.get(p, ()):
            out[q] = n + 1
            pilha.append((q, n + 1))
    return out


class _Vigia(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.parar, self.max, self.nivel = False, {}, {}

    def run(self):
        eu = os.getpid()
        while not self.parar:
            t = round(time.time(), 1)
            s = _mem()
            linha = {"t": t, "coord": s, "py_coord_mb": tracemalloc.get_traced_memory()[0] >> 20}
            for pid, nivel in _descendentes(eu).items():
                m = _mem(pid)
                if not m:
                    continue
                linha[str(pid)] = [nivel, m[0], m[1]]
                self.max[pid] = max(self.max.get(pid, (0, 0, 0)), (m[1], m[0], nivel))
                if nivel >= 2 and m[1] >= self.nivel.get(pid, 0) + 1024:
                    self.nivel[pid] = m[1] - m[1] % 1024
                    try:
                        os.kill(pid, signal.SIGUSR2)
                    except OSError:
                        pass
            self.max["coord"] = max(self.max.get("coord", (0, 0, 0)), (s[1], s[0], 0))
            _gravar("serie.jsonl", linha)
            time.sleep(2)


@unittest.skipUnless(os.path.exists(LIGAR), "medida M5: só com /saida/m5.ligar")
class MedidaTbvlrmem(unittest.TestCase):
    def test_medida(self):
        codigo = open(LIGAR).read().strip()
        os.makedirs(SAIDA, exist_ok=True)
        os.environ.setdefault("CONECTOR_LOG_DIR", os.path.join(SAIDA, "logs"))
        os.makedirs(os.environ["CONECTOR_LOG_DIR"], exist_ok=True)
        tracemalloc.start(1)
        signal.signal(signal.SIGUSR2, _ao_sinal)
        from sante_conector import plataforma, trabalhador
        trab = trabalhador.Trabalhador(nome="m5-medida")
        with trab.conn.cursor() as c:
            c.execute("SELECT id FROM cliente WHERE codigo=%s", (codigo,))
            cid = c.fetchone()[0]
            c.execute("INSERT INTO cliente_origem (cliente_id, tipo, servidor_host, servidor_porta, servidor_banco,"
                      " servidor_usuario, senha_referencia_cofre, vinculado_em, ativo, criado_em) VALUES (%s,"
                      " 'firebird_servidor', 'fb-prontocardio', 3050, 'prontocardio', %s, 'env:FB_SIM_LEITOR_SENHA',"
                      " NOW(), TRUE, NOW())", (cid, os.environ["FB_SIM_LEITOR_USUARIO"]))
            oid = c.lastrowid
            c.execute("INSERT INTO conector_execucao (cliente_id, cliente_origem_id, tipo, estado, etapa, trabalhador,"
                      " solicitado_em, criado_em) VALUES (%s, %s, 'importar', 'abrindo', 'abrindo a origem',"
                      " 'm5-medida', NOW(), NOW())", (cid, oid))
            eid = c.lastrowid
        self.assertTrue(trab._trava(trab.trava_execucao(eid)))
        vig = _Vigia()
        vig.start()
        t0 = time.time()
        try:
            r = trab.executar(eid)
        finally:
            vig.parar = True
            vig.join(5)
        ex = plataforma.consultar(trab.conn, eid)
        cont = ex.get("contadores") or {}
        _gravar("resumo.jsonl", {"eid": eid, "estado": ex.get("estado"), "dur_s": round(time.time() - t0),
                                 "max_privado_mb": {str(k): v for k, v in vig.max.items()},
                                 "resultado": str(r)[:300], "motivo": str(ex.get("motivo") or "")[:300],
                                 "gravadas": cont.get("gravadas"), "recusadas": cont.get("recusadas"),
                                 "lidos": cont.get("registros_lidos")})


if __name__ == "__main__":
    unittest.main()
