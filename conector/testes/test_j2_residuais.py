"""Rodada J (J2), recusas residuais do ensaio 8: evento de repasse, integração contábil e acesso a módulo que não
existem na origem fecham como lixo (provado por contagem); responsável do empregador sem nome recebe o nome do
profissional de mesmo CPF; regra de alerta sem data entra só no migrado com aviso. Dados falsos, sem banco."""
import unittest

from sante_conector import carga, carga_mapa, mapa

class _Falso(carga_mapa.CargaMapa):
    def __init__(self):  # noqa: D401 - sem banco: só o que _fecho_l usa
        self._codigos = {}


class Plano(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapa = mapa.carregar_execucao()
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(
            cls.mapa, {"RPEVENTOESOC", "RPINTEVE", "TBSGHCONEXAO", "FPRESP", "TBALERTA", "RPEVENTO", "TBMODULO",
                       "TBPROFIS"})}

    def conc(self, t, dt, dc):
        return [c for c in self.plano[t]["colunas"][dt] if c["destino"] == dc]

    def test_pai_inexistente_fecha_como_lixo(self):
        g = _Falso()
        # rodada K (decisão do orquestrador): RPEVENTOESOC e RPINTEVE não são lixo (rubricas próprias): ver
        # test_k2_residuais.test_incidencia_sem_evento_entra_nula_com_aviso; fica o acesso a módulo inexistente
        for t, dt, dc, col in (("TBSGHCONEXAO", "ultimo_acesso_usuario", "modulo_sistema_id", "MODULO"),):
            (c,) = [x for x in self.conc(t, dt, dc) if x["coluna"] == col and x.get("pai_inexistente_lixo")]
            self.assertTrue(c.get("pai_inexistente_lixo"), t)
            self.assertFalse(c.get("lixo_se"), t)
            self.assertEqual(g._fecho_l(t, "1", {col: 99}, c), carga.DESCARTADA_LIXO, t)
            self.assertEqual(carga_mapa.GRAVIDADE_REGRA[carga.DESCARTADA_LIXO], "baixa")

    def test_nome_do_responsavel_sem_ligacao_pelo_cpf(self):
        # rodada K (K2): o CPF sentinela casava 871 profissionais; a ligação CPF -> nome foi desfeita
        cs = self.conc("FPRESP", "responsavel_legal_empregador", "nome")
        self.assertEqual([c["coluna"] for c in cs], ["NOME", "RESPONS"])

    def test_alerta_sem_vigencia_entra_no_migrado_com_aviso(self):
        (c,) = self.conc("TBALERTA", "regra_alerta", "vigencia_inicio")
        self.assertEqual(c.get("pendencia_se_nulo"), "alerta_sem_vigencia")


if __name__ == "__main__":
    unittest.main()
