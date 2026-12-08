"""Recusas fase 3, lote M4: declarações do mapa (L6-06, L6-09, L8-04, L8-09 a L8-12, L8-18, sem_carga e
dependências). Sem banco; só nomes e pares do mapa."""
import os
import unittest

from sante_conector import mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa")


class MapaM4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols = mapa.ler_colunas_declaradas(DECL)
        cls.vals = mapa.ler_valores(DECL)

    def linhas(self, t, dt):
        return [c for c in self.cols if c["tabela"] == t and c["destino"] == dt]

    def pares(self, t, col, dt):
        return {v["valor_origem"]: v["valor_destino"] for v in self.vals
                if v["tabela"] == t and v["coluna"] == col and v["destino"] == dt}

    def test_rateio_sem_item_gerencial_presume_a_classificar(self):
        _, a, b = self.linhas("MFLANGSI", "rateio_lancamento.natureza_financeira_id")
        self.assertEqual((a["coluna"], b["coluna"]), ("=~a_classificar", "=~a_classificar_receita"))
        self.assertIn("se:TP_LAN=0,4", a["via"]); self.assertIn("se:TP_LAN=1", b["via"])

    def test_titulo_receber_devedor_pela_conta_do_documento(self):
        t, e, c = self.linhas("MFCTAREC", "titulo_receber.fonte_pagadora_id")
        # carga única: a coluna do convênio na FCCTAEXT é CON (CONV não existe na FCCTAEXT); recusas-e2 X2: E e I são o
        # tipo da conta (TIPO_CTA); sem paciente pela conta. CPE-D4 (decisão "Devedor do título a receber de convênio",
        # docs/obra/decisoes-tomadas.md): o devedor E/I é primeiro o convênio do próprio título (CONV do MFCTAREC); a
        # conta pelo tipo e número fica concorrente
        self.assertEqual((t["coluna"], t["via"]), ("CONV", "ref:TBCONVEN;se:DEV=E,I"))
        self.assertEqual((e["coluna"], e["via"]),
                         ("DOC", "ref:FCCTAEXT.(TIPO_CTA,COD)=(DEV,DOC)>CON>TBCONVEN;se:DEV=E,I;concorrente"))
        self.assertEqual((c["coluna"], c["via"]), ("COD", "ref:TBCONVEN;se:DEV=C"))
        self.assertEqual(self.linhas("MFCTAREC", "titulo_receber.paciente_id"), [])
        self.assertIsNotNone(mapa.passos_ref(e["via"].split(";")[0][4:]))
        self.assertEqual(self.pares("MFCTAREC", "DEV", "titulo_receber.tipo_devedor")["I"], "fonte_pagadora")
        self.assertEqual(self.pares("MFCTAREC", "DEV", "titulo_receber.tipo_devedor")["C"], "fonte_pagadora")

    def test_item_gerencial_sem_grupo_presumido(self):
        _, s = self.linhas("TBITEDES", "natureza_financeira.subgrupo_natureza_financeira_id")
        _, t = self.linhas("TBITEDES", "natureza_financeira.tipo")
        self.assertEqual((s["coluna"], t["coluna"]), ("=~a_classificar_despesa", "=~despesa"))

    def test_relatorio_modulo_zero_e_envio_pelo_maior_horario(self):
        for dt in ("relatorio.modulo_sistema_id", "triagem_relatorio_legado.modulo_sistema_id"):
            (r,) = self.linhas("TBEDITREL", dt)
            self.assertEqual(r["via"], "ref:TBMODULO;zero_e_chave")
        (g,) = self.linhas("TBEDITREL_AGENDA_LOG", "envio_relatorio.agendamento_relatorio_id")
        self.assertEqual(g["via"], "ref:TBEDITREL_AGENDA.ID_TBEDITREL>max:HORARIO")
        (n,) = self.linhas("TBEDITREL_AGENDA", "agendamento_relatorio.nome")
        self.assertEqual(n["via"], "ref:TBEDITREL>NOME;sufixo_colisao")

    def test_modulo_da_origem_contabil_concorrentes_senao(self):
        d, i, c = self.linhas("COTP_ORIGEM_LANCAMENTO", "origem_lancamento_contabil.modulo")
        self.assertEqual((d["coluna"], i["coluna"], c["coluna"]), ("DESCRICAO", "ID", "=~contabil"))
        self.assertEqual((i["via"], c["via"]), ("senao", "senao"))

    def test_historico_da_faixa_desbloqueado_depois_do_analito(self):
        self.assertFalse([r for r in mapa.ler_tsv(os.path.join(DECL, "declarado", "sem_carga.tsv"))
                          if r["tabela"] == "SIHISTVLREFELEMENTO"])
        self.assertTrue([r for r in mapa.ler_tsv(os.path.join(DECL, "declarado", "dependencias.tsv"))
                         if (r["tabela"], r["depende_de"]) == ("SIHISTVLREFELEMENTO", "SITABELE")])

    def test_pares_de_valores_novos(self):
        self.assertEqual({k: v for k, v in self.pares("PRPARAM_CHECAGEM", "#item", "parametro_valor.valor").items()
                          if k in "TF"}, {"T": "true", "F": "false"})
        self.assertEqual(self.pares("TBGRAUGRAVINT", "NOME", "gravidade_interacao.nivel")["Pouco"], "1")
        b = self.pares("TBPRINC_VALIDACAO", "NOME", "tipo_validacao_dose.base_calculo")
        self.assertEqual((b["QTDE/PESO"], b["QTDE/SC"]), ("peso", "superficie_corporal"))
        self.assertEqual(self.pares("MFADIFOR", "TIPO_CREDOR", "adiantamento.tipo_credor")["E"], "profissional")


if __name__ == "__main__":
    unittest.main()
