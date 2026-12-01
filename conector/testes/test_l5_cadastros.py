"""Rodada L (L5), cadastros e trilha de auditoria pela pré-conferência L0, pelo comportamento e com dados falsos:
a versão do histórico do procedimento com a data sentinela (única do procedimento, com o nome atual) fecha como
redundante e as demais entram na trilha; a rota vazia do ponto de integração (só chaves) fecha como lixo; o histórico
de checagem não administrado sem justificativa entra com o motivo verdadeiro "sem motivo registrado na origem", e só
ele (G5: a constante vale só no evento que o CHECK obriga a ter motivo, resolvida pelo motor sobre linha falsa)."""
import collections
import datetime
import unittest

from sante_conector import carga, carga_mapa, mapa


class _Falso(carga_mapa.CargaMapa):
    def __init__(self):  # noqa: D401 - sem banco: só a condição da linha
        self.existente = {}
        self.subtipo = {}
        self._codigos = {}


_QUANDO = datetime.datetime(2024, 3, 1, 9, 0)


class _Motor(carga_mapa.CargaMapa):
    """Motor sem banco: o destino aceita qualquer coluna do plano (o DDL fica para o teste com banco)."""

    def __init__(self, p):  # noqa: D401
        self.existente, self.subtipo, self._codigos, self.info, self.p = {}, {}, {}, {}, p
        self.seq = collections.defaultdict(lambda: 1)
        self._estab = 1  # estabelecimento único do cliente (sem banco)

    def _carregar_existente(self, tab):
        self.existente.setdefault(tab, {})

    def _info(self, dt):
        return {"origem": (False, "varchar", None, True, None)} | {
            c["destino"]: (True, "varchar", None, False, None) for c in self.p["colunas"][dt]}


def _plano(tabs):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(tabs))}


