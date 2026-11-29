"""M1 (carga-unica): o resultado da semente refeito em objetos novos é igual ao original (as mesmas chaves cobertas,
recusadas e presumidas que a carga usa) e a medição por marco só traz tamanhos."""
import io
import json
import sys
import unittest
from unittest import mock

from sante_conector import memoria, paralelo


class M1Memoria(unittest.TestCase):
    def test_recompactar_igual_e_novo(self):
        chaves = ["%06d|E1" % i for i in range(5000)]
        orig = {"brasindice": {"E1": {"situacao": "semeada", "origem": 5000}},
                "_cobertos": {"FCREFUND": chaves[:4000]}, "_recusas_linhas": {"TBVLRMEM": {k: "semente_x" for k in chaves[4000:]}},
                "_presumidos": {"FCREFUND": chaves[:10]}}
        esperado = json.loads(json.dumps(orig))
        caixa = [orig]
        novo = memoria.recompactar(caixa)
        assert caixa == []
        assert novo == esperado
        assert novo["_cobertos"]["FCREFUND"][0] is not chaves[0]  # objeto novo (não prende a arena da leitura)


    def test_marco_so_tamanhos(self):
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            m = memoria.marco("teste", {"tabela": "X"})
        assert m["rss_mb"] is None or m["rss_mb"] > 0
        assert set(m) >= {"rss_mb", "privado_mb", "tabela"}
        assert err.getvalue().startswith("conector memoria marco teste: {")
        memoria.liberar()


    def test_medir_pendencias_lista(self):
        class CM:
            def __init__(self):
                self.pend = [("T", "1", "r", "baixa")] * 3
                self.pend_dobradas = {("T", "r", "baixa", None): 7}
        m = paralelo.medir(CM())
        assert m["pendencias_lista"] == 3 and m["pendencias"] == 10
