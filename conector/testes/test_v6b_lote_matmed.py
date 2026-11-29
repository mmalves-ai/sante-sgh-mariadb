"""carga-velocidade V6B: a TBMATMED no caminho em lote. O cabeçalho do grupo (`grupo_faturamento`, agrupar TAB) é criado
ou adotado pela primeira linha do grupo, linha a linha como antes (mesma ordem, mesmos ids); as outras linhas do grupo
vão ao bloco, inclusive o item faturável cuja adoção é pelo `@id` (o item criado na linha, id novo, ou o do espelho na
linha ligada, conferido antes contra as chaves do destino e do bloco). Equivalência na fatia sintética l8_03 ampliada
(a mesma do V6): `novo` = `antigo` (`CONECTOR_SEM_LOTE=1`) nos destinos da TBMATMED, no conector_origem e nas
pendências, com os mesmos ids; `v6` (V6B desligado por remendo) mede o antes. Só dados falsos e contagens."""
import os
import time
import unittest

from sante_conector import carga_mapa, conferencia, controle, sintetica
from sante_conector.sintetica_d import l8_03

from testes import test_v6_espelho_pre as v6

N = v6.N


def _linhas_real(r, ins):
    """Mistura próxima da real (cerca de 4% de adoção, como as mesclas do ensaio): 16% ligadas de código único, 4%
    repetem o código ligado (adotam o item faturável), 16% código fora do espelho, 64% tabela própria."""
    esp = v6._orig_linhas(r, ins)
    cols, j = l8_03.COLUNAS["TBMATMED"], 0
    for i in range(N):
        k = i % 25
        if k < 4:
            tab, cod, j = 1, 5000 + j % v6.NESP, j + 1
        elif k == 4:
            tab, cod = 1, 5000 + (j - 1) % v6.NESP
        elif k < 9:
            tab, cod = 1, 800000 + i
        else:
            tab, cod = 2, 900000 + i
        kw = dict(ID=10000 + i, TAB=tab, COD=cod, CLASSIF=1 + (k == 4), NOME="Item sintético %d" % i, OPM="N",
                  SITUACAO="A", FATOR_Q=1.0, LAB=3)
        ins("TBMATMED", [kw.get(c) for c in cols])
    return esp


