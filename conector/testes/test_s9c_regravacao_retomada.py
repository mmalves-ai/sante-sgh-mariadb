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
    cm._criadas, cm.lt = set(), _Lt()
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
        cm._regravar, cm._assin, cm.lt, cm._criadas = {"T"}, {"T": "a" * 64}, _Lt(), set()
        cm._garantir = lambda nome, ddl: cm._criadas.add(nome)
        cm._commit = lambda: sqls.append(("commit", ()))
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
        for k in ("3", "12", "7"):  # leitura fora de ordem: a faixa não provaria nada (e a já marcada sai)
            cm._regravacao_parcial_vista(k)
        cm._regravacao_parcial_marcar()
        self.assertEqual(sqls, [("ctl.conector_mapa_assinatura_parcial", ["T"]), ("commit", ())])
        del sqls[:]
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


# ----- revisão S9-RC (3): o ciclo pelo `_tabela` (queda no meio com o bloco ESC-C pendente, Sincronizar que retoma) -----
from testes.test_recusas_f3_r3a import _Grava  # noqa: E402

_ME = {"colunas_decl": [_c("T", "A", "x.a")], "valores": []}
_A = mapa.assinatura_declarada(_ME, "T")
_N, _LOTE = 23, 5


class _Queda(Exception):
    pass


class _Lt:
    """A origem com a chave ID como PK inteira (leitura por faixa); `pk=None` = chave que não é a PK."""

    def __init__(self, pk=("ID",), tipo=8):
        self.pk, self.tipo = pk, tipo

    def chave_primaria(self, t):
        return list(self.pk or ())

    def colunas(self, t):
        return [{"nome": "ID", "codigo_tipo": self.tipo}, {"nome": "A", "codigo_tipo": 37}]


class _Banco:
    """O destino e o controle com transação: o que não chegou ao commit some na queda."""

    def __init__(self):
        self.dest = {str(k): "M1" for k in range(1, _N + 1)}  # o dado gravado com o mapa antigo
        self.parcial = {}
        self._tx = []

    def commit(self):
        for f in self._tx:
            f()
        self._tx = []


class _Regrava(_Grava):
    """`_tabela` de verdade sobre a tabela T (PK inteira ID), regravada pelo mapa (assinatura nova = M2) no Sincronizar,
    com o principal adotado por `ultima_vence:` e a coluna NOT NULL com padrão do destino sem valor na origem (`_PADRAO`
    no resumo). O bloco ESC-C fica pendente até o commit do lote; a queda no commit perde o lote."""

    def __init__(self, banco, cair_no_commit=None, regravar_de=None, lt=None):
        super().__init__(lambda: None, sinc=True)
        self.banco, self.cair, self.commits = banco, cair_no_commit, 0
        self.ctl, self.eid, self.lt = "ctl", 9, lt or _Lt()
        self.plano = []  # integração com a S9-B: `_gravar_assinaturas` guarda a lista do resumo pelo plano (aqui vazio)
        # a origem não mudou entre as execuções (mesmo resumo da linha): só o mapa (assinatura) mudou
        self.existente["T"] = {str(k): (k, bytes.fromhex(carga_mapa.hash_linha([k, "M2"])), b"\x02" * 32, None, None)
                               for k in range(1, _N + 1)}
        self.cont.update({"puladas_iguais": 0})
        self.vistas, self._excluidas, self._criadas = {}, {}, set()
        self._regravar, self._assin, self._regravar_de = {"T"}, {"T": _A}, dict(regravar_de or {})
        self.decididas, self.gravadas, self._adiando, self._esvaziando = [], [], False, False
        self._garantir = lambda nome, ddl: self._criadas.add(nome)

    def _retentar(self, *a):
        return False

    def _reemitir_avisos(self, *a, **k):
        pass

    def _situacao(self, t, chave, h):
        return carga_mapa.CargaMapa._situacao(self, t, chave, h)

    def _linhas_mapa(self, p):
        for k in range(1, _N + 1):
            yield {"ID": k, "A": "M2"}, None

    def _valores(self, p, linha, chave):
        v = {"a": linha["A"]}
        return {"x": [("", v)]}, {"x": [(("a", "lancamento_retroativo"), ("M2", carga_mapa._PADRAO("0")))]}, [], None, []

    def _rl_preparar(self, p, regravar, em_lote=True):  # o plano real vai ao bloco: test_escc (plano do horário)
        self._rl, self._rl_rid, self._rl_cache, self._rl_lote, self._rl_pos = None, None, {}, [], {}
        if regravar:
            self._rl = ("T", "x", ("a",), frozenset(), ("ID",), (), True)

    def _rl_decidir(self, t, chave, ant, v, pnul):
        self.decididas.append(chave)
        return ant[0]

    def _linha_nova(self, t, chave, ent, h, gravar):
        if not self._adiar_linha:
            return gravar()
        self._fila.append({"linha": (t, chave, ent, h), "ins": [], "reg": [], "origem": []})  # o bloco do lote
        self._adiando = True
        try:
            return gravar()
        finally:
            self._adiando = False

    def _gravar_ou_adotar(self, dt, v, *a, **k):
        rid, self._rl_rid = self._rl_rid, None  # o bloco: a linha decidida vai à fila do lote
        chave, val = self._linha[1], v["a"]
        self.gravadas.append(chave)
        self.banco._tx.append(lambda: self.banco.dest.__setitem__(chave, val))
        return rid, True

    def _c(self):
        cm = self

        class _Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args=()):
                if "INSERT INTO ctl.conector_mapa_assinatura_parcial" in sql:
                    cm.banco._tx.append(lambda: cm.banco.parcial.__setitem__(args[0], (args[1], args[2])))
                elif "DELETE FROM ctl.conector_mapa_assinatura_parcial" in sql:
                    cm.banco._tx.append(lambda: [cm.banco.parcial.pop(x, None) for x in args])
        return _Cur()

    def _commit(self):
        self.commits += 1
        if self.cair is not None and self.commits >= self.cair:
            self.banco._tx = []
            raise _Queda()
        self.banco.commit()
        self._fila = []


