"""PAR-D (08/12/2026): conta externa.
1. Valor total em ponto flutuante com mais casas que a coluna DECIMAL(15,2): o motor arredonda como o MariaDB grava
   (metade para longe do zero), e o resumo da origem bate com o relido; antes, 47 contas viravam `edicao_no_destino` e
   `conflito_origem_venceu` a cada Sincronizar (diferença de 0,0001 a 0,0004). O conflito sem coluna diferente não
   é registrado.
2. Situação A da origem (191.648 contas, tratada como S pelo PSQL de lançamento) entra como fechada.
Pelo motor (_valores), sobre linha falsa da conta externa."""
import decimal
import unittest

from sante_conector import carga_mapa, mapa, sincronizar
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

D = decimal.Decimal


class _Linha(dict):
    def __missing__(self, k):
        return None


class ContaValorESituacao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = dict({x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"FCCTAEXT"})}["FCCTAEXT"])
        p["colunas"] = {"conta_hospitalar": [c for c in p["colunas"]["conta_hospitalar"]
                                             if c["destino"] in ("valor_total", "situacao")]}
        p["destinos"] = ["conta_hospitalar"]
        cls.p = p

    def _conta(self, total, fechada="S"):
        cm = motor({})
        cm._estab = 1
        cm.info = {"conta_hospitalar": {"id": (False, "bigint", None, False, None),
                                        "valor_total": (True, "decimal", None, False, 2),
                                        "situacao": (False, "varchar", None, True, None)}}
        r = cm._valores(self.p, _Linha(ID=7, TIPO_CTA="I", TOTAL_CONTA=total, FECHADA=fechada), "7")
        vals = {k: v for _, d in r[0]["conta_hospitalar"] for k, v in d.items()}
        return vals, r[1]["conta_hospitalar"], {(x[0], x[1]) for x in r[2]}

    def test_valor_com_quatro_casas_vai_na_escala_da_coluna(self):
        for total, esperado in ((1234.5601, "1234.56"), (8765.4349, "8765.43"), (10.125, "10.13"),
                                (-3.335, "-3.34"), (99.5, "99.5")):
            v, campos, _ = self._conta(total)
            self.assertEqual(v["valor_total"], D(esperado), total)
            # o resumo é o do valor que o banco devolve na releitura (canon igual dos dois lados)
            self.assertEqual(carga_mapa.canon(v["valor_total"]), carga_mapa.canon(D(esperado)))

    def test_situacao_a_entra_fechada(self):
        for cod, sit in (("A", "fechada"), ("S", "fechada"), ("N", "aberta")):
            v, _, pend = self._conta(1.0, cod)
            self.assertEqual(v["situacao"], sit, cod)
            self.assertFalse([p for p in pend if p[0] == "valor_fora_do_dominio"], cod)

    def test_situacao_desconhecida_segue_visivel(self):
        _, _, pend = self._conta(1.0, "F")
        self.assertIn("valor_fora_do_dominio", {p[0] for p in pend})


class _CmConflito:
    def __init__(self, antes):
        self.existente = {"FCCTAEXT": {"k": (5, None, b"guardado")}}
        self._estado = {("conta_hospitalar", "k"): b"atual"}
        self.antes = antes
        self.pend = []
        self.gravou = False

    def _todas(self, sql, args):
        return [self.antes]

    def _c(self):
        self.gravou = True
        raise AssertionError("não deveria gravar conflito")

    def _pendencia(self, *a):
        self.pend.append(a)


class ConflitoSemColunaDiferente(unittest.TestCase):
    def test_resumo_diferente_mas_colunas_iguais_nao_e_conflito(self):
        cm = _CmConflito((D("1234.56"), "x"))
        self.assertFalse(sincronizar.conflito(cm, "FCCTAEXT", "k", "conta_hospitalar", 5, None,
                                              {"valor_total": D("1234.56"), "observacao": "x"}))
        self.assertEqual(cm.pend, [])
        self.assertFalse(cm.gravou)


if __name__ == "__main__":
    unittest.main()
