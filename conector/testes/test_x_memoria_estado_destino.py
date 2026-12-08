"""X-mem (decisão 151, 07/12/2026): o resumo do destino do Sincronizar (`cm._estado`) não cresce por linha comparada.

Antes, `estado_destino` guardava o sha256 de TODA linha do destino, montava o dicionário da tabela inteira, nunca
zerava e o atributo ia a cada gravador novo: ~2 GiB por milhão de linhas comparadas, mesmo com 100% iguais.
Prova aqui, sem banco:
- a decisão de `conflito` é a mesma do algoritmo antigo para toda linha (igual, editada, sem resumo guardado, chave
  repetida, destino secundário, item desdobrado);
- linha igual não ocupa memória; o dicionário é zerado a cada tabela;
- o destino é lido em fluxo (`_destino_linhas`), nunca pelo dicionário inteiro (`_destino`);
- `_estado` fica fora da sincronização entre gravador e coordenador (`_FORA` e `_NAO_ENVIA`)."""
import hashlib
import random
import unittest

from sante_conector import carga_mapa, paralelo, sincronizar


def _h(txt):
    return hashlib.sha256(txt.encode()).digest()


class _CM:
    def __init__(self, linhas, existente, desd=()):
        self._linhas = linhas            # dt -> [(k, txt, ed, base)]
        self.existente = existente
        self._desd = set(desd)
        self._estado = {("velho", "x"): b"lixo da tabela anterior"}

    def _desdobrado(self, p, dt):
        return dt in self._desd

    def _destino_linhas(self, p, dt, ent, principal, paginado=False):
        assert paginado, "o estado do destino é lido em páginas (X-mem 2)"
        yield from self._linhas.get(dt, [])

    def _destino(self, p, dt, ent, principal):
        raise AssertionError("o destino inteiro em dicionário não pode ser montado (memória)")


class _Paginas:
    """Só o que `_paginas_destino` usa: `_todas` com o SQL e os argumentos, sobre linhas em memória."""
    _PAGINA_DESTINO = 3
    _paginas_destino = carga_mapa.CargaMapa._paginas_destino

    def __init__(self, chaves):
        self.chaves, self.consultas = sorted(chaves), []

    def _todas(self, sql, args):
        self.consultas.append((sql, args))
        assert sql.endswith(" ORDER BY co.chave_original LIMIT 3")
        if " AND co.chave_original > %s " in sql:
            ult = args[-1]
            rs = [c for c in self.chaves if c > ult]
        else:
            rs = list(self.chaves)
        return [(c, "x") for c in rs[:3]]


def _antigo(cm, p):
    """O algoritmo de antes da correção, para comparar a decisão de `conflito`."""
    est = {}
    for i, dt in enumerate(p["destinos"]):
        desd = i == 0 and cm._desdobrado(p, dt)
        d = {k: (txt, ed, base) for k, txt, ed, base in cm._destino_linhas(p, dt, None, i == 0, paginado=True)}
        for k, (txt, _ed, base) in d.items():
            kx = sincronizar._chave_ctl(k, base, dt, i == 0, desd)
            if kx is not None:
                est[(dt, kx)] = _h(txt)
    return est


def _decide(est, existente, t, dt, kx):
    """O teste de `conflito`: há edição no destino quando o resumo atual existe e difere do guardado."""
    guardado = (existente.get(t, {}).get(kx) or (None, None, None))[2]
    atual = est.get((dt, kx))
    return not (guardado is None or atual is None or atual == guardado)


