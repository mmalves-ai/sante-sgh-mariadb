"""J-15a (SIRES01, resultados de exame): a recusa 1366/1292 sai com o NOME da coluna do destino, nunca com o valor.

Na execução 51 do ensaio_pc14, as 210.713 recusas `restricao_destino_1366` de SIRES01 saíram com detalhe nulo: o
MariaDB escreve a coluna entre crases e qualificada ("for column `banco`.`tabela`.`coluna` at row 1") e a extração só
conhecia a forma "Column 'x'". Pelo motor (`carga.detalhe_erro`, o mesmo que `_recusar` grava na pendência), com
mensagens sintéticas no formato do servidor; o valor (entre aspas, antes da coluna) nunca é devolvido, nem quando ele
imita o formato de um nome de coluna.

J-15c (decisões 131 e 132), pelo motor (`_valores` com o plano real de L7-03/L7-04) e dados falsos:
- o exame sem componente na origem (nenhuma linha de SITABELE pelo mnemônico) grava o seu analito (secundário antes) e
  o vínculo exame_analito de ordem 0; o exame com componentes grava o analito sem o vínculo (J-19b, decisão 138);
- o resultado com ELEMENTO=0 liga ao analito que o exame gravou (`SITABPRO(ATO,EXAME)/analito`); o de componente
  segue pela SITABELE;
- o componente sem valor na origem grava sem valor (o CHECK relaxa só no migrado: 10_SADT/99zw_j15) com o aviso
  componente_sem_valor_na_origem; com valor, sem aviso."""
import collections
import os
import unittest
from pathlib import Path

from sante_conector import carga, carga_mapa, depara, mapa

NO_CONTAINER = os.path.isdir("/app/sante_conector")
MIG = "db/migracoes/10_SADT/99zw_j15_resultado_analito_sem_valor_migrado_tabelas.sql"
AVISO = "componente_sem_valor_na_origem"
ORIGEM = {"SITABELE": {"HEM|1": {"CODPRC": "HEM", "CODELE": 1}, "HEM|2": {"CODPRC": "HEM", "CODELE": 2}}}
EXISTENTE = {"SITABPRO": {"1|GLI/analito": (501,)}, "SITABELE": {"HEM|1": (601,)}}


class _Falso(carga_mapa.CargaMapa):
    """Motor sem banco: a origem dos pais vem de ORIGEM; o destino já gravado, de EXISTENTE."""

    def __init__(self, p):  # noqa: D401
        self.existente, self.subtipo, self._codigos, self.info, self.p = {}, {}, {}, {}, p
        self.seq = collections.defaultdict(lambda: 1)
        self._origem_pai, self._alt, self._alt_lista, self._estab = {}, {}, {}, 1

    def _ler_pai(self, tab, colunas):
        return [(k, dict(d)) for k, d in ORIGEM.get(tab, {}).items()]

    def _carregar_existente(self, tab):
        self.existente.setdefault(tab, dict(EXISTENTE.get(tab, {})))

    def _depara(self, cat):
        return depara.Depara(cat, [])

    def _sufixo_colisao(self, dt, dc, v, chave, pend):  # sem banco: nenhuma colisão de sigla
        return v.get(dc)

    def _info(self, dt):
        return {"origem": (False, "varchar", None, True, None)} | {
            c["destino"]: (True, "varchar", None, False, None) for c in self.p["colunas"][dt]}


class _Erro(Exception):
    pass


def _det(cod, msg):
    return carga.detalhe_erro(_Erro(cod, msg))


class DetalheDaColuna(unittest.TestCase):
    def test_1366_decimal_da_coluna_qualificada(self):
        self.assertEqual(_det(1366, "Incorrect decimal value: 'abc' for column `cliente_x`.`resultado_analito`."
                                    "`valor_numerico` at row 1"), "valor_numerico")

    def test_1366_inteiro_e_1292_data(self):
        self.assertEqual(_det(1366, "Incorrect integer value: 'mg/dL' for column `c`.`resultado_analito`."
                                    "`unidade_resultado_id` at row 1"), "unidade_resultado_id")
        self.assertEqual(_det(1292, "Incorrect datetime value: '0000-00-00' for column `c`.`resultado_exame`."
                                    "`resultado_em` at row 7"), "resultado_em")

    def test_valor_que_imita_coluna_nunca_sai(self):
        m = "Incorrect integer value: 'for column `a`.`b`.`segredo` at row 1' for column `c`.`t`.`analito_id` at row 1"
        self.assertEqual(_det(1366, m), "analito_id")
        m = "Incorrect integer value: 'Column 'segredo'' for column `c`.`t`.`sequencia` at row 1"
        self.assertEqual(_det(1366, m), "sequencia")

    def test_formas_antigas_inalteradas(self):
        self.assertEqual(_det(1048, "Column 'analito_id' cannot be null"), "analito_id")
        self.assertEqual(_det(4025, "CONSTRAINT `ck_resultado_analito_valor` failed for `c`.`resultado_analito`"),
                         "ck_resultado_analito_valor")
        self.assertEqual(_det(1406, "Data too long for column 'valor_texto' at row 1"), "valor_texto")


