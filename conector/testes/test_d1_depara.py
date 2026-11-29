"""D1 (carga-memoria): o de-para no coordenador pelo leitor real e o de-para grande só no banco (`_Agenda.banco`).

- equivalência na fatia `exemplo_d1` (pai -> filhos -> neto, mais uma tabela do mesmo destino que não lê o pai) entre
  o caminho novo e o antigo (CONECTOR_DEPARA_ANTIGO=1): as mesmas linhas, ids e pendências;
- memória do coordenador (`medir` a cada tabela concluída): o novo nunca guarda o de-para grande; com
  CONECTOR_SO=d1_medir:<linhas>, a medida do privado do coordenador (antes x depois) vai à saída.
"""
import os
import unittest
from unittest import mock

from sante_conector import controle, memoria, paralelo, sintetica

from testes.test_paralelo_fila import _comparavel, _foto


def _carregar(antigo, env_extra=None, fatia="exemplo_d1"):
    from sante_conector import conferencia
    ctl = controle.nome_ctl("cf" + sintetica.nome_modulo(fatia))
    pico, ag, fotos = {"existente_linhas": 0, "privado_mb": 0, "pai_no_coordenador": 0}, [], []
    medir0, init0 = paralelo.medir, paralelo._Agenda.__init__

    def medir(cm):
        m = medir0(cm)
        pico["existente_linhas"] = max(pico["existente_linhas"], m["existente_linhas"])
        pico["privado_mb"] = max(pico["privado_mb"], memoria.medir()["privado_mb"] or 0)
        pico["pai_no_coordenador"] += int(len(dict.get(cm.existente, "EXD_PAI") or ()) > 0)
        return m

    def init(self_, *a, **k):
        init0(self_, *a, **k)
        ag.append(self_)
    env = dict({"CONECTOR_GRAVADORES": "3", "CONECTOR_ONDAS": "", "CONECTOR_FILA_PRECEDENCIA": "",
                "CONECTOR_DEPARA_ANTIGO": "1" if antigo else ""}, **(env_extra or {}))
    with mock.patch.dict(os.environ, env), mock.patch.object(paralelo, "medir", medir), \
            mock.patch.object(paralelo._Agenda, "__init__", init):
        r = conferencia.conferir(fatia, depois_da_primeira=lambda cc: fotos.append(_foto(cc, ctl, fatia)))
    return r, fotos[0], pico, ag


class DeParaPeloLeitor(unittest.TestCase):
    def test_equivalencia_e_memoria(self):
        env = {"CONECTOR_ESTADO_MIN": "50"}
        res = {m: _carregar(m == "antigo", env) for m in ("antigo", "novo")}
        for m, (r, _f, _p, _a) in res.items():
            self.assertEqual(r["erros"], [], m)
        fa, fn = (_comparavel(res[m][1], set()) for m in ("antigo", "novo"))
        self.assertTrue(fa["conector_origem"])
        self.assertEqual(sum(1 for x in fa["pendencia"] if x[2] == "pai_inexistente"), 6)
        for k in fa:
            self.assertEqual(fn[k], fa[k], k)
        # o grafo do leitor: os filhos leem o pai, o neto lê o F1; a do mesmo destino não lê o pai
        ag = res["novo"][3][0]
        nomes = [p["tabela"] for p in ag.cm.plano]
        ix = nomes.index
        self.assertEqual(ag.leit[ix("EXD_PAI")], {ix("EXD_F1"), ix("EXD_F2")})
        self.assertEqual(ag.leit[ix("EXD_F1")], {ix("EXD_NETO")})
        self.assertIn(ix("EXD_PAI"), ag.refs.get(ix("EXD_PAI2"), ()))  # ligada no grafo (ordem), não leitora
        pa, pn = res["antigo"][2], res["novo"][2]
        print("D1 exemplo_d1: coordenador existente_linhas pico antigo %d x novo %d; medidas com o pai em memória "
              "antigo %d x novo %d" % (pa["existente_linhas"], pn["existente_linhas"], pa["pai_no_coordenador"],
                                       pn["pai_no_coordenador"]))
        self.assertGreater(pa["pai_no_coordenador"], 0)
        self.assertEqual(pn["pai_no_coordenador"], 0)
        self.assertLess(pn["existente_linhas"], pa["existente_linhas"])

    def test_outras_fatias(self):
        """As fatias da fila (cadeias, complemento x filho, mesmo destino) com o de-para grande desde 50 linhas."""
        for fatia in ("exemplo", "exemplo_w2", "exemplo_k1", "exemplo_v7"):
            env = {"CONECTOR_ESTADO_MIN": "50"}
            res = {m: _carregar(m == "antigo", env, fatia) for m in ("antigo", "novo")}
            for m, (r, _f, _p, _a) in res.items():
                self.assertEqual(r["erros"], [], (fatia, m))
            fa, fn = (_comparavel(res[m][1], set()) for m in ("antigo", "novo"))
            self.assertTrue(fa["conector_origem"], fatia)
            for k in fa:
                self.assertEqual(fn[k], fa[k], (fatia, k))
            print("D1 %s: coordenador existente_linhas pico antigo %d x novo %d" % (
                fatia, res["antigo"][2]["existente_linhas"], res["novo"][2]["existente_linhas"]))

    @unittest.skipUnless((os.environ.get("CONECTOR_SO") or "").startswith("d1_medir:"),
                         "medição de memória: CONECTOR_SO=d1_medir:<linhas do pai> (o conector.sh repassa essa variável)")
    def test_medir_memoria(self):
        from sante_conector.sintetica_d import exemplo_d1
        n = int(os.environ["CONECTOR_SO"].split(":")[1])
        with mock.patch.object(exemplo_d1, "NP", n):
            res = {m: _carregar(m == "antigo", {"CONECTOR_SO": ""}) for m in ("antigo", "novo")}
        for m, (r, _f, _p, _a) in res.items():
            self.assertEqual(r["erros"], [], m)
        print("D1 medida pai de %d linhas: coordenador antigo %s x novo %s" % (n, res["antigo"][2], res["novo"][2]))
