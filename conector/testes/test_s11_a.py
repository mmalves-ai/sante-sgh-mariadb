"""S11-A: cauda de faturamento, SUS e orçamento, pelo motor."""
import datetime
import importlib.util
import os
import re
import unittest
from pathlib import Path

from sante_conector import itens_hospital
from sante_conector.carga_mapa import CargaMapa

D = datetime.date
SIG = next(f for f in itens_hospital.FONTES if f["origem"] == "TBPROSUS")


class _LtSig:
    """Leitor falso com os tipos reais da cópia (RDB$FIELDS): CODSUS VARCHAR(10), NOME VARCHAR(100) em bytes CP1252,
    COMP_INICIAL e COMP_FINAL INTEGER AAAAMM."""

    def __init__(self, linhas):
        self.linhas = linhas

    def colunas(self, tabela):
        assert tabela == "TBPROSUS"
        return [{"nome": n} for n in ("ID", "CODSUS", "NOME", "COMP_INICIAL", "COMP_FINAL", "DESCRICAO")]

    def ler_tudo(self, tabela, colunas):
        assert tabela == "TBPROSUS" and colunas == ["CODSUS", "NOME", "COMP_INICIAL", "COMP_FINAL"]
        return colunas, iter([tuple(v.encode("cp1252") if isinstance(v, str) else v for v in r) for r in self.linhas])


class _MotorSig:
    _itens_hospital_catalogo = CargaMapa._itens_hospital_catalogo

    def __init__(self, origem, catalogo, grupos, plano):
        self.lt, self.cat, self.grupos, self.plano = _LtSig(origem), catalogo, grupos, plano
        self.cont, self.pend, self.pular, self.deparas = {}, [], set(), {"sigtap": "lido antes"}

    def _todas(self, sql, args=()):
        if "information_schema" in sql:
            return [(2,)]
        if sql == SIG["grupos"]:
            return [(g,) for g in self.grupos]
        assert sql == "SELECT codigo_sigtap, item_hospital FROM procedimento_sigtap", sql
        return [(c, x["item_hospital"]) for c, x in self.cat.items()]

    def _executar(self, sql, args):
        assert sql == itens_hospital.sql_gravar(SIG)
        c, desc, forma, ini, fim = args
        assert len(c) == 10 and c.isdigit() and len(desc) <= 250 and (fim is None or fim >= ini)
        assert forma in self.grupos  # o subselect do grupo nunca dá nulo (NOT NULL grupo_sigtap_id)
        x = self.cat.get(c)
        if x is None:
            self.cat[c] = {"item_hospital": True, "descricao": desc, "forma": forma, "ini": ini, "fim": fim}
        elif x["item_hospital"]:
            x.update(descricao=desc, forma=forma, fim=fim)

    def _commit(self):
        pass

    def _pendencia(self, tab, chave, regra, grav, detalhe=None, recusa=False):
        self.pend.append((tab, regra, grav, detalhe))


# o consumidor real (L8-08: FCCTRLANCIHA liga o procedimento pelo de-para sigtap), sem a TBPROSUS no plano
PLANO = [{"tabela": "FCCTRLANCIHA", "colunas": {"equivalencia_sigtap_item": [{"depara": "sigtap"}]}}]


def _of():
    return {"item_hospital": False, "descricao": "oficial", "forma": None, "ini": D(2008, 1, 1), "fim": None}


