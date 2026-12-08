"""X-conc (execução 75, 07/12/2026): no Sincronizar, a linha igual não entra no destino alternativo de `senao_destino`
sem a linha gravada nele.

PRCARACTLAN grava a característica da dieta no principal e, só quando a dieta é de protocolo, também no item de
protocolo (`protocolo_prescricao_item_componente`, chave `<linha>/<destino>`): 11.545 de 85.663. A linha igual entrava
no alternativo pelo resumo do principal e a conciliação dele divergia (origem 85.646 x destino 11.545). Agora o
alternativo segue a regra do opcional: entra só a linha registrada nele. Os outros secundários não mudam."""
import unittest

from sante_conector import carga_mapa


def _cm(existente):
    cm = object.__new__(carga_mapa.CargaMapa)
    cm.existente = {"T": existente}
    cm._desdobrado = lambda p, dt: False
    cm.vistos = []
    cm._ja_carregada = lambda ent, chave, sit, ant: cm.vistos.append((ent, chave, ant))
    return cm


P = {"tabela": "T", "destinos": ["principal", "alternativo", "obrigatorio"],
     "opcoes": {"principal": {"senao_destino": {"destino": "alternativo", "coluna": "pai_id"}}}}
ENTS = ["e_principal", "e_alternativo", "e_obrigatorio"]


class SecundarioAlternativo(unittest.TestCase):
    def test_linha_sem_o_alternativo_gravado_nao_entra_nele(self):
        ant = (10, b"h", b"r", None, None)
        cm = _cm({"A": ant})
        cm._secundarias_ja_carregadas(P, ENTS, "A", "igual", ant)
        self.assertEqual([v[0] for v in cm.vistos], ["e_principal", "e_obrigatorio"])

    def test_registro_duplo_do_alternativo_do_principal_nao_entra(self):
        """ESC-B2: `<chave>/<alt>` com a chave também no principal é registro duplo de carga anterior à J-2 (só uma
        das duas linhas vale pela condição); o reparo no início zera o hash e a linha é regravada, nunca pulada com as
        duas. A desviada entra pela chave sem sufixo (J-8)."""
        ant, alt = (10, b"h", b"r", None, None), (20, b"h", b"s", None, None)
        cm = _cm({"A": ant, "A/alternativo": alt})
        cm._secundarias_ja_carregadas(P, ENTS, "A", "igual", ant)
        self.assertEqual(cm.vistos, [("e_principal", "A", ant), ("e_obrigatorio", "A", ant)])

    def test_sem_senao_destino_o_secundario_obrigatorio_segue_como_antes(self):
        p = dict(P, opcoes={})
        ant = (10, b"h", b"r", None, None)
        cm = _cm({"A": ant})
        cm._secundarias_ja_carregadas(p, ENTS, "A", "igual", ant)
        self.assertEqual([v[0] for v in cm.vistos], ENTS)


if __name__ == "__main__":
    unittest.main()
