"""S12-A (11/12/2026): número do orçamento particular (SIORCAME) derivado da chave da origem (NOME, ATO), pelo
COMPORTAMENTO do motor de colunas (`_valores` sobre o plano real do mapa) e com os TIPOS REAIS da cópia (SIORCAME.NOME
VARCHAR, ATO INTEGER, DATA DATE). Só dados falsos.
- dois interessados que diferem só por um espaço interno repetido são 2 orçamentos distintos na origem (a chave os
  separa): o número não pode fundi-los (antes: hash do nome normalizado, 1062 no destino);
- o número do interessado sem espaço repetido não muda (o hash é o mesmo de antes: estável no Sincronizar)."""
import datetime
import hashlib
import unittest

from sante_conector import carga_mapa

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4

COLS = ["NOME", "ATO", "CONV", "PERC", "DATA", "USUARIO", "PRONT"]


class NumeroDoOrcamentoPelaChave(unittest.TestCase):
    def _numero(self, nome, ato=3):
        dados = {"SIORCAME": (COLS, []), "TBCONVEN": (["COD"], []), "TBUSERS": (["LOGIN"], []),
                 "RICADPAC": (["PRONT"], [])}
        cm = C4._mk(dados, {}, chaves={"SIORCAME": ["NOME", "ATO"], "TBCONVEN": ["COD"], "TBUSERS": ["LOGIN"],
                                       "RICADPAC": ["PRONT"]})
        p = C4._plano("SIORCAME")
        lin = C4._linha(p, NOME=nome, ATO=ato, CONV=None, PERC=None, DATA=datetime.date(2024, 5, 3), USUARIO=None,
                        PRONT=None)
        cm.info = {dt: {c["destino"]: (False, C4._tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
                   for dt in p["destinos"]}
        vals, _, pend, _, _ = cm._valores(dict(p, duas_fases=set()), lin, "%s|%s" % (nome, ato))
        return dict(vals["orcamento_particular"][0][1])["numero"]

    def test_espaco_interno_repetido_nao_funde_dois_orcamentos(self):
        a, b = self._numero("MARIA DA SILVA"), self._numero("MARIA  DA SILVA")
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith("S~") and len(a) == 10 and b.startswith("S~") and len(b) == 10)

    def test_sem_espaco_repetido_o_numero_e_o_de_antes(self):
        antes = "S~" + hashlib.sha256("MARIA DA SILVA_3".encode("utf-8")).hexdigest()[:8]
        self.assertEqual(self._numero("MARIA DA SILVA"), antes)
        self.assertEqual(self._numero("  MARIA DA SILVA  "), antes)  # pontas aparadas, como antes

    def test_mapa_declara_texto_e_nao_nome_normalizado(self):
        c = [c for c in C4._plano("SIORCAME")["colunas"]["orcamento_particular"] if c["destino"] == "numero"][0]
        self.assertEqual(c["regra"], "texto")


class ProcedimentoDoItemPelaTabelaDoConvenio(unittest.TestCase):
    """FCORLAME.PROCTO (INTEGER) está em 2 tabelas de honorários na cópia (TBPROCTO.ID INTEGER, ID_TBCTRTHM INTEGER,
    COD_PROCEDIMENTO INTEGER); o orçamento (FCORCAME.CON INTEGER) aponta o convênio (TBCONVEN.THM INTEGER): vale a
    tabela do convênio, como no modelo de orçamento, e não fica ambíguo (antes: CHECK de alvo, 4025)."""

    def _item(self, thm_conv, con=7, procto=((10, 1, 31001), (20, 2, 31001))):
        cols = ["COD", "PROCTO", "TIPO", "SUBTIPO", "NOME", "VALOR", "QTDE"]
        dados = {"FCORLAME": (cols, []), "FCORCAME": (["COD", "CON"], [(1, con)]),
                 "TBCONVEN": (["COD", "THM"], [(7, thm_conv)]),
                 "TBPROCTO": (["ID", "ID_TBCTRTHM", "COD_PROCEDIMENTO"], list(procto))}
        cm = C4._mk(dados, {"FCORCAME": {"1": C4.gravada(50)},
                            "TBPROCTO": {"10": C4.gravada(110), "20": C4.gravada(120)}},
                    chaves={"FCORLAME": ["COD", "PROCTO", "TIPO", "SUBTIPO"], "FCORCAME": ["COD"],
                            "TBCONVEN": ["COD"], "TBPROCTO": ["ID"]})
        p = C4._plano("FCORLAME")
        cm.seq = {"COD": 1}
        lin = C4._linha(p, COD=1, PROCTO=31001, TIPO=1, SUBTIPO=0, NOME=None, VALOR=100, QTDE=None)
        cm.info = {dt: {c["destino"]: (False, C4._tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
                   for dt in p["destinos"]}
        vals, _, pend, _, _ = cm._valores(dict(p, duas_fases=set()), lin, "1|31001|1|0")
        return dict(vals["orcamento_particular_item"][0][1]).get("item_faturavel_id"), [x[0] for x in pend]

    def test_vale_a_tabela_do_convenio_do_orcamento(self):
        self.assertEqual(self._item(2)[0], 120)
        self.assertEqual(self._item(1)[0], 110)

    def test_convenio_sem_a_tabela_do_codigo_fica_visivel(self):
        v, pend = self._item(9)
        self.assertIsNone(v)
        self.assertTrue(pend)

    def test_sem_convenio_ou_sem_tabela_ou_codigo_so_em_outra_tabela_fica_visivel(self):
        """Medido na cópia (11/12): FCORLAME tem 1 linha, com convênio e THM, e o código em 2 tabelas (antes ambígua,
        agora resolvida); nenhuma linha resolvia antes e deixa de resolver. Decisão: sem a tabela do convênio do
        orçamento não se escolhe preço de outra tabela; a linha fica recusada e visível (CHECK de alvo)."""
        for caso in ({"thm_conv": 2, "con": None}, {"thm_conv": None},
                     {"thm_conv": 2, "procto": ((10, 1, 31001),)}):
            v, pend = self._item(**caso)
            self.assertIsNone(v, caso)
            self.assertTrue(pend, caso)


if __name__ == "__main__":
    unittest.main()
