"""S10-V (10/12/2026): `#grupo_pausa` da velocidade de infusão (PRVELOCINFUSAO), pelo motor com o plano real.

Medido (agregados): na cópia da ProntoCardio, 90.180 zeros de 107.502; só 27 vêm depois de V > 0 do mesmo item em etapa
anterior (pausa real); nenhum item tem duas linhas na mesma etapa. No destino ensaio_pc14 havia 854 zeros em
prescricao_item_velocidade: os 27 e 827 linhas SEM registro no controle (ids 106.647 a 107.473, gravadas em 06/12),
de 377 soluções que o S8-B passou a item de protocolo; as 856 linhas de origem delas (827 + 29) estão em
protocolo_prescricao_item_velocidade, nulas. As 827 eram a linha antiga do principal que o desvio não conseguiu retirar
(execução 89: destino_retirado_sem_exclusao 827), porque a tabela não tinha `excluido_em` (migração 99zz_s10v).

Aqui: (1) a mesma declaração nos dois destinos é UM grupo (cada linha entra uma vez); (2) o hash da linha pausa leva
a dependência da linha anterior, e o Sincronizar que relê a tabela dá o mesmo resultado da carga completa."""
import decimal
import unittest

from sante_conector import carga_mapa, mapa
from sante_conector.carga import hash_linha
from testes.test_l1_prescricao import _T
from testes.test_s9a_solucao_nao_informada import PAUSA, _FalsoLeit

D = decimal.Decimal


class PausaInfusao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(_T))}["PRVELOCINFUSAO"]

    def _linha(self, sol, etapa, v):
        linha = {c["coluna"]: None for cs in self.p["colunas"].values() for c in cs if c.get("coluna")}
        linha.update({"ID_PRPRESCSOL": sol, "ETAPA": etapa, "SEQ": 1, "VELOCIDADE": v})
        for c in self.p["lidas"]:
            linha.setdefault(c, None)
        return linha

    def _motor(self, linhas):
        f = _FalsoLeit(self.p, linhas)
        f._montar_leituras(self.p)
        return f

    def _hash(self, f, linha):
        chave = "|".join(f._chave(linha[c]) for c in self.p["chave"])
        return f._hash_dependente(chave, bytes.fromhex(hash_linha([linha[c] for c in self.p["lidas"]])))

    def _vel(self, f, linha):
        chave = "|".join(f._chave(linha[c]) for c in self.p["chave"])
        pend = []
        return f._leitura(PAUSA, chave, None, pend)

    def test_declarada_nos_dois_destinos_e_um_grupo(self):
        dts = [dt for dt in self.p["destinos"] if any(c["coluna"] == PAUSA for c in self.p["colunas"][dt])]
        self.assertGreaterEqual(len(dts), 2)  # prescrição e item de protocolo: a mesma declaração
        f = self._motor([self._linha(7, 1, D("5.000")), self._linha(7, 2, D("0.000"))])
        self.assertEqual(list(f._leit), [PAUSA])
        self.assertEqual(len(f._leit[PAUSA][0]), 2)  # uma entrada por linha, sem o grupo guardado de novo
        self.assertTrue(all(e[0] is None for e in f._leit[PAUSA][0].values()))

    def test_zero_primeiro_ou_unico_e_nao_informado_e_pausa_e_zero(self):
        ls = [self._linha(1, 1, D("0.000")),                                       # único: não informado
              self._linha(2, 1, D("0.000")), self._linha(2, 2, D("0.000")),        # sem V > 0 antes: não informados
              self._linha(3, 1, D("12.500")), self._linha(3, 2, D("0.000")),       # pausa real
              self._linha(3, 3, D("0.000"))]                                       # segue pausa (há V > 0 antes)
        f = self._motor(ls)
        self.assertEqual([self._vel(f, x) for x in ls], [None, None, None, D("12.500"), D("0.000"), D("0.000")])

    def test_sincronizar_regrava_a_pausa_quando_a_etapa_anterior_muda(self):
        """O diferencial compara o hash da linha: a linha 0 da etapa 2 não muda na origem, mas a etapa 1 passa de 8 a
        0. Na carga completa a etapa 2 sai nula (sem V > 0 antes); o Sincronizar só chega lá se o hash dela mudar."""
        antes = [self._linha(9, 1, D("8.000")), self._linha(9, 2, D("0.000"))]
        depois = [self._linha(9, 1, D("0.000")), self._linha(9, 2, D("0.000"))]
        fa, fd = self._motor(antes), self._motor(depois)
        self.assertEqual(self._vel(fa, antes[1]), D("0.000"))
        self.assertIsNone(self._vel(fd, depois[1]))
        self.assertNotEqual(self._hash(fa, antes[1]), self._hash(fd, depois[1]))  # regravada: mesmo valor da carga
        # e o contrário (V > 0 aparece antes): a etapa 2 vira pausa, o hash muda e a regravação dá 0
        self.assertNotEqual(self._hash(fd, depois[1]), self._hash(fa, antes[1]))
        # a linha que não depende de outra segue com o hash puro (nenhuma regravação em massa)
        puro = bytes.fromhex(hash_linha([depois[1][c] for c in self.p["lidas"]]))
        self.assertEqual(self._hash(fd, depois[1]), puro)
        self.assertEqual(self._hash(fa, antes[0]), bytes.fromhex(hash_linha([antes[0][c] for c in self.p["lidas"]])))

    def test_tipos_reais_da_copia(self):
        """Tipos da cópia (isql): VELOCIDADE NUMERIC(18,3) vem Decimal; ETAPA e SEQ SMALLINT vêm int; o vazio vem None.
        A ordem do grupo é numérica (etapa 10 depois da 9) e o vazio não conta como V > 0."""
        ls = [self._linha(4, 9, D("3.000")), self._linha(4, 10, D("0.000")),
              self._linha(5, 1, None), self._linha(5, 2, D("0.000"))]
        f = self._motor(ls)
        self.assertEqual(self._vel(f, ls[1]), D("0.000"))
        self.assertIsNone(self._vel(f, ls[3]))


if __name__ == "__main__":
    unittest.main()
