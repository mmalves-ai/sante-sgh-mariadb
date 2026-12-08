"""PAR-C (ensaio_pc14, PRCARACTLAN: 485 características de dieta de item de protocolo só no principal; os pais, 359
dietas, também): a linha gravada no principal antes do desvio do pai nunca era reavaliada (hash igual) e, reavaliada,
o alternativo nascia e o principal errado ficava vivo, sem registro no controle. Agora: (1) o reparo no início zera o
hash da linha do principal cujo pai está num alternativo (idempotente); (2) no Sincronizar, com a prova `pai_desviado`,
o alternativo nasce e o principal sai por exclusão lógica, registrada como `<chave>/<principal>` excluído; sem a prova
(R3a, `pai_inexistente`) o principal fica, visível, como antes. Sem banco: o `_Grava` do R3a."""
import unittest

from sante_conector import carga, carga_mapa
from testes.test_esc_b2_registro_duplo import _GravaB2, _rodar
from testes.test_recusas_f3_r3a import _plano_grava, _vals


def _valores_pai_desviado():
    vals, campos = _vals(None)
    pend = [("pai_desviado", "baixa")]
    carga_mapa._marcar_coluna(pend, 0, "etapa", "conta_id")
    return vals, campos, pend, None, []


class SoPrincipalComPaiDesviado(unittest.TestCase):
    def test_alternativo_nasce_e_o_principal_errado_sai(self):
        g = _GravaB2(_valores_pai_desviado, dup=False)
        _rodar(g)
        self.assertEqual(g.ins, ["trilha"])  # o componente nasce no alternativo
        self.assertEqual(g.reg, [("T", "1", "trilha", 901)])
        upd = [s for s in g.sql if s[0] == "UPDATE" and "`etapa`" in s[1]]
        self.assertEqual([u[2] for u in upd], [(55,)])  # exclusão lógica do principal antigo
        self.assertIn("excluido_em=", upd[0][1])
        self.assertFalse(any(s[0] == "DELETE" and "conector_origem" not in s[1] for s in g.sql))
        ins = [s for s in g.sql if s[0] == "INSERT"]
        self.assertEqual(len(ins), 1)
        self.assertIn("conector_origem", ins[0][1])
        self.assertIn("excluido_em", ins[0][1])
        self.assertEqual(ins[0][2][:5], ("T", "1/etapa", "etapa", 55, b"x"))
        self.assertEqual(g.existente["T"]["1"][0], 901)
        self.assertEqual(g.existente["T"]["1/etapa"][0], 55)
        self.assertIn("1/etapa", g._excluidas["T"])
        self.assertIn("destino_retirado_pela_condicao", g.pend_)
        self.assertNotIn("destino_alternativo_principal_mantido", g.pend_)

    def test_sem_a_prova_o_principal_fica_como_antes(self):
        from testes.test_recusas_f3_r3a import _valores_desviada
        g = _GravaB2(_valores_desviada, dup=False)
        _rodar(g)
        self.assertFalse(any("excluido_em" in s[1] for s in g.sql))
        self.assertIn("destino_alternativo_principal_mantido", g.pend_)

    def test_sem_excluido_em_nada_sai_e_fica_visivel(self):
        g = _GravaB2(_valores_pai_desviado, dup=False)
        g._info = lambda dt: {"id": 1}
        _rodar(g)
        self.assertEqual(g.sql, [])
        self.assertIn("destino_retirado_sem_exclusao", g.pend_)


class _Lt:
    def __init__(self, linhas):
        self.linhas, self.pedidos = linhas, []

    def ler_por_valores(self, t, col, vals, colunas=None):
        self.pedidos.append((t, col, sorted(vals)))
        return ["ID", "CONTA"], iter([x for x in self.linhas if x[1] in vals])

    def ler_tudo(self, *a, **k): raise AssertionError("leitura inteira")


class _Reparo(carga_mapa.CargaMapa):
    """Controle falso {chave: [entidade, id, hash]}; desvio do pai já carregado."""

    def __init__(self, ctl, desvio, linhas):  # noqa: D401
        self.c_, self.ctl, self.cont, self.existente, self.filhos = ctl, "ctl", {}, {}, []
        self._desvio, self.lt = {"CONTAS": desvio}, _Lt(linhas)

    def _todas(self, sql, args=()):
        t, ent0, hz, ks = args[0], args[1], args[2], args[3:]
        assert "hash_linha<>" in sql and t == "T"
        return [(k,) for k in ks if k in self.c_ and self.c_[k][0] == ent0 and self.c_[k][2] != hz]

    def _zerar_hash(self, t, ks, soltar=()):
        for k in ks:
            self.c_[k][2] = carga.HASH_ZERO

    def _zerar_filhos(self, t, ks): self.filhos.append(sorted(ks))


class ReparoNoInicio(unittest.TestCase):
    def test_reavalia_so_a_do_principal_com_pai_desviado_e_e_idempotente(self):
        ctl = {"1": ["etapa", 55, b"h"],     # pai 10 desviado, no principal: reavaliada
               "2": ["etapa", 56, b"h"],     # pai 20 comum: fica
               "3": ["trilha", 78, b"h"],    # pai 10, já no alternativo: fica
               "4": ["etapa", None, b"h"]}   # pai 10, recusada: volta a ser tentada
        r = _Reparo(ctl, {"10": "protocolo"}, [(1, 10), (2, 20), (3, 10), (4, 10)])
        self.assertEqual(r._reparar_pai_desviado(_plano_grava(), "etapa"), 2)
        self.assertEqual(r.lt.pedidos, [("T", "CONTA", [10])])  # a filha lida só pelos pais desviados
        self.assertEqual([k for k, v in sorted(ctl.items()) if v[2] == carga.HASH_ZERO], ["1", "4"])
        self.assertEqual(r.filhos, [["1", "4"]])
        self.assertEqual(r.cont["pai_desviado_reavaliadas"], 2)
        self.assertEqual(r._reparar_pai_desviado(_plano_grava(), "etapa"), 0)  # segunda vez: nada

    def test_sem_pai_desviado_nao_le_a_origem(self):
        r = _Reparo({}, {}, [])
        r._todas = None
        self.assertEqual(r._reparar_pai_desviado(_plano_grava(), "etapa"), 0)
        self.assertEqual(r.lt.pedidos, [])


if __name__ == "__main__":
    unittest.main()
