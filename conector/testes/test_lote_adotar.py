"""carga-velocidade V1-a: gravação em bloco de tabela com `adotar:`. A linha sem adoção possível (chave de adoção
normalizada fora do destino) vai ao bloco; a que pode adotar vai linha a linha, e o banco decide como antes.
Equivalência com `CONECTOR_SEM_LOTE=1` na fatia sintética `exemplo_r2` ampliada (só dados falsos): mesmas linhas,
ids, `conector_origem` e pendências."""
import datetime
import decimal
import os
import unittest

from sante_conector import carga_mapa, controle, sintetica
from sante_conector.sintetica_d import exemplo_r2

EXTRA = 60


class ChaveAdocao(unittest.TestCase):
    def test_mais_larga_que_a_igualdade_do_banco(self):
        k = carga_mapa._chave_adocao
        self.assertEqual(k(["José ", 1]), k(["JOSE", "01"]))
        self.assertEqual(k([decimal.Decimal("1.50"), b"a"]), k(["1.5", "A"]))
        self.assertEqual(k([datetime.date(2026, 1, 2)]), k([datetime.datetime(2026, 1, 2, 0, 0)]))
        self.assertEqual(k([True]), k([1]))
        self.assertNotEqual(k(["ab"]), k(["ac"]))

    def test_talvez_case_sem_chave(self):
        """Revisão W1: None (a linha vai linha a linha) onde a normalização não acompanha o banco."""
        k = carga_mapa._chave_adocao
        self.assertIsNone(k(["Øster"]))                     # sobra não ASCII depois da normalização
        self.assertIsNone(k(["a", "Ægir"]))                   # idem, em qualquer coluna da chave
        self.assertIsNone(k(["2026-01-02"]))                 # texto com formato de data
        self.assertIsNone(k([" 02/01/2026 10:00"]))         # data e hora em texto
        self.assertIsNone(k(["10:30"]))                      # hora em texto
        self.assertIsNone(k([datetime.timedelta(hours=10)]))  # TIME do banco
        self.assertIsNone(k([datetime.time(10, 30)]))
        self.assertEqual(k(["Conceição"]), k(["CONCEICAO"]))   # acento latino segue com chave
        self.assertEqual(k(["12"]), ("12",))                 # número em texto segue com chave

    def test_none_no_destino_vai_linha_a_linha(self):
        cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        cm._ad_lote = {"d": ["nome"]}
        cm._ad_chaves = {"d": {("ana",)}}
        self.assertTrue(cm._ad_livre({"d": [("", {"nome": "Bia"})]}))
        self.assertFalse(cm._ad_livre({"d": [("", {"nome": "Ana"})]}))
        self.assertFalse(cm._ad_livre({"d": [("", {"nome": "2026-01-02"})]}))  # a linha sem chave
        cm._ad_chaves["d"].add(None)  # linha do destino sem chave segura
        self.assertFalse(cm._ad_livre({"d": [("", {"nome": "Bia"})]}))


def _linhas_amp(r, ins):
    esp = _orig(r, ins)
    for i in range(EXTRA):
        ins(exemplo_r2.R, [100 + i, "Profissional Extra %d" % i, exemplo_r2.cpf_falso(555000000 + i), "X%d" % i])
    # repete o CPF do último extra (ainda no bloco): adota a pessoa criada no bloco e repete o profissional (1062)
    ins(exemplo_r2.R, [100 + EXTRA, "Profissional Extra %d" % (EXTRA - 1), exemplo_r2.cpf_falso(555000000 + EXTRA - 1),
                       "Rep"])
    esp[exemplo_r2.R]["gravados"] += EXTRA
    esp[exemplo_r2.R]["pendencias"]["restricao_destino_1062"] += 1
    return esp


_orig = exemplo_r2.linhas


