"""carga-m M6b (achados R''-2 e R''-3 da revisão da M6). Sem banco: os métodos reais com o cursor falso da M6.

R''-2: a filha leve (recusa em cascata, sem o resumo verdadeiro: `RESUMO_LEVE`) vista de novo nunca vira "alterada"
nem gera `alteracao_aguarda_sincronizar`: é a mesma recusa (regra reemitida, conta como igual), pela chave repetida na
mesma execução e pela cópia por pickle do de-para (gravador que renasce).

R''-3: o teto `DETALHES_MAX` vale só para a contagem em memória; a linha Agregada gravada leva o detalhe inteiro, e o
excedente se junta igual em todos os processos (os detalhes com nome são os de menor `_ordem_detalhe`, não os
primeiros que chegaram; o coordenador refaz a escolha sobre as contagens juntadas). Só dados sintéticos."""
import pickle
import random
import unittest
from unittest import mock

from sante_conector import carga
from sante_conector.depara_compacto import RESUMO_LEVE, DePara, e_leve
from testes.test_m6_memoria_pendencias import _carga, _Cur

H = bytes(range(16))


def _carga_leve():
    cg = _carga()
    cg.vistas, cg.existente, cg.img, cg.reprocessar = {}, {"TFIL": DePara()}, 1, False
    cg._avisos_ant = {"TFIL": {}}
    cg.cont = {"puladas_iguais": 0, "alteradas_aguardam": 0}
    return cg


def _regras(cg):
    return [p[2] for p in cg._buf]


class FilhaLeveRevista(unittest.TestCase):
    def test_chave_repetida_na_mesma_execucao(self):
        cg = _carga_leve()
        self.assertEqual(cg._situacao("TFIL", "k1", H)[0], "nova")
        cg._recusar("TFIL", "k1", "filha", H, "pai_pendente", "alta")
        self.assertTrue(e_leve(cg.existente["TFIL"]["k1"]))
        cg._commit()
        sit, ant = cg._situacao("TFIL", "k1", H)  # a mesma chave de novo
        self.assertEqual(sit, "igual")
        self.assertEqual(ant[1], RESUMO_LEVE)
        self.assertEqual(_regras(cg), ["pai_pendente"])  # a mesma recusa, nunca alteracao_aguarda_sincronizar
        self.assertEqual(cg.cont["alteradas_aguardam"], 0)
        self.assertEqual(cg.cont["puladas_iguais"], 1)

    def test_gravador_que_renasce_com_o_de_para_por_pickle(self):
        cg = _carga_leve()
        cg._recusar("TFIL", "k1", "filha", H, "pai_pendente", "critica")
        cg._commit()
        filho = _carga_leve()
        filho.existente = pickle.loads(pickle.dumps(cg.existente))  # a cópia herdada pelo gravador que renasce
        self.assertTrue(e_leve(pickle.loads(pickle.dumps(filho.existente["TFIL"]["k1"]))))  # por valor
        sit, _ = filho._situacao("TFIL", "k1", bytes(range(1, 17)))  # o resumo verdadeiro (qualquer) da linha
        self.assertEqual(sit, "igual")
        self.assertEqual([(p[2], p[3]) for p in filho._buf], [("pai_pendente", "critica")])
        self.assertEqual(filho.cont["alteradas_aguardam"], 0)

    def test_recusada_completa_alterada_segue_alterada(self):
        cg = _carga_leve()
        cg._recusar("TFIL", "k2", "filha", H, "regra_violada", "alta")  # não é cascata: linha completa
        cg._commit()
        self.assertFalse(e_leve(cg.existente["TFIL"]["k2"]))
        self.assertEqual(cg._situacao("TFIL", "k2", bytes(range(1, 17)))[0], "alterada")
        self.assertIn("alteracao_aguarda_sincronizar", _regras(cg))


