"""S14-C (12/12/2026): cauda do financeiro, pelo COMPORTAMENTO do motor e com os TIPOS REAIS da cópia (colunas.tsv:
MFPAGADF.VLR_UTIL e MFCONPAG.PAGO NUMERIC(18,2), MFCONPAG.DT_PGTO DATE, MFPARAM.NMESES SMALLINT). Só dados falsos.
- compensação de adiantamento que aponta para um adiantamento inexistente na origem: fecha como REDUNDANTE só com a
  prova na linha (valor compensado > 0 e a parcela compensada com PAGO >= VLR_UTIL e data de pagamento: a baixa dela,
  que já inclui a compensação, guarda o pagamento); sem a prova, segue visível;
- a encadeada parada no 0 com `pai_inexistente_lixo` (ramo S13-C) não fecha como lixo quando a corrente tem `min:` ou
  `max:` (a escolha pode parar no 0 de um candidato com outro pai real): TBESPPRO PROCTO segue visível; SIREFCON
  CODAMB vazio segue visível (a chave vazia não prova nada);
- parâmetro do financeiro de outra EMPRESA da origem com o MESMO valor no estabelecimento único: adota o registro que já
  está no destino (redundante pelo valor já existente, `adotar:` com o valor na chave da adoção); valor diferente não
  adota e a chave única recusa (1062 visível, decisão L8-11 r4)."""
import datetime
import decimal
import sqlite3
import unittest
from unittest import mock

from sante_conector import carga, carga_mapa

try:
    from testes import test_cpe_c4_resultado as C4
    from testes._motor_recusas_falso import gravada
except ImportError:
    import test_cpe_c4_resultado as C4
    from _motor_recusas_falso import gravada

D = decimal.Decimal
sqlite3.register_adapter(datetime.datetime, lambda d: d.strftime("%Y-%m-%d %H:%M:%S.%f"))
sqlite3.register_converter("DATAHORA", lambda b: datetime.datetime.fromisoformat(b.decode()))
REDUNDANTE = (carga.DESCARTADA_REDUNDANTE, "baixa")


class CompensacaoSemAdiantamento(unittest.TestCase):
    def _rodar(self, pago=D("150.00"), dt_pgto=datetime.date(2019, 4, 2), vlr=D("150.00"), adiantamento=3732,
               adiantamentos=()):
        p = C4._plano("MFPAGADF")
        dados = {"MFADIFOR": (["ID_MFADIFOR"], [(a,) for a in adiantamentos]),
                 "MFCONPAG": (["ID", "PAGO", "DT_PGTO"], [(52, pago, dt_pgto)])}
        exist = {"MFCONPAG": {"52": gravada(5), "52/baixa_titulo": gravada(6), "52/parcela_pagar": gravada(7)},
                 "MFADIFOR": {str(a): gravada(9) for a in adiantamentos}}
        cm = C4._mk(dados, exist)
        lin = C4._linha(p, ID_MFADIFOR=adiantamento, ID_MFCONPAG=52, PARC_MFCONPAG=1, VLR_UTIL=vlr,
                        DATA_COMP=datetime.date(2019, 4, 2), ID_MFPAGADF=1)
        return C4._rodar(cm, p, lin)

    def test_parcela_paga_cobre_o_valor_fecha_como_redundante(self):
        for pago in (D("150.00"), D("200.00")):
            _v, _pend, rec = self._rodar(pago=pago)
            self.assertEqual(rec, REDUNDANTE, pago)

    def test_parcela_paga_a_menor_segue_visivel(self):
        _v, _pend, rec = self._rodar(pago=D("149.99"))
        self.assertNotEqual(rec, REDUNDANTE)

    def test_parcela_sem_pagamento_segue_visivel(self):
        for pago, dt in ((None, None), (D("0.00"), None), (D("150.00"), None)):
            _v, _pend, rec = self._rodar(pago=pago, dt_pgto=dt)
            self.assertNotEqual(rec, REDUNDANTE, (pago, dt))

    def test_valor_compensado_zero_segue_visivel(self):
        _v, _pend, rec = self._rodar(vlr=D("0.00"), pago=D("0.00"))
        self.assertNotEqual(rec, REDUNDANTE)

    def test_adiantamento_existente_grava(self):
        v, pend, rec = self._rodar(adiantamentos=(3732,))
        self.assertIsNone(rec, pend)
        self.assertEqual(v["compensacao_adiantamento"]["adiantamento_id"], 9)


LIXO = (carga.DESCARTADA_LIXO, "baixa")


def _mk_nulas(dados, existente, **k):
    """Motor falso em que a coluna do pai não declarada nos dados falsos é lida como NULA."""
    cm = C4._mk(dados, existente, **k)

    def ler_tudo(tab, colunas=None):
        nomes, linhas = cm.lt.d[tab]
        return list(colunas), iter([tuple(x[nomes.index(c)] if c in nomes else None for c in colunas) for x in linhas])
    cm.lt.ler_tudo = ler_tudo
    cm._vigencia = lambda *a, **k: datetime.datetime(2026, 12, 12)
    return cm


