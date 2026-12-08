"""CPE-D5 (08/12/2026), corrigido pela CPE-D7: código repetido na mesma edição do espelho.

- A linha de valor SEM TIPO (lista de referência do hospital: a fonte declara um único campo de preço, sem condição) cujo
  valor é igual ao preço de fábrica da linha COM TIPO na MESMA data é redundante (coberta) e o valor é lido como preço de
  fábrica; em data diferente, ou valor diferente, continua `codigo_repetido_preco_divergente`.
- Duas linhas com tipo nunca casam um preço com outro tipo: fábrica = x contra (fábrica = y, consumidor = x) é divergente.
- A decisão é simétrica (não depende da ordem de leitura) e a mantida recebe o tipo que só a repetida compatível informa.
- A conferência da edição já semeada (`_divergentes_do_espelho`) compara tipo a tipo, com a interpretação provada acima.
Pela função de validação da edição (semente_espelho._validar), sobre linhas sintéticas, e pela leitura da fonte
(`_ler_fonte`, que marca a data e o leiaute sem tipo pela declaração)."""
import datetime
import unittest

from sante_conector import semente_espelho as se

D1, D2 = datetime.date(2024, 3, 1), datetime.date(2024, 4, 1)


def _t(ko, f, c, d=D1):
    return ("TBVLRMEM", ko, {"codigo": "X", "preco_fabrica": f, "preco_maximo_consumidor": c, "_data": d})


def _s(ko, v, d=D1):
    return ("FCREFUND", ko, {"codigo": "X", "preco_fabrica": None, "preco_maximo_consumidor": v, "_data": d,
                             "_sem_tipo": True})


class Lic:
    class LinhaInvalida(Exception):
        pass
    NORMALIZAR = {"t_d5": lambda r: {"_chave": r["codigo"], "codigo": r["codigo"], "preco_fabrica": r["preco_fabrica"],
                                     "preco_maximo_consumidor": r["preco_maximo_consumidor"]}}


def _validar(linhas):
    return se._validar(Lic, "t_d5", linhas)


class PrecoRepetido(unittest.TestCase):
    def test_valor_sem_tipo_igual_ao_de_fabrica_na_mesma_data_e_redundante(self):
        for linhas in ([_t("1", "10.5", None), _s("2", "10.50")], [_s("2", "10.50"), _t("1", "10.5", None)]):
            val, rec, donos, por_linha, precos = _validar(linhas)
            self.assertEqual(por_linha, [])
            self.assertEqual(rec.get("codigo_repetido"), 1)
            self.assertEqual(sorted(donos["X"]), [("FCREFUND", "2"), ("TBVLRMEM", "1")])
            self.assertEqual(se._precos(val[0]), (10.5, None))  # fica a com tipo, nas duas ordens
            self.assertEqual(precos[("FCREFUND", "2")][1], (10.5, None))  # o valor sem tipo lido como fábrica

    def test_valor_sem_tipo_em_outra_data_e_divergente(self):
        for linhas in ([_t("1", "10.5", None, D1), _s("2", "10.5", D2)], [_s("2", "10.5", D2), _t("1", "10.5", None, D1)]):
            _, rec, _, por_linha, _ = _validar(linhas)
            self.assertEqual(rec.get(se.REPETIDO_DIVERGENTE), 1)
            self.assertEqual(len(por_linha), 1)

    def test_preco_diferente_continua_divergente(self):
        _, _, _, por_linha, _ = _validar([_t("1", "10.5", None), _s("2", "11")])
        self.assertEqual(por_linha, [("FCREFUND", "2", se.REPETIDO_DIVERGENTE)])

    def test_duas_com_tipo_nunca_casam_tipos_diferentes(self):
        # achado do revisor: só fábrica = x contra fábrica = y e consumidor = x era 'redundante'
        for linhas in ([_t("1", "2.0", "3.0"), _t("2", "3.0", None)], [_t("2", "3.0", None), _t("1", "2.0", "3.0")]):
            _, rec, _, por_linha, _ = _validar(linhas)
            self.assertEqual(rec.get(se.REPETIDO_DIVERGENTE), 1, linhas)
        _, rec, _, _, _ = _validar([_t("1", "2.0", "3.0"), _t("2", None, "2.0")])
        self.assertEqual(rec.get(se.REPETIDO_DIVERGENTE), 1)

    def test_compativel_junta_os_tipos_nas_duas_ordens(self):
        for linhas in ([_t("1", "10", None), _t("2", None, "12")], [_t("2", None, "12"), _t("1", "10", None)]):
            val, rec, _, por_linha, _ = _validar(linhas)
            self.assertEqual((por_linha, se._precos(val[0])), ([], (10.0, 12.0)))

    def test_contido_e_tipo_a_tipo(self):
        self.assertFalse(se._contido((1.0, 2.0), (2.0, 1.0)))
        self.assertFalse(se._contido((None, 2.0), (2.0, 3.0)))
        self.assertTrue(se._contido((2.0, None), (2.0, 3.0)))

    def test_espelho_ja_semeado_nao_aceita_valor_de_outro_tipo_sem_prova(self):
        class Cur:
            def execute(self, *_a):
                pass

            def fetchall(self):
                return [("X", 10.5, 12.0)]
        donos = {"X": [("TBVLRMEM", "9")]}
        # atualização com valor único igual ao preço de fábrica gravado, sem a linha com tipo da mesma data: divergente
        self.assertEqual(se._divergentes_do_espelho(Cur(), "c", "e", donos, {("TBVLRMEM", "9"): ("X", (None, 10.5))}),
                         {("TBVLRMEM", "9")})
        # com a interpretação provada em _validar (mesma data): coberta
        self.assertEqual(se._divergentes_do_espelho(Cur(), "c", "e", donos, {("TBVLRMEM", "9"): ("X", (10.5, None))}),
                         set())

    def test_leitura_marca_data_e_leiaute_sem_tipo(self):
        self.assertTrue(se._sem_tipo({"preco_maximo_consumidor": "VALOR", "codigo": "COD"}))
        self.assertFalse(se._sem_tipo({"preco_fabrica": "VALOR;se:PFB=T", "preco_maximo_consumidor": "VALOR;se:PFB=F,"}))
        self.assertFalse(se._sem_tipo({"preco_fabrica": "A", "preco_maximo_consumidor": "B"}))

        class Lt:
            def ler_tudo(self, _tab, colunas=None):
                return ["COD", "VALOR", "DATA", "ID"], iter([("X", 5, D1, 1)])
        campos = {"codigo": "COD", "preco_maximo_consumidor": "VALOR", "#edicao": "DATA", "#vigencia": "DATA"}
        out = se._ler_fonte(Lt(), "FCREFUND", [("c", campos, {}, ["ID"])], None)
        (_vig, ls), = out["c"].values()
        self.assertEqual((ls[0][2]["_data"], ls[0][2].get("_sem_tipo")), (D1, True))


if __name__ == "__main__":
    unittest.main()
