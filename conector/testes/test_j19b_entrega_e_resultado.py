"""J-19b (decisões 136, 138 e 139), pelo COMPORTAMENTO do motor com o plano real (L7-03, L7-04, L7-08) e dados falsos:
- (136) GECTRLENTREGADOCSAIDA: o armazém da entrega vem do documento de saída (1ª fonte pelo id; 2ª pela chave antiga
  DOC/ANO/MES que o lançamento ao paciente guarda), nunca do LOCAL do lançamento (local de consumo: a colisão de código
  ligava ~1.181 entregas a armazém errado); sem documento na origem: armazém nulo SÓ no migrado com o aviso
  armazem_nao_informado; documento ou armazém informados e não achados recusam. O LOCAL vira a 2ª fonte do setor
  (e do centro de custo dele só quando o documento não tem CONS);
- (138) o exame com componentes grava o analito do próprio exame (sem o vínculo exame_analito) e o resultado
  ELEMENTO=0 dele liga a esse analito;
- (139) a redigitação do resultado (mesmo resultado do exame e analito, chave maior) adota o mesmo resultado_analito e
  vale a ÚLTIMA digitação pela data do evento (no empate, a chave), em qualquer ordem de leitura; as anteriores ficam
  no histórico da mescla;
- o destino relaxa o NOT NULL do armazém só no registro migrado (CHECK com origem = 'migracao'), migração aplicada duas
  vezes (no container, com o MariaDB)."""
import datetime
import itertools
import os
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import motor, gravada
    from testes.test_g1_agenda import _rodar
    from testes import test_j15a_resultado_analito as j15
    from testes.test_j14_alta_ultima import _Cur
except ImportError:
    from _motor_recusas_falso import motor, gravada
    from test_g1_agenda import _rodar
    import test_j15a_resultado_analito as j15
    from test_j14_alta_ultima import _Cur
from sante_conector import carga_mapa, mapa

NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG = "db/migracoes/11_SUP/99zw_j19b_entrega_armazem_migrado_tabelas.sql"
AVISO = "armazem_nao_informado"
T = "GECTRLENTREGADOCSAIDA"
_PLANO = {}


def _plano(t):
    if t not in _PLANO:
        _PLANO[t] = carga_mapa.planejar(mapa.carregar_execucao(), {t})[0]
    return _PLANO[t]


def _cols(t, dt, destinos):
    return [dict(c) for c in _plano(t)["colunas"][dt] if c["destino"] in destinos]


DADOS = {
    "GECADSAI": (["ID", "DOC", "ANO", "MES", "ARM", "CONS"],
                 [(1, 100, 2024, 5, 3, 7), (2, 200, 2024, 6, None, None), (3, 300, 2024, 7, 9, 8),
                  (4, 400, 2024, 8, 4, None)]),
    "GELANPAC": (["ID", "DOC_SAI", "ANO_SAI", "MES_SAI", "LOCAL"],
                 [(10, 100, 2024, 5, 3), (11, None, None, None, 4), (12, 999, 2024, 5, 4), (13, 400, 2024, 8, 4),
                  (14, 300, 2024, 7, 4)]),
    "GELOCARM": (["COD"], [(3,), (4,)]),
    "TBLOCCON": (["COD", "NOME", "CDC"], [(7, "UTI", 50), (4, "Posto 4", 60)]),
}
EXIST = {"GELOCARM": {"3": gravada(77), "4": gravada(78)}, "TBCENCUS": {"50": gravada(500), "60": gravada(600)}}


def _entrega(dt, destinos, doc, lanc):
    cm = motor(dados=DADOS, existente={k: dict(v) for k, v in EXIST.items()})
    return _rodar(cm, T, dt, _cols(T, dt, destinos), {"ID_GECADSAI": doc, "ID_GELANPAC": lanc})