class Comportamento(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano({"HTPROCTO", "TBPROCTO", "TBENDPOINTURI", "TBIDENTIFICACAOENDPOINT", "HTCHKGERAL",
                            "PRCHKGERAL", "PREXTRATOITEM_PRCHKGERAL",
                            "TBEMPHOS", "TBEMPHOSLOGO", "TBMEDSOL", "TBUNIDADEMEDIDA"})

    def test_historico_do_procedimento_com_data_sentinela_fecha_como_redundante(self):
        (f,) = self.plano["HTPROCTO"]["filtros"]
        self.assertEqual(f["regra"], "descartada_redundante")
        self.assertEqual(carga.DESCARTADA_REDUNDANTE, "descartada_redundante")
        g = _Falso()
        for d in (datetime.datetime(1899, 12, 30), datetime.datetime(1900, 1, 1), datetime.datetime(1500, 1, 1)):
            self.assertFalse(g._cond({"DATA_HORA_HISTORICO": d}, f))  # sentinela: fora, redundante
        self.assertTrue(g._cond({"DATA_HORA_HISTORICO": datetime.datetime(2019, 5, 3, 10, 0)}, f))  # entra

    def test_rota_vazia_do_ponto_de_integracao_fecha_como_lixo(self):
        (f,) = self.plano["TBENDPOINTURI"]["filtros"]
        self.assertEqual(f["regra"], carga.DESCARTADA_LIXO)
        g = _Falso()
        self.assertFalse(g._cond({"URI": "  "}, f))
        self.assertFalse(g._cond({"URI": None}, f))
        self.assertTrue(g._cond({"URI": "/api/v1/pacientes"}, f))

    def _motivo(self, tab, **linha_extra):
        """Resolve a linha falsa pelo motor (conversor) e devolve (evento, motivo) gravados no evento do horário."""
        p = self.plano[tab]
        linha = collections.defaultdict(lambda: None)  # coluna da origem não informada = nula (o retrato lê todas)
        linha |= {c["coluna"]: None for cs in p["colunas"].values() for c in cs if c.get("coluna")
                 and not c["coluna"].startswith("=")}
        linha.update(linha_extra)
        vals, _campos, _pend, recusa, _ad = _Motor(p)._valores(p, linha, "1")
        self.assertIsNone(recusa, (tab, linha_extra))
        (_, ev), = vals["horario_administracao_evento"]
        return ev.get("evento"), ev.get("motivo")

    def test_motivo_constante_so_no_evento_que_o_check_obriga(self):
        """G5 (R2-3): o motivo "sem motivo registrado" só onde o CHECK exige (não administrado, reaprazamento)."""
        sem = "sem motivo registrado na origem"
        for tab, sit in (("HTCHKGERAL", "ID_PRSITUACAOCHECAGEM"), ("PREXTRATOITEM_PRCHKGERAL", "ID_PRSITUACAOCHECAGEM")):
            self.assertEqual(self._motivo(tab, **{sit: "N"}), ("nao_administrado", sem), tab)
            for s, ev in (("A", "checagem"), ("S", "suspensao")):
                self.assertEqual(self._motivo(tab, **{sit: s}), (ev, None), (tab, s))  # sem motivo constante
        self.assertEqual(self._motivo("HTCHKGERAL", ID_PRSITUACAOCHECAGEM="N", JUSTIFICATIVA_SITUACAO_CHECAGEM="Recusou"),
                         ("nao_administrado", "Recusou"))  # a justificativa da origem vem antes
        self.assertEqual(self._motivo("PRCHKGERAL", SITUACAO_CHECAGEM="N", DATA_HORA_SITUACAO_CHECAGEM=_QUANDO),
                         ("nao_administrado", "sem motivo próprio na origem (ver a justificativa do horário)"))
        self.assertEqual(self._motivo("PRCHKGERAL", SITUACAO_CHECAGEM="A", DATA_HORA_SITUACAO_CHECAGEM=_QUANDO),
                         ("checagem", None))
        self.assertEqual(self._motivo("PRCHKGERAL", SITUACAO_CHECAGEM="S", DATA_HORA_SITUACAO_CHECAGEM=_QUANDO),
                         ("suspensao", None))
        ev, mot = self._motivo("PREXTRATOITEM_PRCHKGERAL", ID_PRSITUACAOCHECAGEM="A",
                               DATA_HORA_APRAZADO=datetime.datetime(2024, 3, 1, 10, 0))
        self.assertEqual((ev, mot), ("reaprazamento", "sem motivo do reaprazamento registrado na origem"))
        self.assertFalse(self.plano["HTCHKGERAL"].get("filtros"))  # nenhuma linha do histórico fica de fora

    def _filtro_lixo(self, tab):
        (f,) = self.plano[tab]["filtros"]
        self.assertEqual(f["regra"], carga.DESCARTADA_LIXO, tab)
        return f

    def test_cadastro_vazio_fecha_como_lixo_e_o_preenchido_entra(self):
        """L'5 (R2-6): logotipo sem nenhum dos dois arquivos, solicitante sem nome e unidade sem nome nem símbolo."""
        g = _Falso()
        f = self._filtro_lixo("TBEMPHOSLOGO")
        self.assertFalse(g._cond({"LOGO_EMPRESA": None, "LOGO_PREFEITURA": None}, f))
        self.assertFalse(g._cond({"LOGO_EMPRESA": b"", "LOGO_PREFEITURA": None}, f))
        self.assertTrue(g._cond({"LOGO_EMPRESA": None, "LOGO_PREFEITURA": b"\x89PNG"}, f))  # só o da prefeitura
        self.assertTrue(g._cond({"LOGO_EMPRESA": b"\x89PNG", "LOGO_PREFEITURA": None}, f))
        f = self._filtro_lixo("TBMEDSOL")
        self.assertFalse(g._cond({"NOME": "   "}, f))
        self.assertFalse(g._cond({"NOME": None}, f))
        self.assertTrue(g._cond({"NOME": "Fulano de Tal"}, f))
        f = self._filtro_lixo("TBUNIDADEMEDIDA")
        self.assertFalse(g._cond({"NOME": None, "SIMBOLO": " "}, f))
        self.assertTrue(g._cond({"NOME": None, "SIMBOLO": "mg"}, f))  # só o símbolo: entra (descrição pelo símbolo)
        self.assertTrue(g._cond({"NOME": "Miligrama", "SIMBOLO": None}, f))

if __name__ == "__main__":
    unittest.main()
