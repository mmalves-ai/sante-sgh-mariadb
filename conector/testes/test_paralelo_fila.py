"""carga-velocidade W2: fila por dependência, sem barreira de onda (`paralelo._Fila`, `_Agenda`).

1. Grafo sintético (sem banco): a tabela lenta não bloqueia as irmãs independentes nem os filhos delas; o filho só fica
   pronto depois que o pai foi JUNTADO (relatado não basta); a tabela dividida libera o filho só com todas as partes
   juntadas; a liberação do de-para espera a tabela e todas as ligadas a ela.
2. Equivalência na carga sintética (dados falsos, fatias `exemplo`, `exemplo_v2` e `exemplo_w2` com 3 gravadores): fila x
   CONECTOR_ONDAS=1 dão o mesmo conector_origem (fora o id), as mesmas pendências e as mesmas marcas de continuação
   (tabela e onda); em toda tarefa entregue pela fila, as tabelas ligadas antes dela já estavam juntadas."""
import os
import time
import unittest
from unittest import mock

from sante_conector import controle, paralelo, sintetica


def _fila(refs, total, puladas=(), grandes=None, partes=None):
    grandes, partes = grandes or {}, partes or {}

    def partes_de(i):
        q = partes.get(i, 1)
        if q == 1:
            return [(grandes.get(i, 1), (i, 0), i)]
        return [(grandes.get(i, 1) / q, (i, j), (i, j, q)) for j in range(q)]
    return paralelo._Fila(refs, total, set(puladas), partes_de)


class GrafoSintetico(unittest.TestCase):
    # 0 lenta (grande, sem ligação); 1 e 2 independentes; 3 filho de 1; 4 filho de 3 e de 2; 5 filho de 0
    REFS = {3: {1}, 4: {3, 2}, 5: {0}}

    def test_lenta_nao_bloqueia_irmas_nem_os_filhos_delas(self):
        f = _fila(self.REFS, 6, grandes={0: 1000})
        self.assertEqual(f.livres, {(0, 0), (1, 0), (2, 0)})
        self.assertEqual(f.pegar(), ((0, 0), 0))  # a maior primeiro
        self.assertEqual(f.pegar()[1], 1)
        self.assertEqual(f.pegar()[1], 2)
        # 1 terminou e foi juntada enquanto 0 segue: 3 fica pronta (na onda antiga esperaria a 0)
        self.assertTrue(f.relatar(1))
        self.assertEqual(f.juntar([1]), ([1], [3]))
        f.preparar([3])
        self.assertEqual(f.pegar()[1], 3)
        self.assertTrue(f.relatar(3))
        self.assertEqual(f.juntar([3]), ([3], []))  # 4 ainda espera a 2
        self.assertTrue(f.relatar(2))
        self.assertEqual(f.juntar([2]), ([2], [4]))
        f.preparar([4])
        self.assertEqual(f.pegar()[1], 4)
        self.assertNotIn(5, f.preparadas)  # filho da lenta: só depois dela
        f.relatar(4)
        f.juntar([4])
        f.relatar(0)
        self.assertEqual(f.juntar([0]), ([0], [5]))
        f.preparar([5])
        f.relatar(f.pegar()[1])
        f.juntar([5])
        self.assertTrue(f.acabou())
        # a onda antiga punha 3 e 5 juntas na onda 1, depois da 0
        self.assertEqual(paralelo.ondas([{"tabela": "T%d" % i, "destinos": ["d%d" % i]} for i in range(6)],
                                        {"deps": [{"tabela": "T%d" % j, "depende_de": "T%d" % i}
                                                  for j, ds in self.REFS.items() for i in ds]}),
                         [[0, 1, 2], [3, 5], [4]])

    def test_filho_so_depois_do_pai_juntado(self):
        f = _fila({1: {0}}, 2)
        f.pegar()
        self.assertTrue(f.relatar(0))  # relatada: o estado ainda está no gravador
        self.assertEqual(f.livres, set())
        self.assertNotIn(1, f.preparadas)
        self.assertTrue(f.espera(0))  # o gravador devolve o estado já
        self.assertEqual(f.juntar([0]), ([0], [1]))

    def test_dividida_libera_o_filho_so_com_todas_as_partes_juntadas(self):
        f = _fila({1: {0}}, 2, grandes={0: 900}, partes={0: 3})
        self.assertEqual(f.livres, {(0, 0), (0, 1), (0, 2)})
        for _ in range(3):
            f.pegar()
        self.assertFalse(f.relatar(0))
        self.assertFalse(f.relatar(0))
        self.assertTrue(f.relatar(0))
        self.assertEqual(f.juntar([0, 0]), ([], []))
        self.assertEqual(f.juntar([0]), ([0], [1]))

    def test_elegiveis_e_puladas(self):
        f = _fila({1: {0}, 2: {1}}, 3, puladas={0})
        self.assertEqual(f.livres, {(1, 0)})  # a pulada conta como concluída
        self.assertIsNone(f.pegar(frozenset({(2, 0)})))  # só pega tarefa pronta quando o gravador nasceu
        self.assertEqual(f.pegar(frozenset({(1, 0)}))[1], 1)

    def test_liberacao_do_depara(self):
        f = _fila({1: {0}, 2: {0}}, 3)
        f.pegar()
        f.relatar(0)
        f.juntar([0])
        self.assertFalse(f.livre(0))  # 1 e 2 ainda usam
        f.preparar([1, 2])
        for _ in range(2):
            i = f.pegar()[1]
            f.relatar(i)
            f.juntar([i])
        self.assertTrue(all(f.livre(j) for j in range(3)))