class Armazem136(unittest.TestCase):
    def _arm(self, doc, lanc):
        return _entrega("entrega_setor", {"origem_local_estoque_id"}, doc, lanc)

    def test_declaracao_sem_o_local_do_lancamento(self):
        cs = _cols(T, "entrega_setor", {"origem_local_estoque_id"})
        self.assertEqual(len(cs), 2)
        self.assertTrue(all(c.get("nulo_so_se") for c in cs))
        self.assertEqual(cs[1].get("pendencia_se_nulo"), AVISO)

    def test_documento_pelo_id_liga_o_armazem_dele(self):
        v, pend, recusa = self._arm(1, None)
        self.assertEqual((v["origem_local_estoque_id"], recusa), (77, None))
        self.assertNotIn(AVISO, pend)

    def test_documento_pela_chave_antiga_do_lancamento(self):
        v, pend, recusa = self._arm(None, 10)
        self.assertEqual((v["origem_local_estoque_id"], recusa), (77, None))
        v, _p, recusa = self._arm(None, 13)  # o LOCAL 4 do lançamento coincide com o armazém 4 do documento
        self.assertEqual((v["origem_local_estoque_id"], recusa), (78, None))
        v, _p, recusa = self._arm(77, 10)  # o documento da entrega não existe na origem: vale a chave do lançamento
        self.assertEqual((v["origem_local_estoque_id"], recusa), (77, None))

    def test_local_do_lancamento_nunca_vira_armazem(self):
        v, pend, recusa = self._arm(None, 11)  # sem documento na origem; LOCAL 4 colide com o código do armazém 4
        self.assertIsNone(recusa)
        self.assertIsNone(v["origem_local_estoque_id"])
        self.assertIn(AVISO, pend)

    def test_sem_armazem_na_origem_entra_nulo_com_aviso(self):
        v, pend, recusa = self._arm(2, None)
        self.assertIsNone(recusa)
        self.assertIsNone(v["origem_local_estoque_id"])
        self.assertIn(AVISO, pend)
        v, pend, recusa = self._arm(77, None)  # documento inexistente na origem e sem lançamento
        self.assertEqual((v["origem_local_estoque_id"], recusa), (None, None))
        self.assertIn(AVISO, pend)

    def test_documento_do_lancamento_inexistente_na_origem_entra_nulo_com_aviso(self):
        v, pend, recusa = self._arm(None, 12)  # J-19d: DOC_SAI preenchido, documento inexistente em GECADSAI
        self.assertEqual((v["origem_local_estoque_id"], recusa), (None, None))
        self.assertIn(AVISO, pend)

    def test_documento_do_lancamento_com_armazem_nao_achado_recusa(self):
        _v, _p, recusa = self._arm(None, 14)  # J-19d: o documento existe (ARM 9), o armazém não: recusa
        self.assertIsNotNone(recusa)

    def test_armazem_informado_e_nao_achado_recusa(self):
        _v, _p, recusa = self._arm(3, None)
        self.assertIsNotNone(recusa)


class Setor136(unittest.TestCase):
    def _setor(self, doc, lanc):
        return _entrega("setor_funcional", {"codigo", "centro_custo_id"}, doc, lanc)

    def test_cons_do_documento_vence(self):
        v, _p, recusa = self._setor(1, 11)
        self.assertIsNone(recusa)
        self.assertEqual((str(v["codigo"]), v["centro_custo_id"]), ("7", 500))

    def test_sem_cons_vale_o_local_do_lancamento(self):
        v, _p, recusa = self._setor(None, 11)
        self.assertIsNone(recusa)
        self.assertEqual((str(v["codigo"]), v["centro_custo_id"]), ("4", 600))
        v, _p, _r = self._setor(4, 13)  # documento sem CONS: o local do lançamento, com o centro de custo dele
        self.assertEqual((str(v["codigo"]), v["centro_custo_id"]), ("4", 600))
        v, _p, _r = self._setor(77, 11)  # documento inexistente na origem
        self.assertEqual((str(v["codigo"]), v["centro_custo_id"]), ("4", 600))


class Analito138(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"SITABPRO", "SIRES01"})}

    def _vals(self, t, linha, chave):
        p = self.plano[t]
        base = dict.fromkeys(p["lidas"])
        base.update(linha)
        with mock.patch.dict(j15.EXISTENTE["SITABPRO"], {"1|HEM/analito": (502,)}):
            vals, _c, pend, recusa, _a = j15._Falso(p)._valores(p, base, chave)
        self.assertIsNone(recusa)
        return vals, [r for r, _ in pend]

    def test_exame_com_componentes_grava_o_analito_sem_vinculo(self):
        vals, _ = self._vals("SITABPRO", {"ID": 7, "ATO": 1, "CODALF": "HEM", "NOME": "Hemograma",
                                          "SITUACAO": "A"}, "1|HEM")
        (_s, a), = vals["analito"]
        self.assertEqual((a["codigo"], a["nome"]), ("EXAME-7", "Hemograma"))
        self.assertFalse(vals.get("exame_analito"))
        vals, _ = self._vals("SITABPRO", {"ID": 8, "ATO": 1, "CODALF": "GLI", "NOME": "Glicose", "SITUACAO": "A"},
                             "1|GLI")
        self.assertTrue(vals.get("exame_analito"))  # sem componente: o vínculo de ordem 0 continua

    def test_elemento_0_do_exame_com_componentes_liga_ao_analito_do_exame(self):
        vals, pend = self._vals("SIRES01", {"ID": 5, "ID_SILANEXA": 1, "ATO": 1, "EXAME": "HEM", "ELEMENTO": 0,
                                            "NUMERICO": 13}, "5")
        (_s, v), = vals["resultado_analito"]
        self.assertEqual(str(v["analito_id"]), "502")


D = datetime.datetime
# chave -> (evento, resultado_exame_id, analito_id, valor_numerico, valor_texto)
VERSOES = {"500": (D(2026, 1, 1, 8), 1, 9, 5, "obs"), "501": (D(2026, 1, 1, 9), 1, 9, 6, None),
           "502": (D(2026, 1, 1, 9), 1, 9, 7, None),  # mesmo evento: vence a chave maior
           "400": (D(2026, 1, 1, 7), 1, 8, 3, None)}