class EquivalenciaLoteAdotar(unittest.TestCase):
    def _foto(self, cc, ctl, foto):
        with cc.cursor() as c:
            c.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND"
                      " TABLE_NAME LIKE 'exr\\_%%' OR (TABLE_SCHEMA=DATABASE() AND"
                      " TABLE_NAME='historico_mescla_migracao') ORDER BY TABLE_NAME")
            for (tb,) in c.fetchall():
                c.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND"
                          " TABLE_NAME=%s AND COLUMN_NAME NOT IN ('criado_em', 'alterado_em') ORDER BY"
                          " ORDINAL_POSITION", (tb,))
                cols = [x[0] for x in c.fetchall()]
                c.execute("SELECT %s FROM `%s` ORDER BY 1" % (", ".join("`%s`" % x for x in cols), tb))
                foto[tb] = [tuple(x) for x in c.fetchall()]
            c.execute("SELECT tabela_origem, chave_original, entidade_destino, id_destino, hash_linha, hash_destino,"
                      " regra_recusa, gravidade_recusa FROM `%s`.conector_origem ORDER BY 1, 2, 3" % ctl)
            foto["conector_origem"] = [tuple(x) for x in c.fetchall()]
            c.execute("SELECT tabela_origem, chave_original, regra, gravidade, detalhe FROM `%s`.pendencia"
                      " ORDER BY 1, 2, 3, 4, 5" % ctl)
            foto["pendencia"] = [tuple(x) for x in c.fetchall()]

    def test_bloco_igual_ao_linha_a_linha(self):
        from sante_conector import conferencia
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo("exemplo_r2"))
        livres = []
        orig_livre = carga_mapa.CargaMapa._ad_livre

        def ad_livre(self, vals):
            r = orig_livre(self, vals)
            livres.append(r)
            return r
        fotos, ant = {}, (os.environ.get("CONECTOR_SEM_LOTE"), os.environ.get("CONECTOR_GRAVADORES"))
        os.environ["CONECTOR_GRAVADORES"] = "1"  # um processo só: a contagem das linhas do bloco fica neste
        exemplo_r2.linhas = _linhas_amp
        carga_mapa.CargaMapa._ad_livre = ad_livre
        try:
            for modo, sem in (("lote", ""), ("linha", "1")):
                os.environ["CONECTOR_SEM_LOTE"] = sem
                fotos[modo] = {}
                r = conferencia.conferir("exemplo_r2", depois_da_primeira=lambda cc, f=fotos[modo]: self._foto(
                    cc, ctl, f))
                self.assertEqual(r["erros"], [], modo)
                fotos[modo]["_livres"] = (livres.count(True), livres.count(False))
                del livres[:]
        finally:
            exemplo_r2.linhas, carga_mapa.CargaMapa._ad_livre = _orig, orig_livre
            for nome, x in zip(("CONECTOR_SEM_LOTE", "CONECTOR_GRAVADORES"), ant):
                if x is None:
                    os.environ.pop(nome, None)
                else:
                    os.environ[nome] = x
        # no bloco: os extras novos; linha a linha: as que adotam (2 da fatia e a repetida)
        self.assertEqual(fotos["lote"].pop("_livres"), (EXTRA + 1, 3))
        self.assertEqual(fotos["linha"].pop("_livres"), (0, 0))
        self.assertEqual(len(fotos["lote"]["exr_pessoa"]), EXTRA + 2)
        self.assertEqual(sorted(fotos["lote"]), sorted(fotos["linha"]))
        for tb in fotos["lote"]:
            self.assertEqual(fotos["lote"][tb], fotos["linha"][tb], tb)


