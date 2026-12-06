"""J-19a (decisões 133, 134 e 135; precedente da decisão 72 e regra G2): três vínculos da dispensação que a ORIGEM não
tem entram nulos SÓ no registro migrado, com aviso agregado; o vínculo que a origem tem continua ligando, e o vínculo
informado e não achado continua recusado (`nulo_so_se:`). Pelo COMPORTAMENTO do motor de colunas (`_valores` com as
colunas do plano real, L7-08.tsv), só dados falsos, sem banco:
- (133) PREXTRATOITEM_SUBST: o horário sem nenhuma dose dispensada (224.301 de 1.531.745) fica com o item nulo e o
  aviso; a dose que existe sem item na origem (decisão 135) também; com dose liga; várias doses (ambíguo) e item
  não carregado recusam;
- (134) GELANDISPENSACAO: a unidade de estoque do insumo preenchida com código inexistente no cadastro (18.463) fica
  nula com o código em unidade_medida_informada e o aviso; a unidade achada liga sem o código; insumo ausente recusa no
  motor e unidade vazia no destino (CHECK: nula só com o código informado; nunca unidade presumida);
- (135) GEDISPHOR: a dose sem item de dispensação na origem (1.711) fica com o item nulo e o aviso; com item liga; o item
  informado e não carregado recusa;
- o destino relaxa o NOT NULL só no registro migrado (CHECK com origem = 'migracao'), migração aplicada duas vezes."""
import os
import unittest
from pathlib import Path

try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import motor, gravada, recusada
    from testes.test_g1_agenda import _rodar
except ImportError:
    from _motor_recusas_falso import motor, gravada, recusada
    from test_g1_agenda import _rodar
from sante_conector import carga_mapa, mapa

NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG = "db/migracoes/11_SUP/99zw_j19a_dispensacao_migrada_sem_vinculo_tabelas.sql"
A133, A134, A135 = ("substituicao_sem_item_dispensado_na_origem", "unidade_estoque_inexistente_na_origem",
                    "dose_sem_item_dispensacao_na_origem")
_PLANO = {}


def _cols(t, dt, destinos):
    """As colunas como o PLANO real as monta (L7-08.tsv)."""
    if t not in _PLANO:
        _PLANO[t] = carga_mapa.planejar(mapa.carregar_execucao(), {t})[0]
    return [dict(c) for c in _PLANO[t]["colunas"][dt] if c["destino"] in destinos]


def _substituicao(horario):
    cm = motor(dados={"GEDISPHOR": (["ID", "ID_PRCHKGERAL", "ID_GELANDISPENSACAO"],
                                    [(1, 10, 20), (2, 30, 20), (3, 30, 21), (4, 40, None), (5, 50, 22)])},
               existente={"GELANDISPENSACAO": {"20": gravada(9001), "21": gravada(9002)}})
    return _rodar(cm, "PREXTRATOITEM_SUBST", "substituicao_dispensacao",
                  _cols("PREXTRATOITEM_SUBST", "substituicao_dispensacao", {"dispensacao_item_id"}),
                  {"ID_PRCHKGERAL": horario})


def _item(item):
    cm = motor(dados={"GEITENS": (["COD", "UNI_ARM"], [(1, "CX"), (2, "ZZ9"), (3, None)]),
                      "TBUNICON": (["COD"], [("CX",)])},
               existente={"TBUNICON": {"CX": gravada(55)}})
    return _rodar(cm, "GELANDISPENSACAO", "dispensacao_item",
                  _cols("GELANDISPENSACAO", "dispensacao_item", {"unidade_medida_id", "unidade_medida_informada"}),
                  {"ITEM": item})


def _dose(item):
    cm = motor(dados={}, existente={"GELANDISPENSACAO": {"20": gravada(9001)}})
    return _rodar(cm, "GEDISPHOR", "dose_dispensada",
                  _cols("GEDISPHOR", "dose_dispensada", {"dispensacao_item_id"}), {"ID_GELANDISPENSACAO": item})


class Substituicao133(unittest.TestCase):
    def test_declaracao(self):
        cs = _cols("PREXTRATOITEM_SUBST", "substituicao_dispensacao", {"dispensacao_item_id"})
        self.assertEqual([(c.get("pendencia_se_nulo"), bool(c.get("nulo_so_se"))) for c in cs], [(A133, True)])

    def test_horario_com_dose_liga(self):
        v, pend, recusa = _substituicao(10)
        self.assertEqual((v["dispensacao_item_id"], recusa), (9001, None))
        self.assertNotIn(A133, pend)

    def test_horario_sem_dose_na_origem_entra_nulo_com_aviso(self):
        v, pend, recusa = _substituicao(99)
        self.assertIsNone(recusa)
        self.assertIsNone(v["dispensacao_item_id"])
        self.assertIn(A133, pend)

    def test_varias_doses_recusa_ambiguo(self):
        v, pend, recusa = _substituicao(30)
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_ambiguo")
        self.assertNotIn(A133, pend)

    def test_dose_sem_item_na_origem_entra_nulo_com_aviso(self):
        v, pend, recusa = _substituicao(40)
        self.assertIsNone(recusa)
        self.assertIsNone(v["dispensacao_item_id"])
        self.assertIn(A133, pend)

    def test_item_nao_carregado_recusa(self):
        v, pend, recusa = _substituicao(50)
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_inexistente")
        self.assertNotIn(A133, pend)


