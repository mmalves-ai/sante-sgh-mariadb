"""Rodada J (J-7, 04/12/2026): memória do job substituicao_dispensacao (PREXTRATOITEM_SUBST, 1.531.745 linhas).

Medida da execução 48 (memória anônima + troca do contêiner, minuto a minuto): durante a tabela, dentes de ~4,4 GB
(18:23 15,9 GB -> 18:29 20,9 GB -> 18:30 16,9 GB; seis dentes até o pico de 22.224 MiB às 19:06) e o batimento parado
entre eles. Causa: as referências da tabela seguem cadeias pela origem do pai (`GEDISPHOR.ID_PRCHKGERAL` alternativa,
`PRCHKGERAL>ID_PRPRESCMED|ID_PRITENSGERAL|ID_PRITENSESQ>...>ID_GEITENS` e o `comparar_pai` do aviso
substituicao_sem_troca_na_origem). Cada coluna de pai (`_coluna_pai`) e cada chave alternativa (`_chave_alternativa`)
era montada a partir de `_ler_pai`, que guardava a tabela do pai INTEIRA numa lista de (chave, dict da linha) antes
de virar o dicionário final: ~300 B por linha do pai só de transitório, um dente por coluna lida. A chave alternativa
guardava ainda uma lista por valor (`lista`) para depois ficar só com os repetidos.

Correção: `_ler_pai` entrega as linhas em fluxo (gerador sobre o cursor da origem) e a chave alternativa guarda lista
só do valor repetido. Mesmo resultado (as mesmas chaves, a mesma ordem dos candidatos); o pico passa a ser o
dicionário final.

Prova sem banco: (1) o pico acima do dicionário final por linha do pai, com 30 mil e 90 mil linhas do pai, fica
abaixo de 40 B (antes ~370 B na coluna e ~440 B na alternativa); (2) as linhas da tabela, da forma da origem (aviso
substituicao_sem_troca_na_origem por linha e pai inexistente na alternativa), pelo `_valores` real e pelas pendências
reais (`_pendencia` + `_commit` com cursor falso): o que fica retido de 30 mil para 90 mil linhas cresce menos de
40 B por linha. Só dados sintéticos."""
import collections
import gc
import os
import tracemalloc
import unittest

from sante_conector import carga, carga_mapa, mapa
from testes.test_m6_memoria_pendencias import _ConM6

T = "PREXTRATOITEM_SUBST"
N1, N3 = (int(x) for x in (os.environ.get("J7_LINHAS") or "30000,90000").split(","))
PAIS = 2000  # horários (PRCHKGERAL) e doses (GEDISPHOR) do teste das linhas da tabela


class _Leitor:
    """Origem falsa: `ler_tudo` em fluxo, como o leitor real (um cursor, gerador de tuplas)."""

    def __init__(self, tabelas):
        self.t = tabelas  # tab -> (nomes, função que gera as tuplas)

    def tabelas(self):
        return list(self.t)

    def ler_tudo(self, tab, colunas=None):
        nomes, gerar = self.t[tab]
        ix = [nomes.index(c) for c in colunas] if colunas else list(range(len(nomes)))
        return [nomes[i] for i in ix], (tuple(x[i] for i in ix) for x in gerar())


