"""J-15b (05/12/2026, execução 51 do ensaio_pc14), pelo comportamento do motor e com dados falsos.
- (1) SIRES01 -> resultado_exame: 523.814 recusas ck_resultado_exame_liberacao. Medido na origem: os 523.814 resultados
  são exatamente os do exame com DATA_HORA_LIBERA_EXAME na data sentinela. A situação vinha 'liberado' pela data
  preenchida (encadeada ao exame) e liberado_em nulo (sentinela). Como a J-5 no exame: a situação segue a mesma data
  válida (regra `data_preenchida` na data encadeada do exame, no lugar de `preenchido`): sentinela -> 'digitado' (concorrente).
- (2) SIASSLAUDO_IMP_SILANEXA -> emissao_laudo_exame: 139.514 recusas FK 1452 em emissao_laudo_id. A impressão
  (SIASSLAUDO_IMPRESSAO) gravava só a trilha de auditoria: a emissão do laudo nunca existia no destino. Agora a
  impressão grava também o secundário emissao_laudo (paciente e requisição pela corrente reversa dos exames da
  emissão: na origem, 10.673 de 10.681 emissões têm exame e 0 têm exames de duas requisições), e o exame da emissão
  liga ao secundário (`ref:SIASSLAUDO_IMPRESSAO/emissao_laudo`). A emissão sem exame fica só na trilha."""
import collections
import datetime
import unittest

from sante_conector import carga_mapa, depara, mapa

TABS = {"SIRES01", "SIASSLAUDO_IMPRESSAO", "SIASSLAUDO_IMP_SILANEXA"}
ORIGEM = {  # tabela -> {chave: linha}; só o que as encadeadas leem
    "SILANEXA": {"1": {"ID": 1, "DATA_HORA_LIBERA_EXAME": datetime.datetime(1899, 12, 30), "ID_SICADATE": 50},
                 "2": {"ID": 2, "DATA_HORA_LIBERA_EXAME": datetime.datetime(2025, 3, 4, 10, 0), "ID_SICADATE": 50},
                 "3": {"ID": 3, "DATA_HORA_LIBERA_EXAME": None, "ID_SICADATE": 51}},
    "SICADATE": {"50": {"ID": 50, "ID_ATCABECATEND": 70}, "51": {"ID": 51, "ID_ATCABECATEND": 71}},
    "ATCABECATEND": {"70": {"ID": 70, "ID_RICADPAC": 700}, "71": {"ID": 71, "ID_RICADPAC": 710}},
    # emissão 900: exames 1 e 2 (mesma requisição); 901: exame 3; 902: sem exame
    "SIASSLAUDO_IMP_SILANEXA": {"10": {"ID": 10, "ID_SIASSLAUDO_IMPRESSAO": 900, "ID_SILANEXA": 1},
                                "11": {"ID": 11, "ID_SIASSLAUDO_IMPRESSAO": 900, "ID_SILANEXA": 2},
                                "12": {"ID": 12, "ID_SIASSLAUDO_IMPRESSAO": 901, "ID_SILANEXA": 3}},
}


class _Falso(carga_mapa.CargaMapa):
    """Motor sem banco: a origem dos pais vem de ORIGEM; as referências ao destino não acham id."""

    def __init__(self, p):  # noqa: D401
        self.existente, self.subtipo, self._codigos, self.info, self.p = {}, {}, {}, {}, p
        self.seq = collections.defaultdict(lambda: 1)
        self._origem_pai, self._alt, self._alt_lista, self._estab = {}, {}, {}, 1

    def _ler_pai(self, tab, colunas):
        return [(k, dict(d)) for k, d in ORIGEM.get(tab, {}).items()]

    def _carregar_existente(self, tab):
        self.existente.setdefault(tab, {})

    def _depara(self, cat):
        return depara.Depara(cat, [])

    def _info(self, dt):  # tudo anulável: a FK do pai ausente não recusa aqui
        return {"origem": (False, "varchar", None, True, None)} | {
            c["destino"]: (True, "varchar", None, False, None) for c in self.p["colunas"][dt]}


