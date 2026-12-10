"""S8-E2: motivo de glosa próprio do hospital entra ativo e marcado no catálogo oficial, ligado pelo código; o oficial
nunca é tocado; o passo roda pelo motor (CargaMapa._itens_hospital_catalogo) antes da fila."""
import datetime
import unittest

from sante_conector import itens_hospital
from sante_conector.carga_mapa import CargaMapa

F = itens_hospital.FONTES[0]
D = datetime.date


class _Lt:
    def __init__(self, linhas, nomes=None):
        self.linhas = linhas
        self.nomes = itens_hospital.colunas_da_consulta(F) if nomes is None else nomes

    def colunas(self, tabela):  # o catálogo da origem (leitor.colunas): só o nome importa ao passo
        assert tabela == F["origem"]
        return [{"nome": n} for n in self.nomes]

    def ler_tudo(self, tabela, colunas):
        # como o leitor real: texto em bytes crus da origem (CP1252, CHAR com preenchimento)
        assert tabela == F["origem"] and colunas == itens_hospital.colunas_da_consulta(F)
        return colunas, iter([tuple(v.encode("cp1252") + b"  " if isinstance(v, str) else v for v in r)
                              for r in self.linhas])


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
        c, desc, reap, ini, fim = args
        assert fim is None or fim >= ini  # ck_motivo_glosa_vigencia
        x = self.cat.get(c)
        if x is None:
            self.cat[c] = {"descricao": desc, "item_hospital": True, "motivo": "codigo_local", "ini": ini,
                           "fim": fim, "reap": reap}
        elif x["item_hospital"]:
            x.update(descricao=desc, reap=reap, fim=fim)

    def _commit(self):
        self.commits += 1

    def _pendencia(self, tab, chave, regra, grav, detalhe=None, recusa=False):
        self.pend.append((tab, regra, grav))


def _oficial(desc):
    return {"descricao": desc, "item_hospital": False, "motivo": None, "ini": D(2012, 10, 10), "fim": None,
            "reap": False}


