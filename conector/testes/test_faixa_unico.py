"""carga-velocidade V2-a: divisão por faixa da tabela barrada só pelo índice único do destino. A contagem prévia na
origem (uma consulta, só contagem) libera a divisão quando nenhum grupo do índice se repete entre faixas; com a
repetição a tabela vai inteira. Prova de equivalência na fatia sintética `exemplo_v2` (dados falsos): dividida x
inteira (CONECTOR_FAIXA=0) dão as mesmas linhas por chave da origem, o mesmo conector_origem (fora o id reservado por
gravador) e as mesmas pendências."""
import os
import unittest
from unittest import mock

from sante_conector import controle, paralelo, sintetica
from sante_conector.sintetica_d import exemplo_v2

G = exemplo_v2.G


def _foto(cc, ctl, foto):
    with cc.cursor() as c:
        for tb, cols in (("exv_grande", "d.codigo, d.nome"), ("exv_trilha", "d.nome, d.elo")):
            c.execute("SELECT o.chave_original, %s FROM `%s` d JOIN `%s`.conector_origem o ON o.id_destino = d.id AND"
                      " o.entidade_destino LIKE %%s ORDER BY 1" % (cols, tb, ctl), (tb + "%",))
            foto[tb] = [tuple(x) for x in c.fetchall()]
            c.execute("SELECT COUNT(*), COUNT(DISTINCT id) FROM `%s`" % tb)
            foto[tb + "#n"] = tuple(c.fetchone())
        c.execute("SELECT tabela_origem, chave_original, entidade_destino, id_destino IS NULL, hash_linha, hash_destino,"
                  " regra_recusa, gravidade_recusa FROM `%s`.conector_origem ORDER BY 1, 2, 3" % ctl)
        foto["conector_origem"] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT tabela_origem, chave_original, regra, gravidade, detalhe FROM `%s`.pendencia"
                  " ORDER BY 1, 2, 3, 4, 5" % ctl)
        foto["pendencia"] = [tuple(x) for x in c.fetchall()]


class Classificacao(unittest.TestCase):
    """O índice único diante da divisão, sem banco (`_indice_por_linha`)."""
    COLS = {"ID": {"codigo_tipo": 8, "escala": 0}, "COD": {"codigo_tipo": 8, "escala": 0},
            "TXT": {"codigo_tipo": 37, "escala": 0}, "PAI": {"codigo_tipo": 16, "escala": 0}}

    @staticmethod
    def _cm(via_pai="", estrategia="", tabela_pai="P"):
        """Mapa mínimo do pai `P` (destino `pai`), com a `via` dada na coluna dele."""
        return type("CM", (), {"mapa_exec": {
            "tabelas": [{"tabela": tabela_pai, "tabelas_destino": "pai", "estrategia": estrategia}],
            "colunas_decl": [{"tabela": tabela_pai, "coluna": "COD", "destino": "pai.codigo", "via": via_pai}]}})()

    def _r(self, specs, cols, ddest=None, cm=None):
        p = {"tabela": "T", "chave": ["ID"], "colunas": {"d": specs}}
        ddest = ddest or {c: (True, None, False, None) for c in cols}
        return paralelo._indice_por_linha(cm or self._cm(), p, "d", cols, ddest, self.COLS)[0]

    def test_pai_que_junta_chaves_nao_conta(self):
        """Revisão W1: pai adotado/agrupado/complementado/de-para dá o mesmo id a duas chaves: 'nao'."""
        sp = [{"coluna": "PAI", "destino": "a", "regra": "chave_origem", "referencia": "P"}]
        self.assertEqual(self._r(sp, ["a"], cm=self._cm()), "contar")
        for via in ("adotar:codigo", "agrupar:COD", "complementa", "complementa_ou_cria", "adotar_maior:codigo",
                    "adotar_ativo:codigo"):
            self.assertEqual(self._r(sp, ["a"], cm=self._cm(via)), "nao", via)
        self.assertEqual(self._r(sp, ["a"], cm=self._cm(estrategia="depara_catalogo_oficial")), "nao")
        self.assertEqual(self._r(sp, ["a"], cm=self._cm(tabela_pai="OUTRA")), "nao")  # pai fora do mapa
        self.assertEqual(self._r(sp, ["a"], cm=type("CM", (), {})()), "nao")  # sem mapa: seguro

    def test_casos(self):
        sp = lambda c, d, **k: dict({"coluna": c, "destino": d}, **k)  # noqa: E731
        self.assertEqual(self._r([sp("COD", "a")], ["a", "elo"]), "livre")  # elo fora do mapa, nulo
        self.assertEqual(self._r([sp("ID", "a", regra="inteiro"), sp("TXT", "b")], ["b", "a"]), "livre")
        self.assertEqual(self._r([sp("COD", "a", regra="inteiro"), sp("=x", "b")], ["a", "b"]), "contar")
        self.assertEqual(self._r([sp("PAI", "a", regra="chave_origem", referencia="P")], ["a"]), "contar")
        self.assertEqual(self._r([sp("TXT", "a")], ["a"]), "nao")  # texto: sem caixa nem acento no banco
        self.assertEqual(self._r([sp("PAI", "a", regra="chave_origem", referencia="P>X>Q")], ["a"]), "nao")
        self.assertEqual(self._r([sp("COD", "a", depara="m")], ["a"]), "nao")
        self.assertEqual(self._r([sp("#seq_livre:A:B", "a")], ["a"]), "nao")
        self.assertEqual(self._r([sp("COD", "a")], ["a", "g"], {"a": (True, None, False, None),
                                                               "g": (False, None, True, None)}), "nao")  # gerada

    def test_seq_faixa_nao_divide(self):
        with mock.patch.dict(os.environ, {"CONECTOR_FAIXA": "", "CONECTOR_FAIXA_MIN": "10"}):
            p = {"tabela": "T", "chave": ["ID"], "destinos": ["d"], "opcoes": {},
                 "colunas": {"d": [{"coluna": "#seq_faixa:A+B", "destino": "numero"}]}}
            self.assertFalse(paralelo.divisivel_spec(p, 100))


