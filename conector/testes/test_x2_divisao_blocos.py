"""X-2 (ensaio 12): (1) a tabela que a X-1 poda não é dividida por faixa (a poda só arma na tabela inteira num gravador;
a parte de tabela dividida guardava vistas, origem e de-para da faixa até o fim, ~400 B por linha na TBCABTRILHA);
(2) o hash por bloco do diferencial é feito em fluxo, sem guardar o hash de 16 B de cada linha até o fim da tabela, e dá
o MESMO resumo que a lista inteira."""
import hashlib
import os
import unittest
from unittest import mock

from sante_conector import carga_mapa, mapa, paralelo, sincronizar
from sante_conector.leitor import hash_bloco


class X2Divisao(unittest.TestCase):
    def setUp(self):
        me = mapa.carregar_execucao()
        alvo = {"TBCABTRILHA", "TBVLRMEM"}
        pres = {t["tabela"] for t in me.get("tabelas", [])} | alvo
        self.pl = {p["tabela"]: p for p in carga_mapa.planejar(me, pres)}
        self.cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)

    def test_tabela_podada_nao_divide(self):
        with mock.patch.dict(os.environ, {"CONECTOR_X1": ""}):
            ok, motivo = paralelo.motivo_divisao(self.cm, self.pl["TBCABTRILHA"], {"TBCABTRILHA": 32907894})
        self.assertFalse(ok)
        self.assertIn("X-2", motivo)

    def test_tabela_fora_da_poda_segue_a_regra_antiga(self):
        # TBVLRMEM (3 destinos) fica fora da poda: a decisão não é a da X-2 (segue as outras condições)
        with mock.patch.dict(os.environ, {"CONECTOR_X1": ""}), \
                mock.patch.object(paralelo, "divisivel_spec", return_value=False):
            ok, motivo = paralelo.motivo_divisao(self.cm, self.pl["TBVLRMEM"], {"TBVLRMEM": 6186813})
        self.assertFalse(ok)
        self.assertNotIn("X-2", motivo)

    def test_tabela_menor_que_o_minimo_segue_a_regra_antiga(self):
        with mock.patch.dict(os.environ, {"CONECTOR_X1": ""}), \
                mock.patch.object(paralelo, "divisivel_spec", return_value=False):
            ok, motivo = paralelo.motivo_divisao(self.cm, self.pl["TBCABTRILHA"], {"TBCABTRILHA": 2000000})
        self.assertNotIn("X-2", motivo)

    def test_x1_desligada_volta_a_regra_antiga(self):
        with mock.patch.dict(os.environ, {"CONECTOR_X1": "0"}), \
                mock.patch.object(paralelo, "divisivel_spec", return_value=False):
            ok, motivo = paralelo.motivo_divisao(self.cm, self.pl["TBCABTRILHA"], {"TBCABTRILHA": 32907894})
        self.assertNotIn("X-2", motivo)


class X2HashBloco(unittest.TestCase):
    def test_mesmo_resumo_da_lista_inteira(self):
        hs = [hashlib.blake2b(str(i).encode(), digest_size=16).digest() for i in range(10000)]
        hb = sincronizar.HashBloco()
        for h in hs:
            hb.add(h)
        self.assertEqual(len(hb), len(hs))
        self.assertEqual(hb.digest(), bytes.fromhex(hash_bloco([h.hex() for h in hs])))
        self.assertEqual(sincronizar._resumo_bloco(hb), sincronizar._resumo_bloco(hs))

    def test_memoria_constante(self):
        import tracemalloc
        hb = sincronizar.HashBloco()
        h = b"\x01" * 16
        tracemalloc.start()
        a = tracemalloc.get_traced_memory()[0]
        for _ in range(200000):
            hb.add(h)
        b = tracemalloc.get_traced_memory()[0]
        tracemalloc.stop()
        self.assertLess((b - a) / 200000, 1.0)  # antes: lista com 16 B + objeto bytes (~64 B) por linha


if __name__ == "__main__":
    unittest.main()
