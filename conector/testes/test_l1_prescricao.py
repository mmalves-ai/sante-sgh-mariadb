"""Rodada L (L1 e L'1a, 30/11/2026): recusas da prescrição pela pré-conferência L0, pelo comportamento e com dados falsos.
- O medicamento padronizado leva o item prescritível do insumo (PRITEM_GEITENS), como a solução, a glicemia e a
  receita; o item prescritível só vai quando não há item não padronizado (CHECK: exatamente um dos dois).
- A faixa da glicemia com fim 0 é faixa sem limite superior: o máximo fica nulo (CHECK máxima >= mínima).
- O modo da ventilação prescrita (PRMODOVENT) vai também ao catálogo de modos ventilatórios do produto, que a
  prescrição referencia; pelo nome no cadastro respiratório nenhum modo achava par.
- L'1a (decisão 72): dose 0 da solução, quantidade 0 do material, velocidade vazia e data sentinela da mudança de
  velocidade e indicação vazia do hemocomponente entram nulas só no migrado, com o aviso, pelo motor sobre linha falsa;
  no banco (migração 06_PEP/99zv_l1a aplicada duas vezes) o migrado entra e o registro novo continua recusado (4025)."""
import collections
import datetime
import decimal
import os
import unittest

from sante_conector import carga_mapa, mapa, sentinela
from testes import apoio_migracao

_T = ("PRPRESCMED", "PRITENSESQ", "PRITENSGLICEMIA", "PRMODOVENT", "PRPRESCVI", "PRPRESCVNI", "PRITENSGERAL",
      "PRVELOCINFUSAO", "PRPRESCHEMO")
NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG_L1A = "db/migracoes/06_PEP/99zv_l1a_prescricao_dado_ausente_migrado_tabelas.sql"


class _Falso(carga_mapa.CargaMapa):
    """Motor sem banco: o destino aceita qualquer coluna do plano (o DDL fica para o teste com banco)."""

    def __init__(self, p):  # noqa: D401
        self.existente, self.subtipo, self._codigos, self.info, self.p = {}, {}, {}, {}, p
        self.seq = collections.defaultdict(lambda: 1)

    def _carregar_existente(self, tab):
        self.existente.setdefault(tab, {})

    def _info(self, dt):
        return {"origem": (False, "varchar", None, True, None)} | {
            c["destino"]: (True, "decimal", None, False, 4) for c in self.p["colunas"][dt]}