SEM_FIM = D(9999, 12, 31)  # sentinela "sem fim" da origem
ORIGEM = [(1705, "Nome local de um código oficial", "T", D(2016, 1, 1), SEM_FIM),
          (1005, "Motivo do hospital A", "T", D(2006, 5, 1), SEM_FIM),
          (" 1007 ", "  Motivo   do hospital B ", "F", datetime.datetime(1899, 12, 30), None),
          (0, "Sem glosa", "T", D(1899, 12, 30), SEM_FIM),
          ("01005", "Repetido pela normalização", "T", D(2006, 5, 1), SEM_FIM),
          (9999, None, None, None, None)]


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
        m.lt.linhas = [(1005, "Motivo do hospital A renomeado", "F", D(2006, 5, 1), SEM_FIM)]
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat["1005"]["descricao"], "Motivo do hospital A renomeado")
        self.assertEqual(m.cat["1705"], _oficial("Valor apresentado a maior"))

    def test_sem_a_migracao_fica_pendente_visivel(self):
        m = _Motor(ORIGEM, {"1705": _oficial("x")}, com_coluna=False)
        m._itens_hospital_catalogo()
        self.assertEqual(sorted(m.cat), ["1705"])
        self.assertIn(("TBMOTGLO", "catalogo_sem_item_hospital", "alta"), m.pend)

    def test_so_roda_quando_o_plano_usa_o_catalogo(self):
        ofi = lambda: {"1705": _oficial("x")}  # noqa: E731
        m = _Motor(ORIGEM, ofi(), plano=[{"tabela": "TBPACIEN", "colunas": {"paciente": [{"coluna": "X"}]}}])
        m._itens_hospital_catalogo()
        self.assertEqual(sorted(m.cat), ["1705"])
        m = _Motor(ORIGEM, ofi(), plano=[{"tabela": "TBMOTGLO", "colunas": {}}])
        m._itens_hospital_catalogo()
        self.assertIn("1005", m.cat)
        m = _Motor(ORIGEM, ofi())
        m.pular = {"FCLANEXT"}
        m._itens_hospital_catalogo()
        self.assertEqual(sorted(m.cat), ["1705"])

    def test_catalogo_sem_oficial_nao_congela_o_oficial_como_do_hospital(self):
        # S8-E2C: sem a edição oficial (vazio ou só itens do hospital), o passo não roda: pendência alta, nada gravado
        for cat in ({}, {"1005": dict(_oficial("h"), item_hospital=True, motivo="codigo_local")}):
            m = _Motor(ORIGEM, {c: dict(x) for c, x in cat.items()})
            m._itens_hospital_catalogo()
            self.assertEqual(m.cat, cat)
            self.assertIn(("TBMOTGLO", "catalogo_oficial_vazio", "alta"), m.pend)
            self.assertNotIn("itens_hospital_motivo_glosa_gravados", m.cont)
        # depois do carregador oficial, o mesmo passo grava e o oficial liga pelo código
        m.cat["1705"] = _oficial("Valor apresentado a maior")
        m.pend.clear()
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat["1705"], _oficial("Valor apresentado a maior"))
        self.assertTrue(m.cat["1007"]["item_hospital"])
        self.assertNotIn(("TBMOTGLO", "catalogo_oficial_vazio", "alta"), m.pend)

    def test_fim_de_vigencia_da_origem(self):
        # S8-E2C: o vencido entra com o fim declarado (segue ligável pelo histórico); 9999 = sem fim; fim antes do
        # início presumido fica no início, contado e visível
        origem = [(1705, "oficial", "T", D(2016, 1, 1), SEM_FIM),
                  (2001, "Vencido", "T", D(2006, 5, 1), D(2015, 12, 31)),
                  (2002, "Vigente", "F", D(2006, 5, 1), SEM_FIM),
                  (2003, "Fim antes do início presumido", "F", None, D(2000, 1, 1))]
        m = _Motor(origem, {"1705": _oficial("x")})
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat["2001"]["fim"], D(2015, 12, 31))
        self.assertTrue(m.cat["2001"]["item_hospital"])
        self.assertIsNone(m.cat["2002"]["fim"])
        self.assertEqual((m.cat["2003"]["ini"], m.cat["2003"]["fim"]), (D(2006, 5, 1), D(2006, 5, 1)))
        self.assertEqual(m.cont["itens_hospital_motivo_glosa_vencidos"], 2)
        self.assertEqual(m.cont["itens_hospital_motivo_glosa_fim_ajustado"], 1)
        self.assertIn(("TBMOTGLO", "vigencia_item_hospital_fim_antes_do_inicio", "baixa"), m.pend)
        # a origem muda o fim: o Sincronizar regrava o fim do item do hospital
        m.lt.linhas = [(2002, "Vigente", "F", D(2006, 5, 1), D(2026, 1, 31))]
        m._itens_hospital_catalogo()
        self.assertEqual(m.cat["2002"]["fim"], D(2026, 1, 31))

    def test_sql_nunca_altera_o_oficial(self):
        sql = itens_hospital.sql_gravar(F)
        self.assertIn("descricao = IF(item_hospital, VALUES(descricao), descricao)", sql)
        self.assertIn("permite_reapresentacao = IF(item_hospital, VALUES(permite_reapresentacao), "
                      "permite_reapresentacao)", sql)
        self.assertIn("vigencia_fim = IF(item_hospital, VALUES(vigencia_fim), vigencia_fim)", sql)
        self.assertNotIn("vigencia_inicio =", sql.split("ON DUPLICATE KEY UPDATE")[1])
        self.assertNotIn("versao_fonte =", sql.split("ON DUPLICATE KEY UPDATE")[1])


