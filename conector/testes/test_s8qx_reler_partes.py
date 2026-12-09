"""S8-QX: a releitura do registro adotado (`CargaMapa._rl_reler`) com o estado da origem da tabela grande em partes.

A exec 90 (Sincronizar da PRCHKGERAL, 6,28 M linhas) caiu aos 2,03 M com TypeError em `ko in o`: depois da poda X-1,
`origem[ent]` da tabela em curso é `paralelo.CompactoPartes`, que não tem `in`. O resumo relido tem de valer no estado
(`abrir` da conciliação), sem derrubar o gravador, e o dict comum segue como antes."""
import hashlib
import unittest

from sante_conector import paralelo
from sante_conector.carga_mapa import CargaMapa, canon


class _Cursor:
    def __init__(self, linhas):
        self.linhas, self._r = linhas, []

    def execute(self, sql, args=None):
        self._r = [(i,) + self.linhas[i] for i in args]

    def fetchall(self):
        return self._r


class _Cm:
    def __init__(self, origem):
        self.origem, self.existente = origem, {}


def _rec(ko, j=0):
    reg = [("t", ko, "horario_administracao", 7, None, b"x" * 32, None)]
    return {"reg": reg, "reler": [("horario_administracao", 7, ("previsto_em",), "PRCHKGERAL", ko,
                                   "horario_administracao", ko, j)]}


HD = hashlib.sha256("|".join(canon(x) for x in ("2024-01-01 08:00:00",)).encode()).hexdigest()


class RelerComEstadoEmPartes(unittest.TestCase):
    def test_partes_nao_derruba_e_o_relido_vale_no_abrir(self):
        partes = paralelo.CompactoPartes({"1": "antigo-1"})
        partes.despejar()  # a parte anterior (já gravada) vai ao Compacto
        partes["2"] = "antigo-2"  # chave do lote em curso
        cm = _Cm({"horario_administracao": partes})
        rec = _rec("2")
        CargaMapa._rl_reler(cm, _Cursor({7: ("2024-01-01 08:00:00",)}), [rec])
        self.assertEqual(rec["reg"][0][5].hex(), HD)
        tudo = partes.abrir()
        self.assertEqual(tudo["2"], HD)
        self.assertEqual(tudo["1"], "antigo-1")

    def test_partes_chave_fora_do_lote_nao_entra(self):
        partes = paralelo.CompactoPartes({})
        cm = _Cm({"horario_administracao": partes})
        CargaMapa._rl_reler(cm, _Cursor({7: ("2024-01-01 08:00:00",)}), [_rec("9")])
        self.assertNotIn("9", partes.abrir())

    def test_dict_comum_como_antes(self):
        o = {"2": "antigo"}
        CargaMapa._rl_reler(_Cm({"horario_administracao": o}), _Cursor({7: ("2024-01-01 08:00:00",)}), [_rec("2")])
        self.assertEqual(o["2"], HD)

    def test_compacto_inteiro_nao_derruba(self):
        c = paralelo.Compacto({"2": "antigo"})
        CargaMapa._rl_reler(_Cm({"horario_administracao": c}), _Cursor({7: ("2024-01-01 08:00:00",)}), [_rec("2")])
        self.assertEqual(c.abrir()["2"], "antigo")


if __name__ == "__main__":
    unittest.main()
