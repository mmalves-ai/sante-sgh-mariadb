"""J-17 (execução 52 do ensaio_pc14), pelo motor, só com dados falsos.

1. SIRES01 -> resultado_analito.referencia_texto (`ref:SIHISTVLREFELEMENTO>VLRREF`, texto_longo): o valor do pai vinha
   convertido pelo subtipo da coluna DA LINHA (a chave inteira, subtipo 0), e o texto_longo virava `blob`: os bytes
   CP1252 crus iam ao MariaDB e todo texto acentuado recusava (1366, 97 mil linhas). Agora vale o subtipo da coluna do
   PAI (BLOB de texto, SUB_TYPE 1): o texto chega decodificado, inteiro, com o acento e o controle C1 preservados.
   O texto acima de 1.000 caracteres (1406; 19 referências na origem, nenhuma acima de 4.000) cabe: a coluna passa a
   TEXT (10_SADT/99zw_j17).
2. SITABPRO -> exame.sigla (uq_exame_sigla, 4 recusas 1062): 4 mnemônicos repetidos entre atos (8 linhas na origem).
   O sufixo da colisão não repete a parte da chave igual ao texto ('COMG' de '21|COMG' vira 'COMG (21)', cabe nas 10
   posições sem perder o mnemônico), e a linha reaplicada (refazer, Sincronizar) não colide com o próprio registro."""
import unittest
from pathlib import Path

from sante_conector import mapa

try:
    from testes._motor_recusas_falso import motor
except ImportError:  # pragma: no cover
    from _motor_recusas_falso import motor

RAIZ = Path("/app") if Path("/app/db/migracoes").is_dir() else Path(__file__).resolve().parents[2]  # no container
MIG = RAIZ / "db/migracoes/10_SADT/99zw_j17_resultado_analito_referencia_texto_tabelas.sql"
# texto CP1252 com acento, cedilha, grau, micro e o byte 0x81 (sem caractere no CP1252: vira o controle C1 U+0081)
BYTES = "Até 5,0 µg/dL; ação a 37°C".encode("cp1252") + b"\x81" + b" fim"


class _Leitor:
    def __init__(self, dados, subtipos):
        self.d, self.s = dados, subtipos

    def tabelas(self):
        return list(self.d)

    def ler_tudo(self, tab, colunas=None):
        nomes, linhas = self.d[tab]
        idx = [nomes.index(c) for c in colunas]
        return list(colunas), iter([tuple(x[i] for i in idx) for x in linhas])

    def colunas(self, tab):
        return [{"nome": n, "subtipo": self.s.get((tab, n), 0)} for n in self.d[tab][0]]


def _col():
    return {"coluna": "ID_SIHISTVLREFELEMENTO", "destino": "referencia_texto", "regra": "texto_longo",
            "depara": None, "referencia": None, "passos": mapa.passos_ref("SIHISTVLREFELEMENTO>VLRREF")}


class ReferenciaTexto(unittest.TestCase):
    def _converter(self, subtipo_pai, valor=BYTES):
        dados = {"SIHISTVLREFELEMENTO": (["ID", "VLRREF"], [(7, valor)])}
        cm = motor(dados)
        cm.lt = _Leitor(dados, {("SIHISTVLREFELEMENTO", "VLRREF"): subtipo_pai})
        cm.subtipo = {"ID_SIHISTVLREFELEMENTO": 0}  # a coluna da linha é a chave inteira
        pend = []
        x, recusa, _ = cm._converter("SIRES01", "1", {"tabela": "SIRES01", "duas_fases": ()},
                                     {"ID_SIHISTVLREFELEMENTO": 7}, _col(), 7, pend)
        return x, recusa, pend

    def test_texto_do_pai_decodificado_pelo_subtipo_do_pai(self):
        x, recusa, pend = self._converter(1)
        self.assertIsInstance(x, str)  # antes: bytes crus (1366 no MariaDB)
        self.assertEqual(x, BYTES.decode("cp1252", errors="ignore")[:-4] + "\x81 fim")
        self.assertIn("ç", x)
        self.assertIsNone(recusa)
        self.assertEqual(pend, [])
        x.encode("utf-8")  # utf8mb4 aceita

    def test_texto_longo_inteiro_sem_corte(self):
        longo = ("Ref. " + "á" * 2995).encode("cp1252")  # 3.000 caracteres: acima dos 1.000 de antes
        x, recusa, _ = self._converter(1, longo)
        self.assertEqual(len(x), 3000)
        self.assertIsNone(recusa)

    def test_blob_binario_do_pai_segue_binario(self):
        x, _, _ = self._converter(0)
        self.assertIsInstance(x, (bytes, bytearray))

    def test_migracao_coluna_text_idempotente(self):
        sql = MIG.read_text(encoding="utf-8")
        self.assertIn("MODIFY COLUMN referencia_texto TEXT NULL", sql)
        self.assertTrue(MIG.name.endswith("_tabelas.sql"))


class SiglaRepetidaEntreAtos(unittest.TestCase):
    """Destino falso: id 214 = 'COMG' (ato 15), id 791 = a linha do ato 21 já gravada antes."""

    def _cm(self, gravados, atualizar=None):
        def um(sql, a):
            if "CHARACTER_MAXIMUM_LENGTH" in sql:
                return 10
            ex = "id<>" in sql and a[-1] or None
            return sum(1 for i, s in gravados.items() if s.lower() == str(a[0]).lower() and i != ex)
        cm = motor(um=um)
        cm._unicos_dc = {("exame", "sigla"): [["sigla"]]}
        cm._atualizar = atualizar
        return cm

    def test_sufixo_sem_repetir_o_mnemonico_e_cabe(self):
        cm, pend = self._cm({214: "COMG", 196: "CL"}), []
        x = cm._sufixo_colisao("exame", "sigla", {"sigla": "COMG"}, "21|COMG", pend, "exame")
        self.assertEqual(x, "COMG (21)")
        self.assertLessEqual(len(x), 10)
        self.assertEqual(pend, [("sufixo_na_colisao", "baixa")])
        x = cm._sufixo_colisao("exame", "sigla", {"sigla": "CL"}, "99|CL", [], "exame")
        self.assertEqual(x, "CL (99)")

    def test_reaplicada_nao_colide_consigo_e_nunca_grava_o_repetido(self):
        # refazer: a linha do ato 21 (id 791) já tem 'COMG (21)'; antes o sufixo era pulado e gravava 'COMG' (1062)
        cm, pend = self._cm({214: "COMG", 791: "COMG (21)"}, atualizar=(791, None)), []
        x = cm._sufixo_colisao("exame", "sigla", {"sigla": "COMG"}, "21|COMG", pend, "exame")
        self.assertEqual(x, "COMG (21)")  # o mesmo valor: resultado idêntico a cada refazer
        # a linha do ato 15, dona do 'COMG', reaplicada: o próprio registro não é colisão
        cm = self._cm({214: "COMG", 791: "COMG (21)"}, atualizar=(214, None))
        self.assertEqual(cm._sufixo_colisao("exame", "sigla", {"sigla": "COMG"}, "15|COMG", [], "exame"), "COMG")

    def test_secundario_nao_usa_o_id_do_principal(self):
        cm = self._cm({214: "COMG"}, atualizar=(214, None))
        x = cm._sufixo_colisao("exame", "sigla", {"sigla": "COMG"}, "15|COMG", [], "outro_destino")
        self.assertEqual(x, "COMG (15)")


if __name__ == "__main__":
    unittest.main()