class Unidade134(unittest.TestCase):
    def test_unidade_achada_liga_sem_o_codigo(self):
        v, pend, recusa = _item(1)
        self.assertIsNone(recusa)
        self.assertEqual((v["unidade_medida_id"], v.get("unidade_medida_informada")), (55, None))
        self.assertNotIn(A134, pend)  # J-19e: o destino aceita no migrado (99zy)

    def test_codigo_inexistente_no_cadastro_vai_para_o_informado(self):
        v, pend, recusa = _item(2)
        self.assertIsNone(recusa)
        self.assertIsNone(v["unidade_medida_id"])  # nunca unidade presumida
        self.assertEqual(v["unidade_medida_informada"], "ZZ9")
        self.assertIn(A134, pend)

    def test_insumo_ausente_recusa(self):
        v, pend, recusa = _item(8)
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_inexistente")
        self.assertNotIn(A134, pend)  # J-19e: o destino aceita no migrado (99zy)

    def test_unidade_vazia_sem_codigo_informado(self):
        v, pend, recusa = _item(3)  # J-19e: unidade nula sem código, sem presumir; o destino aceita só no migrado (99zy)
        self.assertEqual((v["unidade_medida_id"], v["unidade_medida_informada"]), (None, None))
        self.assertNotIn(A134, pend)  # J-19e: o destino aceita no migrado (99zy)


class Dose135(unittest.TestCase):
    def test_com_item_liga(self):
        v, pend, recusa = _dose(20)
        self.assertEqual((v["dispensacao_item_id"], recusa), (9001, None))
        self.assertNotIn(A135, pend)

    def test_sem_item_na_origem_entra_nulo_com_aviso(self):
        v, pend, recusa = _dose(None)
        self.assertIsNone(recusa)
        self.assertIsNone(v["dispensacao_item_id"])
        self.assertIn(A135, pend)

    def test_item_informado_nao_carregado_recusa(self):
        v, pend, recusa = _dose(77)
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_inexistente")
        self.assertNotIn(A135, pend)

    def test_item_recusado_recusa_pai_pendente(self):
        cm = motor(dados={}, existente={"GELANDISPENSACAO": {"20": recusada()}})
        v, pend, recusa = _rodar(cm, "GEDISPHOR", "dose_dispensada",
                                 _cols("GEDISPHOR", "dose_dispensada", {"dispensacao_item_id"}),
                                 {"ID_GELANDISPENSACAO": 20})
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_pendente")


class MigracaoTexto(unittest.TestCase):
    def test_relaxa_so_no_migrado(self):
        arq = next(p for p in (Path(__file__).resolve().parents[2] / MIG, Path("/app") / MIG) if p.is_file())
        sql = arq.read_text(encoding="utf-8")
        for t in ("CHECK (dispensacao_item_id IS NOT NULL OR origem = 'migracao')",
                  "unidade_medida_id IS NOT NULL OR (origem = 'migracao' AND unidade_medida_informada IS NOT NULL)",
                  "CHECK (unidade_medida_informada IS NULL OR origem = 'migracao')",
                  "ADD COLUMN IF NOT EXISTS unidade_medida_informada"):
            self.assertIn(t, sql)


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoJ19a(unittest.TestCase):
    BANCO = "j19a_dispensacao_teste"

    def test_nulos_so_no_migrado_e_aplicada_duas_vezes(self):
        import pymysql
        from sante_conector import banco
        try:
            from testes import apoio_migracao
        except ImportError:
            import apoio_migracao
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                tabs = ["dispensacao_item", "dose_dispensada", "substituicao_dispensacao"]
                apoio_migracao.montar(c, self.BANCO, tabs, alvo=(MIG,))
                for t, ck in (("dispensacao_item", "ck_dispensacao_item_unidade_migrada"),
                              ("dispensacao_item", "ck_dispensacao_item_unidade_informada_migrada"),
                              ("dose_dispensada", "ck_dose_dispensada_item_migrado"),
                              ("substituicao_dispensacao", "ck_substituicao_dispensacao_item_migrado")):
                    self.assertIn(ck, apoio_migracao.travas_de_tabela(c, self.BANCO, t))

                def item(seq, um, inf, origem):
                    c.execute("INSERT INTO dispensacao_item (dispensacao_id, sequencia, prescricao_item_id, insumo_id,"
                              " unidade_medida_id, unidade_medida_informada, quantidade, origem, criado_em)"
                              " VALUES (1, %s, 1, 1, %s, %s, 1, %s, UTC_TIMESTAMP(3))", (seq, um, inf, origem))

                def dose(seq, it, origem):
                    c.execute("INSERT INTO dose_dispensada (dispensacao_item_id, sequencia, previsto_em, quantidade,"
                              " origem, criado_em) VALUES (%s, %s, UTC_TIMESTAMP(3), 1, %s, UTC_TIMESTAMP(3))",
                              (it, seq, origem))

                def subst(it, origem):
                    c.execute("INSERT INTO substituicao_dispensacao (dispensacao_item_id, anterior_insumo_id,"
                              " novo_insumo_id, quantidade_dose, unidade_medida_id, motivo, ocorrido_em, usuario_id,"
                              " origem, criado_em) VALUES (%s, 1, 2, 1, 1, 'troca', UTC_TIMESTAMP(3), 1, %s,"
                              " UTC_TIMESTAMP(3))", (it, origem))

                item(1, None, "ZZ9", "migracao")
                item(2, 5, None, "sistema")
                dose(1, None, "migracao")
                dose(1, None, "migracao")  # o nulo não colide na unicidade (item, sequência)
                dose(2, 7, "sistema")
                subst(None, "migracao")
                subst(7, "sistema")
                for f in (lambda: item(3, None, None, "sistema"), lambda: item(5, None, None, "migracao"), lambda: item(4, 5, "ZZ9", "sistema"),
                          lambda: dose(3, None, "sistema"), lambda: subst(None, "sistema")):
                    with self.assertRaises(pymysql.err.OperationalError) as e:
                        f()  # fora do migrado os vínculos continuam obrigatórios
                    self.assertEqual(e.exception.args[0], 4025)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
