"""Rodada F (C2, 30/11/2026): recusas da cauda do ensaio 7 no centro cirúrgico, na agenda e nos preços. Dados falsos.
- `COL<>OUTRA` (sala com a janela da agenda web vazia, início = fim): os dois nulos, com o aviso agenda_web_sem_janela;
- agendamento migrado sem a sala da origem ou com convênio não informado: entra (08_CC/99zx), o novo continua recusado;
- REAGECRI pela categoria de código único consulta; FCREFUND com a vigência da edição concorrente pela evidência."""
import csv
import datetime
import os
import unittest

from sante_conector import carga_mapa, mapa

RAIZ = os.path.join(os.path.dirname(__file__), "..")
DECL = os.path.join(RAIZ, "mapa", "declarado", "colunas.d")
MIG = "db/migracoes/08_CC/99zx_agendamento_cirurgico_migrado_tabelas.sql"


def _decl(arq, tab):
    with open(os.path.join(DECL, arq), encoding="utf-8") as f:
        return [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r["tabela"] == tab]


def _cm():
    return carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)


class JanelaVazia(unittest.TestCase):
    def test_condicao(self):
        cd = mapa.condicao("HORARIO_INICIAL_AGENDA_WEB<>HORARIO_FINAL_AGENDA_WEB")
        self.assertEqual((cd["coluna"], cd["difere"], cd["regra"]),
                         ("HORARIO_INICIAL_AGENDA_WEB", "HORARIO_FINAL_AGENDA_WEB", ""))
        self.assertNotIn("difere", mapa.condicao("ITEM>GEITENS>COD"))  # a encadeada segue como era
        self.assertEqual(mapa.condicao("QTDE>0")["comparar"], (">", "0"))  # o comparador numérico também

    def test_cond(self):
        c, cd = _cm(), mapa.condicao("A<>B")
        h = datetime.time
        self.assertFalse(c._cond({"A": h(7, 0), "B": h(7, 0)}, cd))  # janela vazia: fora (os dois nulos)
        self.assertFalse(c._cond({"A": " 7 ", "B": "7"}, cd))
        self.assertTrue(c._cond({"A": h(7, 0), "B": h(19, 0)}, cd))  # janela real: grava
        self.assertTrue(c._cond({"A": None, "B": h(19, 0)}, cd))  # um só informado: segue como veio
        self.assertTrue(c._cond({"A": None, "B": None}, cd))
        lidas = []
        carga_mapa._ler_cond(cd, lidas.append)
        self.assertEqual(lidas, ["A", "B"])

    def test_mapa_ccsalas(self):
        ls = {r["coluna"]: r for r in _decl("L6-16.tsv", "CCSALAS")}
        for n in ("HORARIO_INICIAL_AGENDA_WEB", "HORARIO_FINAL_AGENDA_WEB"):
            self.assertIn("se:HORARIO_INICIAL_AGENDA_WEB<>HORARIO_FINAL_AGENDA_WEB", ls[n]["via"].split(";"))
        self.assertIn("pendencia_se_nulo:agenda_web_sem_janela", ls["HORARIO_INICIAL_AGENDA_WEB"]["via"])
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["agenda_web_sem_janela"], "baixa")


