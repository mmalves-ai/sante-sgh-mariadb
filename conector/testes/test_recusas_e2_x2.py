"""Recusas do ensaio 2, X2 (contas a receber): o devedor do título pela corrente REAL do mapa (plano de `planejar`,
`_valores`, `_seguir` e `_referencia_chave` do motor), com a origem e o de-para em dublês. Só valores inventados.

Causas provadas por contagem no ensaio 2 (execução 34):
- 5.097 ck_titulo_receber_devedor = 5.096 DEV=I + 1 DEV=E sem conta: o DEV E/I é o tipo da conta (TIPO_CTA); a conta
  de internação não tem atendimento na ficha (0 de 5.095 pela REG_ATE), então o paciente nunca saía; o devedor das
  duas é o convênio da conta (CON).
- 2.378 FK 1452 em fonte_pagadora_id = todas DEV=C: a linha declarava a regra `inteiro` junto com `ref:TBCONVEN`, e
  com regra explícita o motor não resolve a referência: gravava o código do convênio da origem como id.
- 333 ck_parcela_receber_quitada: PGTO na data sentinela (1899-12-30, sem pagamento) virava 'recebida' com
  quitada_em nula.
"""
import datetime
import os
import unittest

from sante_conector import carga_mapa, mapa, sentinela

ID_CONV = {"7": 501, "8": 502}      # TBCONVEN.COD -> fonte_pagadora.id (de-para)
ID_CLIENTE = {"40": 901}            # TBCLIENT.COD -> cliente_financeiro.id
# contas: (ID, TIPO_CTA, COD, CON); o número 300 repete entre os tipos (só o tipo desfaz)
CONTAS = [(1, "E", 300, 7), (2, "I", 300, 8), (3, "I", 310, 7)]


class _Origem:
    def tabelas(self):
        return ["FCCTAEXT", "TBCONVEN", "TBCLIENT"]

    def ler_tudo(self, tab, colunas=None):
        assert tab == "FCCTAEXT", tab
        linhas = [dict(zip(("ID", "TIPO_CTA", "COD", "CON"), c)) for c in CONTAS]
        return colunas, iter([tuple(d[c] for c in colunas) for d in linhas])


def _motor():
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.subtipo = {}
    c.lt = _Origem()
    c.chaves = {"FCCTAEXT": ["ID"], "TBCONVEN": ["COD"], "TBCLIENT": ["COD"]}
    c._origem_pai, c._alt, c._alt_lista = {}, {}, {}
    c.existente = {"TBCONVEN": {k: (v, None, None, None, None) for k, v in ID_CONV.items()},
                   "TBCLIENT": {k: (v, None, None, None, None) for k, v in ID_CLIENTE.items()}}
    info = {"tipo_devedor": (False, "varchar", None, False, None)}
    for x in ("fonte_pagadora_id", "paciente_id", "cliente_financeiro_id"):
        info[x] = (True, "bigint", None, False, None)
    c._info = lambda dt: info
    return c


class DevedorPelaCorrente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"MFCTAREC"}, frozenset())}
        cls.p = plano["MFCTAREC"]
        cols = [c for c in cls.p["colunas"]["titulo_receber"] if c["destino"] in
                ("tipo_devedor", "fonte_pagadora_id", "paciente_id", "cliente_financeiro_id")]
        cls.pt = {"tabela": "MFCTAREC", "destinos": ["titulo_receber"], "opcoes": {}, "duas_fases": set(),
                  "colunas": {"titulo_receber": cols}}

    def devedor(self, **linha):
        vals, _, pend, recusa, _ = _motor()._valores(self.pt, dict({"OBS": None, "CONV": None}, **linha), "1")
        self.assertIsNone(recusa, linha)
        ((_, v),) = vals["titulo_receber"]
        return (v.get("tipo_devedor"), v.get("fonte_pagadora_id"), v.get("paciente_id"),
                v.get("cliente_financeiro_id")), [r for r, _ in pend]

    def test_externa_e_internacao_pelo_convenio_da_conta_do_mesmo_tipo(self):
        self.assertEqual(self.devedor(DEV="E", COD=300, DOC=300)[0], ("fonte_pagadora", 501, None, None))
        self.assertEqual(self.devedor(DEV="I", COD=300, DOC=300)[0], ("fonte_pagadora", 502, None, None))
        self.assertEqual(self.devedor(DEV="I", COD=310, DOC=310)[0], ("fonte_pagadora", 501, None, None))

    def test_conta_inexistente_fica_sem_devedor_com_pendencia(self):
        dev, pend = self.devedor(DEV="E", COD=999, DOC=999)
        self.assertEqual(dev, ("fonte_pagadora", None, None, None))  # o CHECK recusa a linha (visível)
        self.assertIn("pai_inexistente", pend)

    def test_convenio_e_cliente_pelo_de_para_nunca_o_codigo_cru(self):
        self.assertEqual(self.devedor(DEV="C", COD=8, DOC=12345)[0], ("fonte_pagadora", 502, None, None))
        self.assertEqual(self.devedor(DEV="L", COD=40, DOC=12345)[0], ("cliente", None, None, 901))
        dev, pend = self.devedor(DEV="C", COD=9, DOC=12345)  # convênio fora do cadastro: nulo e pendência
        self.assertEqual(dev[1], None)
        self.assertIn("pai_inexistente", pend)

    def test_referencia_simples_sem_regra_explicita(self):
        for c in self.pt["colunas"]["titulo_receber"]:
            if c["referencia"] and not c.get("passos"):
                self.assertEqual(c["regra"], "chave_origem", c["coluna"])


class QuitacaoPelaData(unittest.TestCase):
    def test_data_sentinela_e_aberta(self):
        self.assertEqual(sentinela.aplicar("data_preenchida", datetime.date(1899, 12, 30)), (False, None))
        self.assertEqual(sentinela.aplicar("data_preenchida", datetime.date(2025, 3, 10)), (True, None))
        decl = os.path.join(os.path.dirname(__file__), "..", "mapa")
        (s,) = [c for c in mapa.ler_colunas_declaradas(decl)
                if c["tabela"] == "MFCTAREC" and c["destino"] == "parcela_receber.situacao"]
        self.assertEqual(s["regra"], "data_preenchida")


if __name__ == "__main__":
    unittest.main()
