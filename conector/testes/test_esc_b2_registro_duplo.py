"""ESC-B2 (exec 82, PRITENSGERAL): chave registrada no principal E em `<chave>/<alt>` (carga anterior à J-2). Pela
condição de hoje só uma das duas linhas vale: (a) o pai na condição do alternativo: o alternativo segue com o MESMO id e
o principal antigo sai (exclusão lógica, registro `<chave>/<principal>` excluído); (b) o pai item de paciente: o
principal segue e o alternativo antigo sai (exclusão lógica, registro `<chave>/<alt>` apagado). Pendência média
`destino_retirado_pela_condicao`. Reparo no início idempotente. Sem banco: o `_Grava` do R3a."""
import unittest
from unittest import mock

from sante_conector import carga, carga_mapa
from testes.test_recusas_f3_r3a import _Grava, _plano_grava, _valores_com_conta, _valores_desviada

H = (b"x", b"y", None, None)


class _GravaB2(_Grava):
    def __init__(self, valores, dup=True, **k):  # noqa: D401
        super().__init__(valores, sit=("alterada", (55,) + H), ent_ant="etapa", sinc=True, **k)
        self.ctl, self.sql, self._excluidas = "ctl", [], {}
        if dup:
            self.existente["T"]["1/trilha"] = (77,) + H

    def _info(self, dt): return {"id": 1, "excluido_em": 1, "versao": 1, "alterado_em": 1}
    def _executar(self, sql, args): self.sql.append((sql.split()[0], sql, tuple(args)))


def _rodar(g, alvo=None):
    with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
            mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
            mock.patch.object(carga_mapa.sincronizar_mod, "conflito", return_value=False), \
            mock.patch.object(carga_mapa.sincronizar_mod, "alvo", return_value=alvo), \
            mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", side_effect=lambda cm, dt, i, *a: i) as at:
        g._tabela(_plano_grava())
    return at


class RegistroDuplo(unittest.TestCase):
    def test_caso_a_alternativo_segue_o_mesmo_id_e_o_principal_sai(self):
        g = _GravaB2(_valores_desviada)
        at = _rodar(g)
        self.assertEqual(g.ins, [])  # nenhum componente novo: o de carga anterior (77) é regravado
        self.assertEqual([c[0][1:3] for c in at.call_args_list], [("trilha", 77)])
        self.assertEqual(g.reg, [("T", "1", "trilha", 77)])
        upd = [s for s in g.sql if s[0] == "UPDATE" and "`etapa`" in s[1]]
        self.assertEqual(len(upd), 1)
        self.assertIn("excluido_em=", upd[0][1])
        self.assertIn("excluido_em IS NULL", upd[0][1])
        self.assertEqual(upd[0][2], (55,))  # o principal antigo, nunca DELETE do destino
        self.assertFalse(any(s[0] == "DELETE" and "conector_origem" not in s[1] for s in g.sql))
        rek = [s for s in g.sql if s[0] == "UPDATE" and "conector_origem" in s[1]]
        self.assertEqual(rek[0][2], ("1/etapa", "etapa", 55, "T", "1/trilha"))  # exclusão registrada no controle
        self.assertIn("excluido_em=", rek[0][1])
        self.assertNotIn("1/trilha", g.existente["T"])
        self.assertEqual(g.existente["T"]["1/etapa"][0], 55)
        self.assertIn("1/etapa", g._excluidas["T"])
        self.assertIn("destino_retirado_pela_condicao", g.pend_)
        self.assertNotIn("destino_alternativo_principal_mantido", g.pend_)

    def test_caso_b_principal_segue_e_o_alternativo_sai(self):
        g = _GravaB2(_valores_com_conta)
        _rodar(g, alvo=55)
        self.assertNotIn("trilha", g.ins)
        self.assertEqual(g.reg[0][:4], ("T", "1", "etapa", 55))
        upd = [s for s in g.sql if s[0] == "UPDATE" and "`trilha`" in s[1]]
        self.assertEqual([u[2] for u in upd], [(77,)])
        dele = [s for s in g.sql if s[0] == "DELETE"]
        self.assertEqual([d[2] for d in dele], [("T", "1/trilha")])
        self.assertIn("conector_origem", dele[0][1])
        self.assertNotIn("1/trilha", g.existente["T"])
        self.assertIn("destino_retirado_pela_condicao", g.pend_)
        # idempotente: a segunda passada não acha mais o registro duplo
        g.sql, g.pend_, g.reg = [], [], []
        _rodar(g, alvo=55)
        self.assertEqual(g.sql, [])
        self.assertNotIn("destino_retirado_pela_condicao", g.pend_)

    def test_caso_comum_nao_muda(self):
        for valores, alvo in ((_valores_com_conta, 55), (_valores_desviada, None)):
            g = _GravaB2(valores, dup=False)
            _rodar(g, alvo=alvo)
            self.assertEqual(g.sql, [])
            self.assertNotIn("destino_retirado_pela_condicao", g.pend_)
        self.assertIn("destino_alternativo_principal_mantido", g.pend_)  # R3a: sem o duplo, como antes

    def test_sem_excluido_em_nada_sai_e_fica_visivel(self):
        g = _GravaB2(_valores_com_conta)
        g._info = lambda dt: {"id": 1}
        _rodar(g, alvo=55)
        self.assertEqual(g.sql, [])
        self.assertIn("1/trilha", g.existente["T"])
        self.assertIn("destino_retirado_sem_exclusao", g.pend_)


