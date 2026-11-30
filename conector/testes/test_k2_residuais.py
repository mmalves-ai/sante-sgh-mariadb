"""Rodada K (K2), recusas residuais do ensaio 8 (cadastros e repasse), pelo comportamento e com dados falsos:
responsável do empregador vazio (sem nome em nenhum leiaute) fecha como lixo e o cadastro do empregador entra sem ele,
com aviso; incidência do eSocial liga ao evento pelo código quando a chave não acha (presumida, visível) e, sem
nenhum dos dois, fecha como lixo; referência em branco a pai em branco descartado como lixo é filho de lixo; regra de
alerta sem início entra só no migrado (migração 99zw_j2 aplicada duas vezes, no banco)."""
import os
import unittest

from sante_conector import carga, carga_mapa, mapa

MIG = "db/migracoes/02_ADM/99zw_j2_regra_alerta_sem_vigencia_tabelas.sql"
LIXO = (None, "h", None, carga.DESCARTADA_LIXO, "baixa")


class _Falso(carga_mapa.CargaMapa):
    def __init__(self, existente):  # noqa: D401 - sem banco: só o que a referência simples usa
        self.existente = existente
        self.subtipo = {}
        self._codigos = {}

    def _carregar_existente(self, tab):
        self.existente.setdefault(tab, {})


def _plano(tabs):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(tabs))}