def _plano_t():
    return {"tabela": "T", "destinos": ["x"], "chave": ["ID"], "lidas": ["ID", "A"],
            "colunas": {"x": [{"coluna": "A", "destino": "a"}]}, "opcoes": {"x": {"adotar": ["a"], "ultima_vence": True}}}


def _guardada(banco, lt=None):
    """O `_tabelas_a_regravar` do Sincronizar seguinte, com o controle deixado pela queda."""
    cm, _ = _cm_regravar([(t, ("nova" if a == _A else a), k) for t, (a, k) in banco.parcial.items()])
    cm.lt = lt or _Lt()
    cm.plano = [dict(_plano_t(), **{"tabela": "T"})]
    cm.mapa_exec = dict(_ME, remapear=[])
    cm._todas = lambda sql, args=(): ([(t, a, k) for t, (a, k) in banco.parcial.items()]
                                      if "assinatura_parcial" in sql else [("T", "velha")])
    cm._tabelas_a_regravar()
    return cm._regravar_de


class CicloPeloMotor(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.multiple(carga_mapa, LOTE_COMMIT=_LOTE)
        self.p.start()
        self.s = mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino")
        self.s.start()

    def tearDown(self):
        self.s.stop()
        self.p.stop()

    def test_padrao_no_principal_vai_ao_bloco_pelo_tabela(self):
        b = _Banco()
        g = _Regrava(b)
        g._tabela(_plano_t())
        self.assertEqual(g.decididas, [str(k) for k in range(1, _N + 1)])  # toda linha decidida para o bloco
        self.assertEqual(g.cont["regravadas_em_bloco"], _N)
        self.assertEqual(set(b.dest.values()), {"M2"})

    def test_queda_no_meio_e_sincronizar_que_retoma(self):
        ref = _Banco()
        _Regrava(ref)._tabela(_plano_t())  # a regravação inteira, sem queda
        b = _Banco()
        with self.assertRaises(_Queda):
            _Regrava(b, cair_no_commit=3)._tabela(_plano_t())  # cai no 3º commit (o lote 11..15 se perde)
        self.assertEqual(b.parcial, {"T": (_A, 10)})  # a faixa só até o que chegou ao commit
        self.assertEqual(sorted((k for k, v in b.dest.items() if v == "M2"), key=int), [str(k) for k in range(1, 11)])
        de = _guardada(b)
        self.assertEqual(de, {"T": 10})
        g = _Regrava(b, regravar_de=de)
        g._tabela(_plano_t())
        self.assertEqual(g.gravadas, [str(k) for k in range(11, _N + 1)])  # só o resto, nada da faixa relido/regravado
        self.assertEqual(g.cont["regravacao_retomada_puladas"], 10)
        self.assertEqual(b.dest, ref.dest)  # o mesmo estado final da regravação inteira
        g._gravar_assinaturas()
        self.assertEqual(b.parcial, {})  # a assinatura inteira tira a faixa

    def test_chave_que_nao_e_pk_inteira_nao_marca_nem_retoma(self):
        for lt in (_Lt(pk=("OUTRA",)), _Lt(tipo=37)):  # leitura em ordem de texto: "10" antes de "5"
            b = _Banco()
            b.parcial["T"] = (_A, 10)  # faixa de antes (não deveria existir): nunca usada
            with self.assertRaises(_Queda):
                _Regrava(b, cair_no_commit=3, lt=lt)._tabela(_plano_t())
            self.assertEqual(_guardada(b, lt), {})

    def test_fora_de_ordem_tira_a_faixa_ja_marcada(self):
        b = _Banco()
        g = _Regrava(b)
        g._linhas_mapa = lambda p: iter([({"ID": k, "A": "M2"}, None) for k in list(range(1, 13)) + [3, 14]])
        g._tabela(_plano_t())
        self.assertEqual(b.parcial, {})


class FaixaSaiNoIniciar(unittest.TestCase):
    def test_iniciar_tira_a_faixa_da_queda(self):
        """S9-RC (2): Sincronizar com M2 cai (faixa M2,k) -> Iniciar com M3 -> a faixa sai com a assinatura inteira."""
        b = _Banco()
        b.parcial["T"] = (_A, 10)
        g = _Regrava(b)
        g.sinc = False
        g._gravar_assinaturas()
        self.assertEqual(b.parcial, {})
        self.assertIn("conector_mapa_assinatura_parcial", g._criadas)


if __name__ == "__main__":
    unittest.main()
