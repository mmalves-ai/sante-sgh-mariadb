"""CPE-C4 (08/12/2026): variável de fórmula (SIRESVAR) de exame pedido sem linha de resultado na origem cria o
resultado (setor pelo exame pedido, momento presumido visível), pelo COMPORTAMENTO do motor de colunas (`_valores`
sobre o plano real do mapa). O exame que já tem resultado na origem não cria nada nem deixa pendência. Só dados falsos."""
import datetime
import unittest

from sante_conector import carga_mapa, mapa
try:
    from testes._motor_recusas_falso import motor, gravada
except ImportError:
    from _motor_recusas_falso import motor, gravada
from sante_conector import carga
try:
    from testes.test_recusas_f3_r3a import _Grava
except ImportError:
    from test_recusas_f3_r3a import _Grava


def _plano(t):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {t})}[t]


def _tipo(d):
    return "bigint" if d.endswith("_id") else ("datetime" if d.endswith("_em") else "varchar")


def _rodar(cm, p, linha):
    cm.info = {dt: {c["destino"]: (False, _tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
               for dt in p["destinos"]}
    vals, _, pend, rec, _ = cm._valores(dict(p, duas_fases=set()), linha, "1")
    return {dt: (dict(v[0][1]) if v else None) for dt, v in (vals or {}).items()}, [x[0] for x in pend], rec


class VariavelSemResultado(unittest.TestCase):
    def setUp(self):
        d = datetime.date(2024, 5, 3)
        dados = {"SILANEXA": (["ID", "ID_SICADATE", "ATO", "DATA", "DTEMIRES"], [(10, 7, 3, d, None), (11, 7, 3, d, None)]),
                 "SIRES01": (["ID", "ID_SILANEXA"], [(500, 11)]), "SICADATE": (["ID", "ID_ATCABECATEND"], [(7, 8)]),
                 "ATCABECATEND": (["ID", "ID_RICADPAC"], [(8, 9)]), "RICADPAC": (["ID"], [(9,)]),
                 "SIMODULO": (["ATO"], [(3,)]), "SIVARFORMULA": (["ID"], [(4,)])}
        self.cm = motor(dados=dados, existente={"SILANEXA": {"10": gravada(21), "11": gravada(22)},
                                                "RICADPAC": {"9": gravada(31)}, "SIMODULO": {"3": gravada(41)},
                                                "SIVARFORMULA": {"4": gravada(51)}},
                        todas=lambda sql, *a: [(77,)] if "resultado_exame" in sql and "22" in repr(a) else [])
        self.cm._cod, self.cm.seq = {}, {"ID_SILANEXA": 1}
        self.p = _plano("SIRESVAR")

    def test_sem_resultado_cria_presumido_visivel(self):
        v, pend, rec = _rodar(self.cm, self.p, {"ID": 1, "ID_SILANEXA": 10, "CODIGOVARFORMULA": 4, "VALOR": 2.5})
        self.assertIsNone(rec)
        r = v["resultado_exame"]
        self.assertEqual((r["exame_item_id"], r["paciente_id"], r["setor_diagnostico_id"]), (21, 31, 41))
        self.assertEqual(r["resultado_em"], datetime.datetime(2024, 5, 3))
        self.assertIn("valor_presumido", pend)
        self.assertEqual(v["resultado_variavel_formula"]["valor_numerico"], "2.5")

    def test_com_resultado_na_origem_so_liga(self):
        v, pend, rec = _rodar(self.cm, self.p, {"ID": 2, "ID_SILANEXA": 11, "CODIGOVARFORMULA": 4, "VALOR": 2.5})
        self.assertIsNone(rec)
        self.assertIsNone(v["resultado_exame"])
        self.assertEqual(v["resultado_variavel_formula"]["resultado_exame_id"], 77)
        self.assertEqual(pend, [])


def _linha(p, **k):
    r = dict.fromkeys(p["lidas"])
    r.update(k)
    return r


def _mk(dados, existente, chaves=None, todas=None):
    cm = motor(dados=dados, existente=existente, chaves=chaves, todas=todas)
    cm._cod, cm.seq, cm._estab, cm._unico = {}, {}, 1, {"unidade_cirurgica": 5}
    return cm


class _PelaGravacao(_Grava):
    """CPE-C5: a linha pelo `_tabela` (e o `gravar` dela) com o `_valores` REAL do motor; guarda o que foi gravado."""

    def __init__(self, cm, p, linha):  # noqa: D401
        cm.info = {dt: {c["destino"]: (False, _tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
                   for dt in p["destinos"]}
        r = cm._valores(dict(p, duas_fases=set()), linha, "1")
        super().__init__(lambda: r)
        self.existente, self._lin, self.gravado = {p["tabela"]: {}}, linha, []
        self._ids_repetidos = lambda *a: {}  # CPE-F: a trava do reparo no início lê o controle (sem banco aqui)
        self._reparar_retirado_sem_exclusao = lambda *a: 0  # s14-v: idem (pendências do controle, sem banco aqui)
        self._tabela(p)

    def _linhas_mapa(self, p):
        yield self._lin, "1"

    def _gravar_ou_adotar(self, dt, v, *a, **k):
        self.gravado.append((dt, dict(v)))
        self.ins.append(dt)
        return 900 + len(self.ins), False


class VariavelPelaGravacao(VariavelSemResultado):
    def test_id_do_resultado_criado_liga_a_variavel(self):
        g = _PelaGravacao(self.cm, self.p, _linha(self.p, ID=1, ID_SILANEXA=10, CODIGOVARFORMULA=4, VALOR=2.5))
        self.assertEqual([dt for dt, _ in g.gravado], ["resultado_exame", "resultado_variavel_formula"])
        self.assertEqual(g.gravado[1][1]["resultado_exame_id"], 901)  # o @id:resultado_exame na gravação
        self.assertNotIn("pai_inexistente", g.pend_)


class ObservacaoSemResultado(unittest.TestCase):
    def setUp(self):
        d = datetime.date(2024, 5, 3)
        dados = {"SILANEXA": (["ID", "ID_SICADATE", "ATO", "DATA", "DTEMIRES"], [(10, 7, 3, d, None), (11, 7, 3, d, None)]),
                 "SIRES01": (["ID", "ID_SILANEXA"], [(500, 11)]), "SICADATE": (["ID", "ID_ATCABECATEND"], [(7, 8)]),
                 "ATCABECATEND": (["ID", "ID_RICADPAC"], [(8, 9)]), "RICADPAC": (["ID"], [(9,)]),
                 "SIMODULO": (["ATO"], [(3,)])}
        self.cm = _mk(dados, {"SILANEXA": {"10": gravada(21), "11": gravada(22)}, "RICADPAC": {"9": gravada(31)},
                              "SIMODULO": {"3": gravada(41)}, "SIRES01": {"500": gravada(77)}},
                      todas=lambda sql, *a: [(77,)] if "resultado_exame" in sql and "22" in repr(a) else [])
        self.cm.seq = {"ID_SILANEXA": 1}
        self.p = _plano("SIRESOBS")

    def test_sem_resultado_cria_e_liga_na_gravacao(self):
        lin = _linha(self.p, ID=1, ID_SILANEXA=10, OBSERVACAO="texto falso")
        v, pend, rec = _rodar(self.cm, self.p, lin)
        self.assertIsNone(rec)
        r = v["resultado_exame"]
        self.assertEqual((r["exame_item_id"], r["paciente_id"], r["setor_diagnostico_id"]), (21, 31, 41))
        self.assertEqual(r["resultado_em"], datetime.datetime(2024, 5, 3))
        self.assertIn("valor_presumido", pend)
        g = _PelaGravacao(self.cm, self.p, lin)
        obs = [v for dt, v in g.gravado if dt == "resultado_observacao"]
        self.assertEqual([dt for dt, _ in g.gravado], ["resultado_exame", "resultado_observacao"])
        self.assertEqual(obs[0]["resultado_exame_id"], 901)  # o @id:resultado_exame na gravação
        self.assertNotIn("pai_inexistente", g.pend_)

    def test_com_resultado_na_origem_so_liga(self):
        v, pend, rec = _rodar(self.cm, self.p, _linha(self.p, ID=2, ID_SILANEXA=11, OBSERVACAO="texto falso"))
        self.assertIsNone(rec)
        self.assertIsNone(v["resultado_exame"])
        self.assertEqual(v["resultado_observacao"]["resultado_exame_id"], 77)
        self.assertEqual(pend, [])


class ContaRefeitaSemAtendimento(unittest.TestCase):
    """RECONTAS: conta que não existe por nenhuma das três chaves; sem o REG no cadastro de atendimentos, lixo provado;
    com o atendimento, segue para a trilha de auditoria (senao_destino)."""

    def setUp(self):
        self.p = _plano("RECONTAS")
        dados = {"FCCTAEXT": (["REG_ATE", "COD", "ANOPRO", "MESPRO", "TIPO_CTA"], [(9, 1, 2024, 1, "E")]),
                 "RECADATE": (["REG"], [(6,)])}
        self.cm = _mk(dados, {"RECADATE": {"6": gravada(61)}})

    def _lin(self, reg):
        return _linha(self.p, REG=reg, CONTA=3, ANOPRO=2024, MESPRO=2, DATA=datetime.date(2024, 5, 3))

    def test_sem_reg_fecha_como_lixo(self):
        v, pend, rec = _rodar(self.cm, self.p, self._lin(5))
        self.assertEqual(rec[0], carga.DESCARTADA_LIXO)

    def test_com_reg_segue_para_a_trilha(self):
        v, pend, rec = _rodar(self.cm, self.p, self._lin(6))
        self.assertIsNone(rec)
        self.assertIsNone(v["conta_hospitalar_etapa"]["conta_hospitalar_id"])
        self.assertEqual((v["trilha_auditoria"]["entidade"], v["trilha_auditoria"]["entidade_id"]), ("atendimento", 61))
        self.assertEqual(_PelaGravacao(self.cm, self.p, self._lin(6)).ins, ["trilha_auditoria"])


class SalaAusenteDoCadastro(unittest.TestCase):
    def setUp(self):
        self.p = _plano("CCCADCIR")
        dados = {"CCCADCIR": (["ID", "REG", "HORA_IA", "HORA_T"], [(1, 6, 0, 900)]), "CCSALAS": (["COD"], [("S2",)]),
                 "RECADATE": (["REG", "PRONT"], [(6, 4)]), "RICADPAC": (["PRONT"], [(4,)])}
        self.cm = _mk(dados, {"CCSALAS": {"S2": gravada(71)}, "RECADATE": {"6": gravada(61)},
                              "RICADPAC": {"4": gravada(81)}})

    def _lin(self, sala):
        return _linha(self.p, ID=1, REG=6, ATEND="A", SALA=sala, DATA=datetime.date(2024, 5, 3), HORA_I=800,
                      HORA_T=900, HORA_IA=0, HORA_TA=0)

    def test_sala_ausente_cria_inativa_presumida_e_liga(self):
        v, pend, rec = _rodar(self.cm, self.p, self._lin("X1"))
        self.assertIsNone(rec)
        self.assertEqual(v["sala_cirurgica"], {"estabelecimento_id": 1, "unidade_cirurgica_id": 5, "codigo": "X1",
                                               "descricao": "Sala não cadastrada no sistema anterior",
                                               "situacao": "inativa"})
        self.assertIn("valor_presumido", pend)
        g = _PelaGravacao(self.cm, self.p, self._lin("X1"))
        self.assertEqual([dt for dt, _ in g.gravado], ["sala_cirurgica", "ato_cirurgico"])
        self.assertEqual(g.gravado[1][1]["sala_cirurgica_id"], 901)  # o @id:sala_cirurgica na gravação
        self.assertNotIn("pai_inexistente", g.pend_)  # a sala criada: o aviso do pai ausente não fica
        self.assertNotIn("sala_inexistente_na_origem", g.pend_)

    def test_sala_existente_nao_cria(self):
        v, pend, rec = _rodar(self.cm, self.p, self._lin("S2"))
        self.assertIsNone(rec)
        self.assertIsNone(v["sala_cirurgica"])
        self.assertEqual(v["ato_cirurgico"]["sala_cirurgica_id"], 71)
        self.assertNotIn("pai_inexistente", pend)
        self.assertEqual(_PelaGravacao(self.cm, self.p, self._lin("S2")).ins, ["ato_cirurgico"])


class AjusteComAnoTruncado(unittest.TestCase):
    def test_ano_224_vira_a_data_do_pagamento_presumida(self):
        p = _plano("MFDESACR")
        dados = {"MFCONPAG": (["ID", "EMPRESA", "FORN", "DOC", "TIPO", "SERIE", "PARC", "DT_PGTO", "VENC"],
                              [(88, 1, 2, 3, "T", "S", 1, datetime.date(2024, 7, 9), datetime.date(2024, 6, 30))])}
        cm = _mk(dados, {"MFCONPAG": {"88": gravada(91)}}, chaves={"MFCONPAG": ["ID"]})
        v, pend, rec = _rodar(cm, p, _linha(p, EMPRESA=1, COD=2, DOC=3, TIPO="T", SERIE="S", PARC=1, TP_LAN=0, SEQ=1,
                                            DATA=datetime.date(224, 7, 9), VALOR=5, TPDES_ACR=1))
        self.assertIsNone(rec)
        self.assertEqual((v["ajuste_titulo"]["parcela_pagar_id"], v["ajuste_titulo"]["data_ajuste"]),
                         (91, datetime.date(2024, 7, 9)))
        self.assertIn("valor_presumido", pend)


class HorarioDeItemDePlanejamento(unittest.TestCase):
    def test_item_sem_prescricao_acha_o_atendimento_pelo_planejamento(self):
        p = _plano("PRCHKGERAL")
        dados = {"PRLANGERAL": (["ID", "ID_PRPRESC", "ID_PRPLANPRESC"], [(5, None, 6)]),
                 "PRPLANPRESC": (["ID", "ID_HTATENDIMENTO"], [(6, 7)]),
                 "HTATENDIMENTO": (["ID", "ID_ATCABECATEND"], [(7, 8)]), "ATCABECATEND": (["ID"], [(8,)]),
                 "PRPRESC": (["ID"], [])}
        cm = _mk(dados, {"ATCABECATEND": {"8": gravada(61)}, "PRPLANPRESC": {"6/prescricao": gravada(73)}})
        v, pend, rec = _rodar(cm, p, _linha(p, ID=1, ID_PRLANGERAL=5,
                                            DATA_HORA_CHECAR=datetime.datetime(2024, 5, 3, 8, 0)))
        self.assertIsNone(rec)
        self.assertEqual(v["horario_administracao"]["atendimento_id"], 61)
        # S8-A: a prescrição é a prescrição futura que o planejamento grava (a mesma do item), não mais nula (era 1048)
        self.assertEqual(v["horario_administracao"]["prescricao_id"], 73)

    def test_item_com_prescricao_segue_pela_prescricao(self):
        p = _plano("PRCHKGERAL")
        dados = {"PRLANGERAL": (["ID", "ID_PRPRESC", "ID_PRPLANPRESC"], [(5, 4, 6)]),
                 "PRPRESC": (["ID", "ID_HTATENDIMENTO"], [(4, 7)]), "PRPLANPRESC": (["ID", "ID_HTATENDIMENTO"], [(6, 7)]),
                 "HTATENDIMENTO": (["ID", "ID_ATCABECATEND"], [(7, 8)]), "ATCABECATEND": (["ID"], [(8,)])}
        cm = _mk(dados, {"ATCABECATEND": {"8": gravada(61)}, "PRPRESC": {"4": gravada(44)},
                         "PRPLANPRESC": {"6/prescricao": gravada(73)}})
        v, pend, rec = _rodar(cm, p, _linha(p, ID=1, ID_PRLANGERAL=5,
                                            DATA_HORA_CHECAR=datetime.datetime(2024, 5, 3, 8, 0)))
        self.assertIsNone(rec)
        self.assertEqual(v["horario_administracao"]["prescricao_id"], 44)


if __name__ == "__main__":
    unittest.main()
