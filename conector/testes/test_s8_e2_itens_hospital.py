"""S8-E2: motivo de glosa próprio do hospital entra ativo e marcado no catálogo oficial, ligado pelo código; o oficial
nunca é tocado; o passo roda pelo motor (CargaMapa._itens_hospital_catalogo) antes da fila."""
import datetime
import unittest

from sante_conector import itens_hospital
from sante_conector.carga_mapa import CargaMapa

F = itens_hospital.FONTES[0]
D = datetime.date


class _Lt:
    def __init__(self, linhas):
        self.linhas = linhas

    def consultar(self, sql):
        assert sql == F["consulta"]
        return self.linhas


class _Motor:
    """Falso do destino: catálogo em memória com a semântica do INSERT ... ON DUPLICATE KEY UPDATE do passo."""
    _itens_hospital_catalogo = CargaMapa._itens_hospital_catalogo

    def __init__(self, origem, catalogo, com_coluna=True, plano=None):
        self.lt, self.cat, self.com_coluna = _Lt(origem), catalogo, com_coluna
        self.cont, self.pend, self.commits, self.pular = {}, [], 0, set()
        self.plano = plano if plano is not None else [
            {"tabela": "FCLANEXT", "colunas": {"conta_hospitalar_item": [{"cod": ("motivo_glosa", "codigo_tuss")}]}}]

    def _todas(self, sql, args=()):
        if "information_schema" in sql:
            return [(2 if self.com_coluna else 0,)]
        return [(c, x["item_hospital"]) for c, x in self.cat.items()]

    def _executar(self, sql, args):
        assert sql == itens_hospital.sql_gravar(F)
        c, desc, reap, ini = args
        x = self.cat.get(c)
        if x is None:
            self.cat[c] = {"descricao": desc, "item_hospital": True, "motivo": "codigo_local", "ini": ini,
                           "fim": None, "reap": reap}
        elif x["item_hospital"]:
            x.update(descricao=desc, reap=reap)

    def _commit(self):
        self.commits += 1

    def _pendencia(self, tab, chave, regra, grav, detalhe=None, recusa=False):
        self.pend.append((tab, regra, grav))


def _oficial(desc):
    return {"descricao": desc, "item_hospital": False, "motivo": None, "ini": D(2012, 10, 10), "fim": None,
            "reap": False}


ORIGEM = [(1705, "Nome local de um código oficial", "T", D(2016, 1, 1)),
          (1005, "Motivo do hospital A", "T", D(2006, 5, 1)),
          (" 1007 ", "  Motivo   do hospital B ", "F", datetime.datetime(1899, 12, 30)),
          (0, "Sem glosa", "T", D(1899, 12, 30)),
          ("01005", "Repetido pela normalização", "T", D(2006, 5, 1)),
          (9999, None, None, None)]


class TestItensHospitalPeloMotor(unittest.TestCase):
    def test_codigo_do_hospital_entra_ativo_marcado_e_oficial_intocado(self):
        m = _Motor(ORIGEM, {"1705": _oficial("Valor apresentado a maior")})
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat["1705"], _oficial("Valor apresentado a maior"))  # oficial: liga pelo código, sem mudar
        self.assertEqual(sorted(m.cat), ["1005", "1007", "1705", "9999"])  # 0 = sem glosa; 01005 = 1005
        for c in ("1005", "1007", "9999"):
            x = m.cat[c]
            self.assertTrue(x["item_hospital"])
            self.assertEqual(x["motivo"], "codigo_local")
            self.assertIsNone(x["fim"])  # ativo
        self.assertEqual(m.cat["1007"]["descricao"], "Motivo do hospital B")
        self.assertEqual(m.cat["9999"]["descricao"], "Motivo de glosa 9999 do hospital")
        self.assertTrue(m.cat["1005"]["reap"])
        self.assertFalse(m.cat["1007"]["reap"])
        # sentinela/ausente: o menor início válido da origem, contado e visível (baixa)
        self.assertEqual(m.cat["1007"]["ini"], D(2006, 5, 1))
        self.assertEqual(m.cont["itens_hospital_motivo_glosa_gravados"], 3)
        self.assertEqual(m.cont["itens_hospital_motivo_glosa_vigencia_presumida"], 2)
        self.assertIn(("TBMOTGLO", "vigencia_item_hospital_presumida", "baixa"), m.pend)
        self.assertEqual(m.commits, 1)

    def test_idempotente_e_atualiza_so_o_do_hospital(self):
        m = _Motor(ORIGEM, {"1705": _oficial("Valor apresentado a maior")})
        m._itens_hospital_catalogo()
        antes = {c: dict(x) for c, x in m.cat.items()}
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat, antes)
        m.lt.linhas = [(1005, "Motivo do hospital A renomeado", "F", D(2006, 5, 1))]
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat["1005"]["descricao"], "Motivo do hospital A renomeado")
        self.assertEqual(m.cat["1705"], _oficial("Valor apresentado a maior"))

    def test_sem_a_migracao_fica_pendente_visivel(self):
        m = _Motor(ORIGEM, {}, com_coluna=False)
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat, {})
        self.assertIn(("TBMOTGLO", "catalogo_sem_item_hospital", "alta"), m.pend)

    def test_so_roda_quando_o_plano_usa_o_catalogo(self):
        m = _Motor(ORIGEM, {}, plano=[{"tabela": "TBPACIEN", "colunas": {"paciente": [{"coluna": "X"}]}}])
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat, {})
        m = _Motor(ORIGEM, {}, plano=[{"tabela": "TBMOTGLO", "colunas": {}}])
        m._itens_hospital_catalogo()
        self.assertIn("1005", m.cat)
        m = _Motor(ORIGEM, {})
        m.pular = {"FCLANEXT"}
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat, {})

    def test_sql_nunca_altera_o_oficial(self):
        sql = itens_hospital.sql_gravar(F)
        self.assertIn("descricao = IF(item_hospital, VALUES(descricao), descricao)", sql)
        self.assertIn("permite_reapresentacao = IF(item_hospital, VALUES(permite_reapresentacao), "
                      "permite_reapresentacao)", sql)
        self.assertNotIn("vigencia_fim =", sql.split("ON DUPLICATE KEY UPDATE")[1])
        self.assertNotIn("versao_fonte =", sql.split("ON DUPLICATE KEY UPDATE")[1])


if __name__ == "__main__":
    unittest.main()
