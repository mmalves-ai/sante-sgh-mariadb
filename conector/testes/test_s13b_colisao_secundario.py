"""S13-B (11/12/2026): código da unidade de dose (secundário `opcional` unidade_medida da unidade de prescrição) que só
difere pela caixa ('M' Metro e 'm' Mês na mesma origem, numa coluna sem caixa no destino). Antes, as duas linhas eram
recusadas por inteiro (codigo_colisao_caixa). Agora a unidade de prescrição de cada uma grava; o secundário grava só na
variante igual, com a mesma caixa, ao código que já existe no destino (a da tabela de unidades, carregada antes), e a
outra não adota nem cria a unidade de dose, com o aviso médio. Pelo COMPORTAMENTO do motor (`_colisoes` e `_valores`
reais sobre o plano real do mapa). Só dados falsos."""
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

T = "TBUNIDADEMEDIDA"


def _plano(t):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {t})}[t]


def _tipo(d):
    return "bigint" if d.endswith("_id") else "varchar"


class ColisaoNoSecundarioOpcional(unittest.TestCase):
    def _rodar(self, existentes):
        p = _plano(T)
        self.assertEqual(p["destinos"][0], "unidade_prescricao")
        self.assertTrue((p["opcoes"].get("unidade_medida") or {}).get("opcional"))
        linhas = {"4": {"ID": 4, "SIGLA_API": "M", "SIMBOLO": "m", "NOME": "Metro", "SITUACAO": "A"},
                  "35": {"ID": 35, "SIGLA_API": "m", "SIMBOLO": "m", "NOME": "Mes", "SITUACAO": "A"},
                  "7": {"ID": 7, "SIGLA_API": "ML", "SIMBOLO": "ml", "NOME": "Mililitro", "SITUACAO": "A"}}
        consultas = []

        def todas(sql, args=()):
            consultas.append(sql)
            if "information_schema.STATISTICS" in sql:
                return [("uq_codigo", "codigo")] if args == ("unidade_medida",) else []
            if "information_schema.COLUMNS" in sql:
                return [("codigo", "utf8mb4_unicode_ci")]
            if sql.startswith("SELECT `codigo` FROM `unidade_medida`"):
                # colação sem caixa: o IN acha as duas variantes na mesma linha do destino
                return [(c,) for c in existentes if c.casefold() in {a.casefold() for a in args}]
            return []

        cm = motor(dados={T: (["ID"], [])}, todas=todas)
        cm._cod, cm.seq, cm._estab, cm._unico, cm.deparas = {}, {}, 1, {}, {}
        cm.info = {dt: {c["destino"]: (True, _tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
                   for dt in p["destinos"]}
        cm._linhas_mapa = lambda _p: iter([(dict(dict.fromkeys(p["lidas"]), **v), k) for k, v in linhas.items()])
        colide = cm._colisoes(p)
        r = {}
        for k, v in linhas.items():
            vals, _, pend, rec, _ = cm._valores(dict(p, duas_fases=set()), dict(dict.fromkeys(p["lidas"]), **v), k)
            r[k] = ({dt: bool(x) for dt, x in (vals or {}).items()}, [x[0] for x in pend], rec)
        return colide, r

    def test_so_a_variante_igual_ao_destino_adota_a_outra_fica_sem_dose(self):
        colide, r = self._rodar(existentes=["M"])
        self.assertEqual(colide, set())  # nenhuma linha recusada pela colisão do secundário
        for k in ("4", "35", "7"):
            self.assertIsNone(r[k][2], k)
            self.assertTrue(r[k][0]["unidade_prescricao"], k)
        self.assertTrue(r["4"][0]["unidade_medida"])          # Metro: 'M' igual ao existente, adota
        self.assertNotIn("codigo_colisao_caixa", r["4"][1])
        self.assertFalse(r["35"][0]["unidade_medida"])        # Mês: não adota o Metro nem cria
        self.assertIn("codigo_colisao_caixa", r["35"][1])
        self.assertTrue(r["7"][0]["unidade_medida"])          # sem colisão: segue como antes
        self.assertNotIn("codigo_colisao_caixa", r["7"][1])

    def test_nenhuma_igual_no_destino_nenhuma_grava_o_secundario(self):
        colide, r = self._rodar(existentes=[])
        self.assertEqual(colide, set())
        for k in ("4", "35"):
            self.assertIsNone(r[k][2], k)
            self.assertTrue(r[k][0]["unidade_prescricao"], k)
            self.assertFalse(r[k][0]["unidade_medida"], k)
            self.assertIn("codigo_colisao_caixa", r[k][1])

    def test_colisao_no_principal_segue_recusando_a_linha(self):
        cm = motor(dados={"X": (["ID"], [])}, todas=lambda sql, a=(): (
            [("uq", "codigo")] if "STATISTICS" in sql else [("codigo", "utf8mb4_unicode_ci")]))
        p = {"tabela": "X", "chave": ["ID"], "destinos": ["d"], "opcoes": {},
             "colunas": {"d": [{"coluna": "COD", "destino": "codigo", "regra": "codigo_char"}]}}
        cm._linhas_mapa = lambda _p: iter([({"ID": 1, "COD": "A"}, "1"), ({"ID": 2, "COD": "a"}, "2")])
        self.assertEqual(cm._colisoes(p), {"1", "2"})


if __name__ == "__main__":
    unittest.main()
