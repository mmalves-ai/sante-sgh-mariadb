"""Rodada J (J-6, 04/12/2026): alerta do evento de auditoria (job evento_auditoria_alerta), pelo comportamento do motor e
com dados falsos.
Medido na execução 48: 1.760.775 gravados e 487.578 recusados com 1264 (valor fora do limite) na sequencia. O contador
do `#seq:ID_TBCABTRILHA` está certo (zera por evento, tabela lida inteira num gravador, sem divisão por faixa): a
origem tem um evento com 553.113 alertas (553.113 - 65.535 = 487.578, os recusados; o 1º e o último recusados são do
mesmo evento, e o 1º recusado é o 65.536º alerta dele). A causa é o tipo da coluna: SMALLINT UNSIGNED não comporta a
posição do alerta num evento com mais de 65.535 alertas. Correção: 02_ADM/99zw_j6 (INT UNSIGNED, idempotente).
O teste com banco (migração aplicada duas vezes, sequencia 553.113 aceita, unicidade mantida) só roda no container do
conector, com o MariaDB."""
import collections
import os
import unittest

from sante_conector import carga_mapa, mapa, paralelo
from testes import apoio_migracao

T = "TBLANTRALERTA"
NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG = "db/migracoes/02_ADM/99zw_j6_evento_auditoria_alerta_sequencia_tabelas.sql"
GRANDE = 70000  # um evento com mais de 65.535 alertas (na origem: 553.113)


class _Falso(carga_mapa.CargaMapa):
    """Motor sem banco: as referências não acham pai (a FK fica fora do que se confere aqui)."""

    def __init__(self, p):  # noqa: D401
        self.existente, self.subtipo, self._codigos, self.info, self.p = {}, {}, {}, {}, p
        self.seq = collections.defaultdict(lambda: 1)

    def _carregar_existente(self, tab):
        self.existente.setdefault(tab, {})

    def _info(self, dt):  # todas as colunas anuláveis e adiáveis: a linha não recusa pela FK do pai ausente
        return {"origem": (False, "varchar", None, True, None)} | {
            c["destino"]: (True, "varchar", None, False, None) for c in self.p["colunas"][dt]}


class AlertaSequenciaJ6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {T})}[T]

    def _linha(self, i, evento):
        linha = dict.fromkeys(self.p["lidas"])
        linha.update({"ID": i, "ID_TBCABTRILHA": evento, "ID_TBEVENTOS": 1, "DESCRICAO_MENSAGEM": "alerta"})
        return linha

    def test_tabela_com_seq_por_evento_nao_se_divide(self):
        # a chave é o ID do alerta (não o evento): com `#seq:ID_TBCABTRILHA` a tabela é lida inteira num gravador, e o
        # contador vê todos os alertas do evento na ordem da chave
        self.assertEqual(self.p["chave"], ["ID"])
        self.assertFalse(paralelo.divisivel_spec(self.p, 2248353))

    def test_evento_com_mais_de_65535_alertas_numera_1_a_n_e_cabe_no_tipo(self):
        g = _Falso(self.p)
        seqs = [c["coluna"][5:] for dt in self.p["destinos"] for c in self.p["colunas"][dt]
                if c["coluna"].startswith("#seq:")]
        self.assertEqual(seqs, ["ID_TBCABTRILHA"])
        cont, got, outro = {}, [], []
        for i in range(1, GRANDE + 1):  # o evento 7 com 70.000 alertas, intercalado com alertas do evento 8
            for linha in ([self._linha(2 * i, 7)] + ([self._linha(2 * i + 1, 8)] if i % 10000 == 0 else [])):
                g._contar_seq(seqs, cont, linha)
                if linha["ID_TBCABTRILHA"] == 8:
                    outro.append(g.seq["ID_TBCABTRILHA"])
                elif i in (1, 2, 65535, 65536, GRANDE):
                    vals, _c, _p, recusa, _ad = g._valores(self.p, linha, str(linha["ID"]))
                    self.assertIsNone(recusa)
                    (_suf, v), = vals["evento_auditoria_alerta"]
                    got.append(int(v["sequencia"]))
        self.assertEqual(got, [1, 2, 65535, 65536, GRANDE])  # o contador zera por evento e passa de 65.535 sem saltos
        self.assertEqual(outro, [1, 2, 3, 4, 5, 6, 7])        # o outro evento numera à parte
        # o tipo do destino (DDL + migrações, como o instalador) comporta a posição: INT UNSIGNED depois da J-6
        ddl = mapa.ler_ddl(apoio_migracao.raiz())["evento_auditoria_alerta"]
        modif = [a for a in ddl["alter"] if "MODIFY COLUMN sequencia" in a]
        self.assertTrue(modif and "INT UNSIGNED NOT NULL" in modif[-1] and "SMALLINT" not in modif[-1])
        self.assertLessEqual(max(got), 4294967295)


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoJ6(unittest.TestCase):
    BANCO = "j6_alerta_sequencia_teste"

    def test_sequencia_int_aplicada_duas_vezes(self):
        import pymysql
        from sante_conector import banco
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                apoio_migracao.montar(c, self.BANCO, ["evento_auditoria_alerta"], alvo=(MIG,))
                c.execute("SELECT COLUMN_TYPE, IS_NULLABLE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s"
                          " AND TABLE_NAME='evento_auditoria_alerta' AND COLUMN_NAME='sequencia'", (self.BANCO,))
                self.assertEqual(c.fetchone(), ("int(10) unsigned", "NO"))
                for n in apoio_migracao.travas_de_tabela(c, self.BANCO, "evento_auditoria_alerta"):
                    if n not in ("ck_evento_auditoria_alerta_origem",):
                        c.execute("ALTER TABLE evento_auditoria_alerta DROP CONSTRAINT `%s`" % n)

                def ins(seq):
                    c.execute("INSERT INTO evento_auditoria_alerta (evento_auditoria_id, sequencia, mensagem, origem,"
                              " criado_em) VALUES (1, %s, 'x', 'migracao', '2020-01-01')", (seq,))

                for s in (1, 65535, 65536, 553113):  # o evento da origem com 553.113 alertas cabe
                    ins(s)
                with self.assertRaises(pymysql.err.IntegrityError) as e:  # a unicidade (evento, sequencia) continua
                    ins(65536)
                self.assertEqual(e.exception.args[0], 1062)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