class TestSigtapItemDoHospital(unittest.TestCase):
    def test_codigo_usado_fora_da_competencia_entra_ligavel_e_oficial_intocado(self):
        origem = [("0301010072", "Oficial carregado", 200801, 999999),
                  ("301010005", "Forma de organizacao usada pelo hospital", 200801, 0),  # sem zero à esquerda
                  ("0208020004", "Codigo do hospital", 201605, 202301),
                  ("0999990001", "Forma sem grupo no oficial", 200801, None),
                  ("", "sem codigo", 200801, None)]
        m = _MotorSig(origem, {"0301010072": _of()}, {"030101", "020802"}, PLANO)
        self.assertEqual(itens_hospital.usadas(PLANO), (SIG,))
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat["0301010072"], _of())
        self.assertEqual(m.cat["0301010005"]["forma"], "030101")
        self.assertEqual((m.cat["0301010005"]["ini"], m.cat["0301010005"]["fim"]), (D(2008, 1, 1), None))
        self.assertEqual((m.cat["0208020004"]["ini"], m.cat["0208020004"]["fim"]), (D(2016, 5, 1), D(2023, 1, 31)))
        self.assertNotIn("0999990001", m.cat)  # sem o grupo oficial: não entra e a pendência fica visível
        self.assertIn(("TBPROSUS", "item_hospital_sem_grupo_oficial", "alta", "procedimento_sigtap: 1"), m.pend)
        self.assertEqual(m.cont["itens_hospital_procedimento_sigtap_gravados"], 2)
        self.assertNotIn("sigtap", m.deparas)  # o de-para já lido é relido com os itens novos

    def test_sql_grava_o_grupo_pela_forma_e_nunca_altera_o_oficial(self):
        sql = itens_hospital.sql_gravar(SIG)
        self.assertIn("grupo_sigtap g WHERE g.nivel = 'forma_organizacao' AND g.codigo_sigtap = %s", sql)
        self.assertIn("grupo_sigtap_id = IF(item_hospital, VALUES(grupo_sigtap_id), grupo_sigtap_id)", sql)
        self.assertEqual(sql.count("%s"), 5)
        mg = itens_hospital.sql_gravar(itens_hospital.FONTES[0])
        self.assertIn("permite_reapresentacao = IF(item_hospital, VALUES(permite_reapresentacao), "
                      "permite_reapresentacao)", mg)

    def test_competencia(self):
        c = itens_hospital._competencia
        self.assertEqual((c(202302), c(202302, fim=True), c(202312, fim=True)),
                         (D(2023, 2, 1), D(2023, 2, 28), D(2023, 12, 31)))
        self.assertEqual((c(0), c(None), c(999999, fim=True), c(202313)), (None, None, None, None))


RAIZ = Path(__file__).resolve().parents[2]


def _carregador_sigtap():
    esp = importlib.util.spec_from_file_location("carregador_sigtap_teste_s11", RAIZ / "catalogos/carregadores/sigtap.py")
    mod = importlib.util.module_from_spec(esp)
    esp.loader.exec_module(mod)
    return mod


class TestPromocaoNoCarregador(unittest.TestCase):
    """S11-AC (revisão S11-RA, 2): o código que o pacote oficial traz deixa de ser item do hospital; a promoção vem
    depois das atribuições que ainda leem item_hospital (MariaDB avalia o SET da esquerda para a direita)."""

    def test_promover_por_ultimo_nas_duas_cargas(self):
        sig = _carregador_sigtap()
        for cols, atualizar, antes in ((sig.PROC_VIGENTE_COLUNAS, sig.PROC_VIGENTE_ATUALIZAR, sig.PROC_VIGENTE_ANTES),
                                       (sig.PROC_HISTORICO_COLUNAS, (), sig.PROC_HISTORICO_ANTES)):
            sql = sig.sql_upsert("procedimento_sigtap", cols, [[None] * len(cols)], atualizar, antes, sig.PROMOVER)
            upd = sql.split("ON DUPLICATE KEY UPDATE ", 1)[1].rstrip(";")
            self.assertTrue(upd.endswith("motivo_item_hospital = NULL, item_hospital = FALSE"), upd[-80:])
            self.assertEqual(upd.count("item_hospital = FALSE"), 1)
            self.assertLess(upd.rfind("IF(item_hospital"), upd.find("motivo_item_hospital = NULL"))


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


