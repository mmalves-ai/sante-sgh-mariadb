"""Recusas L2 (pré-conferência L0, confirmadas no ensaio 8): marcação da agenda de exames e preferência por usuário.

- fonte pagadora 0 (2.632 marcações): o 0 é a chave de um convênio da origem, não vazio (`zero_e_chave`, só liga
  quando a chave 0 existe no pai);
- duração (2.035 marcações): o par (nome, CRM) repetido em 2 agendas de mesma duração dava `pai_ambiguo`; vale a de
  maior id (`escolha_pelo_maior`), pela duração HHMM da origem;
- preferência de login em branco (SIPAR*): gravada como registro migrado, que é o que o CHECK da rodada K relaxa.
Sem banco: o plano real do mapa e o motor com o pai falso."""
import unittest

from sante_conector import carga_mapa, mapa

SIPAR = ("SIPAREND", "SIPARHEM", "SIPARLAB", "SIPAROUT", "SIPARRX", "SIPARTM", "SIPARULT")


class _Falso(carga_mapa.CargaMapa):
    def __init__(self, pais):  # noqa: D401 - sem banco: só a leitura do pai
        self.pais = pais

    def _ler_pai(self, tab, _pend):
        return [(k, None) for k in self.pais.get(tab, ())]


class Comportamento(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tabs = {"SIPACAGD", "SIAGENDA", "TBCONVEN", *SIPAR}
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), tabs)}

    def col(self, t, dt, dc):
        return [c for c in self.plano[t]["colunas"][dt] if c["destino"] == dc]

    def test_convenio_zero_liga_ao_pai_de_chave_zero(self):
        for dt in ("marcacao_horario", "pre_cadastro"):
            (c,) = self.col("SIPACAGD", dt, "fonte_pagadora_id")
            self.assertTrue(c.get("zero_e_chave"), dt)
        self.assertTrue(_Falso({"TBCONVEN": ("0", "3")})._chave_zero("TBCONVEN"))
        self.assertFalse(_Falso({"TBCONVEN": ("3",)})._chave_zero("TBCONVEN"))  # sem o pai 0: continua vazio

    def test_duracao_pela_agenda_de_maior_id_sem_ambiguidade(self):
        (c,) = self.col("SIPACAGD", "marcacao_horario", "duracao_minutos")
        self.assertEqual(c.get("regra"), "minutos_hhmm")
        passos = mapa.passos_ref("SIAGENDA.(NOME,CRM)=(NOME,CRM)>max:ID>DURACAO")
        self.assertEqual(passos[0]["escolha"], ("max", "ID"))
        self.assertEqual(passos[-1], {"coluna": "DURACAO"})
        self.assertIn("max:ID>DURACAO", str(c))

    def test_preferencia_sem_usuario_entra_como_migrada(self):
        for t in SIPAR:
            (c,) = self.col(t, "parametro_valor", "origem")
            self.assertEqual(c["coluna"], "=migracao", t)
            (u,) = self.col(t, "parametro_valor", "usuario_id")
            self.assertEqual(u.get("pendencia_se_nulo"), "preferencia_sem_usuario_na_origem", t)


if __name__ == "__main__":
    unittest.main()
