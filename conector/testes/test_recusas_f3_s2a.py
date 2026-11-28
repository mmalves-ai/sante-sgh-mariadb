"""Recusas da carga, fase 3, lote S2a: declarações do mapa que recuperam linhas antes recusadas pelo modelo (só no
migrado). Sem banco e sem dados: confere o plano da carga gerado das declarações."""
import pathlib
import unittest

from sante_conector import mapa

DECL = pathlib.Path(__file__).resolve().parent.parent / "mapa" / "declarado"


def declaracoes(arq, tabela, destino):
    """(coluna, regra, via, motivo) das linhas ativas da tabela para o destino, na ordem declarada."""
    out = []
    for l in (DECL / "colunas.d" / arq).read_text(encoding="utf-8").splitlines():
        c = l.rstrip("\n").split("\t")
        if c[0] == tabela and c[2] == destino:
            out.append((c[1], c[3], c[5], c[6]))
    return out


class PlanoS2a(unittest.TestCase):
    def test_regra_alerta_sem_cenario_entra_com_pendencia(self):
        ((_, _, via, _),) = declaracoes("L5-03.tsv", "TBALERTA", "regra_alerta.cenario_alerta_id")
        self.assertEqual(via, "pendencia_se_nulo:alerta_sem_cenario")

    def test_autor_da_trilha_pelo_papel_logado_depois_do_login(self):
        d = declaracoes("L5-03.tsv", "TBCABTRILHA", "evento_auditoria.usuario_id")
        self.assertEqual([(c, v) for c, _, v, _ in d],
                         [("USUARIO", "ref:TBUSERS"), ("ID_TBUSERS_TBPAPEL_LOGADO", "ref:TBUSERS_TBPAPEL>USUARIO>TBUSERS")])
        self.assertIsNotNone(mapa.passos_ref(d[1][2][4:]))

    def test_remarcacao_pelo_novo_horario_e_origem_migracao(self):
        d = declaracoes("L6-16.tsv", "CCHISAGE", "reagendamento_cirurgico.agendamento_cirurgico_id")
        self.assertEqual(d[0][2], "ref:CCAGENDA.(SALA,DATA_HORA)=(SALA_R,DATA_HORA_R)")
        self.assertIsNotNone(mapa.passos_ref(d[0][2][4:]))
        self.assertEqual(declaracoes("L6-16.tsv", "CCHISAGE", "reagendamento_cirurgico.origem")[0][0], "=migracao")

    def test_gerador_e_grupo_de_balanco_marcados_como_migrados(self):
        self.assertEqual(declaracoes("L6-02.tsv", "TBGERASENHA", "gerador_senha.origem")[0][0], "=migracao")
        self.assertEqual(declaracoes("L6-05.tsv", "PRAGRUPBALANCO", "grupo_balanco_hidrico.origem")[0][0], "=migracao")

    def test_rascunho_de_retirada_de_alergia_entra(self):
        ((_, regra, via, _),) = declaracoes("L6-12.tsv", "PRALERGIAPACTMP", "alergia_paciente.retirada_proposta")
        self.assertEqual((regra, via), ("booleano_sn", "alergia_paciente"))
        ((_, _, via, _),) = declaracoes("L6-12.tsv", "PRALERGIAPACTMP", "alergia_paciente.alergeno_id")
        self.assertEqual(via, "alergia_paciente")


class DeclaracoesS2a(unittest.TestCase):
    def test_referencia_de_dose_por_periodo(self):
        p = DECL / "valores.d" / "L6-09.tsv"
        linhas = [l.rstrip("\n").split("\t") for l in p.read_text(encoding="utf-8").splitlines() if l.startswith("TBREFERENCIA\tNOME\t")]
        base = {l[3]: l[4] for l in linhas if l[2] == "referencia_dose.base_calculo"}
        unid = {l[3]: l[4] for l in linhas if l[2] == "referencia_dose.unidade_base"}
        for v in ("PERÍODO", "Período", "período", "PERIODO", "Periodo", "periodo"):
            self.assertEqual(base.get(v), "periodo", v)
            self.assertEqual(unid.get(v), "", v)


if __name__ == "__main__":
    unittest.main()
