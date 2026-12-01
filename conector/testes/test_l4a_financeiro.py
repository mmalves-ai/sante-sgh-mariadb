"""Rodada L' (L'4a, 30/11/2026): credor do título a pagar, do adiantamento e sequência do ajuste. Dados falsos.
- G2: título do RPA tem o profissional do RPA como credor (inscrição do RPA; sem ela, pelos lançamentos do RPA); fora
  do RPA, o fornecedor pelo cadastro; o código sem par seguro fica em credor_informado, sem credor ligado só no
  migrado, com o aviso credor_sem_cadastro_na_origem (nunca vínculo presumido, decisão 47).
- G4: a sequência repetida na parcela é renumerada (#seq_livre) e a da origem fica em sequencia_origem.
- No banco (14_FIN/99zv_l4a aplicada duas vezes): o migrado sem credor e com o código entra; o novo recusa (4025)."""
import collections
import os
import unittest

from sante_conector import carga_mapa, mapa

NO_CONTAINER = os.path.isdir("/app/sante_conector")


class _Falso(carga_mapa.CargaMapa):
    def __init__(self):  # noqa: D401
        self.existente, self.subtipo, self._codigos, self.info = {}, {}, {}, {}
        self.seq = collections.defaultdict(lambda: 1)


class CredorEAjusteL4a(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(),
                                                                 {"MFCONPAG", "MFDESACR", "MFADIFOR"})}

    def _cols(self, tab, dt, dc):
        return [c for c in self.plano[tab]["colunas"][dt] if c["destino"] == dc]

    def test_fornecedor_so_fora_do_rpa_com_aviso(self):
        (c,) = self._cols("MFCONPAG", "titulo_pagar", "empresa_fornecedora_id")
        self.assertEqual(c.get("pendencia_se_nulo"), "credor_sem_cadastro_na_origem")
        m = _Falso()
        self.assertTrue(m._cond({"FORN": 10, "ID_RPRPA": None}, c["se"]))
        self.assertFalse(m._cond({"FORN": 10, "ID_RPRPA": 55}, c["se"]))  # RPA: o credor é o profissional

    def test_rpa_da_o_profissional_e_o_codigo_fica_informado(self):
        cs = self._cols("MFCONPAG", "titulo_pagar", "profissional_id")
        self.assertEqual(len(cs), 2)  # inscrição do RPA e, concorrente, os lançamentos do RPA
        self.assertEqual(cs[1].get("pendencia_se_nulo"), "credor_sem_cadastro_na_origem")
        m = _Falso()
        self.assertTrue(m._cond({"FORN": 10, "ID_RPRPA": 55}, cs[1]["se"]))
        self.assertFalse(m._cond({"FORN": 10, "ID_RPRPA": None}, cs[1]["se"]))
        (inf,) = self._cols("MFCONPAG", "titulo_pagar", "credor_informado")
        self.assertEqual((inf["coluna"], inf.get("se")), ("FORN", None))

    def test_adiantamento_de_empresa_medica_guarda_o_codigo(self):
        (inf,) = self._cols("MFADIFOR", "adiantamento", "credor_informado")
        m = _Falso()
        self.assertTrue(m._cond({"TIPO_CREDOR": "E", "COD": 3}, inf["se"]))
        self.assertFalse(m._cond({"TIPO_CREDOR": "F", "COD": 3}, inf["se"]))

    def test_sequencia_repetida_renumerada_e_original_guardada(self):
        (s,) = self._cols("MFDESACR", "ajuste_titulo", "sequencia")
        self.assertEqual(s["coluna"], "#seq_livre:EMPRESA+COD+DOC+SERIE+PARC+TP_LAN:SEQ")
        m = _Falso()
        m._seq_livre = {s["coluna"]: {"9": (4, 1)}}
        pend = []
        self.assertEqual(m._seq_livre_valor(s["coluna"], {"SEQ": 1}, "9", pend), 4)
        self.assertEqual(pend[0][0], "sequencia_renumerada")
        self.assertEqual(m._seq_livre_valor(s["coluna"], {"SEQ": 2}, "8", []), 2)  # única: fica
        (o,) = self._cols("MFDESACR", "ajuste_titulo", "sequencia_origem")
        self.assertEqual(o["coluna"], "SEQ")


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoL4a(unittest.TestCase):
    BANCO = "l4a_financeiro_teste"

    def test_migrado_sem_credor_entra_e_o_novo_recusa(self):
        import pymysql
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                for t, ck in (("titulo_pagar", "ck_titulo_pagar_credor"), ("adiantamento", "ck_adiantamento_credor")):
                    c.execute(conferencia._sem_fk(ddl[t]["create"]))
                    for _ in range(2):  # idempotente
                        for a in ddl[t]["alter"]:
                            if "FOREIGN KEY" not in a:
                                c.execute(a)
                    c.execute("SELECT CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=%s"
                              " AND TABLE_NAME=%s AND CONSTRAINT_NAME=%s", (self.BANCO, t, ck))
                    (cl,) = c.fetchone()
                    self.assertIn("credor_informado", cl, t)
                    for (cond, ok) in (("origem='migracao' AND credor_informado='4321'", True),
                                       ("origem='migracao' AND credor_informado IS NULL", False),
                                       ("origem='sistema' AND credor_informado='4321'", False)):
                        c.execute("SELECT %s FROM (SELECT NULL empresa_fornecedora_id, NULL profissional_id,"
                                  " NULL colaborador_id, 'profissional' tipo_credor, %s origem, %s credor_informado) x"
                                  % (cl, "'migracao'" if "migracao" in cond else "'sistema'",
                                     "NULL" if "IS NULL" in cond else "'4321'"))
                        self.assertEqual(bool(c.fetchone()[0]), ok, (t, cond))
                c.execute(conferencia._sem_fk(ddl["ajuste_titulo"]["create"]))
                for _ in range(2):
                    for a in ddl["ajuste_titulo"]["alter"]:
                        if "FOREIGN KEY" not in a:
                            c.execute(a)
                c.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s AND"
                          " TABLE_NAME='ajuste_titulo' AND COLUMN_NAME='sequencia_origem'", (self.BANCO,))
                self.assertEqual(c.fetchone()[0], 1)
                self.assertTrue(pymysql)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