def _motor_sqlite():
    cx = sqlite3.connect(":memory:")
    cx.executescript("""
        CREATE TABLE resultado_analito (id INTEGER PRIMARY KEY, resultado_exame_id INT, analito_id INT, sequencia INT,
            valor_numerico NUMERIC, valor_texto TEXT, origem TEXT DEFAULT 'migracao');
        CREATE TABLE historico_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            coluna TEXT, valor_origem TEXT, tabela_origem TEXT, chave_origem TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, coluna, tabela_origem, chave_origem));
        CREATE TABLE versao_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            tabela_origem TEXT, chave_origem TEXT, ordem TEXT, preenchidas TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, tabela_origem, chave_origem));""")
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"cont": {}, "_criadas": {"historico_mescla_migracao", "versao_mescla_migracao"},
                       "_fila": None, "_esvaziando": False, "cr": mock.Mock(cursor=lambda: _Cur(cx)), "pends": []})
    c._info = lambda dt: {"origem": (True,)}
    c._pendencia = lambda t, k, regra, grav, *a, **kw: c.pends.append((t, k, regra, grav))

    def inserir(dt, v):
        cur = cx.cursor()
        cur.execute("INSERT INTO resultado_analito (%s) VALUES (%s)" % (", ".join(v), ", ".join("?" * len(v))),
                    list(v.values()))
        return cur.lastrowid
    c._inserir = inserir
    return c, cx


class Redigitacao139(unittest.TestCase):
    def setUp(self):
        self.op = _plano("SIRES01")["opcoes"]["resultado_analito"]

    def test_plano_adota_e_ultima_vence_pelo_evento(self):
        self.assertEqual((sorted(self.op["adotar"]), self.op["ultima_vence"]),
                         (["analito_id", "resultado_exame_id"], "DATA_HORA_EVENTO"))
        self.assertIn("DATA_HORA_EVENTO", _plano("SIRES01")["lidas"])

    def _passar(self, c, chaves):
        for seq, k in enumerate(chaves, 1):
            ev, re_, an, num, txt = VERSOES[k]
            c._linha = ("SIRES01", k)
            c._gravar_ou_adotar("resultado_analito", {"resultado_exame_id": re_, "analito_id": an, "sequencia": seq,
                                                      "valor_numerico": num, "valor_texto": txt},
                                self.op["adotar"], nulo=self.op["adotar_nulo"],
                                ultima=carga_mapa._ordem_versao(ev, k), ordem_col=self.op["ultima_vence"])

    def test_vale_a_ultima_digitacao_em_qualquer_ordem(self):
        esperado = None
        for ordem in itertools.permutations(list(VERSOES)):
            c, cx = _motor_sqlite()
            self._passar(c, ordem)
            reg = cx.execute("SELECT analito_id, valor_numerico, valor_texto FROM resultado_analito"
                             " ORDER BY analito_id").fetchall()
            hist = sorted(cx.execute("SELECT chave_origem, coluna, valor_origem FROM historico_mescla_migracao"
                                     " WHERE coluna <> 'sequencia'").fetchall())
            if esperado is None:
                esperado = (reg, hist)
            self.assertEqual((reg, hist), esperado, ordem)
        reg, hist = esperado
        self.assertEqual(reg, [(8, 3, None), (9, 7, None)])  # uma linha por analito; vigente: a última digitação
        self.assertEqual([(k, col) for k, col, _x in hist],
                         [("500", "valor_numerico"), ("500", "valor_texto"), ("501", "valor_numerico")])


class MigracaoTexto(unittest.TestCase):
    def test_relaxa_so_no_migrado(self):
        arq = next(p for p in (Path(__file__).resolve().parents[2] / MIG, Path("/app") / MIG) if p.is_file())
        sql = arq.read_text(encoding="utf-8")
        for t in ("CHECK (origem_local_estoque_id IS NOT NULL OR origem = 'migracao')",
                  "DROP CONSTRAINT IF EXISTS ck_entrega_setor_armazem_migrado"):
            self.assertIn(t, sql)


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoJ19b(unittest.TestCase):
    BANCO = "j19b_entrega_teste"

    def test_armazem_nulo_so_no_migrado_e_aplicada_duas_vezes(self):
        import pymysql
        from sante_conector import banco
        try:
            from testes import apoio_migracao
        except ImportError:
            import apoio_migracao
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                apoio_migracao.montar(c, self.BANCO, ["entrega_setor"], alvo=(MIG,))
                self.assertIn("ck_entrega_setor_armazem_migrado",
                              apoio_migracao.travas_de_tabela(c, self.BANCO, "entrega_setor"))

                def ins(arm, origem):
                    c.execute("INSERT INTO entrega_setor (estabelecimento_id, setor_funcional_id,"
                              " origem_local_estoque_id, entregador_usuario_id, saida_em, origem, criado_em)"
                              " VALUES (1, 1, %s, 1, UTC_TIMESTAMP(3), %s, UTC_TIMESTAMP(3))", (arm, origem))

                ins(None, "migracao")  # a entrega migrada sem documento na origem
                ins(5, "sistema")
                for origem in ("sistema", "integracao"):
                    with self.assertRaises(pymysql.err.OperationalError) as e:
                        ins(None, origem)  # fora do migrado o armazém continua obrigatório
                    self.assertEqual(e.exception.args[0], 4025)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