class Comportamento(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano({"FPRESP", "FPPARAM", "RPEVENTOESOC", "RPINTEVE", "RPEVENTO", "TBCTRPRTUSU", "TBUSERS", "TBALERTA"})

    def col(self, t, dt, dc, coluna=None, **flag):
        return [c for c in self.plano[t]["colunas"][dt] if c["destino"] == dc and c["coluna"] == (coluna or c["coluna"])
                and all(bool(c.get(k)) == v for k, v in flag.items())]

    def test_responsavel_sem_nome_em_nenhum_leiaute_fecha_como_lixo(self):
        (f,) = self.plano["FPRESP"]["filtros"]
        self.assertEqual(f["regra"], carga.DESCARTADA_LIXO)
        g = _Falso({})
        self.assertFalse(g._cond({"NOME": "  ", "RESPONS": None}, f))  # vazio: fora do filtro, fecha como lixo
        self.assertFalse(g._cond({"NOME": None, "RESPONS": b" "}, f))
        self.assertTrue(g._cond({"NOME": "", "RESPONS": "Fulano"}, f))  # leiaute antigo: entra
        self.assertTrue(g._cond({"NOME": "Fulana", "RESPONS": None}, f))

    def test_empregador_entra_sem_o_responsavel_lixo_com_aviso(self):
        p = self.plano["FPPARAM"]
        (c,) = self.col("FPPARAM", "cadastro_empregador", "responsavel_legal_empregador_id")
        self.assertTrue(c.get("pai_lixo_nulo"))
        g, pend = _Falso({"FPRESP": {"7": LIXO}}), []
        self.assertEqual(g._converter("FPPARAM", "1", p, {"ID_RESP_EMP": 7}, c, 7, pend, anulavel=True),
                         (None, None, None))
        self.assertEqual(pend, [("pai_descartado_lixo", "baixa")])
        # sem a opção (ou coluna NOT NULL) o filho de pai lixo continua lixo
        pend = []
        x, recusa, _ = g._converter("FPPARAM", "1", p, {"ID_RESP_EMP": 7}, c, 7, pend, anulavel=False)
        self.assertEqual(recusa, (carga.DESCARTADA_LIXO, "baixa"))

    def test_incidencia_sem_evento_entra_nula_com_aviso(self):
        # rodada K (decisão do orquestrador, revisão K3-1/2): sem ligação presumida pelo código (chave e código nunca
        # coincidem na origem) e sem lixo (as rubricas são do hospital): evento nulo com o aviso, só no migrado
        g = _Falso({"RPEVENTO": {}})
        for t, dt, col in (("RPEVENTOESOC", "evento_repasse_incidencia", "ID_RPEVENTO"),
                           ("RPINTEVE", "evento_repasse_contabil", "EVENTO")):
            cs = self.col(t, dt, "evento_repasse_id")
            self.assertEqual(len(cs), 1, t)
            self.assertFalse(cs[0].get("pai_inexistente_lixo") or cs[0].get("concorrente"), t)
            self.assertEqual(cs[0].get("pendencia_se_nulo"), "evento_repasse_inexistente_na_origem", t)
            self.assertIsNone(g._fecho_l(t, "1", {col: 999}, cs[0]), t)

    def test_usuario_em_branco_de_pai_lixo_e_filho_de_lixo(self):
        p = self.plano["TBCTRPRTUSU"]
        (c,) = self.col("TBCTRPRTUSU", "usuario_tipo_prontuario", "usuario_id", "USUARIO")
        for k in ("", "   "):  # a chave do usuário em branco, aparada ou não
            g, pend = _Falso({"TBUSERS": {k: LIXO}}), []
            x, recusa, _ = g._converter("TBCTRPRTUSU", "1", p, {"USUARIO": "   "}, c, "   ", pend)
            self.assertEqual(recusa, (carga.DESCARTADA_LIXO, "baixa"), repr(k))
        # pai em branco que NÃO é lixo, ou coluna anulável: o branco segue "sem pai" (NULL), nunca lixo
        g = _Falso({"TBUSERS": {"": (None, "h", None, "login_ausente", "alta")}})
        self.assertEqual(g._converter("TBCTRPRTUSU", "1", p, {"USUARIO": " "}, c, " ", [])[1], None)
        g = _Falso({"TBUSERS": {"": LIXO}})
        self.assertEqual(g._converter("TBCTRPRTUSU", "1", p, {"USUARIO": " "}, c, " ", [], anulavel=True)[1], None)
        self.assertFalse(g._pai_branco_lixo("TBUSERS", "joao"))

    def test_alerta_sem_inicio_deixa_o_aviso(self):
        (c,) = self.col("TBALERTA", "regra_alerta", "vigencia_inicio")
        self.assertEqual(c.get("pendencia_se_nulo"), "alerta_sem_vigencia")


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


@unittest.skipUnless(os.path.isdir("/app/db/migracoes") and _mariadb(), "só no container do conector, com o MariaDB")
class MigracaoNoBanco(unittest.TestCase):
    BANCO = "k2_residuais_teste"

    def test_regra_sem_inicio_so_no_migrado_e_aplicada_duas_vezes(self):
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                c.execute(conferencia._sem_fk(ddl["regra_alerta"]["create"]))
            with open(os.path.join("/app", MIG), encoding="utf-8") as f:
                sql = f.read()
            for _ in range(2):  # idempotente
                banco.aplicar_script(root, sql)
            with root.cursor() as c:
                c.execute("SELECT COLUMN_NAME, DATA_TYPE, COLUMN_TYPE FROM information_schema.COLUMNS WHERE"
                          " TABLE_SCHEMA=%s AND TABLE_NAME='regra_alerta' AND IS_NULLABLE='NO' AND COLUMN_DEFAULT"
                          " IS NULL AND EXTRA NOT LIKE '%%auto_increment%%'", (self.BANCO,))
                obrig = [r for r in c.fetchall() if r[0] not in ("vigencia_inicio", "origem")]

                def ins(n, vig, origem):
                    cols = [r[0] for r in obrig] + ["vigencia_inicio", "origem"]
                    vals = [_valor(r, n) for r in obrig] + [vig, origem]
                    c.execute("INSERT INTO regra_alerta (%s) VALUES (%s)" % (
                        ",".join("`%s`" % x for x in cols), ",".join(["%s"] * len(cols))), vals)
                ins(1, None, "migracao")  # migrada sem data: entra
                ins(2, "2026-01-01", "sistema")
                with self.assertRaises(Exception):
                    ins(3, None, "sistema")  # no sistema a data segue obrigatória
                c.execute("SELECT COUNT(*), SUM(vigencia_inicio IS NULL) FROM regra_alerta")
                self.assertEqual(tuple(int(x) for x in c.fetchone()), (2, 1))
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


def _valor(r, n):
    nome, tipo, ct = r
    if tipo == "enum":
        return ct[ct.index("'") + 1:].split("'")[0]
    if tipo in ("date",):
        return "2026-01-01"
    if tipo in ("datetime", "timestamp"):
        return "2026-01-01 00:00:00"
    if tipo in ("tinyint", "smallint", "int", "bigint", "decimal", "mediumint"):
        return 1 if tipo != "tinyint" else 0
    return "%s_%d" % (nome[:10], n)


if __name__ == "__main__":
    unittest.main()