class EstadoDestino(unittest.TestCase):
    def _cenario(self, n, semente):
        rnd = random.Random(semente)
        p = {"tabela": "T", "destinos": ["principal", "secundario"]}
        linhas, ex = {"principal": [], "secundario": []}, {}
        for j in range(n):
            k = "C%d" % rnd.randrange(n)  # chaves repetidas de propósito: a última vence nos dois algoritmos
            txt = "v%d" % rnd.randrange(3)
            linhas["principal"].append((k, txt, False, k))
            sorte = rnd.random()
            if sorte < 0.6:
                ex[k] = (j, None, _h(txt))              # igual ao guardado
            elif sorte < 0.8:
                ex[k] = (j, None, _h(txt + "editado"))  # editado no destino
            elif sorte < 0.9:
                ex[k] = (j, None, None)                 # sem resumo guardado
            ks = k + "/item"
            linhas["secundario"].append((ks, txt, False, k))
            kx = sincronizar._chave_ctl(ks, k, "secundario", False, False)
            if rnd.random() < 0.5:
                ex[kx] = (j, None, _h(txt) if rnd.random() < 0.5 else _h("outro"))
            linhas["secundario"].append(((k, "linha"), txt, False, k))  # chave em tupla: fora do controle
        return p, linhas, {"T": ex}

    def test_mesma_decisao_de_conflito_que_o_algoritmo_antigo(self):
        for semente in range(5):
            p, linhas, ex = self._cenario(3000, semente)
            cm = _CM(linhas, ex)
            velho = _antigo(cm, p)
            sincronizar.estado_destino(cm, p, [None, None])
            chaves = set(velho) | set(cm._estado)
            self.assertTrue(chaves)
            for dt, kx in chaves:
                self.assertEqual(_decide(cm._estado, ex, "T", dt, kx), _decide(velho, ex, "T", dt, kx), (semente, dt, kx))
            # só ficam as editadas: nenhuma entrada com resumo igual ao guardado ou sem resumo guardado
            for (dt, kx), atual in cm._estado.items():
                g = ex["T"][kx][2]
                self.assertIsNotNone(g)
                self.assertNotEqual(atual, g)

    def test_desdobrado_usa_a_chave_de_controle_do_item(self):
        p = {"tabela": "T", "destinos": ["d"]}
        kx = sincronizar._chave_ctl("A/rot", "A", "d", True, True)
        cm = _CM({"d": [("A/rot", "novo", False, "A"), (("A", "linha"), "x", False, "A")]},
                 {"T": {kx: (1, None, _h("antes"))}}, desd={"d"})
        sincronizar.estado_destino(cm, p, [None])
        self.assertEqual(cm._estado, {("d", kx): _h("novo")})

    def test_linha_igual_nao_ocupa_memoria_e_zera_por_tabela(self):
        n = 200_000
        p = {"tabela": "T", "destinos": ["d"]}
        linhas = {"d": [("K%d" % j, "t%d" % j, False, "K%d" % j) for j in range(n)]}
        ex = {"T": {"K%d" % j: (j, None, _h("t%d" % j)) for j in range(n)}}
        cm = _CM(linhas, ex)
        sincronizar.estado_destino(cm, p, [None])
        self.assertEqual(cm._estado, {})  # o lixo da tabela anterior também saiu

    def test_destino_em_paginas_pela_chave(self):
        for n in (0, 1, 3, 7, 9):
            fake = _Paginas(["K%02d" % j for j in range(n)])
            lidas = [r[0] for r in fake._paginas_destino("SELECT ... WHERE co.tabela_origem=%s", ("T",))]
            self.assertEqual(lidas, fake.chaves)                  # todas, uma vez, em ordem
            self.assertEqual(len(fake.consultas), n // 3 + 1)     # página cheia pede a próxima; a incompleta encerra
            for sql, args in fake.consultas[1:]:
                self.assertEqual(args[0], "T")                    # os argumentos do filtro seguem na frente

    def test_destino_paginado_pelo_indice_unico_forcado(self):
        """Sem o índice forçado, a 1ª página escolhia o índice do destino e ordenava a tabela inteira num temporário."""
        cm = object.__new__(carga_mapa.CargaMapa)
        cm.ctl, cm._PAGINA_DESTINO = "ctl", 2
        cm._info = lambda dt: {"x": (True,)}
        cm._desdobrado = lambda p, dt: False
        cm._indice_destino = lambda t, e: "chave"  # CPE-B3: a entidade não tem menos linhas que a tabela
        vistas = []

        def todas(sql, args):
            vistas.append(sql)
            return [] if len(vistas) > 1 else [("A", "1", 0), ("B", "2", 0)]
        cm._todas = todas
        p = {"tabela": "T", "destinos": ["d"], "duas_fases": set(),
             "colunas": {"d": [{"coluna": "X", "destino": "x", "regra": "texto", "referencia": "", "depara": ""}]}}
        linhas = list(cm._destino_linhas(p, "d", "d", True, paginado=True))
        self.assertEqual([r[0] for r in linhas], ["A", "B"])
        self.assertEqual(len(vistas), 2)
        for sql in vistas:
            self.assertIn("conector_origem co FORCE INDEX (uq_conector_origem_chave) JOIN", sql)
            self.assertIn("ORDER BY co.chave_original LIMIT 2", sql)

    def test_fora_da_sincronizacao_entre_processos(self):
        self.assertIn("_estado", paralelo._FORA)
        self.assertIn("_estado", paralelo._NAO_ENVIA)


if __name__ == "__main__":
    unittest.main()
