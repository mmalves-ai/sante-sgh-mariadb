"""S14-V (12/12/2026): texto da origem em bytes (o leitor entrega CHAR/VARCHAR como CAST OCTETS) nos testes de vazio,
sentinela e comparação do motor, e a checagem `_colide_sec` só nos secundários. Só dados falsos.

Medição pelo mapa real (colunas.tsv): os pontos que comparam o vazio só em `str` recebem valor já convertido pela regra
(texto decodificado) ou lido do destino (pymysql utf8mb4: str), nunca o cru; os passos que leem a origem crua sem
decodificar (`#data:`, `=~sentinela`, `#seq_livre:`) só são declarados sobre colunas numéricas ou de data. Este teste
trava essa invariante: se o mapa passar a declará-los sobre texto, ele falha antes da carga (como na REPACAGD da S13-M).
"""
import datetime
import re
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor

_TEXTO = ("CHAR", "VARCHAR", "BLOB")
# (passo, expressão, grupos lidos crus): no `#seq_livre:` só a coluna numerada (`_inteiro`) é crua; as do grupo passam
# por `_chave` (decodificam bytes)
_PASSOS_CRUS = (("#data:", re.compile(r"#data:([A-Z0-9_,]+)"), (1,)),
                ("=~sentinela", re.compile(r"([A-Z0-9_]+)=~sentinela"), (1,)),
                ("#seq_livre:", re.compile(r"#seq_livre:([A-Z0-9_+]+):([A-Z0-9_]+)"), (2,)))


def _textos_decl(r):
    return [v for v in r.values() if isinstance(v, str)]


class PassosCrusSoSobreNumeroOuData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = mapa.carregar_execucao()
        cls.forma = {(r["tabela"], r["coluna"]): r["forma"] for r in cls.m["colunas"]}

    def test_nenhum_passo_cru_sobre_coluna_de_texto(self):
        vistos, texto = {k: 0 for k, _, _ in _PASSOS_CRUS}, []
        for r in list(self.m["colunas_decl"]) + list(self.m["tabelas"]):
            t = r.get("tabela") or ""
            for s in _textos_decl(r):
                for k, rx, crus in _PASSOS_CRUS:
                    for mt in rx.finditer(s):
                        vistos[k] += 1
                        for col in (x for i in crus for x in re.split("[,+]", mt.group(i))):
                            f = self.forma.get((t, col))
                            if f and f.upper().startswith(_TEXTO):
                                texto.append((k, t, col, f))
        self.assertTrue(all(vistos.values()), vistos)  # a varredura acha os três passos no mapa real
        self.assertEqual(texto, [])

    def test_blob_cru_nunca_vai_a_coluna_do_destino(self):
        # a regra `blob` deixa os bytes originais (sem conversão): nenhuma coluna do destino os recebe, então o teste
        # de vazio só em `str` da mescla e das versões nunca vê bytes
        cols = [r for r in self.m["colunas_decl"] if (r.get("regra") or "").startswith("blob")]
        self.assertTrue(cols)
        self.assertEqual([(r["tabela"], r["coluna"]) for r in cols if (r.get("destino") or "").strip()], [])


class HoraEmBytesNaOrdem(unittest.TestCase):
    def test_hora_varchar_em_bytes_monta_a_data_e_hora(self):
        # FCCTAEXT `BAIXA+HOR_BAI<=ALTA+HOR_ALT`: HOR_BAI é VARCHAR(4) (bytes no leitor), BAIXA é DATE
        d = datetime.date(2024, 5, 3)
        x = carga_mapa._valor_ordem(d, {"HOR_BAI": b"0930"}, "HOR_BAI")
        self.assertEqual(x, datetime.datetime(2024, 5, 3, 9, 30))
        for vazio in (b"", b"    ", None):
            self.assertEqual(carga_mapa._valor_ordem(d, {"HOR_BAI": vazio}, "HOR_BAI"), datetime.datetime(2024, 5, 3))


def _tipo(d):
    return "bigint" if d.endswith("_id") else "varchar"


class ColideSecSoNosSecundarios(unittest.TestCase):
    T = "TBUNIDADEMEDIDA"

    def _valores(self, colide_sec):
        p = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {self.T})}[self.T]
        self.assertEqual(p["destinos"][:1], ["unidade_prescricao"])
        cm = motor(dados={self.T: (["ID"], [])}, todas=lambda sql, a=(): [])
        cm._cod, cm.seq, cm._estab, cm._unico, cm.deparas = {}, {}, 1, {}, {}
        cm.info = {dt: {c["destino"]: (True, _tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
                   for dt in p["destinos"]}
        cm._colide_sec = colide_sec
        lin = dict(dict.fromkeys(p["lidas"]), ID=35, SIGLA_API=b"m", SIMBOLO=b"m", NOME=b"Mes", SITUACAO=b"A")
        vals, _, pend, rec, _ = cm._valores(dict(p, duas_fases=set()), lin, "35")
        return {dt: bool(x) for dt, x in (vals or {}).items()}, [x[0] for x in pend], rec

    def test_estado_no_principal_nao_pula_o_principal(self):
        v, pend, rec = self._valores({"unidade_prescricao": {"35"}})
        self.assertIsNone(rec)
        self.assertTrue(v["unidade_prescricao"])
        self.assertNotIn("codigo_colisao_caixa", pend)

    def test_secundario_segue_pulado_com_o_aviso(self):
        v, pend, rec = self._valores({"unidade_medida": {"35"}})
        self.assertIsNone(rec)
        self.assertTrue(v["unidade_prescricao"])
        self.assertFalse(v["unidade_medida"])
        self.assertIn("codigo_colisao_caixa", pend)


if __name__ == "__main__":
    unittest.main()