def _ddl():
    """O DDL real das migrações: grupo_sigtap, procedimento_sigtap e os ALTER do item do hospital (sem as FKs)."""
    m = RAIZ / "db/migracoes/13_SUS"
    g = re.search(r"CREATE TABLE grupo_sigtap \(.*?\n\)[^;]*;", (m / "01_tabelas.sql").read_text(), re.S).group(0)
    p = re.search(r"CREATE TABLE procedimento_sigtap \(.*?\n\)[^;]*;", (m / "02_tabelas.sql").read_text(),
                  re.S).group(0)
    sem_coment = "\n".join(ln for ln in (m / "40_tabelas.sql").read_text().splitlines()
                           if not ln.lstrip().startswith("--"))
    alt = [x.strip() + ";" for x in sem_coment.split(";") if x.strip().startswith("ALTER TABLE procedimento_sigtap")]
    return [g, p] + alt


class _MotorBanco(_MotorSig):
    """O motor com o destino real (MariaDB): `_todas`/`_executar`/`_commit` pelo pymysql, como a carga."""

    def __init__(self, conn, origem, plano):
        self.conn, self.lt, self.plano = conn, _LtSig(origem), plano
        self.cont, self.pend, self.pular, self.deparas = {}, [], set(), {"sigtap": "lido antes"}

    def _todas(self, sql, args=()):
        with self.conn.cursor() as c:
            c.execute(sql, args or None)
            return c.fetchall()

    def _executar(self, sql, args):
        with self.conn.cursor() as c:
            c.execute(sql, args)

    def _commit(self):
        self.conn.commit()


@unittest.skipUnless((RAIZ / "db/migracoes/13_SUS/40_tabelas.sql").exists() and _mariadb(),
                     "só com o MariaDB (container do conector) e as migrações")