class PrescricaoL1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(_T))}

    def _col(self, tab, dest, coluna):
        cs = [c for c in self.plano[tab]["colunas"][dest] if c["destino"] == coluna
              and not c.get("senao")]  # J-3: o `@id:item_prescritivel;senao` do insumo sem par é a 2ª fonte
        self.assertEqual(len(cs), 1, (tab, dest, coluna))
        return cs[0]

    def _linha(self, tab, **extra):
        p = self.plano[tab]
        linha = {c["coluna"]: None for cs in p["colunas"].values() for c in cs if c.get("coluna")}
        linha.update(extra)
        for c in p["chave"]:
            linha.setdefault(c, None)
        f = _Falso(p)
        f._linhas_mapa = lambda _p: iter([(linha, "1")])  # S9-A2: grupos de leitura (`#grupo_pausa:`) pela linha
        f._montar_leituras(p)
        vals, campos, pend, recusa, _adiadas = f._valores(p, linha, "1")
        if vals is not None and recusa is None:
            # S8-IT: como o motor (carga_mapa, gravação da linha): o destino alternativo (`senao_destino`, item de
            # PROTOCOLO da S8-B) que a linha não usa sai com as pendências dele
            carga_mapa.CargaMapa._senao_destino(p, p["destinos"], vals, campos, pend, recusa)
        return vals, [r for r, _ in pend], recusa

    def test_item_prescritivel_so_sem_nao_padronizado(self):
        cm = _Falso(self.plano["PRPRESCMED"])
        for tab, dest in (("PRPRESCMED", "prescricao_item_medicamento"), ("PRITENSESQ", "prescricao_item_solucao_etapa")):
            c = self._col(tab, dest, "item_prescritivel_id")
            self.assertEqual(c["referencia"], "PRITEM_GEITENS/item_prescritivel", tab)
            self.assertIn("se", c, tab)  # a condição tem de estar no plano (sem ela o CHECK recusa os dois juntos)
            self.assertEqual(c["se"]["coluna"], "ID_PRITEMNAOPAD", tab)
            for naopad, vai in ((None, True), (0, True), (7, False)):
                self.assertEqual(bool(cm._cond({"ID_GEITENS": 5, "ID_PRITEMNAOPAD": naopad}, c["se"])), vai, (tab, naopad))
            self.assertEqual(self._col(tab, dest, "item_nao_padronizado_id")["coluna"], "ID_PRITEMNAOPAD")

    def test_glicemia_fim_zero_e_sem_limite(self):
        c = self._col("PRITENSGLICEMIA", "prescricao_item_glicemia", "glicemia_maxima")
        self.assertEqual(c["regra"], "inteiro_zero_nulo")
        self.assertEqual(sentinela.aplicar("inteiro_zero_nulo", 0), (None, None))
        self.assertEqual(sentinela.aplicar("inteiro_zero_nulo", 180)[0], 180)
        self.assertEqual(self._col("PRITENSGLICEMIA", "prescricao_item_glicemia", "glicemia_minima")["regra"], "inteiro")

    def test_modo_ventilatorio_pelo_modo_da_prescricao(self):
        p = self.plano["PRMODOVENT"]
        self.assertIn("modo_ventilatorio", p["colunas"])
        cod = self._col("PRMODOVENT", "modo_ventilatorio", "codigo")
        self.assertEqual(cod["coluna"], "NOME")
        self.assertEqual(self._col("PRMODOVENT", "modo_ventilatorio", "descricao")["coluna"], "NOME")
        self.assertIn("modo_ventilacao_mecanica", p["colunas"])  # o catálogo próprio continua
        for t in ("PRPRESCVI", "PRPRESCVNI"):
            c = self._col(t, "prescricao_item_ventilacao", "modo_ventilatorio_id")
            self.assertEqual(c["referencia"], "PRMODOVENT/modo_ventilatorio", t)

    # L'1a: dado ausente na origem entra nulo só no migrado, com o aviso (decisão 72)
    def test_dose_e_quantidade_zero_entram_nulas_com_aviso(self):
        for tab, dt, dc, aviso in (("PRITENSESQ", "prescricao_item_solucao_etapa", "dose", "dose_nao_informada_na_origem"),
                                   ("PRITENSGERAL", "prescricao_item_material", "quantidade",
                                    "quantidade_nao_informada_na_origem")):
            for zero in (decimal.Decimal(0), None):
                vals, pend, recusa = self._linha(tab, QTDE_DOSE=zero)
                self.assertIsNone(recusa, tab)
                (_, v), = vals[dt]
                self.assertIsNone(v[dc], tab)
                self.assertEqual(v["origem"], "migracao", tab)
                self.assertIn(aviso, pend, tab)
            vals, pend, _ = self._linha(tab, QTDE_DOSE=decimal.Decimal("2.5"))  # informada: o valor, sem aviso
            self.assertEqual(vals[dt][0][1][dc], decimal.Decimal("2.5"), tab)
            self.assertNotIn(aviso, pend, tab)
            vals, _, _ = self._linha(tab, QTDE_DOSE=decimal.Decimal(-1))  # negativa não vira nula: o CHECK recusa
            self.assertEqual(vals[dt][0][1][dc], decimal.Decimal(-1), tab)

    def test_velocidade_vazia_e_data_sentinela_entram_nulas_com_aviso(self):
        vals, pend, recusa = self._linha("PRVELOCINFUSAO", VELOCIDADE=None, VOLUME=decimal.Decimal(5), ETAPA=1,
                                         DATA_HORA_INICIAL=datetime.datetime(1899, 12, 30))
        self.assertIsNone(recusa)
        (_, v), = vals["prescricao_item_velocidade"]
        for dc in ("velocidade", "unidade_infusao_id", "inicio_em", "ocorrido_em"):
            self.assertIsNone(v[dc], dc)
        self.assertEqual(v["origem"], "migracao")
        self.assertIn("velocidade_nao_informada_na_origem", pend)
        self.assertEqual(pend.count("data_sentinela"), 2)  # agregado (decisão 65), um por coluna
        quando = datetime.datetime(2020, 1, 2, 3, 4)
        vals, pend, _ = self._linha("PRVELOCINFUSAO", VELOCIDADE=decimal.Decimal(3), ID_PRUNIDINFUSAO=2, ETAPA=1,
                                    DATA_HORA_INICIAL=quando)
        v = vals["prescricao_item_velocidade"][0][1]
        self.assertEqual((v["velocidade"], v["inicio_em"], v["ocorrido_em"]), (decimal.Decimal(3), quando, quando))
        self.assertNotIn("velocidade_nao_informada_na_origem", pend)
        self.assertNotIn("data_sentinela", pend)

    def test_hemocomponente_sem_indicacao_entra_nulo_com_aviso(self):
        vals, pend, recusa = self._linha("PRPRESCHEMO", INDICACAO_CLINICA=None)
        self.assertIsNone(recusa)
        v = vals["prescricao_item_hemocomponente"][0][1]
        self.assertIsNone(v["indicacao_clinica"])
        self.assertEqual(v["origem"], "migracao")
        self.assertIn("indicacao_clinica_nao_informada_na_origem", pend)
        vals, pend, _ = self._linha("PRPRESCHEMO", INDICACAO_CLINICA="Anemia sintomática".encode("cp1252"))  # BLOB texto
        self.assertIsNotNone(vals["prescricao_item_hemocomponente"][0][1]["indicacao_clinica"])  # texto: decodificado na gravação
        self.assertNotIn("indicacao_clinica_nao_informada_na_origem", pend)


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigradoSemDado(unittest.TestCase):
    BANCO = "l1a_prescricao_teste"
    CASOS = (("prescricao_item_solucao_etapa", ("dose",), "ck_prescricao_item_solucao_etapa_dose"),
             ("prescricao_item_material", ("quantidade",), "ck_prescricao_item_material_02"),
             ("prescricao_item_velocidade", ("velocidade", "unidade_infusao_id", "inicio_em", "ocorrido_em"),
              "ck_prescricao_item_velocidade_dado_migrado"),
             ("prescricao_item_hemocomponente", ("indicacao_clinica",),
              "ck_prescricao_item_hemocomponente_indicacao_migrada"))
    # as travas de origem (valores sistema/migracao/integracao) ficam; as outras CHECK não interessam ao dado falso
    ORIGEM = {"ck_prescricao_item_solucao_etapa_origem", "ck_prescricao_item_material_01",
              "ck_prescricao_item_velocidade_origem", "ck_prescricao_item_hemocomponente_02"}

    @staticmethod
    def _falso(tipo):
        t = tipo.lower()
        if t.startswith(("datetime", "timestamp")):
            return "2020-01-01 00:00:00"
        if t.startswith("date"):
            return "2020-01-01"
        if any(t.startswith(x) for x in ("int", "bigint", "smallint", "tinyint", "decimal")):
            return 1
        if t.startswith("json") or "longtext" in t:  # a coluna JSON é LONGTEXT com json_valid
            return "{}"
        return "x"

    def test_migrado_entra_e_o_novo_recusa(self):
        import pymysql
        from sante_conector import banco
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                # na ordem do instalador; a migração da L1 reaplicada (idempotente)
                apoio_migracao.montar(c, self.BANCO, [t for t, _, _ in self.CASOS], alvo=(MIG_L1A,))
                for t, nulas, ck in self.CASOS:
                    nomes = apoio_migracao.travas_de_tabela(c, self.BANCO, t)
                    self.assertIn(ck, nomes, t)
                    for n in nomes:
                        if n != ck and n not in self.ORIGEM:
                            c.execute("ALTER TABLE `%s` DROP CONSTRAINT `%s`" % (t, n))
                    c.execute("SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT FROM information_schema.COLUMNS"
                              " WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND EXTRA NOT LIKE '%%auto_increment%%'"
                              " AND EXTRA NOT LIKE '%%GENERATED%%'", (self.BANCO, t))
                    info = c.fetchall()
                    for n in nulas:
                        self.assertIn((n, "YES"), [(x[0], x[2]) for x in info], (t, n))
                    obrig = [(x[0], self._falso(x[1])) for x in info if x[2] == "NO" and x[3] is None]
                    tipos = {x[0]: x[1] for x in info}
                    for so in [(n,) for n in nulas] + [nulas]:  # uma coluna nula por vez, e todas juntas
                        cheias = [n for n in nulas if n not in so]
                        cols = [k for k, _ in obrig] + cheias + ["origem"]
                        vals = [v for _, v in obrig] + [self._falso(tipos[n]) for n in cheias]
                        ins = "INSERT INTO `%s` (%s) VALUES (%s)" % (t, ", ".join("`%s`" % k for k in cols),
                                                                    ", ".join(["%s"] * len(cols)))
                        c.execute(ins, vals + ["migracao"])
                        c.execute("DELETE FROM `%s`" % t)
                        with self.assertRaises(pymysql.err.OperationalError) as e:
                            c.execute(ins, vals + ["sistema"])
                        self.assertEqual(e.exception.args[0], 4025, (t, so))
                    cols = [k for k, _ in obrig] + list(nulas) + ["origem"]  # preenchido, o registro novo entra
                    c.execute("INSERT INTO `%s` (%s) VALUES (%s)" % (t, ", ".join("`%s`" % k for k in cols),
                                                                    ", ".join(["%s"] * len(cols))),
                              [v for _, v in obrig] + [self._falso(tipos[n]) for n in nulas] + ["sistema"])
                    c.execute("DELETE FROM `%s`" % t)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
