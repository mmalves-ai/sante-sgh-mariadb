"""carga-velocidade L2: tabela SEM chave dividida pela faixa do pai do `#seq:` (paralelo.coluna_pai). Cada parte lê só
as linhas dos seus pais (a 1ª também o pai nulo), ordena pelo hash e numera a ocorrência `#n` e a sequência por pai
como a tabela inteira. Prova na fatia sintética `exemplo_l2` (dados falsos): dividida em 3 partes x inteira
(CONECTOR_FAIXA=0) dão as mesmas chaves `h:<hash>#n` no conector_origem, a mesma sequência por pai e as mesmas
pendências. E o critério (sem banco): só com `#seq:` de uma coluna e nenhuma outra coluna de posição/unicidade."""
import os
import unittest
from unittest import mock

from sante_conector import controle, paralelo, sintetica
from sante_conector.sintetica_d import exemplo_l2


def _spec(colunas, chave=()):
    return {"tabela": "TLAN", "chave": list(chave), "destinos": ["lan"], "opcoes": {}, "colunas": {"lan": colunas}}


class Criterio(unittest.TestCase):
    def test_coluna_pai(self):
        seq = {"coluna": "#seq:ID_CAB", "destino": "sequencia"}
        nome = {"coluna": "NOME", "destino": "nome"}
        self.assertEqual(paralelo.coluna_pai(_spec([seq, nome])), "ID_CAB")
        self.assertEqual(paralelo.coluna_divisao(_spec([seq, nome])), "ID_CAB")
        self.assertIsNone(paralelo.coluna_pai(_spec([nome])))  # sem #seq: sem pai para dividir
        self.assertIsNone(paralelo.coluna_pai(_spec([seq, nome], chave=("ID",))))  # com chave: a divisão é pela chave
        self.assertIsNone(paralelo.coluna_pai(_spec([seq, {"coluna": "#seq:OUTRO", "destino": "s2"}])))
        for c in ("#grupo_seq@A", "#seq_livre:A:B", "#seq_faixa:A", "#retrato", "@unico:x", "#item"):
            self.assertIsNone(paralelo.coluna_pai(_spec([seq, {"coluna": c, "destino": "y"}])), c)
        with mock.patch.dict(os.environ, {"CONECTOR_FAIXA": "", "CONECTOR_FAIXA_MIN": "10"}):
            self.assertTrue(paralelo.divisivel_spec(_spec([seq, nome]), 50))
            self.assertFalse(paralelo.divisivel_spec(_spec([nome]), 50))
            self.assertFalse(paralelo.divisivel_spec(_spec([seq, {"coluna": "X", "destino": "id"}]), 50))


def _foto(cc, ctl, foto):
    with cc.cursor() as c:
        c.execute("SELECT o.chave_original, cab.chave_original, d.sequencia, d.campo, d.valor FROM exl2_lan d JOIN"
                  " `%s`.conector_origem o ON o.id_destino = d.id AND o.entidade_destino LIKE 'exl2_lan%%' LEFT JOIN"
                  " `%s`.conector_origem cab ON cab.id_destino = d.cab_id AND cab.entidade_destino LIKE 'exl2_cab%%'"
                  " ORDER BY 1" % (ctl, ctl))
        foto["exl2_lan"] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT COUNT(cab_id), COUNT(DISTINCT id), COUNT(DISTINCT cab_id, sequencia) FROM exl2_lan")
        foto["exl2_lan#n"] = tuple(c.fetchone())
        c.execute("SELECT tabela_origem, chave_original, entidade_destino, id_destino IS NULL, hash_linha, hash_destino,"
                  " regra_recusa, gravidade_recusa FROM `%s`.conector_origem ORDER BY 1, 2, 3" % ctl)
        foto["conector_origem"] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT tabela_origem, chave_original, regra, gravidade, detalhe FROM `%s`.pendencia"
                  " ORDER BY 1, 2, 3, 4, 5" % ctl)
        foto["pendencia"] = [tuple(x) for x in c.fetchall()]


class EquivalenciaDividida(unittest.TestCase):
    def test_dividida_igual_a_inteira(self):
        from sante_conector import conferencia
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo("exemplo_l2"))
        fotos, decisoes = {}, {}
        orig = paralelo.motivo_divisao
        for modo, env in (("dividida", {"CONECTOR_FAIXA": "", "CONECTOR_FAIXA_MIN": "100"}),
                          ("inteira", {"CONECTOR_FAIXA": "0", "CONECTOR_FAIXA_MIN": ""})):
            dec = decisoes[modo] = []

            def motivo(cm, p, c, dec=dec):
                r = orig(cm, p, c)
                dec.append((p["tabela"], r[0], r[1], len(cm._faixas_divisao(p)) if r[0] else 0))
                return r
            fotos[modo] = {}
            with mock.patch.dict(os.environ, dict(env, CONECTOR_GRAVADORES="3")), \
                    mock.patch.object(paralelo, "motivo_divisao", motivo):
                r = conferencia.conferir("exemplo_l2", depois_da_primeira=lambda cc, f=fotos[modo]: _foto(cc, ctl, f))
            self.assertEqual(r["erros"], [], modo)
        d = {}
        for t, ok, m, nf in decisoes["dividida"]:
            d.setdefault(t, (ok, m, nf))  # a 1ª carga (a 2ª, reexecução, vai inteira)
        self.assertTrue(d[exemplo_l2.L][0], d[exemplo_l2.L][1])
        self.assertIn("por faixa do pai ID_CAB", d[exemplo_l2.L][1])
        self.assertIn("uq_exl2_lan_sequencia", d[exemplo_l2.L][1])  # livre: o pai é a coluna da divisão
        self.assertGreaterEqual(d[exemplo_l2.L][2], 3)  # faixas do pai: 3 partes com 3 gravadores
        self.assertFalse([x for x in decisoes["inteira"] if x[1]])
        self.assertEqual(sorted(fotos["dividida"]), sorted(fotos["inteira"]))
        for tb in fotos["dividida"]:
            self.assertEqual(fotos["dividida"][tb], fotos["inteira"][tb], tb)
        f = fotos["dividida"]
        self.assertTrue(any(k.endswith("#3") for k, *_ in f["exl2_lan"]))  # ocorrências de linhas idênticas
        self.assertEqual(f["exl2_lan#n"][0], f["exl2_lan#n"][2])  # sequência única por pai (fora o pai nulo)
        self.assertTrue(f["pendencia"])  # pai inexistente: as mesmas pendências nas duas


if __name__ == "__main__":
    unittest.main()