class LoteMatmed(unittest.TestCase):
    def test_lote_igual_ao_linha_a_linha(self):
        """Fatia do V6 (1 em 6 linhas adota: blocos curtos, o pior caso)."""
        self._rodar(v6._linhas, "fatia V6")

    def test_mistura_real(self):
        """Mistura próxima da real (4% de adoção): a medida do ganho."""
        res = self._rodar(_linhas_real, "mistura real")
        self.assertGreater(res["novo"][2], N * 3 // 4)

    def _rodar(self, linhas, rot):
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo("l8_03"))
        cls = carga_mapa.CargaMapa
        orig = {k: getattr(cls, k) for k in ("_tabela", "_grupo_pronto", "_ligado_adiavel", "_esvaziar")}
        med = {}

        def tabela(self, p):
            if p["tabela"] != "TBMATMED" or "t" in med:
                return orig["_tabela"](self, p)
            # a fila da tabela anterior, esvaziada no começo desta, não conta
            med["blocos"], med["adiadas"], t0 = 0, -len(self._fila or ()), time.perf_counter()
            try:
                return orig["_tabela"](self, p)
            finally:
                med["t"] = time.perf_counter() - t0
                med["cont"] = dict(self.cont)

        def esvaziar(self):
            if "blocos" in med and "t" not in med and self._fila and not self._esvaziando:
                med["blocos"] += 1 if med["adiadas"] + len(self._fila) > 0 else 0
                med["adiadas"] += len(self._fila)
            return orig["_esvaziar"](self)
        diag = {}

        def conta(nome):
            o = getattr(cls, nome)

            def f(self, *a, **k):
                r = o(self, *a, **k)
                if "blocos" in med and "t" not in med:
                    diag[(nome, bool(r))] = diag.get((nome, bool(r)), 0) + 1
                return r
            return o, f
        for nome in ("_adiavel", "_cabe_no_bloco", "_ad_livre", "_fk_para"):
            o, fn = conta(nome)
            orig[nome] = o
            setattr(cls, nome, fn)
        contado = cls._adiavel

        def antes_v6b(self, p, adotar=False):
            if not adotar:
                return orig["_adiavel"](self, p)
            if orig["_adiavel"](self, p, True) and not self._ad_grupo:
                return True
            self._ad_lote, self._ad_nulo, self._ad_grupo = {}, {}, set()
            return False
        fotos, res = {}, {}
        ant = (os.environ.get("CONECTOR_SEM_LOTE"), os.environ.get("CONECTOR_GRAVADORES"))
        os.environ["CONECTOR_GRAVADORES"] = "1"
        l8_03.linhas, l8_03.PREPARO_DESTINO = linhas, v6._prep()
        cls._tabela, cls._esvaziar = tabela, esvaziar
        try:
            for modo, sem in (("novo", ""), ("v6", ""), ("antigo", "1")):
                os.environ["CONECTOR_SEM_LOTE"] = sem
                # v6: o `_adiavel` de antes do V6B (destino agrupado: a tabela inteira linha a linha)
                cls._adiavel = antes_v6b if modo == "v6" else contado
                cls._ligado_adiavel = (lambda self, *a: False) if modo == "v6" else orig["_ligado_adiavel"]
                fotos[modo] = {}
                med.clear()
                r = conferencia.conferir("l8_03", depois_da_primeira=lambda cc, f=fotos[modo]:
                                         v6.EquivalenciaEspelho._foto(None, cc, ctl, f))
                res[modo] = (sorted(map(str, r["erros"])), med.get("t"), med.get("adiadas", 0), med.get("blocos", 0))
        finally:
            l8_03.linhas, l8_03.PREPARO_DESTINO = v6._orig_linhas, v6._orig_prep
            for k, x in orig.items():
                setattr(cls, k, x)
            for nome, x in zip(("CONECTOR_SEM_LOTE", "CONECTOR_GRAVADORES"), ant):
                if x is None:
                    os.environ.pop(nome, None)
                else:
                    os.environ[nome] = x
        n = N + 8
        print("V6B %s diag %s" % (rot, sorted(diag.items())))
        for modo in res:
            print("V6B " + rot + " %s: TBMATMED %d linhas em %.2f s (%.0f linhas/s); %d linhas adiadas em %d blocos" % (
                modo, n, res[modo][1], n / res[modo][1], res[modo][2], res[modo][3]))
        dif = set()
        for tb in ("conector_origem", "pendencia"):
            for x in set(fotos["novo"][tb]) ^ set(fotos["antigo"][tb]):
                dif.add(x[0])
        print("V6B " + rot + " lote x linha a linha: tabelas de origem com diferença %s" % sorted(dif))
        self.assertEqual(dif, set())  # todas as tabelas da fatia (FCPARAM: a recusa de campo não desloca os ids)
        self.assertGreater(res["novo"][2], N // 2)  # a maior parte da TBMATMED vai ao bloco
        self.assertLessEqual(res["v6"][2], 1)  # antes do V6B, só a recusa da origem (sem destino) ia ao lote
        self.assertEqual(res["novo"][0], res["antigo"][0])
        for tb in fotos["novo"]:
            a, b = fotos["novo"][tb], fotos["antigo"][tb]
            if tb in ("conector_origem", "pendencia"):
                a, b = [x for x in a if x[0] == "TBMATMED"], [x for x in b if x[0] == "TBMATMED"]
            self.assertEqual(a, b, tb)
            self.assertEqual(fotos["novo"][tb], fotos["v6"][tb], tb)  # V6B sozinho: a mesma foto em tudo
        return res


if __name__ == "__main__":
    unittest.main()