class AgendaMigrada(unittest.TestCase):
    def test_mapa_ccagenda(self):
        ls = _decl("L6-16.tsv", "CCAGENDA")
        self.assertTrue(any(r["coluna"] == "=migracao" and r["destino"] == "agendamento_cirurgico.origem" for r in ls))
        via = {r["coluna"]: r["via"] for r in ls if r["destino"] in ("agendamento_cirurgico.sala_cirurgica_id",
                                                                     "agendamento_cirurgico.fonte_pagadora_id")}
        self.assertIn("pendencia_se_nulo:sala_nao_informada_na_origem", via["SALA"])
        self.assertIn("pendencia_se_nulo:fonte_pagadora_nao_informada", via["CONV"])
        self.assertIn("pendencia_se:SALA=0,", via["SALA"].split(";"))  # rodada G (F3-2, G3-1: SALA 0 = não informada)
        self.assertIn("pendencia_se:CONV=0,", via["CONV"].split(";"))  # rodada G (F3-3)

    def test_migracao_relaxa_so_no_migrado(self):
        arq = next(x for x in (os.path.join(RAIZ, MIG), os.path.join(RAIZ, "..", MIG)) if os.path.exists(x))
        sql = open(arq, encoding="utf-8").read()
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_sala", sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_fonte", sql)
        self.assertIn("OR origem = 'migracao')", sql)
        self.assertNotIn("particular'", sql.split("CHECK", 1)[1].split("ck_agendamento_cirurgico_fonte")[0])
        # rodada G (G1, F3-3): a fonte volta à regra original; o migrado sem convênio fica sem cobertura (nulo)
        self.assertIn("CHECK (tipo_cobertura <> 'convenio' OR fonte_pagadora_id IS NOT NULL);", sql)
        self.assertIn("CHECK (tipo_cobertura IS NOT NULL OR origem = 'migracao');", sql)


class CategoriaEVigencia(unittest.TestCase):
    def test_reagecri_pelo_codigo(self):
        r = [x for x in _decl("L6-03.tsv", "REAGECRI") if x["destino"] == "agenda_servico.categoria_agenda_id"]
        self.assertEqual([x["coluna"] for x in r], ["=consulta"])
        self.assertIn("cod:categoria_agenda.codigo", r[0]["via"].split(";"))
        p = [x for x in _decl("L6-03.tsv", "REAGENDA") if x["destino"] == "categoria_agenda.codigo"]
        self.assertTrue(p)  # a REAGENDA cria ou adota a categoria de código consulta (EXAME F)

    def test_fcrefund_vigencia_da_edicao(self):
        r = [x["coluna"] for x in _decl("L8-01.tsv", "FCREFUND")
             if x["destino"] == "edicao_referencia_matmed.vigencia_inicio"]
        self.assertEqual(r, ["#grupo_min:DATA", "@vigencia_carga"])


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


@unittest.skipUnless(os.path.isdir("/app/db/migracoes") and _mariadb(), "só no container do conector, com o MariaDB")
class AgendaMigradaNoBanco(unittest.TestCase):
    BANCO = "f_c2_agenda_teste"

    def test_linha_migrada_entra_e_a_nova_recusa(self):
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                c.execute(conferencia._sem_fk(ddl["agendamento_cirurgico"]["create"]))
            sql = open(os.path.join("/app", MIG), encoding="utf-8").read()
            for _ in range(2):  # idempotente
                banco.aplicar_script(root, sql)
            ins = ("INSERT INTO agendamento_cirurgico (estabelecimento_id, numero, paciente_id,"
                   " cirurgiao_profissional_id, carater_cirurgia_id, solicitado_em, criado_em, situacao, origem,"
                   " sala_cirurgica_id, fonte_pagadora_id, tipo_cobertura, inicio_previsto_em,"
                   " duracao_prevista_minutos)"
                   " VALUES (1, %s, 1, 1, 1, NOW(), NOW(), 'agendado', %s, %s, %s, %s, NOW(), 60)")
            with root.cursor() as c:
                c.execute(ins, ("M1", "migracao", None, 5, "convenio"))  # sala inexistente na origem
                c.execute(ins, ("M2", "migracao", 3, None, None))  # convênio não informado: sem cobertura (G1)
                # rodada G (F3-3, F3-4): nem o migrado presume a cobertura convênio sem a fonte; o novo exige sala,
                # cobertura e fonte (recusa pelo CHECK, erro 4025)
                for numero, origem, sala, fonte, cob in (("S1", "sistema", None, 5, "convenio"),
                                                         ("S2", "sistema", 3, None, "convenio"),
                                                         ("S3", "sistema", 3, None, None),
                                                         ("M3", "migracao", 3, None, "convenio")):
                    with self.assertRaises(Exception) as e:
                        c.execute(ins, (numero, origem, sala, fonte, cob))
                    self.assertEqual(e.exception.args[0], 4025, numero)
                c.execute("SELECT COUNT(*) FROM agendamento_cirurgico")
                self.assertEqual(c.fetchone()[0], 2)
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
