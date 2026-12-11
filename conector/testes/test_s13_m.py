"""S13-M: marcação de horário (REPACAGD) cuja agenda tem o NOME vazio na origem, com os TIPOS que o leitor entrega.

O leitor real (sante_conector/leitor.py) entrega todo texto como `bytes` crus (CAST para CHARACTER SET OCTETS); o
NOME da REPACAGD é VARCHAR(40) e o CRM é INTEGER (mapa/colunas.tsv). A condição
`~NOME>REAGENDA.NOME>NOME?vazio=ausente` só reconhecia o vazio em `str`: com `b""` dava falsa, a agenda "Agenda não
identificada na origem" não era criada e o horário recriado caía em restricao_destino_1048 (agenda_servico_id nulo),
4 linhas na exec 104. Os testes da S11-B passavam `str` e não viam isso.
"""
import datetime
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:  # pragma: no cover - rodado de dentro de testes/
    import test_cpe_c4_resultado as C4

D = datetime.date


def _cm():
    dados = {"REPACAGD": (["ID"], []), "REAGENDA": (["NOME", "CRM", "duracao_horario_minutos"], []),
             "REPACAGI": (["NOME", "CRM", "DATA", "HORA", "SITUACAO"], [])}
    cm = C4._mk(dados, {}, chaves={"REAGENDA": ["NOME", "CRM"], "REPACAGI": ["NOME", "CRM", "DATA", "HORA"]})
    cm.deparas = {}
    return cm


def _valores_plano_real(cm, p, **linha):
    """`_valores` com o plano REAL (duas_fases da REPACAGD incluída), como o motor chama."""
    lin = C4._linha(p, **linha)
    cm.info = {dt: {c["destino"]: (False, C4._tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
               for dt in p["destinos"]}
    vals, _, pend, _, _ = cm._valores(p, lin, "k1")
    return {dt: (dict(x[0][1]) if x else None) for dt, x in (vals or {}).items()}, [x[0] for x in pend]


class AgendaDeNomeVazioComTiposDoLeitor(unittest.TestCase):
    def test_condicao_reconhece_o_vazio_em_bytes(self):
        cm = _cm()
        se = C4._plano("REPACAGD")["opcoes"]["agenda_servico"]["se"]
        for vazio in (b"", b"   ", bytearray(b" "), "", "  ", None):
            self.assertTrue(cm._cond({"NOME": vazio}, se, []), repr(vazio))
        sem = dict(se, vazio_ausente=False)
        self.assertFalse(cm._cond({"NOME": b""}, sem, []))  # sem a marca: como antes (a chave vazia não vale)

    def test_agenda_recriada_com_nome_em_bytes_e_crm_inteiro(self):
        cm = _cm()
        p = C4._plano("REPACAGD")
        self.assertEqual(p.get("duas_fases"), {"REPACAGD"})
        v, pend = _valores_plano_real(cm, p, ID=9, NOME=b"", CRM=1, DATA=D(2021, 6, 1), HORA=b"09:30")
        ag = v.get("agenda_servico")
        self.assertIsNotNone(ag)
        self.assertEqual(ag["nome"], "Agenda não identificada na origem")
        self.assertEqual(str(ag["ativo"]), "0")
        self.assertIn("valor_presumido", pend)
        self.assertIsNotNone(v.get("horario_agenda"))

    def test_nome_preenchido_em_bytes_nao_recria_pela_presuncao(self):
        cm = _cm()
        p = C4._plano("REPACAGD")
        v, _ = _valores_plano_real(cm, p, ID=9, NOME=b"CLINICA X", CRM=1, DATA=D(2021, 6, 1), HORA=b"09:30")
        self.assertTrue(v["agenda_servico"]["nome"].startswith("Agenda excluída na origem - "))


if __name__ == "__main__":
    unittest.main()
