"""CPE-C2 (08/12/2026): grupos pequenos de recusa 1048/1366 do ensaio_pc14, pelo COMPORTAMENTO do motor de colunas
(`_valores` sobre o plano real do mapa). Sem banco, só dados falsos.
- PRITEMRECEITA: posologia ou quantidade vazia entra com o texto presumido visível (valor_presumido), nunca recusa;
- PRITEMRECEITA.OBSERVACAO: BLOB binário com texto CP1252 (texto_em_blob) vira texto, nunca bytes crus (1366);
- SIWSLANCETQTA: o laboratório de apoio da etiqueta vem da interface do pedido (SILANEXA.ID_SITPEQV)."""
import unittest

from sante_conector import carga_mapa, mapa, sentinela
try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import motor, gravada
except ImportError:
    from _motor_recusas_falso import motor, gravada

PRESUMIDO = "Não informada na receita de origem"


def _plano(tab):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {tab})}[tab]


def _rodar(cm, p, dt, linha, so=None):
    cols = [c for c in p["colunas"][dt] if so is None or c["destino"] in so]
    cm.info = {dt: {c["destino"]: (True, "bigint" if c["destino"].endswith("_id") else "varchar", None, False, None)
                    for c in cols}}
    q = dict(p, destinos=[dt], colunas={dt: cols}, opcoes={dt: {}}, duas_fases=set())
    vals, _, pend, recusa, _ = cm._valores(q, linha, "1")
    return (dict(vals[dt][0][1]) if vals and vals.get(dt) else {}), [x[0] for x in pend], recusa


class ReceitaItem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = _plano("PRITEMRECEITA")

    def _linha(self, **k):
        base = {"POSOLOGIA": "1 comprimido de 8/8 h", "QUANTIDADE": "1 caixa", "OBSERVACAO": None}
        base.update(k)
        return base

    def test_concorrentes_presumidas(self):
        for dc in ("posologia", "quantidade_descricao"):
            cs = [c["coluna"] for c in self.p["colunas"]["receita_medica_item"] if c["destino"] == dc]
            self.assertEqual(cs[1:], ["=~" + PRESUMIDO], dc)

    def test_vazia_entra_presumida_e_visivel(self):
        so = {"posologia", "quantidade_descricao"}
        v, pend, rec = _rodar(motor(), self.p, "receita_medica_item", self._linha(QUANTIDADE="  ", POSOLOGIA=None), so)
        self.assertIsNone(rec)
        self.assertEqual((v.get("posologia"), v.get("quantidade_descricao")), (PRESUMIDO, PRESUMIDO))
        self.assertIn("valor_presumido", pend)

    def test_preenchida_segue_a_da_origem_sem_pendencia(self):
        so = {"posologia", "quantidade_descricao"}
        v, pend, rec = _rodar(motor(), self.p, "receita_medica_item", self._linha(), so)
        self.assertIsNone(rec)
        self.assertEqual((v.get("posologia"), v.get("quantidade_descricao")), ("1 comprimido de 8/8 h", "1 caixa"))
        self.assertNotIn("valor_presumido", pend)

    def test_observacao_blob_binario_vira_texto(self):
        obs = [c for c in self.p["colunas"]["receita_medica_item"] if c["destino"] == "observacao"]
        self.assertEqual([c["regra"] for c in obs], ["texto_em_blob"])
        cm = motor()
        cm.subtipo = {"OBSERVACAO": 0}  # o dicionário vivo diz BLOB binário (SUB_TYPE 0), como na origem
        crus = "Tomar após o almoço; não mastigar".encode("cp1252")
        v, _, rec = _rodar(cm, self.p, "receita_medica_item", self._linha(OBSERVACAO=crus), {"observacao"})
        self.assertIsNone(rec)
        self.assertEqual(v.get("observacao"), "Tomar após o almoço; não mastigar")
        self.assertEqual(sentinela.regra_efetiva("texto_em_blob", 0), "texto_em_blob")
        self.assertEqual(sentinela.aplicar("texto_em_blob", b"  "), (None, None))
        # CPE-C6: o byte de controle sai e o texto fica, com a pendência baixa; byte nulo em mais de 10% é binário
        for cru, txt in ((b"a\x01b", "ab"), (b"a\x1bb", "ab"), (b"\x7f", None),
                         (b"observa\x00\xe7\xe3o longa do item", "observação longa do item")):
            self.assertEqual(sentinela.aplicar("texto_em_blob", cru), (txt, "texto_controle_removido"), cru)
        for cru in (b"abc\x00def", b"\x00\x00\x01\x02PK"):
            self.assertEqual(sentinela.aplicar("texto_em_blob", cru), (None, "valor_fora_do_dominio"), cru)
        self.assertEqual(sentinela.aplicar("texto_em_blob", b"linha 1\r\n\tlinha 2\n"), ("linha 1\r\n\tlinha 2\n", None))
        self.assertEqual(sentinela.regra_efetiva("texto_longo", 0), "blob")  # o texto_longo segue como era


class EtiquetaApoio(unittest.TestCase):
    def test_laboratorio_pela_interface_do_pedido(self):
        p = _plano("SIWSLANCETQTA")
        cm = motor(dados={"SILANEXA": (["ID", "ID_SITPEQV"], [(10, 6), (11, None)])},
                   existente={"SITPEQV": {"6/laboratorio_apoio": gravada(1), "6": gravada(7)}})
        so = {"laboratorio_apoio_id"}
        v, _, rec = _rodar(cm, p, "etiqueta_amostra_apoio", {"ID_SILANEXA": 10}, so)
        self.assertIsNone(rec)
        self.assertEqual(v.get("laboratorio_apoio_id"), 1)  # o laboratório, não a interface (7)
        v, _, _ = _rodar(cm, p, "etiqueta_amostra_apoio", {"ID_SILANEXA": 11}, so)
        self.assertIsNone(v.get("laboratorio_apoio_id"))  # pedido sem interface: nulo, a restrição recusa visível


if __name__ == "__main__":
    unittest.main()
