"""S9-C: velocidade e retomada da regravação pelo mapa da tabela grande (PRCHKGERAL, 6,28 M a ~350 linhas/s na exec 91,
uma queda no meio = regravar tudo de novo).

Sem banco, pelo motor (CargaMapa com dados falsos):
- causa da lentidão: o padrão do destino no principal (`lancamento_retroativo` NOT NULL DEFAULT, sem justificativa na
  origem em 6.278.543 de 6.279.243 horários) mandava toda linha à linha a linha. Com `ultima_vence:` a coluna de padrão
  nunca está em `v` e o principal vai por `_ultima_vence` nos dois caminhos: o bloco tem o MESMO efeito (coluna de padrão
  intocada, resumo relido), provado aqui no SQLite com a coluna NOT NULL DEFAULT e valor diferente do padrão;
- assinatura parcial: a faixa já regravada é marcada no commit do lote (mesma transação), só em ordem crescente e sem
  referência adiada; o Sincronizar seguinte com a MESMA assinatura retoma depois dela; outra assinatura, REFAZER,
  Iniciar (sem Sincronizar) ou `#seq:` regravam inteiro."""
import os
import unittest
from unittest import mock

from sante_conector import carga_mapa, mapa
from testes.test_escc_regravacao_lote import T, _em_bloco, _estado, _linha_a_linha, _motor, _v
from testes.test_recusas_f3_r2c import _c


def _cm_regravar(parcial, sinc=True, ant_igual=False, seq=False):
    me = {"colunas_decl": [_c("T", "A", "x.a", "ref:Q"), _c("U", "B", "y.b")], "valores": []}
    a_t = mapa.assinatura_declarada(me, "T")
    ant = {"T": a_t if ant_igual else "velha", "U": "velha"}
    cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    cm.ctl, cm.cont, cm.pular, cm.reprocessar, cm.sinc = "ctl", {}, (), True, sinc
    cm._criadas = set()
    cm._garantir = lambda nome, ddl: cm._criadas.add(nome)

    def todas(sql, args=()):
        if "assinatura_parcial" in sql:
            return [(t, (a_t if a == "nova" else a), n) for t, a, n in parcial]
        return list(ant.items())
    cm._todas = todas
    cm._pendencia = lambda *a, **k: None
    cols = {"x": [{"coluna": "#seq:N" if seq else "A"}], "y": [{"coluna": "B"}]}
    cm.mapa_exec = dict(me, remapear=[])
    cm.plano = [{"tabela": "T", "chave": ["ID"], "destinos": ["x"], "colunas": {"x": cols["x"]}},
                {"tabela": "U", "chave": ["ID"], "destinos": ["y"], "colunas": {"y": cols["y"]}}]
    return cm, cm._tabelas_a_regravar()


class RetomadaDaFaixa(unittest.TestCase):
    def test_mesma_assinatura_retoma_depois_da_faixa(self):
        cm, (reg, grav) = _cm_regravar([("T", "nova", 500), ("U", "outra", 9)])
        self.assertEqual(reg, {"T", "U"})
        self.assertEqual(cm._regravar_de, {"T": 500})  # U: a faixa é de outra assinatura (mapa mudou de novo)
        self.assertEqual(set(grav), {"T", "U"})  # a assinatura inteira só no fim, como antes
        self.assertEqual(cm.cont["regravacao_retomada_tabelas"], 1)

    def test_iniciar_refazer_e_seq_regravam_inteiro(self):
        self.assertEqual(_cm_regravar([("T", "nova", 500)], sinc=False)[0]._regravar_de, {})  # Iniciar = completa
        self.assertEqual(_cm_regravar([("T", "nova", 500)], seq=True)[0]._regravar_de, {})  # I-3: numeração da tabela
        with mock.patch.dict(os.environ, {"CONECTOR_REFAZER": "T"}):
            self.assertEqual(_cm_regravar([("T", "nova", 500)], ant_igual=True)[0]._regravar_de, {})

    def test_linha_da_faixa_segue_o_caminho_de_sempre(self):
        cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        h = b"\x05" * 32
        cm.cont, cm.sinc, cm.vistas, cm._excluidas = {"puladas_iguais": 0}, True, {}, {}
        cm._regravar, cm._regravar_de = {"T"}, {"T": 500}
        cm.existente = {"T": {"499": (1, h, b"\x02" * 32, None, None), "500": (2, h, b"\x02" * 32, None, None),
                              "501": (3, h, b"\x02" * 32, None, None)}}
        cm._retentar = lambda *a: False
        cm._reemitir_avisos = lambda *a, **k: None
        self.assertEqual([cm._situacao("T", k, h)[0] for k in ("499", "500", "501")], ["igual", "igual", "alterada"])
        self.assertEqual((cm.cont["regravacao_retomada_puladas"], cm.cont["remapeadas"], cm.cont["puladas_iguais"]),
                         (2, 1, 2))
        cm._regravar_de = {}  # sem faixa: todas regravadas, como antes
        self.assertEqual({cm._situacao("T", k, h)[0] for k in ("499", "500")}, {"alterada"})