class TestSigtapItemDoHospitalNoBanco(unittest.TestCase):
    """Banco descartável com o DDL real: o INSERT com o subselect do grupo, o ON DUPLICATE KEY, o NOT NULL do grupo,
    ck_procedimento_sigtap_vigencia, ck_procedimento_sigtap_item_hospital e o uq do código rodam no MariaDB."""

    COLS = ("id, codigo_sigtap, descricao, grupo_sigtap_id, vigencia_inicio, vigencia_fim, versao_fonte, ativo, "
            "item_hospital, motivo_item_hospital, versao, alterado_em")

    def setUp(self):
        from sante_conector import banco
        self.nome = "teste_s11_ac_%d" % os.getpid()
        adm = banco.conectar(None)
        with adm.cursor() as c:
            c.execute("DROP DATABASE IF EXISTS %s" % self.nome)
            c.execute("CREATE DATABASE %s" % self.nome)
        adm.close()
        self.conn = banco.conectar(self.nome, autocommit=False)
        with self.conn.cursor() as c:
            for st in _ddl():
                c.execute(st)
            c.execute("INSERT INTO grupo_sigtap (nivel, codigo_sigtap, descricao, vigencia_inicio, versao_fonte, "
                      "criado_em) VALUES ('grupo', '02', 'g', '2008-01-01', '202611', UTC_TIMESTAMP(3))")
            pai = c.lastrowid
            for f in ("020802", "030101"):
                c.execute("INSERT INTO grupo_sigtap (nivel, codigo_sigtap, pai_grupo_sigtap_id, descricao, "
                          "vigencia_inicio, versao_fonte, criado_em) VALUES ('forma_organizacao', %s, %s, 'f', "
                          "'2008-01-01', '202611', UTC_TIMESTAMP(3))", (f, pai))
            c.execute("INSERT INTO procedimento_sigtap (codigo_sigtap, descricao, grupo_sigtap_id, vigencia_inicio, "
                      "versao_fonte, criado_em) SELECT '0301010072', 'oficial', id, '2008-01-01', '202611', "
                      "UTC_TIMESTAMP(3) FROM grupo_sigtap WHERE codigo_sigtap = '030101'")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        from sante_conector import banco
        adm = banco.conectar(None)
        with adm.cursor() as c:
            c.execute("DROP DATABASE IF EXISTS %s" % self.nome)
        adm.close()

    def _linhas(self):
        with self.conn.cursor() as c:
            c.execute("SELECT %s FROM procedimento_sigtap ORDER BY codigo_sigtap" % self.COLS)
            return {r[1]: r for r in c.fetchall()}

    def _grupo(self, forma):
        with self.conn.cursor() as c:
            c.execute("SELECT id FROM grupo_sigtap WHERE codigo_sigtap = %s", (forma,))
            return c.fetchone()[0]

    def _gravar(self, origem):
        m = _MotorBanco(self.conn, origem, PLANO)
        itens_hospital.gravar(m, (SIG,))
        return m

    def test_novo_repetido_oficial_intocado_e_promocao_pelo_carregador(self):
        origem = [("0301010072", "Oficial carregado", 200801, 999999),
                  ("0208020004", "Codigo do hospital", 201605, 202301),
                  ("208020004", "Repetido na origem", 201001, 0)]
        antes = self._linhas()
        m = self._gravar(origem)
        depois = self._linhas()
        self.assertEqual(depois["0301010072"], antes["0301010072"])  # oficial intocado
        novo = depois["0208020004"]
        self.assertEqual(novo[2:10], ("Codigo do hospital", self._grupo("020802"), D(2016, 5, 1), D(2023, 1, 31),
                                      "hospital", 1, 1, "codigo_local"))
        self.assertEqual(m.cont["itens_hospital_procedimento_sigtap_gravados"], 1)
        self._gravar(origem)  # repetido: idempotente, nada muda (nem alterado_em nem versão)
        self.assertEqual(self._linhas(), depois)

        sig = _carregador_sigtap()  # o pacote oficial passa a trazer o código: a linha vira a oficial
        g = self._grupo("020802")
        procs = [["0208020004", "Nome oficial", None, g, "ambos", None, None, None, None, None, None, None, None,
                  False, "2026-11-01", "202611", True, sig.AGORA, 1]]
        with self.conn.cursor() as c:
            c.execute(sig.sql_upsert("procedimento_sigtap", sig.PROC_VIGENTE_COLUNAS, procs,
                                     sig.PROC_VIGENTE_ATUALIZAR, sig.PROC_VIGENTE_ANTES, sig.PROMOVER))
        self.conn.commit()
        prom = self._linhas()["0208020004"]
        self.assertEqual(prom[0], novo[0])  # o id e as ligações ficam
        self.assertEqual(prom[2:11], ("Nome oficial", g, D(2026, 11, 1), None, "202611", 1, 0, None, 2))
        self._gravar([("0208020004", "Nome da TBPROSUS", 201605, 202301)])  # a sincronização seguinte não regrava
        self.assertEqual(self._linhas()["0208020004"], prom)

    def test_promocao_pelo_pacote_historico(self):
        self._gravar([("0301010005", "Forma do hospital", 200801, 0)])
        sig = _carregador_sigtap()
        g = self._grupo("030101")
        hlin = [["0301010005", "Revogado oficial", g, "ambos", None, None, None, None, None, None, False, False,
                 "2010-01-01", "2016-04-30", "201001", sig.AGORA, 1]]
        with self.conn.cursor() as c:
            c.execute(sig.sql_upsert("procedimento_sigtap", sig.PROC_HISTORICO_COLUNAS, hlin, (),
                                     sig.PROC_HISTORICO_ANTES, sig.PROMOVER))
        self.conn.commit()
        r = self._linhas()["0301010005"]
        self.assertEqual(r[2:10], ("Revogado oficial", g, D(2010, 1, 1), D(2016, 4, 30), "201001", 0, 0, None))
        self.assertEqual(self._linhas()["0301010072"][8], 0)


if __name__ == "__main__":
    unittest.main()
