"""carga-memoria E1: o gravador ocioso termina e devolve a memória (medida numa carga sintética com fase serial).

exemplo_w2 com a lenta maior (EXW_LENTA): as duas cadeias acabam e a lenta segue sozinha; com 3 gravadores, os dois das
cadeias ficam ociosos. Mede o privado somado dos gravadores vivos na fase serial (só a lenta faltando), com o
encerramento desligado (CONECTOR_GRAVADOR_OCIOSO_S=-1, o anterior) e ligado (0), e confere que a foto é a mesma."""
import os

os.environ.setdefault("EXW_LENTA", "20000")

import time  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

from sante_conector import controle, paralelo, sintetica  # noqa: E402

from testes.test_paralelo_fila import _comparavel, _foto  # noqa: E402


class MemoriaNaFaseSerial(unittest.TestCase):
    def _medir(self, ocioso):
        from sante_conector import conferencia
        fatia = "exemplo_w2"
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo(fatia))
        amostras, ags, fotos, ult = [], [], [], [0.0]
        vigiar0 = paralelo._Agenda.vigiar

        def vigiar(self_):
            if self_ not in ags:
                ags.append(self_)
            agora = time.monotonic()
            if agora - ult[0] >= 0.2 and len(self_.fila.feitas) >= self_.fila.total - 1:  # fase serial: só a lenta
                ult[0] = agora
                pids = list(self_.vivos.values())
                amostras.append((len(pids), sum(paralelo._privado_mb(p) for p in pids)))
            return vigiar0(self_)
        env = {"CONECTOR_GRAVADORES": "3", "CONECTOR_ONDAS": "", "CONECTOR_FILA_PRECEDENCIA": "",
               "CONECTOR_GRAVADOR_OCIOSO_S": ocioso}
        with mock.patch.dict(os.environ, env), mock.patch.object(paralelo._Agenda, "vigiar", vigiar):
            t0 = time.monotonic()
            r = conferencia.conferir(fatia, depois_da_primeira=lambda cc: fotos.append(_foto(cc, ctl, fatia)))
            seg = time.monotonic() - t0
        self.assertEqual(r["erros"], [])
        self.assertTrue(amostras, "sem fase serial medida")
        n = sum(a[0] for a in amostras) / len(amostras)
        mb = sum(a[1] for a in amostras) / len(amostras)
        enc = sum(a.encerrados for a in ags)
        lps = len(fotos[0]["conector_origem"]) / seg
        print("E1 ocioso=%s: fase serial %d amostras, gravadores vivos %.2f, privado somado medio %.0f MB (pico %.0f),"
              " %d encerrados, %d gravadores criados, %.0f linhas/s" % (
                  ocioso, len(amostras), n, mb, max(a[1] for a in amostras), enc, sum(a.criados for a in ags), lps),
              flush=True)
        return n, mb, enc, _comparavel(fotos[0], set())

    def test_antes_e_depois(self):
        n0, mb0, enc0, f0 = self._medir("-1")
        n1, mb1, enc1, f1 = self._medir("0")
        self.assertEqual(enc0, 0)
        self.assertGreater(enc1, 0)
        self.assertLess(n1, n0)
        self.assertLess(mb1, mb0)
        for k in f0:
            self.assertEqual(f1[k], f0[k], k)
