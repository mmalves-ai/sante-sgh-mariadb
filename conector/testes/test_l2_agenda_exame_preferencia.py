"""Recusas L2 (pré-conferência L0, confirmadas no ensaio 8): marcação da agenda de exames e preferência por usuário.

- fonte pagadora 0 (2.632 marcações): o 0 é a chave de um convênio da origem, não vazio (`zero_e_chave`, só liga
  quando a chave 0 existe no pai);
- duração (2.035 marcações): o par (nome, CRM) repetido em 2 agendas de mesma duração dava `pai_ambiguo`; vale a de
  maior id (`escolha_pelo_maior`), pela duração HHMM da origem;
- duração sem agenda (L'2: 133 marcações cuja agenda a origem excluiu): nula só na marcação migrada, com o aviso
  `duracao_ausente` (05_AGE/99zv_l2); nada presumido;
- preferência de login em branco (SIPAR*): o motor grava origem='migracao' sozinho (coluna origem não declarada), que é
  o que o CHECK da rodada K relaxa; a linha `=migracao` declarada era redundante (revisão R1-4) e saiu.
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
        # comportamento do motor: dois pais pelo (NOME, CRM) -> vale o de maior ID, com a pendência baixa
        f = _Falso({})
        f._alt_lista = {"k": {"EXAME X|0": ["7", "10"]}}
        f._coluna_pai = lambda tab, col: {"7": 7, "10": 10} if (tab, col) == ("SIAGENDA", "ID") else {}
        pend = []
        cp = f._desambiguar({"tabela": "SIAGENDA", "escolha": ("max", "ID")}, "k", "EXAME X|0", False, pend)
        self.assertEqual(cp, "10")
        self.assertEqual(pend, [("escolha_pelo_maior", "baixa")])
        # valor sem lista de repetidos: o motor não escolhe (só chama a escolha quando o par se repete)
        pend = []
        self.assertIs(f._desambiguar({"tabela": "SIAGENDA", "escolha": ("max", "ID")}, "k", "OUTRA|0", False, pend),
                      carga_mapa._AMBIGUO)

    def test_duracao_sem_agenda_nula_so_no_migrado_com_aviso(self):
        (c,) = self.col("SIPACAGD", "marcacao_horario", "duracao_minutos")
        self.assertEqual(c.get("pendencia_se_nulo"), "duracao_ausente")
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA.get("duracao_ausente"), "media")
        import pathlib
        sql = (pathlib.Path(__file__).resolve().parents[2] / "db/migracoes/05_AGE/99zv_l2_marcacao_sem_duracao_migrada_tabelas.sql").read_text()
        self.assertIn("duracao_minutos IS NULL AND origem = 'migracao'", sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_marcacao_horario_duracao", sql)

    def test_preferencia_sem_usuario_entra_como_migrada(self):
        for t in SIPAR:
            self.assertEqual(self.col(t, "parametro_valor", "origem"), [], t)  # o motor preenche (carga_mapa: origem)
            (u,) = self.col(t, "parametro_valor", "usuario_id")
            self.assertEqual(u.get("pendencia_se_nulo"), "preferencia_sem_usuario_na_origem", t)


if __name__ == "__main__":
    unittest.main()