class _CurGrava(_Cur):
    def execute(self, sql, args=()):
        super().execute(sql, args)
        if sql.startswith("INSERT") and "quantidade" in sql:
            self.con.agregadas.append((args[4], args[5]))
            self.con.det_id[self.lastrowid] = args[4]
        elif sql.startswith("UPDATE") and "quantidade=quantidade+" in sql:  # soma na linha agregada do processo
            self.con.agregadas.append((self.con.det_id[args[2]], args[0]))


def _carga_det():
    cg = _carga()
    cg.cr.agregadas, cg.cr.det_id = [], {}
    cg.cr.cursor = lambda *a: _CurGrava(cg.cr)
    return cg


def _agregar(cg, dets, commit_cada=7):
    for i, d in enumerate(dets):
        cg._nova_atual = ("T", str(i))
        cg._pendencia("T", str(i), "valor_presumido", "baixa", d)
        cg._nova_atual = None
        if (i + 1) % commit_cada == 0:
            cg._commit()
    cg._commit()


class DetalheInteiroEDeterminado(unittest.TestCase):
    MAX = 5

    def setUp(self):
        p = mock.patch.object(carga, "DETALHES_MAX", self.MAX)
        p.start()
        self.addCleanup(p.stop)
        self.dets = ["presumido %d" % (i % 23) for i in range(200)]  # 23 detalhes distintos, repetidos

    def test_linha_agregada_gravada_tem_o_detalhe_inteiro(self):
        cg = _carga_det()
        _agregar(cg, self.dets)
        gravadas = {}
        for d, n in cg.cr.agregadas:
            gravadas[d] = gravadas.get(d, 0) + n
        self.assertNotIn(carga.DETALHE_DEMAIS, gravadas)
        self.maxDiff = None
        self.assertEqual(gravadas, {d: self.dets.count(d) for d in set(self.dets)})  # cada detalhe inteiro
        dob = cg.pend_dobradas
        self.assertEqual(sum(dob.values()), 200)
        self.assertEqual(len([k for k in dob if k[3] != carga.DETALHE_DEMAIS]), self.MAX)  # a memória segue limitada
        self.assertLessEqual(len(cg._agreg), self.MAX)

    def test_excedente_igual_em_qualquer_ordem_e_divisao(self):
        ref = _carga_det()
        _agregar(ref, self.dets)
        esperado = dict(ref.pend_dobradas)
        for semente in range(4):
            dets = list(self.dets)
            random.Random(semente).shuffle(dets)
            # coordenador e dois gravadores (a cópia herdada no fork), cada um com uma parte, em ordem diferente
            coord = _carga_det()
            _agregar(coord, dets[:60])
            somas = dict(coord.pend_dobradas)
            for parte in (dets[60:130], dets[130:]):
                g = _carga_det()
                g.pend_dobradas = dict(coord.pend_dobradas)
                g.__dict__["_det_vistos"] = pickle.loads(pickle.dumps(coord._det_vistos))
                base = dict(g.pend_dobradas)
                with mock.patch.object(carga, "EM_GRAVADOR", [True]):
                    _agregar(g, parte)
                for k, v in g.pend_dobradas.items():  # a diferença do gravador volta como soma por chave
                    somas[k] = somas.get(k, 0) + v - base.get(k, 0)
            coord.pend_dobradas = {k: v for k, v in somas.items() if v}
            coord._placar_rebase()  # normalizar_contagens depois de juntar
            self.assertEqual({k: v for k, v in coord.pend_dobradas.items() if v}, esperado, semente)

    def test_gravador_zera_a_chave_em_vez_de_apagar(self):
        g = _carga_det()
        with mock.patch.object(carga, "EM_GRAVADOR", [True]):
            _agregar(g, ["d%d" % i for i in range(40)])
        self.assertTrue(all(v >= 0 for v in g.pend_dobradas.values()))
        self.assertEqual(sum(g.pend_dobradas.values()), 40)
        self.assertEqual(len([k for k, v in g.pend_dobradas.items() if v and k[3] != carga.DETALHE_DEMAIS]), self.MAX)


if __name__ == "__main__":
    unittest.main()