class EncadeadaParadaNoZeroComEscolha(unittest.TestCase):
    def test_especialidade_com_candidato_zero_e_outro_real_nao_fecha(self):
        p = C4._plano("TBESPPRO")
        for thm in ([(1, 500, 0), (2, 500, 77)], [(1, 500, 0)]):
            dados = {"TBTABTHM": (["ID", "COD", "ID_TBPROCTO"], thm), "TBPROCTO": (["ID"], [(77,)]),
                     "TBVLRTHM": (["ID", "COD"], [])}
            cm = _mk_nulas(dados, {"TBPROCTO": {"77": gravada(8)}})
            cm._id_por_codigo = lambda *a: None  # o código não é termo do catálogo oficial
            v, pend, rec = C4._rodar(cm, p, C4._linha(p, PROCTO=500, ESP=3))
            self.assertNotEqual(rec, LIXO, thm)
            self.assertIsNone(v["especialidade_procedimento"]["item_faturavel_id"])

    def test_equivalencia_com_codigo_vazio_nao_fecha(self):
        p = C4._plano("SIREFCON")
        for cod in (None, "", b"", 0):
            dados = {"SITABPRO": (["ATO", "EXAME", "CODAMB"], [(1, 2, None)]),
                     "TBPROCTO": (["ID", "COD_PROCEDIMENTO"], [])}
            cm = _mk_nulas(dados, {}, chaves=dict(C4._mk(dados, {}).chaves, SITABPRO=["ATO", "EXAME"]))
            cm._id_por_codigo = lambda *a: None
            _v, _pend, rec = C4._rodar(cm, p, C4._linha(p, ATO=1, EXAME=2, TIPO_CTA="A", CODAMB=cod))
            self.assertNotEqual(rec, LIXO, repr(cod))


class _Cur:
    def __init__(self, cx):
        self.c = cx.cursor()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.c.execute(sql.replace("%s", "?").replace("UTC_TIMESTAMP(3)", "CURRENT_TIMESTAMP"), tuple(args))

    def fetchall(self):
        return self.c.fetchall()


def _motor_banco():
    cx = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
    cx.executescript("""
        CREATE TABLE parametro_valor (id INTEGER PRIMARY KEY, parametro_definicao_id INT, nivel TEXT,
            estabelecimento_id INT, valor TEXT NOT NULL, vigencia_inicio DATAHORA, origem TEXT DEFAULT 'migracao',
            UNIQUE (parametro_definicao_id, nivel, estabelecimento_id, vigencia_inicio));
        CREATE TABLE historico_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            coluna TEXT, valor_origem TEXT, tabela_origem TEXT, chave_origem TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, coluna, tabela_origem, chave_origem));""")
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"cont": {}, "_criadas": {"historico_mescla_migracao"}, "_fila": None, "_esvaziando": False,
                       "cr": mock.Mock(cursor=lambda: _Cur(cx)), "pends": []})
    c._info = lambda dt: {"origem": (True,)}
    c._pendencia = lambda t, k, regra, grav, *a, **kw: c.pends.append((t, k, regra, grav))

    def inserir(dt, v):
        cur = cx.cursor()
        cur.execute("INSERT INTO %s (%s) VALUES (%s)" % (dt, ", ".join(v), ", ".join("?" * len(v))), list(v.values()))
        return cur.lastrowid
    c._inserir = inserir
    return c, cx


class ParametroDeOutraEmpresa(unittest.TestCase):
    """As duas EMPRESAS da origem viram o estabelecimento único; NMESES (SMALLINT) desdobrado em parametro_valor."""

    def setUp(self):
        self.op = C4._plano("MFPARAM")["opcoes"]["parametro_valor"]
        self.assertIn("valor", self.op["adotar"])  # o valor entra na chave da adoção (nunca a chave do cliente)

    def _itens(self, emp, nmeses):
        """Os itens desdobrados pelo `_valores` REAL do plano (o valor sai como texto, como no MariaDB)."""
        p = C4._plano("MFPARAM")
        cm = C4._mk({"TBITEDES": (["ID"], [])}, {})
        cm._id_por_codigo = lambda *a: 40
        cm._vigencia = lambda *a, **k: datetime.datetime(2026, 12, 12)
        cm.info = {dt: {c["destino"]: (False, C4._tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
                   for dt in p["destinos"]}
        lin = C4._linha(p, EMPRESA=emp, NMESES=nmeses, TIPO_PGTO_OBRIG="N", ANOPRO=2020, MESPRO=1)
        vals, _, pend, rec, _ = cm._valores(dict(p, duas_fases=set()), lin, str(emp))
        self.assertIsNone(rec, pend)
        return [v for _rot, v in vals["parametro_valor"]]

    def _passar(self, valores):
        c, cx = _motor_banco()
        res = []
        for emp, val in enumerate(valores, 1):
            c._linha = ("MFPARAM", str(emp))
            for v in self._itens(emp, val):
                res.append(c._gravar_ou_adotar("parametro_valor", v, self.op["adotar"], nulo=self.op["adotar_nulo"]))
        return res, cx.execute("SELECT COUNT(*) FROM parametro_valor").fetchone()[0], c

    def test_mesmo_valor_adota_o_registro_existente(self):
        (r1, r2), n, c = self._passar([6, 6])
        self.assertEqual((r1[1], r2), (False, (r1[0], True)))
        self.assertEqual(n, 1)
        self.assertEqual(c.pends, [])  # nada de conflito na mescla: o valor é o mesmo

    def test_valor_diferente_nao_adota_e_a_chave_unica_recusa(self):
        with self.assertRaises(sqlite3.IntegrityError):  # 1062 visível no MariaDB (decisão L8-11 r4)
            self._passar([6, 12])



if __name__ == "__main__":
    unittest.main()