class ExameDeResultadoUnico(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"SITABPRO", "SIRES01"})}

    def _vals(self, t, linha, chave):
        p = self.plano[t]
        base = dict.fromkeys(p["lidas"])
        base.update(linha)
        vals, _c, pend, recusa, _a = _Falso(p)._valores(p, base, chave)
        self.assertIsNone(recusa)
        return vals, [r for r, _ in pend]

    def _exame(self, codalf):
        return self._vals("SITABPRO", {"ID": 7, "ATO": 1, "CODALF": codalf, "NOME": "Glicose", "SITUACAO": "A"},
                          "1|%s" % codalf)

    def test_plano_do_exame_grava_analito_antes_e_vinculo(self):
        self.assertEqual(set(self.plano["SITABPRO"]["destinos"]), {"exame", "analito", "exame_analito"})
        self.assertEqual(self.plano["SITABPRO"]["destinos"][0], "exame")

    def test_exame_sem_componente_grava_o_seu_analito_de_ordem_0(self):
        vals, pend = self._exame("GLI")
        (_s, a), = vals["analito"]
        self.assertEqual((a["codigo"], a["nome"]), ("EXAME-7", "Glicose"))
        (_s, ea), = vals["exame_analito"]
        self.assertEqual((str(ea["ordem"]), str(ea["obrigatorio"])), ("0", "0"))
        self.assertNotIn("pai_ambiguo", pend)

    def test_exame_com_componentes_grava_o_analito_sem_vinculo(self):
        # J-19b (decisão 138, emenda da 131): o analito do próprio exame também no exame com componentes (o resultado
        # ELEMENTO=0 dele liga ao analito); sem o vínculo exame_analito, a tela de digitação não ganha campo
        vals, pend = self._exame("HEM")
        self.assertTrue(vals.get("exame"))
        (_s, a), = vals["analito"]
        self.assertEqual(a["codigo"], "EXAME-7")
        self.assertFalse(vals.get("exame_analito"))
        self.assertNotIn("pai_ambiguo", pend)
        self.assertNotIn("escolha_pelo_menor", pend)

    def _resultado(self, **k):
        linha = {"ID": 5, "ID_SILANEXA": 1, "ATO": 1, "EXAME": "GLI", "ELEMENTO": 0, "NUMERICO": 98}
        linha.update(k)
        vals, pend = self._vals("SIRES01", linha, "5")
        (_s, v), = vals["resultado_analito"]
        return v, pend

    def test_elemento_0_liga_ao_analito_do_exame(self):
        v, _ = self._resultado()
        self.assertEqual(str(v["analito_id"]), "501")

    def test_componente_liga_pela_tabela_de_componentes(self):
        v, _ = self._resultado(EXAME="HEM", ELEMENTO=1)
        self.assertEqual(str(v["analito_id"]), "601")

    def test_componente_sem_valor_grava_sem_valor_com_o_aviso(self):
        v, pend = self._resultado(EXAME="HEM", ELEMENTO=1, NUMERICO=None, ALFA=None)
        self.assertIsNone(v["valor_numerico"])
        self.assertIsNone(v["valor_texto"])
        self.assertIn(AVISO, pend)
        _v, pend = self._resultado(EXAME="HEM", ELEMENTO=1, NUMERICO=None, ALFA="positivo")
        self.assertNotIn(AVISO, pend)
        _v, pend = self._resultado(EXAME="HEM", ELEMENTO=1)
        self.assertNotIn(AVISO, pend)

    def test_migracao_relaxa_so_no_migrado(self):
        arq = next(p for p in (Path(__file__).resolve().parents[2] / MIG, Path("/app") / MIG) if p.is_file())
        sql = arq.read_text(encoding="utf-8")
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_resultado_analito_valor", sql)
        self.assertIn("OR resposta_padrao_id IS NOT NULL OR origem = 'migracao')", sql)


@unittest.skipUnless(NO_CONTAINER and os.path.isdir("/app/db/migracoes"), "só no container do conector, com o MariaDB")
class MigracaoJ15c(unittest.TestCase):
    BANCO = "j15c_resultado_analito_teste"

    def test_sem_valor_so_no_migrado_e_aplicada_duas_vezes(self):
        import pymysql
        from sante_conector import banco
        try:
            from testes import apoio_migracao
        except ImportError:
            import apoio_migracao
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                apoio_migracao.montar(c, self.BANCO, ["resultado_analito"], alvo=(MIG,))
                self.assertIn("ck_resultado_analito_valor",
                              apoio_migracao.travas_de_tabela(c, self.BANCO, "resultado_analito"))

                def ins(seq, num, origem):
                    c.execute("INSERT INTO resultado_analito (resultado_exame_id, sequencia, analito_id, valor_numerico,"
                              " origem, criado_em) VALUES (1, %s, %s, %s, %s, UTC_TIMESTAMP(3))", (seq, seq, num, origem))

                ins(1, None, "migracao")  # o componente migrado sem valor na origem
                ins(2, 5, "sistema")      # o resultado novo, com valor
                for i, origem in enumerate(("sistema", "integracao")):
                    with self.assertRaises(pymysql.err.OperationalError) as e:
                        ins(3 + i, None, origem)  # fora do migrado o valor continua obrigatório
                    self.assertEqual(e.exception.args[0], 4025)
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        finally:
            root.close()


if __name__ == "__main__":
    unittest.main()