def _foto(cc, ctl):
    foto = {}
    with cc.cursor() as c:
        c.execute("SELECT tabela_origem, chave_original, entidade_destino, id_destino IS NULL, hash_linha, hash_destino,"
                  " regra_recusa, gravidade_recusa FROM `%s`.conector_origem ORDER BY 1, 2, 3" % ctl)
        foto["conector_origem"] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT tabela_origem, chave_original, regra, gravidade, detalhe FROM `%s`.pendencia"
                  " ORDER BY 1, 2, 3, 4, 5" % ctl)
        foto["pendencia"] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT DISTINCT tabela_origem, onda FROM `%s`.conector_tabela_concluida ORDER BY 1, 2" % ctl)
        foto["marcas"] = [tuple(x) for x in c.fetchall()]
    return foto


class Equivalencia(unittest.TestCase):
    def _rodar(self, fatia):
        from sante_conector import conferencia
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo(fatia))
        fotos, tempos, entregues = {}, {}, []
        pegar0 = paralelo._Fila.pegar

        def pegar(self_, elegiveis=None):  # toda tarefa entregue: as tabelas ligadas antes já juntadas
            r = pegar0(self_, elegiveis)
            if r is not None:
                entregues.append((r[0][0], self_.refs[r[0][0]] <= self_.feitas))
            return r
        for modo, env in (("ondas", {"CONECTOR_ONDAS": "1"}), ("fila", {"CONECTOR_ONDAS": ""})):
            with mock.patch.dict(os.environ, dict(env, CONECTOR_GRAVADORES="3")), \
                    mock.patch.object(paralelo._Fila, "pegar", pegar):
                t0 = time.monotonic()
                r = conferencia.conferir(fatia, depois_da_primeira=lambda cc, m=modo: fotos.__setitem__(
                    m, _foto(cc, ctl)))
                tempos[modo] = round(time.monotonic() - t0, 2)
            self.assertEqual(r["erros"], [], modo)
        self.assertTrue(entregues)
        self.assertEqual([i for i, ok in entregues if not ok], [])
        for k in fotos["ondas"]:
            self.assertEqual(fotos["fila"][k], fotos["ondas"][k], k)
        print("fila x ondas %s: %d linhas no conector_origem, segundos %s" % (
            fatia, len(fotos["fila"]["conector_origem"]), tempos))

    def test_exemplo(self):
        self._rodar("exemplo")

    def test_exemplo_v2(self):
        self._rodar("exemplo_v2")

    def test_exemplo_w2(self):  # tabela lenta e duas cadeias independentes (perfil da W2)
        self._rodar("exemplo_w2")


if __name__ == "__main__":
    unittest.main()