class _Reparo(carga_mapa.CargaMapa):
    """Controle falso: {chave: [entidade, id, hash]}; o SELECT do reparo avaliado em Python."""

    def __init__(self, ctl):  # noqa: D401
        self.c_, self.ctl, self.cont, self.existente, self.filhos = ctl, "ctl", {}, {}, []

    def _todas(self, sql, args=()):
        suf, t, ent0, hz = args
        assert "hash_linha<>" in sql and t == "T"
        return [(k,) for k, (e, i, h) in sorted(self.c_.items()) if e == ent0 and i is not None and h != hz
                and (self.c_.get(k + suf) or (None, None))[1] is not None]

    def _zerar_hash(self, t, ks, soltar=()):
        for k in ks:
            self.c_[k][2] = carga.HASH_ZERO

    def _zerar_filhos(self, t, ks): self.filhos.append(sorted(ks))


class ReparoNoInicio(unittest.TestCase):
    def _ctl(self):
        return {"1": ["etapa", 55, b"h"], "1/trilha": ["trilha", 77, b"h"],  # duplo
                "2": ["etapa", 56, b"h"],                                     # comum
                "3": ["trilha", 78, b"h"], "3/trilha": ["trilha", 78, b"h"]}  # já desviada: fora

    def test_acha_so_o_duplo_e_e_idempotente(self):
        r = _Reparo(self._ctl())
        self.assertEqual(r._reparar_registro_duplo(_plano_grava(), "etapa"), 1)
        self.assertEqual(r.c_["1"][2], carga.HASH_ZERO)
        self.assertEqual(r.c_["2"][2], b"h")
        self.assertEqual(r.filhos, [["1"]])  # filhos repontados pelo Sincronizar
        self.assertEqual(r._reparar_registro_duplo(_plano_grava(), "etapa"), 0)  # segunda vez: nada
        self.assertEqual(r.filhos, [["1"]])
        self.assertEqual(r.cont["registros_duplos"], 1)

    def test_sem_alternativo_no_principal_nao_consulta(self):
        p = _plano_grava()
        p["opcoes"] = {}
        r = _Reparo(self._ctl())
        r._todas = None  # nenhuma consulta
        self.assertEqual(r._reparar_registro_duplo(p, "etapa"), 0)


if __name__ == "__main__":
    unittest.main()