class AdotarNulo(unittest.TestCase):
    """G1: `adotar_nulo:<coluna>` (lote_insumo.validade nula do lote SEM_LOTE de data sentinela): a coluna casa também
    NULA com NULA (`<=>`), no caminho linha a linha e no bloco."""
    def test_chave_com_nulo(self):
        k = carga_mapa._chave_adocao
        self.assertEqual(k([None, "Ana"]), k([None, "ANA "]))
        self.assertNotEqual(k([None, "Ana"]), k(["", "Ana"]))
        self.assertNotEqual(k([None, "1"]), k(["none", "1"]))
        self.assertIsNotNone(k([None, "Ana"]))

    def test_livre_com_nulo(self):
        cm = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        cm._ad_lote, cm._ad_nulo = {"d": ("validade", "lote")}, {"d": frozenset({"validade"})}
        cm._ad_chaves = {"d": {carga_mapa._chave_adocao([None, "SEM_LOTE"])}}
        self.assertFalse(cm._ad_livre({"d": [("", {"validade": None, "lote": "sem_lote"})]}))  # adotaria
        self.assertTrue(cm._ad_livre({"d": [("", {"validade": None, "lote": "L1"})]}))
        self.assertFalse(cm._ad_livre({"d": [("", {"validade": None, "lote": "L2"}), ("", {"validade": None,
                                                                                           "lote": "L2"})]}))
        cm._ad_nulo = {}  # sem a opção: a linha com a coluna nula não tem chave (cria, como antes)
        self.assertTrue(cm._ad_livre({"d": [("", {"validade": None, "lote": "sem_lote"})]}))

    def test_mapa_valida(self):
        from sante_conector import mapa
        cols = [{"tabela": "T", "coluna": "A", "destino": "d.a", "via": "adotar:a,b;adotar_nulo:b"}]
        self.assertEqual(mapa.opcoes_destino(cols)["d"]["adotar_nulo"], ["b"])

    def test_bloco_igual_ao_linha_a_linha_com_nulo(self):
        """exemplo_r2 com `adotar:cpf;adotar_nulo:cpf` (a chave de adoção cobre a chave única, como no lote_insumo):
        as linhas sem CPF adotam a primeira pessoa sem CPF (antes: uma pessoa por linha) e o profissional repete a
        pessoa (1062); bloco e linha a linha iguais."""
        import copy
        from sante_conector import conferencia
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo("exemplo_r2"))
        mapa_orig = exemplo_r2.MAPA_TESTE
        m = copy.deepcopy(mapa_orig)
        for c in m["colunas_decl"]:
            if c["tabela"] == exemplo_r2.R and c["coluna"] == "CPF":
                c["via"] = "antes;adotar:cpf;adotar_nulo:cpf"

        def linhas(r, ins):
            esp = _orig(r, ins)
            for i in range(EXTRA):
                ins(exemplo_r2.R, [200 + i, "Sem Cpf %d" % i, None, "S%d" % i])
            e = esp[exemplo_r2.R]
            e["gravados"] += 1  # a primeira sem CPF cria; as outras adotam a pessoa e o profissional dá 1062
            e["pendencias"]["restricao_destino_1062"] += EXTRA - 1
            return esp
        fotos, ant = {}, (os.environ.get("CONECTOR_SEM_LOTE"), os.environ.get("CONECTOR_GRAVADORES"))
        os.environ["CONECTOR_GRAVADORES"] = "1"
        exemplo_r2.linhas, exemplo_r2.MAPA_TESTE = linhas, m
        try:
            for modo, sem in (("lote", ""), ("linha", "1")):
                os.environ["CONECTOR_SEM_LOTE"] = sem
                fotos[modo] = {}
                r = conferencia.conferir("exemplo_r2", depois_da_primeira=lambda cc, f=fotos[modo]:
                                         EquivalenciaLoteAdotar._foto(self, cc, ctl, f))
                self.assertEqual(r["erros"], [], modo)
        finally:
            exemplo_r2.linhas, exemplo_r2.MAPA_TESTE = _orig, mapa_orig
            for nome, x in zip(("CONECTOR_SEM_LOTE", "CONECTOR_GRAVADORES"), ant):
                if x is None:
                    os.environ.pop(nome, None)
                else:
                    os.environ[nome] = x
        sem_cpf = [x for x in fotos["linha"]["exr_pessoa"] if x[1] is None]
        self.assertEqual(len(sem_cpf), 1)  # sem a opção: EXTRA
        self.assertEqual(sorted(fotos["lote"]), sorted(fotos["linha"]))
        for tb in fotos["lote"]:
            self.assertEqual(fotos["lote"][tb], fotos["linha"][tb], tb)


if __name__ == "__main__":
    unittest.main()