class TestItensHospitalNoVerificador(unittest.TestCase):
    """S8-E2C: a exceção depara_catalogo_oficial + itens do hospital só passa declarada nas duas pontas."""

    def setUp(self):
        from sante_conector import mapa
        self.mapa = mapa
        self.decl = [{"tabela": "TBMOTGLO", "catalogo": "oficial:motivo_glosa", "itens_hospital": "S"}]
        self.por = {"TBMOTGLO": {"estrategia": "depara_catalogo_oficial", "destinos_oficiais": "motivo_glosa"}}
        self.ddl = {"motivo_glosa": {"colunas": ["id", "codigo_tuss", "item_hospital", "motivo_item_hospital"]}}

    def test_mapa_real_ok(self):
        d = self.mapa.carregar()
        por = {r["tabela"]: r for r in d["tabelas"]}
        self.assertEqual(self.mapa.erros_itens_hospital(d["catalogos_decl"], por, d["ddl"]), [])

    def test_recusa_sem_declaracao_sem_marca_no_ddl_ou_tabela_gravavel(self):
        e = self.mapa.erros_itens_hospital
        self.assertEqual(e(self.decl, self.por, self.ddl), [])
        self.assertTrue(e([dict(self.decl[0], itens_hospital="")], self.por, self.ddl)[0].startswith(
            "fonte de itens do hospital sem declaração"))
        self.assertIn("sem coluna no DDL", e(self.decl, self.por, {"motivo_glosa": {"colunas": ["codigo_tuss"]}})[0])
        por = {"TBMOTGLO": {"estrategia": "hash_linha", "destinos_oficiais": ""}}
        self.assertIn("só em tabela de de-para", e(self.decl, por, self.ddl)[0])
        extra = self.decl + [{"tabela": "TBX", "catalogo": "oficial:x", "itens_hospital": "S"}]
        self.assertIn("sem fonte no passo itens_hospital: TBX", e(extra, self.por, self.ddl)[0])



class S8QYTextoDaOrigem(unittest.TestCase):
    """S8-QY: a exec 94 caiu com UnicodeDecodeError lendo a TBMOTGLO; o texto vem em bytes CP1252 e é decodificado."""

    def test_descricao_acentuada_cp1252(self):
        lt = _Lt([("1999", "Glosa por ausência de autorização", "S", None, None)])
        linhas = itens_hospital.ler_origem(lt, F)
        self.assertEqual(linhas[0][0], "1999")
        self.assertEqual(linhas[0][1], "Glosa por ausência de autorização")


class _LtTiposReais(_Lt):
    """S9-M (baixa da RQY): o falso com os TIPOS REAIS da TBMOTGLO na cópia da origem (RDB$FIELDS, 10/12): CODIGO
    INTEGER (int), NOME BLOB texto charset NONE e REAPRESENTA CHAR(1) charset NONE (bytes crus pelo CAST para OCTETS),
    DATA_VIGENCIA_INICIAL e DATA_VIGENCIA_FINAL DATE (datetime.date)."""

    def ler_tudo(self, tabela, colunas):
        assert tabela == F["origem"] and colunas == itens_hospital.colunas_da_consulta(F)
        for c, nome, rep, ini, fim in self.linhas:
            assert isinstance(c, int) and isinstance(nome, bytes) and (rep is None or isinstance(rep, bytes))
            assert all(x is None or type(x) is D for x in (ini, fim))
        return colunas, iter(self.linhas)


class S9MTiposReaisEColunaAusente(unittest.TestCase):
    def test_tipos_reais_da_origem(self):
        m = _Motor([], {"1705": _oficial("x")})
        m.lt = _LtTiposReais([(1705, b"Nome local", b"T", D(2016, 1, 1), D(9999, 12, 31)),
                              (1005, "Glosa por ausência".encode("cp1252"), b"F", D(2006, 5, 1), None),
                              (1006, b"Sem reapresenta", None, D(2006, 5, 1), D(2007, 1, 1))])
        m._itens_hospital_catalogo()
        self.assertEqual(sorted(m.cat), ["1005", "1006", "1705"])
        self.assertEqual(m.cat["1005"]["descricao"], "Glosa por ausência")
        self.assertTrue(m.cat["1005"]["item_hospital"])
        self.assertFalse(m.cat["1705"]["item_hospital"])  # o oficial intocado

    def test_coluna_ausente_vira_pendencia_alta(self):
        m = _Motor(ORIGEM, {"1705": _oficial("x")})
        m.lt = _Lt(ORIGEM, nomes=["CODIGO", "NOME", "REAPRESENTA", "DATA_VIGENCIA_INICIAL"])  # base de outra versão
        m._itens_hospital_catalogo()  # antes: KeyError em leitor._select
        self.assertEqual(sorted(m.cat), ["1705"])
        self.assertIn(("TBMOTGLO", "coluna_ausente_na_origem", "alta"), m.pend)
        self.assertEqual(m.commits, 0)


if __name__ == "__main__":
    unittest.main()