class EquivalenciaDividida(unittest.TestCase):
    def _cenario(self, dup):
        from sante_conector import conferencia
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo("exemplo_v2"))
        fotos, decisoes, contagens = {}, {}, {}
        orig_m, orig_r = paralelo.motivo_divisao, paralelo._repetidas_entre_faixas
        exemplo_v2.DUPLICATA_ENTRE_FAIXAS = dup
        try:
            for modo, env in (("dividida", {"CONECTOR_FAIXA": "", "CONECTOR_FAIXA_MIN": "100"}),
                              ("inteira", {"CONECTOR_FAIXA": "0", "CONECTOR_FAIXA_MIN": ""})):
                dec, cont = decisoes[modo], contagens[modo] = [], []

                def motivo(cm, p, c, dec=dec):
                    r = orig_m(cm, p, c)
                    dec.append((p["tabela"], r[0], r[1]))
                    return r

                def repetidas(cm, t, ch, cols, cont=cont):
                    n = orig_r(cm, t, ch, cols)
                    cont.append((t, tuple(cols), n))
                    return n
                fotos[modo] = {}
                with mock.patch.dict(os.environ, dict(env, CONECTOR_GRAVADORES="3")), \
                        mock.patch.object(paralelo, "motivo_divisao", motivo), \
                        mock.patch.object(paralelo, "_repetidas_entre_faixas", repetidas):
                    r = conferencia.conferir("exemplo_v2", depois_da_primeira=lambda cc, f=fotos[modo]: _foto(
                        cc, ctl, f))
                self.assertEqual(r["erros"], [], modo)
        finally:
            exemplo_v2.DUPLICATA_ENTRE_FAIXAS = False
        self.assertEqual(sorted(fotos["dividida"]), sorted(fotos["inteira"]))
        for tb in fotos["dividida"]:
            self.assertEqual(fotos["dividida"][tb], fotos["inteira"][tb], tb)
        return fotos["dividida"], decisoes, contagens

    def test_sem_repeticao_entre_faixas_divide(self):
        foto, dec, cont = self._cenario(False)
        prim = {t: (ok, m) for t, ok, m in dec["dividida"][:2]}
        self.assertTrue(prim[G][0], prim[G][1])
        self.assertIn("uq_exv_grande_codigo", prim[G][1])
        self.assertTrue(prim[exemplo_v2.T][0], prim[exemplo_v2.T][1])  # elo nulo: sem contagem
        self.assertEqual(cont["dividida"], [(G, ("CODIGO",), 0)])  # a repetição na mesma faixa não conta
        self.assertEqual(cont["inteira"], [])
        self.assertEqual(foto["exv_grande#n"], (exemplo_v2.N, exemplo_v2.N))
        self.assertEqual(sum(1 for x in foto["pendencia"] if x[2] == "restricao_destino_1062"), 1)

    def test_repeticao_entre_faixas_vai_inteira(self):
        foto, dec, cont = self._cenario(True)
        prim = {t: (ok, m) for t, ok, m in dec["dividida"][:2]}
        self.assertFalse(prim[G][0])
        self.assertIn("1 grupos de CODIGO repetidos entre faixas", prim[G][1])
        self.assertTrue(prim[exemplo_v2.T][0])
        self.assertEqual(cont["dividida"], [(G, ("CODIGO",), 1)])
        self.assertEqual(sum(1 for x in foto["pendencia"] if x[2] == "restricao_destino_1062"), 2)


if __name__ == "__main__":
    unittest.main()
