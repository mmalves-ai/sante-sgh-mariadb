"""CPE-C3 (08/12/2026): grupos pequenos de recusa 1048 do ensaio_pc14, pelo COMPORTAMENTO do motor de colunas
(`_valores` sobre o plano real do mapa). Sem banco, só dados falsos.
- PRPRESC_PRPROTGERAL: a aplicação do protocolo 0 (o pai nunca existiu) fecha como lixo, nunca 1048 em silêncio;
- REUNIFIC: regra de impressão de um modelo que nunca existiu na origem fecha como lixo;
- RESEGUR: titular de um atendimento que nunca existiu na origem (o REG é a única ligação) fecha como lixo;
- FCCTAEXT: tipo de conta em branco entra presumido (externa), visível pela pendência valor_presumido."""
import unittest

from sante_conector import carga, carga_mapa, mapa
try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import motor, gravada
except ImportError:
    from _motor_recusas_falso import motor, gravada

LIXO = (carga.DESCARTADA_LIXO, "baixa")


def _plano(tab):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {tab})}[tab]


def _rodar(cm, p, dt, linha, so=None):
    cols = [c for c in p["colunas"][dt] if so is None or c["destino"] in so]
    cm.info = {dt: {c["destino"]: (False, "bigint" if c["destino"].endswith("_id") else "varchar", None, False, None)
                    for c in cols}}  # NOT NULL, como no destino
    q = dict(p, destinos=[dt], colunas={dt: cols}, opcoes={dt: {}}, duas_fases=set())
    vals, _, pend, recusa, _ = cm._valores(q, linha, "1")
    return (dict(vals[dt][0][1]) if vals and vals.get(dt) else {}), [x[0] for x in pend], recusa


def _rec(r):
    return None if r is None else tuple(r)[:2]


class ProtocoloZero(unittest.TestCase):
    def test_protocolo_zero_e_lixo_e_o_existente_liga(self):
        p = _plano("PRPRESC_PRPROTGERAL")
        dt, so = "prescricao_protocolo_aplicado", {"protocolo_prescricao_id"}
        cm = motor(existente={"PRPROTGERAL": {"9": gravada(3)}})
        _, _, rec = _rodar(cm, p, dt, {"ID_PRPRESC": 5, "ID_PROTGERAL": 0}, so)
        self.assertEqual(_rec(rec), LIXO)
        _, _, rec = _rodar(cm, p, dt, {"ID_PRPRESC": 5, "ID_PROTGERAL": 77}, so)
        self.assertEqual(_rec(rec), LIXO)  # pai ausente (já era lixo)
        v, _, rec = _rodar(cm, p, dt, {"ID_PRPRESC": 5, "ID_PROTGERAL": 9}, so)
        self.assertIsNone(rec)
        self.assertEqual(v.get("protocolo_prescricao_id"), 3)


class PaiQueNuncaExistiu(unittest.TestCase):
    def test_regra_de_ficha_sem_modelo_e_lixo(self):
        p = _plano("REUNIFIC")
        cm = motor(existente={"REMODFIC": {"5|T": gravada(2)}})
        so = {"modelo_ficha_impressa_id"}
        _, _, rec = _rodar(cm, p, "regra_impressao_ficha", {"COD": 900, "UNID": 1, "GRAFICA": "T"}, so)
        self.assertEqual(_rec(rec), LIXO)
        v, _, rec = _rodar(cm, p, "regra_impressao_ficha", {"COD": 5, "UNID": 1, "GRAFICA": "T"}, so)
        self.assertIsNone(rec)
        self.assertEqual(v.get("modelo_ficha_impressa_id"), 2)

    def test_titular_sem_atendimento_e_lixo(self):
        p = _plano("RESEGUR")
        cm = motor(existente={"RECADATE": {"100/cobertura_paciente": gravada(4)}})
        _, _, rec = _rodar(cm, p, "titular_cobertura", {"REG": 7}, {"cobertura_paciente_id"})
        self.assertEqual(_rec(rec), LIXO)


class TipoContaPresumido(unittest.TestCase):
    def test_tipo_em_branco_entra_externa_visivel(self):
        p = _plano("FCCTAEXT")
        cm = motor(todas=lambda sql, *a: [(8,)] if "tipo_conta" in sql else [])
        cm._cod = {}
        so = {"tipo_conta_id", "natureza"}
        v, pend, rec = _rodar(cm, p, "conta_hospitalar", {"TIPO_CTA": " "}, so)
        self.assertIsNone(rec)
        self.assertEqual((v.get("tipo_conta_id"), v.get("natureza")), (8, "externo"))
        self.assertIn("valor_presumido", pend)
        v, pend, rec = _rodar(cm, p, "conta_hospitalar", {"TIPO_CTA": "I"}, so)
        self.assertEqual(v.get("natureza"), "internacao")
        self.assertNotIn("valor_presumido", pend)


if __name__ == "__main__":
    unittest.main()
