"""Rodada J (J-5, 04/12/2026): exame_item da origem (job exame_item), pelo comportamento do motor e com dados falsos.
- (A) A numeração da origem não identifica o item na requisição (170.512 pares requisição+numeração para 1.957.150
  linhas; com o exame, 1.517.474): pela regra G4, a sequencia do produto é 1..n na ordem da chave da origem DENTRO da
  requisição (`#seq:ID_SICADATE`) e a numeração da origem vai a `sequencia_origem`, só no migrado
  (10_SADT/99zw_j5, CHECK que a exige nula fora do migrado).
- (B) A data sentinela da liberação não é liberação: a situação segue a mesma data válida que vai a `liberado_em`
  (`se:~DATA_HORA_LIBERA_EXAME=~sentinela` na situação): sentinela -> situação do padrão (nunca 'liberado') e
  liberado_em nulo com a pendência data_sentinela; data válida -> 'liberado' com a data.
O teste com banco (migração aplicada duas vezes) só roda no container do conector, com o MariaDB."""
import collections
import datetime
import os
import unittest

from sante_conector import carga_mapa, depara, mapa
from testes import apoio_migracao

T = "SILANEXA"
NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG = "db/migracoes/10_SADT/99zw_j5_exame_item_sequencia_origem_tabelas.sql"


class _Falso(carga_mapa.CargaMapa):
    """Motor sem banco: as referências não acham pai (a FK fica fora do que se confere aqui)."""

    def __init__(self, p):  # noqa: D401
        self.existente, self.subtipo, self._codigos, self.info, self.p = {}, {}, {}, {}, p
        self.seq = collections.defaultdict(lambda: 1)

    def _carregar_existente(self, tab):
        self.existente.setdefault(tab, {})

    def _depara(self, cat):  # catálogo oficial sem pares (sem banco): o código fica sem par, a linha não recusa
        return depara.Depara(cat, [])

    def _info(self, dt):  # todas as colunas anuláveis e adiáveis: a linha não recusa pela FK do pai ausente
        return {"origem": (False, "varchar", None, True, None)} | {
            c["destino"]: (True, "varchar", None, False, None) for c in self.p["colunas"][dt]}


