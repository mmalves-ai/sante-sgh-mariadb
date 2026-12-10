"""S10-VC (revisão S10-RV, achado 1): as 827 velocidades do principal que a retirada pela condição não conseguiu
excluir (execução 89, `destino_retirado_sem_exclusao`; a tabela não tinha `excluido_em`) ficavam vivas e sem dono no
controle. Medido (agregados, ensaio_pc14): 827 órfãs, todas com o pai (solução) retirado como
`<pai>/prescricao_item_solucao` com `excluido_em`; 827 chaves distintas na pendência, cada órfã com UM candidato
(pai + etapa) e as 827 chaves registradas no alternativo (protocolo_prescricao_item_velocidade).
Pelo motor, com o plano real: com a coluna, o reparo no início acha a linha, faz a exclusão lógica e registra
`<chave>/prescricao_item_velocidade` com `excluido_em` (a conciliação a conta como apagada). Sem banco."""
import unittest

from sante_conector import carga_mapa, mapa
from testes.test_l1_prescricao import _T

DT0, ALT = "prescricao_item_velocidade", "protocolo_prescricao_item_velocidade"


class _Reparo(carga_mapa.CargaMapa):
    def __init__(self, pend, orfas, reg, colunas=("id", "excluido_em", "origem", "versao", "alterado_em")):
        self.ctl, self.cont, self.existente, self.img = "ctl", {}, {"PRVELOCINFUSAO": {}}, 7
        self.pend, self.orfas, self.reg_, self.cols = pend, orfas, reg, colunas
        self.sql, self.pend_ = [], []

    def _info(self, dt):
        assert dt == DT0
        return {c: None for c in self.cols}

    def _todas(self, sql, args=()):
        if "FROM ctl.pendencia" in sql:
            assert args == ("PRVELOCINFUSAO", "destino_retirado_sem_exclusao")
            return [(k,) for k in self.pend]
        if sql.startswith("SELECT v.id"):
            assert "`prescricao_item_solucao_id`" in sql and "v.`etapa`" in sql and "v.origem='migracao'" in sql
            assert args == ("PRPRESCSOL", "prescricao_item_solucao", DT0)
            return self.orfas
        assert "chave_original IN" in sql
        return [(k,) + self.reg_[k] for k in args[1:] if k in self.reg_]

    def _executar(self, sql, args):
        self.sql.append((sql, args))

    def _pendencia(self, t, chave, regra, grav):
        self.pend_.append((t, chave, regra))


class RetiradoSemExclusao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(_T))}["PRVELOCINFUSAO"]

    def _rodar(self, g):
        return g._reparar_retirado_sem_exclusao(self.p, DT0)

    def test_orfa_unica_sai_por_exclusao_logica_e_fica_registrada(self):
        g = _Reparo(["40|1|1", "40|2|1"], [(106647, 40, 1), (106648, 40, 2)],
                    {"40|1|1": (ALT, b"h1"), "40|2|1": (ALT, b"h2")})
        self.assertEqual(self._rodar(g), 2)
        upd = [s for s in g.sql if s[0].startswith("UPDATE")]
        self.assertEqual([u[1] for u in upd], [(106647,), (106648,)])
        self.assertTrue(all("`%s`" % DT0 in u[0] and "excluido_em=" in u[0] for u in upd))
        self.assertFalse(any(s[0].startswith("DELETE") for s in g.sql))  # nunca DELETE físico
        ins = [s for s in g.sql if s[0].startswith("INSERT")]
        self.assertEqual([i[1][:5] for i in ins], [("PRVELOCINFUSAO", "40|1|1/" + DT0, DT0, 106647, b"h1"),
                                                   ("PRVELOCINFUSAO", "40|2|1/" + DT0, DT0, 106648, b"h2")])
        self.assertTrue(all("excluido_em" in i[0] and "conector_origem" in i[0] for i in ins))
        self.assertEqual(g.existente["PRVELOCINFUSAO"]["40|1|1/" + DT0][0], 106647)
        self.assertEqual({r for _, _, r in g.pend_}, {"destino_retirado_pela_condicao"})
        self.assertEqual(g.cont["retiradas_sem_dono_reparadas"], 2)

    def test_idempotente_a_ja_retirada_fica(self):
        g = _Reparo(["40|1|1"], [(106647, 40, 1)], {"40|1|1": (ALT, b"h"), "40|1|1/" + DT0: (DT0, b"h")})
        self.assertEqual(self._rodar(g), 0)
        self.assertEqual(g.sql, [])

    def test_ambigua_ou_sem_prova_nada_sai_e_o_aviso_volta(self):
        g = _Reparo(["40|1|1", "40|1|2", "41|1|1"], [(1, 40, 1), (2, 41, 1)],
                    {"40|1|1": (ALT, b"h"), "40|1|2": (ALT, b"h"), "41|1|1": (DT0, b"h")})
        self.assertEqual(self._rodar(g), 0)
        self.assertEqual(g.sql, [])
        self.assertEqual(sorted(k for _, k, r in g.pend_ if r == "destino_retirado_sem_exclusao"),
                         ["40|1|1", "40|1|2", "41|1|1"])

    def test_sem_excluido_em_ou_sem_pendencia_nada_muda(self):
        g = _Reparo(["40|1|1"], [(1, 40, 1)], {"40|1|1": (ALT, b"h")}, colunas=("id", "origem"))
        self.assertEqual(self._rodar(g), 0)
        g = _Reparo([], [(1, 40, 1)], {"40|1|1": (ALT, b"h")})
        self.assertEqual(self._rodar(g), 0)
        self.assertEqual(g.sql, [])

    def test_entra_no_reparo_do_inicio(self):
        g = _Reparo(["40|1|1"], [(106647, 40, 1)], {"40|1|1": (ALT, b"h")})
        g._faixa_lim, g._commit = None, lambda: g.sql.append(("COMMIT", ()))
        for nome in ("_reparar_desviadas", "_reparar_ids_repetidos", "_reparar_registro_duplo",
                     "_reparar_pai_desviado"):
            setattr(g, nome, lambda p, e: 0)
        g._reparo_no_inicio(self.p, DT0)
        self.assertEqual(g.sql[-1][0], "COMMIT")
        self.assertEqual(g.cont["retiradas_sem_dono_reparadas"], 1)


if __name__ == "__main__":
    unittest.main()