class J15b(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), TABS)}

    def _vals(self, t, linha):
        p = self.plano[t]
        base = dict.fromkeys(p["lidas"])
        base.update(linha)
        vals, _c, pend, recusa, _a = _Falso(p)._valores(p, base, str(base["ID"]))
        self.assertIsNone(recusa)
        return vals, [r for r, _ in pend]

    # (1) resultado do exame
    def _resultado(self, exame):
        vals, pend = self._vals("SIRES01", {"ID": 5, "ID_SILANEXA": exame, "DATA": datetime.date(2025, 3, 4)})
        (_s, v), = vals["resultado_exame"]
        return v, pend

    def test_liberacao_sentinela_nao_libera_o_resultado(self):
        v, pend = self._resultado(1)
        self.assertEqual(v["situacao"], "digitado")
        self.assertIsNone(v["liberado_em"])

    def test_liberacao_valida_libera_com_a_data(self):
        v, _ = self._resultado(2)
        self.assertEqual(v["situacao"], "liberado")
        self.assertEqual(str(v["liberado_em"])[:16], "2025-03-04 10:00")

    def test_sem_liberacao_fica_digitado(self):
        v, _ = self._resultado(3)
        self.assertEqual(v["situacao"], "digitado")
        self.assertIsNone(v["liberado_em"])

    # (2) emissão do laudo
    def test_plano_impressao_grava_trilha_e_emissao_e_o_exame_liga_ao_secundario(self):
        self.assertEqual(self.plano["SIASSLAUDO_IMPRESSAO"]["destinos"], ["trilha_auditoria", "emissao_laudo"])
        (c,) = [c for c in self.plano["SIASSLAUDO_IMP_SILANEXA"]["colunas"]["emissao_laudo_exame"]
                if c["destino"] == "emissao_laudo_id"]
        self.assertEqual(mapa.passos_ref(c["referencia"] if "/" in (c.get("referencia") or "") else
                                         "SIASSLAUDO_IMPRESSAO/emissao_laudo")[-1].get("destino"), "emissao_laudo")
        self.assertIn("/emissao_laudo", repr(c))
        self.assertLess(int(next(r["ordem"] for r in mapa.carregar_execucao()["tabelas"] if r["tabela"] == "SICADATE")),
                        int(next(r["ordem"] for r in mapa.carregar_execucao()["tabelas"]
                                 if r["tabela"] == "SIASSLAUDO_IMPRESSAO")))

    def _impressao(self, id_):
        return {"ID": id_, "UUID": "u-%d" % id_, "ID_TBUSERS": "X",
                "DATA_HORA_GERACAO_LAUDO": datetime.datetime(2025, 3, 4, 9, 0),
                "DATA_HORA_IMPRESSAO": datetime.datetime(2025, 3, 4, 11, 0)}

    def test_emissao_com_exames_da_mesma_requisicao_grava_a_emissao(self):
        vals, _ = self._vals("SIASSLAUDO_IMPRESSAO", self._impressao(900))
        self.assertTrue(vals.get("trilha_auditoria"))
        (_s, v), = vals["emissao_laudo"]
        self.assertEqual((v["numero"], v["codigo_autenticacao"]), ("900", "u-900"))
        self.assertEqual(str(v["emitida_em"])[:16], "2025-03-04 11:00")
        # paciente e requisição pela corrente reversa dos exames (os dois exames levam ao mesmo paciente)
        g = _Falso(self.plano["SIASSLAUDO_IMPRESSAO"])
        (cp,) = [c for c in self.plano["SIASSLAUDO_IMPRESSAO"]["colunas"]["emissao_laudo"]
                 if c["destino"] == "paciente_id"]
        _v, atual, pr = g._seguir({"ID": 900}, "ID", cp["passos"], [])
        self.assertEqual((atual, pr), (("RICADPAC", "700"), None))
        _v, atual, pr = g._seguir({"ID": 901}, "ID", cp["passos"], [])
        self.assertEqual((atual, pr), (("RICADPAC", "710"), None))

    def test_emissao_sem_exame_fica_so_na_trilha(self):
        vals, pend = self._vals("SIASSLAUDO_IMPRESSAO", self._impressao(902))
        self.assertTrue(vals.get("trilha_auditoria"))
        self.assertFalse(vals.get("emissao_laudo"))
        self.assertIn("pai_inexistente", pend)


if __name__ == "__main__":
    unittest.main()
