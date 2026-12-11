"""S11-A: cauda de faturamento, SUS e orçamento, pelo motor."""
import datetime
import unittest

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


if __name__ == "__main__":
    unittest.main()