class MarcacaoDaFaixa(unittest.TestCase):
    def _cm(self, adiadas=()):
        cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        cm.sinc, cm.ctl, cm.eid, cm.adiadas = True, "ctl", 7, list(adiadas)
        cm._regravar, cm._assin = {"T"}, {"T": "a" * 64}
        sqls = []

        class _Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args=()):
                sqls.append((sql.split(" ", 3)[2], args))
        cm._c = lambda: _Cur()
        p = {"tabela": "T", "chave": ["ID"], "destinos": ["x"], "colunas": {"x": [{"coluna": "A"}]}}
        return cm, p, sqls

    def test_marca_a_ultima_chave_no_commit_do_lote(self):
        cm, p, sqls = self._cm()
        cm._regravacao_parcial_inicio(p, ())
        for k in ("3", "7", "12"):
            cm._regravacao_parcial_vista(k)
        cm._regravacao_parcial_marcar()
        self.assertEqual(sqls, [("ctl.conector_mapa_assinatura_parcial", ("T", "a" * 64, 12, 7))])

    def test_fora_de_ordem_adiada_ou_duas_fases_nao_marcam(self):
        cm, p, sqls = self._cm()
        cm._regravacao_parcial_inicio(p, ())
        for k in ("3", "12", "7"):  # leitura fora de ordem: a faixa não provaria nada
            cm._regravacao_parcial_vista(k)
        cm._regravacao_parcial_marcar()
        cm._regravacao_parcial_inicio(p, ())
        cm._regravacao_parcial_vista("3")
        cm.adiadas.append(("x", "c", 1, None, None, "T", "3"))  # referência adiada à fase 2
        cm._regravacao_parcial_marcar()
        cm._regravacao_parcial_inicio(p, ("coluna_em_duas_fases",))
        cm._regravacao_parcial_vista("4")
        cm._regravacao_parcial_marcar()
        cm._regravacao_parcial_inicio(dict(p, chave=["A", "B"]), ())  # chave composta
        cm._regravacao_parcial_vista("4|1")
        cm._regravacao_parcial_marcar()
        self.assertEqual(sqls, [])


class PadraoDoDestinoNoBloco(unittest.TestCase):
    """A coluna NOT NULL com padrão (lancamento_retroativo) sem valor na origem: fora de `v`, intocada nos dois caminhos."""

    def test_bloco_igual_a_linha_a_linha_com_coluna_de_padrao(self):
        n = 30
        ref, cxr, _ = _motor(n)
        lote, cxl, _ = _motor(n)
        for cx in (cxr, cxl):
            cx.execute("ALTER TABLE horario_administracao ADD COLUMN lancamento_retroativo INT NOT NULL DEFAULT 0")
            cx.execute("UPDATE horario_administracao SET lancamento_retroativo = id % 2")
        ks = [str(i) for i in range(1, n + 1)]
        vs = {k: _v(int(k)) for k in ks}
        self.assertTrue(all("lancamento_retroativo" not in v for v in vs.values()))
        for k in ks:
            _linha_a_linha(ref, k, vs[k])
        lote._rl_prefetch(ks)
        for k in ks:
            rid = lote._rl_decidir(T, k, lote.existente[T][k], vs[k], frozenset())
            self.assertIsNotNone(rid)
            _em_bloco(lote, k, vs[k], rid)
        lote._esvaziar()
        self.assertEqual(_estado(cxr), _estado(cxl))
        self.assertEqual(cxl.execute("SELECT SUM(lancamento_retroativo) FROM horario_administracao").fetchone()[0],
                         n // 2)  # o valor do destino ficou: nada voltou ao padrão em nenhum dos dois caminhos


if __name__ == "__main__":
    unittest.main()
