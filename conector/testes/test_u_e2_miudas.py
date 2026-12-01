"""Rodada U (U-e2, 01/12/2026): miúdas do ensaio 9. Só dados falsos; a resolução é a do motor (plano do mapa real).
- GECTRVMM: o lote do insumo repetido no documento liga à linha de menor SEQ (escolha_pelo_menor), não recusa.
- MFLANGSI e MFDESACR: o rateio e o ajuste cujo título/parcela nunca existiu na origem fecham como descartada_lixo.
- MFCONPAG: o vencimento sentinela é a previsão de pagamento da parcela (o aviso data_sentinela fica).
- TBFORNEC: CPF só na pessoa física; o documento como a origem informou vai para documento_informado (só migrado)."""
import datetime
import os
import unittest

from sante_conector import carga, carga_mapa, mapa
from testes import apoio_migracao
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG = "db/migracoes/11_SUP/99zu_e2_fornecedor_documento_informado_tabelas.sql"


class MiudasU_e2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(
            mapa.carregar_execucao(), {"GECTRVMM", "MFLANGSI", "MFDESACR", "MFCONPAG", "TBFORNEC"})}

    def _cols(self, tab, dt, dc):
        return [c for c in self.plano[tab]["colunas"][dt] if c["destino"] == dc]

    def _conv(self, cm, tab, linha, c):
        pend = []
        r = cm._converter(tab, "1", self.plano[tab], linha, c, linha.get(c["coluna"]), pend)
        return r, pend

    def test_lote_do_insumo_repetido_liga_a_menor_seq(self):
        (c,) = self._cols("GECTRVMM", "movimento_lote", "movimento_estoque_id")
        cm = motor({"GELANSAI": (["ID_GELANSAI", "ANO", "MES", "DOC", "SEQ", "ITEM"],
                                 [(500, 2026, 1, 9, 3, 77), (501, 2026, 1, 9, 1, 77), (502, 2026, 1, 9, 2, 88)])},
                   chaves={"GELANSAI": ["ID_GELANSAI"]})
        pend = []
        r = cm._seguir({"ANO": 2026, "MES": 1, "DOC": 9, "ITEM": 77}, "ITEM", c["passos"], pend)
        self.assertEqual(r[1:], (("GELANSAI", "501"), None))  # a linha de menor SEQ do mesmo insumo
        self.assertIn(("escolha_pelo_menor", "baixa"), pend)
        pend = []
        r = cm._seguir({"ANO": 2026, "MES": 1, "DOC": 9, "ITEM": 88}, "ITEM", c["passos"], pend)
        self.assertEqual(r[1:], (("GELANSAI", "502"), None))  # linha única: sem aviso
        self.assertNotIn(("pai_ambiguo", "media"), pend)

    def test_rateio_de_titulo_que_nunca_existiu_e_lixo(self):
        vazio = {"MFCONPAG": (["ID", "EMPRESA", "FORN", "DOC", "TIPO", "SERIE"], []),
                 "MFADIFOR": (["ID", "EMPRESA", "COD", "DOC"], [])}
        linha = {"TP_LAN": 0, "EMPRESA": 1, "FORN": 5, "DOC": 10, "TIPO": "N", "SERIE": "1"}
        for dc, tp in (("titulo_pagar_id", 0), ("adiantamento_id", 4)):
            (c,) = self._cols("MFLANGSI", "rateio_lancamento", dc)
            self.assertTrue(c.get("pai_inexistente_lixo"), dc)
            (v, rec, _), _p = self._conv(motor(vazio), "MFLANGSI", dict(linha, TP_LAN=tp), c)
            self.assertIsNone(v)
            self.assertEqual(rec, (carga.DESCARTADA_LIXO, "baixa"), dc)

    def test_ajuste_de_parcela_que_nunca_existiu_e_lixo(self):
        vazio = {"MFCONPAG": (["ID", "EMPRESA", "FORN", "DOC", "TIPO", "SERIE", "PARC"], []),
                 "MFCTAREC": (["ID", "EMPRESA", "COD", "DOC", "SERIE", "PARC"], [])}
        linha = {"EMPRESA": 1, "COD": 5, "DOC": 10, "TIPO": "N", "SERIE": "1", "PARC": 1}
        for dc, tp in (("parcela_pagar_id", 0), ("parcela_receber_id", 1)):
            (c,) = self._cols("MFDESACR", "ajuste_titulo", dc)
            (v, rec, _), _p = self._conv(motor(vazio), "MFDESACR", dict(linha, TP_LAN=tp), c)
            self.assertEqual((v, rec), (None, (carga.DESCARTADA_LIXO, "baixa")), dc)

    def test_vencimento_sentinela_vem_da_previsao(self):
        for dc in ("vencimento", "vencimento_original"):
            cs = self._cols("MFCONPAG", "parcela_pagar", dc)
            self.assertEqual([c["coluna"] for c in cs], ["VENC", "DATA_PREVISTA_PGTO"], dc)
            linha = {"VENC": datetime.date(1899, 12, 30), "DATA_PREVISTA_PGTO": datetime.date(2024, 5, 10)}
            cm = motor({})
            (v0, rec0, _), p0 = self._conv(cm, "MFCONPAG", linha, cs[0])
            self.assertIsNone(v0)
            self.assertIsNone(rec0)
            self.assertTrue(any(r == "data_sentinela" for r, _g in p0), p0)  # o aviso fica
            (v1, rec1, _), _p1 = self._conv(cm, "MFCONPAG", linha, cs[1])
            self.assertIsNone(rec1)
            self.assertEqual(str(v1)[:10], "2024-05-10")

    def test_cpf_so_na_fisica_e_documento_informado(self):
        (cpf,) = self._cols("TBFORNEC", "empresa_fornecedora", "cpf")
        cm = motor({})
        self.assertTrue(cm._cond({"PESSOA": "F"}, cpf["se"]))
        self.assertFalse(cm._cond({"PESSOA": "J"}, cpf["se"]))  # jurídica com CPF no CGC: sem cpf, não recusa
        (inf,) = self._cols("TBFORNEC", "empresa_fornecedora", "documento_informado")
        self.assertEqual((inf["coluna"], inf.get("se")), ("CGC", None))


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoU_e2(unittest.TestCase):
    BANCO = "u_e2_miudas_teste"

    def test_documento_informado_so_no_migrado(self):
        from sante_conector import banco
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                apoio_migracao.montar(c, self.BANCO, ["empresa_fornecedora"], alvo=(MIG,))
                c.execute("SELECT CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=%s"
                          " AND TABLE_NAME='empresa_fornecedora' AND CONSTRAINT_NAME="
                          "'ck_empresa_fornecedora_documento_informado'", (self.BANCO,))
                (cl,) = c.fetchone()
                for origem, doc, ok in (("migracao", "'12345678909'", True), ("sistema", "'12345678909'", False),
                                        ("sistema", "NULL", True)):
                    c.execute("SELECT %s FROM (SELECT '%s' origem, %s documento_informado) x" % (cl, origem, doc))
                    self.assertEqual(bool(c.fetchone()[0]), ok, (origem, doc))
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
