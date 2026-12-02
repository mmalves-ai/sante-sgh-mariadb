"""Rodada U (U-e1, 01/12/2026): sobra do ensaio 9 pelo motor sobre linha falsa.
- RICTRLOC (526 recusas 1048 acomodacao_id): o par bloco+quarto ausente da RIACOMOD tem o leito em RILEITOS; o quarto
  vem do que o leito gravou (quarto implícito da RILEITOS), concorrente depois da RIACOMOD.
- CCCADCIR (655 ck_ato_cirurgico_sala): o texto da origem chega em bytes (CAST ... OCTETS) e o `se:COL<=[..]` da
  entrada na sala comparava str(b'0930'): sempre FORA, a entrada virava a incisão e a saída (fim da anestesia antes
  da incisão, 652 linhas) ficava antes dela. O teste usa bytes, como o leitor real; depende da correção do motor
  (_comparar e comparar_pai decodificam bytes), proposta ao orquestrador."""
import datetime
import unittest

from sante_conector import carga_mapa, mapa
from testes.test_l1_prescricao import _Falso
from testes.test_l3c_cauda import _Linha, _Motor


class _Leitor:
    def __init__(self, linhas):
        self.linhas = linhas

    def tabelas(self):
        return ["CCCADCIR"]

    def ler_tudo(self, tab, colunas):
        return colunas, [tuple(r.get(c) for c in colunas) for r in self.linhas]


class _MotorOrigem(_Falso):
    _estab = 1

    def _info(self, dt):
        return {"origem": (False, "varchar", None, True, None)} | {
            c["destino"]: (True, "datetime", None, False, None) for c in self.p["colunas"][dt]}

    def _referencia_chave(self, t, chave, nome, tab, k):
        return 1000, None, None


def _motor_bytes():
    return carga_mapa._comparar(b"0930", "<=", "1000")


class CaudaUe1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {"RICTRLOC", "CCCADCIR"})}

    def test_ocupacao_sem_quarto_na_riacomod_usa_o_quarto_do_leito(self):
        p = self.plano["RICTRLOC"]
        cs = [c for c in p["colunas"]["ocupacao_leito"] if c["destino"] == "acomodacao_id"]
        self.assertEqual(len(cs), 2)
        linha = _Linha({c["coluna"]: None for x in p["colunas"].values() for c in x if c.get("coluna")})
        linha.update(REG=1, BLOCO=2, ACOMOD=3, LEITO=4, ENTRADA=datetime.date(2024, 1, 2), HORAENT="0800")
        m = _Motor(p)
        m.mundo = {("RIACOMOD",): None, ("RILEITOS",): 55}
        m._princ = {"RILEITOS": "leito_hospitalar"}
        m._coluna_destino = lambda dt, col, k: 77 if (dt, col) == ("leito_hospitalar", "acomodacao_id") else None  # noqa: E731
        vals, _c, pend, recusa, _a = m._valores(p, linha, "1")
        self.assertIsNone(recusa, pend)
        self.assertEqual(vals["ocupacao_leito"][0][1]["acomodacao_id"], 77)

    @unittest.skipUnless(_motor_bytes(), "aguarda a correção do motor proposta na U-e1 (bytes no comparador)")
    def test_entrada_na_sala_com_texto_em_bytes_e_a_menor(self):
        p = self.plano["CCCADCIR"]
        for ia, i, ta, h in [(b"0800", b"0930", b"0900", 8), (b"0000", b"0900", b"0000", 9), (b"1000", b"0900", b"1130", 9)]:
            linha = _Linha({c["coluna"]: None for x in p["colunas"].values() for c in x if c.get("coluna")})
            linha.update(ID=7, DATA=datetime.date(2024, 1, 2), HORA_IA=ia, HORA_I=i, HORA_TA=ta, HORA_T=b"1100")
            m = _MotorOrigem(p)
            m.chaves, m.lt, m._origem_pai, m._alt, m._alt_lista = {"CCCADCIR": ["ID"]}, _Leitor([dict(linha)]), {}, {}, {}
            vals, _c, _pend, recusa, _a = m._valores(p, linha, "7")
            a = vals["ato_cirurgico"][0][1]
            self.assertIsNone(recusa)
            self.assertEqual(a["entrada_sala_em"], datetime.datetime(2024, 1, 2, h), ia)
            self.assertGreaterEqual(a["saida_sala_em"], a["entrada_sala_em"])


if __name__ == "__main__":
    unittest.main()