class ExameItemJ5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {T})}[T]

    def _linha(self, **extra):
        linha = dict.fromkeys(self.p["lidas"])
        linha.update({"ID": 1, "ID_SICADATE": 10, "SEQUENCIA": 1, "ATO": 1, "EXAME": "X"})
        linha.update(extra)
        return linha

    def _valores(self, linha, g=None):
        g = g or _Falso(self.p)
        vals, _campos, pend, recusa, _ad = g._valores(self.p, linha, str(linha["ID"]))
        self.assertIsNone(recusa)
        (_suf, v), = vals["exame_item"]
        return v, [r for r, _ in pend]

    def test_mesma_numeracao_da_origem_vira_1_2_3_na_ordem_dentro_da_requisicao(self):
        g = _Falso(self.p)
        seqs = [c["coluna"][5:] for dt in self.p["destinos"] for c in self.p["colunas"][dt]
                if c["coluna"].startswith("#seq:")]
        self.assertEqual(seqs, ["ID_SICADATE"])
        # leitura na ordem da chave (ID): três itens da requisição 10 com a mesma numeração 1, intercalados com
        # itens de outra requisição (20), que não mudam a posição dos da 10
        lidas = [self._linha(ID=1, ID_SICADATE=10, SEQUENCIA=1, EXAME="A"),
                 self._linha(ID=2, ID_SICADATE=20, SEQUENCIA=1, EXAME="A"),
                 self._linha(ID=3, ID_SICADATE=10, SEQUENCIA=1, EXAME="B"),
                 self._linha(ID=4, ID_SICADATE=10, SEQUENCIA=1, EXAME="A"),
                 self._linha(ID=5, ID_SICADATE=20, SEQUENCIA=7, EXAME="C")]
        cont, got = {}, []
        for linha in lidas:
            g._contar_seq(seqs, cont, linha)
            v, _ = self._valores(linha, g)
            got.append((linha["ID_SICADATE"], int(v["sequencia"]), int(v["sequencia_origem"])))
        self.assertEqual(got, [(10, 1, 1), (20, 1, 1), (10, 2, 1), (10, 3, 1), (20, 2, 7)])
        # determinística: só as linhas da própria requisição contam (sem a requisição 20, a 10 numera igual)
        cont, so10 = {}, []
        for linha in [x for x in lidas if x["ID_SICADATE"] == 10]:
            g._contar_seq(seqs, cont, linha)
            so10.append(int(self._valores(linha, g)[0]["sequencia"]))
        self.assertEqual(so10, [1, 2, 3])

    def test_data_sentinela_nao_libera(self):
        for d in (datetime.datetime(1899, 12, 30), datetime.datetime(1900, 1, 1)):
            v, pend = self._valores(self._linha(DATA_HORA_LIBERA_EXAME=d))
            self.assertIsNone(v.get("liberado_em"), d)
            self.assertNotIn(v.get("situacao"), ("liberado", "entregue"), d)
            self.assertIn("data_sentinela", pend, d)
            sem, _ = self._valores(self._linha(DATA_HORA_LIBERA_EXAME=None))
            self.assertEqual(v.get("situacao"), sem.get("situacao"), d)  # mesma situação da data nula

    def test_data_valida_libera(self):
        d = datetime.datetime(2024, 5, 6, 7, 8, 9)
        v, pend = self._valores(self._linha(DATA_HORA_LIBERA_EXAME=d))
        self.assertEqual(v["situacao"], "liberado")
        self.assertEqual(v["liberado_em"], d)
        self.assertNotIn("data_sentinela", pend)


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoJ5(unittest.TestCase):
    BANCO = "j5_exame_item_teste"

    def test_sequencia_origem_so_no_migrado_e_aplicada_duas_vezes(self):
        import pymysql
        from sante_conector import banco
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                apoio_migracao.montar(c, self.BANCO, ["exame_item"], alvo=(MIG,))
                nomes = apoio_migracao.travas_de_tabela(c, self.BANCO, "exame_item")
                self.assertIn("ck_exame_item_sequencia_origem", nomes)
                self.assertIn("ck_exame_item_liberacao", nomes)  # a trava da liberação continua para todos
                for n in nomes:
                    if n not in ("ck_exame_item_sequencia_origem", "ck_exame_item_origem", "ck_exame_item_liberacao"):
                        c.execute("ALTER TABLE exame_item DROP CONSTRAINT `%s`" % n)
                c.execute("SELECT COLUMN_NAME, DATA_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s"
                          " AND TABLE_NAME='exame_item' AND IS_NULLABLE='NO' AND COLUMN_DEFAULT IS NULL"
                          " AND EXTRA NOT LIKE '%%auto_increment%%' AND EXTRA NOT LIKE '%%GENERATED%%'", (self.BANCO,))
                obrig = [(n, "2020-01-01 00:00:00" if t in ("datetime", "timestamp") else 1)
                         for n, t in c.fetchall() if n not in ("sequencia",)]

                def ins(seq, seq_origem, origem):
                    cols = [n for n, _ in obrig] + ["sequencia", "sequencia_origem", "origem"]
                    c.execute("INSERT INTO exame_item (%s) VALUES (%s)" % (
                        ", ".join("`%s`" % k for k in cols), ", ".join(["%s"] * len(cols))),
                        [v for _, v in obrig] + [seq, seq_origem, origem])

                # três itens migrados com a mesma numeração da origem e sequencia 1,2,3 na mesma requisição
                for s in (1, 2, 3):
                    ins(s, 1, "migracao")
                ins(4, None, "sistema")  # o registro novo, sem numeração da origem
                with self.assertRaises(pymysql.err.OperationalError) as e:
                    ins(5, 1, "sistema")  # fora do migrado a numeração da origem é proibida
                self.assertEqual(e.exception.args[0], 4025)
                with self.assertRaises(pymysql.err.OperationalError) as e:  # liberado sem data segue recusado
                    c.execute("UPDATE exame_item SET situacao='liberado', liberado_em=NULL WHERE sequencia=1")
                self.assertEqual(e.exception.args[0], 4025)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
