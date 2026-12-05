"""J-13 (precedente da decisão 72): na execução 51 do ensaio_pc14, 689.232 assinaturas de exame foram recusadas pelo
documento do prontuário nulo (NOT NULL). Contagem na origem (05/12/2026): 1.515.404 assinaturas, 826.172 com linha na
tabela de ligação com o evento de assinatura (todas chegam ao cabeçalho, que é o documento), 689.232 SEM ligação: a
origem não diz o documento delas (dado ausente provado, não ligação errada). Pelo COMPORTAMENTO do motor de colunas
(`_valores` com a coluna do plano real, L7-04.tsv), só dados falsos, sem banco:
- com a ligação, o documento é o do cabeçalho pela cadeia, sem o aviso;
- sem a ligação, o documento fica nulo com o aviso assinatura_sem_documento_na_origem (e nunca outro documento);
- o cabeçalho recusado segue pai_pendente, sem o aviso;
- J-16 (`nulo_so_se:`): só a FALTA da ligação grava o nulo; a ligação ambígua (documentos diferentes), a quebrada
  (evento ou cabeçalho ausente) e o cabeçalho recusado RECUSAM a linha, como antes da J-13 (contagem de 05/12: 2.021
  com mais de uma linha de ligação, todas para o mesmo cabeçalho, que liga; 0 com dois documentos; 0 quebradas);
- o destino relaxa o NOT NULL só no registro migrado (CHECK com origem = 'migracao')."""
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

T, DT, AVISO = "PREXAMEASSINATURA", "exame_item_assinatura", "assinatura_sem_documento_na_origem"
NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG = "db/migracoes/10_SADT/99zw_j13_exame_item_assinatura_documento_migrado_tabelas.sql"


_COLS = []


def _cols():
    """A coluna do documento como o PLANO real a monta (L7-04.tsv: passos da encadeada e o aviso)."""
    if not _COLS:
        p = carga_mapa.planejar(mapa.carregar_execucao(), {T})[0]
        _COLS.extend(c for c in p["colunas"][DT] if c["destino"] == "documento_prontuario_id")
    return [dict(c) for c in _COLS]


def _assinatura(id_, cab_existente=None):
    cm = motor(dados={"PRASS_DOC_PREXAMEASS": (["ID", "ID_PRASSINATURA_DOC", "ID_PREXAMEASSINATURA"], [(1, 10, 100), (2, 10, 300), (3, 11, 300), (4, 12, 400), (5, 10, 500), (6, 14, 500),
                                                (7, 13, 600)]),
                      "PRASSINATURA_DOC": (["ID", "ID_PRASSINATURA_CAB"], [(10, 50), (11, 51), (13, 52), (14, 50)]),
                      "PRASSINATURA_CAB": (["ID"], [(50,), (51,), (52,)])},
               existente={"PRASSINATURA_CAB": {"50": cab_existente or gravada(7001), "51": gravada(7002)}})
    return _rodar(cm, T, DT, _cols(), {"ID": id_})


class DocumentoDaAssinatura(unittest.TestCase):
    def test_declaracao_tem_o_aviso(self):
        self.assertEqual([c.get("pendencia_se_nulo") for c in _cols()], [AVISO])

    def test_com_ligacao_liga_ao_documento_do_cabecalho(self):
        v, pend, recusa = _assinatura(100)
        self.assertEqual(v["documento_prontuario_id"], 7001)
        self.assertNotIn(AVISO, pend)
        self.assertIsNone(recusa)

    def test_sem_ligacao_entra_nula_com_o_aviso(self):
        v, pend, recusa = _assinatura(200)
        self.assertIsNone(v["documento_prontuario_id"])  # nunca o documento de outra assinatura
        self.assertIn(AVISO, pend)
        self.assertIsNone(recusa)

    def test_declaracao_so_anula_sem_a_ligacao(self):
        self.assertEqual([bool(c.get("nulo_so_se")) for c in _cols()], [True])

    def test_ligada_a_documentos_diferentes_e_recusada_ambigua(self):
        v, pend, recusa = _assinatura(300)  # J-16: o nulo nunca é gravado no lugar da ligação ambígua
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_ambiguo")
        self.assertNotIn(AVISO, pend)

    def test_varias_ligacoes_ao_mesmo_documento_ligam(self):
        v, pend, recusa = _assinatura(500)  # o caso real das 2.021: duas linhas, o mesmo cabeçalho
        self.assertEqual(v["documento_prontuario_id"], 7001)
        self.assertIsNone(recusa)

    def test_ligacao_com_evento_ausente_e_recusada(self):
        v, pend, recusa = _assinatura(400)  # J-16: a ligação existe, o evento de assinatura não
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_inexistente")
        self.assertNotIn(AVISO, pend)

    def test_ligacao_com_cabecalho_nao_carregado_e_recusada(self):
        v, pend, recusa = _assinatura(600)  # J-16: o cabeçalho existe na origem, mas não no destino
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_inexistente")

    def test_cabecalho_recusado_recusa_pai_pendente_sem_o_aviso(self):
        v, pend, recusa = _assinatura(100, recusada("restricao_destino_4025"))
        self.assertIsNone(v)
        self.assertEqual(recusa[0], "pai_pendente")
        self.assertNotIn(AVISO, pend)

    def test_destino_relaxa_so_no_migrado(self):
        arq = next(p for p in (Path(__file__).resolve().parents[2] / MIG, Path("/app") / MIG) if p.is_file())
        sql = arq.read_text(encoding="utf-8")
        self.assertIn("MODIFY COLUMN documento_prontuario_id BIGINT UNSIGNED NULL", sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_exame_item_assinatura_documento_migrado", sql)
        self.assertIn("CHECK (documento_prontuario_id IS NOT NULL OR origem = 'migracao')", sql)


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoJ13(unittest.TestCase):
    BANCO = "j13_assinatura_teste"

    def test_documento_nulo_so_no_migrado_e_aplicada_duas_vezes(self):
        import pymysql
        from sante_conector import banco
        try:
            from testes import apoio_migracao
        except ImportError:
            import apoio_migracao
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                apoio_migracao.montar(c, self.BANCO, [DT], alvo=(MIG,))
                nomes = apoio_migracao.travas_de_tabela(c, self.BANCO, DT)
                self.assertIn("ck_exame_item_assinatura_documento_migrado", nomes)

                def ins(item, doc, origem):
                    c.execute("INSERT INTO exame_item_assinatura (exame_item_id, documento_prontuario_id, origem,"
                              " criado_em) VALUES (%s, %s, %s, UTC_TIMESTAMP(3))", (item, doc, origem))

                ins(1, None, "migracao")  # a assinatura migrada sem a ligação na origem
                ins(1, None, "migracao")  # outra do mesmo exame: o nulo não colide na unicidade
                ins(1, 9, "sistema")      # a assinatura nova, com o documento
                with self.assertRaises(pymysql.err.OperationalError) as e:
                    ins(2, None, "sistema")  # fora do migrado o documento continua obrigatório
                self.assertEqual(e.exception.args[0], 4025)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