def _origem(n):
    """Pais sintéticos: PRCHKGERAL (horário -> prescrição/ medicamento), PRPRESCMED (-> insumo) e GEDISPHOR (dose ->
    horário, chave alternativa; cada 7º horário com duas doses = ambíguo)."""
    return {
        "PRCHKGERAL": (["ID", "ID_PRLANGERAL", "ID_PRPRESCMED", "ID_PRITENSGERAL", "ID_PRITENSESQ"],
                       lambda: ((i, 500000 + i // 4, 700000 + i, None, None) for i in range(1, n + 1))),
        "PRPRESCMED": (["ID", "ID_GEITENS"], lambda: ((700000 + i, 30 + i % 50) for i in range(1, n + 1))),
        "PRITENSGERAL": (["ID", "ID_GEITENS"], lambda: iter(())),
        "PRITENSESQ": (["ID", "ID_GEITENS"], lambda: iter(())),
        "GEDISPHOR": (["ID", "ID_PRCHKGERAL", "ID_GELANDISPENSACAO"],
                      lambda: ((i, i if i <= n else (i - n) * 7, 900000 + i) for i in range(1, n + n // 7 + 1))),
    }


class _Motor(carga_mapa.CargaMapa):
    """Motor sem banco: origem falsa, de-para vazio (o pai do destino fica pendente), pendências com cursor falso."""

    def __init__(self, p, origem):  # noqa: D401
        self.p, self.lt = p, _Leitor(origem)
        self.chaves = {t: ["ID"] for t in origem}
        self.existente, self.subtipo, self._codigos, self.info = {}, {}, {}, {}
        self.seq = collections.defaultdict(lambda: 1)
        self._origem_pai, self._alt, self._alt_lista = {}, {}, {}
        self.cr, self.ctl, self.eid = _ConM6(), "`ctl`", 1
        self.pend, self._buf, self._diario, self._reemitidas = [], [], [], {}
        self.pend_dobradas, self.placar, self.cont = {}, None, {}
        self.progresso = carga.Batimento(lambda pct, etapa: None)
        self._fila, self._esvaziando = [], False

    def _carregar_existente(self, tab):
        self.existente.setdefault(tab, {})

    def _depara(self, cat):
        from sante_conector import depara
        return depara.Depara(cat, [])

    def _info(self, dt):  # colunas anuláveis: a linha segue (o NOT NULL do destino é do banco, fora daqui)
        return {"origem": (False, "varchar", None, True, None)} | {
            c["destino"]: (True, "varchar", None, False, None) for c in self.p["colunas"][dt]}

    def _commit(self):
        carga.Carga._commit(self)


def _pico_acima_do_final(f):
    """(bytes retidos pelo resultado, pico acima dele) de f()."""
    gc.collect()
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        r = f()
        atual, pico = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return r, atual - base, pico - atual


class J7PaiEmFluxo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {T})}[T]

    def test_coluna_do_pai_sem_a_lista_inteira(self):
        for n in (N1, N3):
            m = _Motor(self.p, _origem(n))
            d, ret, sobra = _pico_acima_do_final(lambda: m._coluna_pai("PRCHKGERAL", "ID_PRPRESCMED"))
            print("\nJ-7 coluna do pai, %d linhas: dicionário %d B/linha, pico acima dele %d B/linha"
                  % (n, ret // n, sobra // n))
            self.assertEqual(len(d), n)
            self.assertEqual(d["5"], 700005)
            self.assertLess(sobra / n, 40)

    def test_chave_alternativa_sem_lista_por_valor(self):
        for n in (N1, N3):
            m = _Motor(self.p, _origem(n))
            alt, _ret, sobra = _pico_acima_do_final(lambda: m._chave_alternativa("GEDISPHOR", "ID_PRCHKGERAL"))
            print("\nJ-7 chave alternativa, %d linhas: pico acima do final %d B/linha" % (n, sobra // n))
            self.assertLess(sobra / n, 40)
            # mesmo resultado: o 7 tem duas doses (a 7 e a n+1), na ordem da origem; o 8, uma só
            self.assertIs(alt["7"], carga_mapa._AMBIGUO)
            self.assertEqual(alt["8"], "8")
            self.assertEqual(m._alt_lista[("GEDISPHOR", "ID_PRCHKGERAL")]["7"], ["7", str(n + 1)])
            self.assertEqual(len(m._alt_lista[("GEDISPHOR", "ID_PRCHKGERAL")]), n // 7)

    def test_ler_pai_continua_validando_a_chave(self):
        m = _Motor(self.p, _origem(10))
        m.chaves = {}
        with self.assertRaises(carga.ErroCarga):
            m._ler_pai("PRCHKGERAL", ["ID_PRPRESCMED"])


class J7LinhasDaTabela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {T})}[T]

    def _linha(self, i):
        """Forma da origem: o horário i % PAIS; o insumo novo igual ao prescrito em 2 de 3 linhas (aviso
        substituicao_sem_troca_na_origem); horário acima de PAIS sem dose (pai inexistente na alternativa)."""
        h = 1 + i % (PAIS + PAIS // 4)
        return {"ID": 10 ** 6 + i, "ID_PRCHKGERAL": h, "ID_GEITENS": (30 + (700000 + h) % 50) if i % 3 else 99,
                "QTDE_DOSE": 1, "ID_TBUNICON_UNI_PRESC": 3, "DATA_HORA_HISTORICO": None, "ID_TBUSERS": 5,
                "ID_GENOMCOM": None}

    def _rodar(self, m, ini, fim, regras):
        for i in range(ini, fim):
            linha = self._linha(i)
            ch = str(linha["ID"])
            _vals, _campos, pend, recusa, _ad = m._valores(self.p, linha, ch)
            for x in pend:
                regras[x[0]] += 1
                m._pendencia(T, ch, *carga_mapa._pa(x))
            if recusa:
                m._pendencia(T, ch, *carga_mapa._pa(recusa), recusa=True)
            if i % 1000 == 999:
                m._commit()
        m._commit()

    def test_retido_nao_cresce_com_n(self):
        # I-2 (tempo: ~214 s com 100 mil/300 mil linhas): 30 mil/90 mil linhas e o limite da lista de pendências em
        # memória (CONECTOR_PEND_MEMORIA, padrão 200 mil) baixo, para a lista dobrar várias vezes dentro da medida e o
        # serrote dela (até o limite) não pesar por linha; a prova continua: o retido entre N1 e N3 por linha
        os.environ["CONECTOR_PEND_MEMORIA"] = "2000"
        self.addCleanup(os.environ.pop, "CONECTOR_PEND_MEMORIA", None)
        m, regras = _Motor(self.p, _origem(PAIS)), collections.Counter()
        self._rodar(m, 0, 2000, regras)  # pais lidos e caches montados antes da medida
        gc.collect()
        tracemalloc.start()
        try:
            self._rodar(m, 2000, N1, regras)
            gc.collect()
            r1 = tracemalloc.get_traced_memory()[0]
            self._rodar(m, N1, N3, regras)
            gc.collect()
            r3 = tracemalloc.get_traced_memory()[0]
        finally:
            tracemalloc.stop()
        por_linha = (r3 - r1) / (N3 - N1)
        print("\nJ-7 linhas da tabela: retido %d B com %d linhas, %d B com %d (%.1f B/linha); pendências %s"
              % (r1, N1, r3, N3, por_linha, dict(regras)))
        self.assertGreater(regras["substituicao_sem_troca_na_origem"], N3 // 2)
        self.assertGreater(regras["pai_inexistente"], N3 // 10)
        self.assertLess(por_linha, 40)


if __name__ == "__main__":
    unittest.main()
