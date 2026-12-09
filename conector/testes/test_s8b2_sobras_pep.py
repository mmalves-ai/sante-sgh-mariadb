"""S8-B2 (sobras-876, 09/12/2026), pelo plano real do motor (L6-12):
- alergia cujo registro de origem tem a data clínica sentinela (1 na ProntoCardio, ano 1899): registrado_em da alergia e
  ocorrido_em do evento de inclusão caem na data de LANÇAMENTO do registro (concorrente presumida, a mesma presunção do
  registro_assistencial.data_hora_clinica), em vez de recusar 1048 e arrastar o princípio ativo (pai_pendente);
- o documento da assinatura de exame (PRASS_DOC_PREXAMEASS, 148) cuja assinatura foi filtrada por exame excluído na
  origem segue o MESMO filtro com a mesma prova (assinatura_exame_excluido_origem), em vez de pai_pendente."""
import unittest

from sante_conector import carga_mapa, mapa

_P = {}


def _plano(t):
    if not _P:
        _P.update({p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(),
                                                                 {"PRALERGIAPAC", "PRASS_DOC_PREXAMEASS"})})
    return _P[t]


class SobrasPep(unittest.TestCase):
    def test_alergia_data_sentinela_usa_lancamento(self):
        p = _plano("PRALERGIAPAC")
        for d, col in (("alergia_paciente", "registrado_em"), ("alergia_paciente_evento", "ocorrido_em")):
            cs = [c for c in p["colunas"][d] if c["destino"] == col]
            self.assertEqual([c["referencia"] for c in cs],
                             ["PRCABEVOL>DATA_HORA_EVOLUCAO", "PRCABEVOL>DATA_HORA_LANCAMENTO"], d)
            self.assertFalse(cs[0].get("presumida"), d)  # a data clínica vence quando existe
            self.assertTrue(cs[1].get("presumida") and cs[1].get("concorrente"), d)

    def test_documento_da_assinatura_segue_o_filtro_da_assinatura(self):
        p = _plano("PRASS_DOC_PREXAMEASS")
        f = [f for f in p["filtros"] if f["regra"] == "assinatura_exame_excluido_origem"]
        self.assertEqual(len(f), 1)
        self.assertEqual(len(f[0]["ou"]), 2)  # sem exame na assinatura OU o exame existe na origem
        self.assertEqual([x["tabela"] for x in f[0]["ou"][1]["passos"] if "tabela" in x],
                         ["PREXAMEASSINATURA", "SILANEXA"])
        self.assertTrue(p["opcoes"]["exame_item_assinatura"]["complementa"])


if __name__ == "__main__":
    unittest.main()
