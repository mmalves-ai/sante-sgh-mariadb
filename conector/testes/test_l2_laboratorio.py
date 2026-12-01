"""Recusas L'2 (laboratório): etapa do evento de liberação de exame (SILIBERACAOEXAME.SITUACAO, 1.719.526 eventos).

- situação 1 (1.642.468): o gatilho da gravação do resultado na origem insere o evento com 1 ao liberar o resultado
  (PSQL lido): liberacao_clinica;
- situação 2 (77.058): sem PSQL, revogação não provada (o exame segue liberado na origem): decisão G2, etapa nula só
  no evento migrado com o código em etapa_informada (10_SADT/99zv_l2) e o aviso valor_fora_do_dominio.
Sem banco: o plano real do mapa e a condição avaliada pelo motor sobre linha sintética."""
import unittest

from sante_conector import carga_mapa, mapa
from testes import apoio_migracao

RAIZ = apoio_migracao.raiz()  # /app no contêiner, a raiz do repositório no host


class _Falso(carga_mapa.CargaMapa):
    def __init__(self):  # noqa: D401 - sem banco: só a condição de linha
        pass


class Etapa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tabs = {"SILIBERACAOEXAME", "SILANEXA", "TBUSERS"}
        plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), tabs)}
        cls.cols = {c["destino"]: c for c in plano["SILIBERACAOEXAME"]["colunas"]["liberacao_exame"]
                    if c["destino"] in ("etapa", "etapa_informada")}

    def test_situacao_1_e_liberacao_clinica_e_2_fica_sem_par(self):
        v = self.cols["etapa"]["valores"]
        self.assertEqual(v.get("1"), "liberacao_clinica")
        self.assertNotIn("2", v)  # sem par: NULL com valor_fora_do_dominio, nunca etapa presumida

    def test_codigo_sem_par_vai_para_etapa_informada_so_quando_2(self):
        c = self.cols["etapa_informada"]
        f = _Falso()
        self.assertTrue(f._cond({"SITUACAO": 2}, c["se"]))
        self.assertFalse(f._cond({"SITUACAO": 1}, c["se"]))

    def test_migracao_relaxa_so_no_migrado(self):
        sql = (RAIZ / "db/migracoes/10_SADT/99zv_l2_liberacao_etapa_informada_tabelas.sql").read_text()
        self.assertIn("etapa IS NOT NULL OR (origem = 'migracao' AND etapa_informada IS NOT NULL)", sql)
        self.assertIn("ADD COLUMN IF NOT EXISTS origem", sql)  # o motor grava origem='migracao' sozinho


if __name__ == "__main__":
    unittest.main()
