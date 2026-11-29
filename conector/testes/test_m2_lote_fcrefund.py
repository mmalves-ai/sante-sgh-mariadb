"""carga-unica M2: a FCREFUND (preço de referência de mat/med) no caminho em lote. A fonte da tabela (adotar:codigo,
citada pela edição agrupada por TAB) e a edição de migração viram cabeçalho: a 1ª linha de cada TAB cria ou adota linha a
linha (mesma ordem, mesmos ids); as outras adotam a fonte no bloco quando a mescla é nula (`_mescla_nula`) e usam a edição
já resolvida. Equivalência na fatia sintética l8_01 ampliada: `novo` = `antigo` (`CONECTOR_SEM_LOTE=1`) nos destinos, no
conector_origem e nas pendências, com os mesmos ids; `antes` (FCREFUND fora de CONECTOR_V6B_TABELAS) mede o antes. Só
dados falsos e contagens."""
import datetime
import decimal
import os
import re
import time
import unittest

from sante_conector import carga_mapa, conferencia, controle, sintetica
from sante_conector.sintetica_d import l8_01

N = int(os.environ.get("M2_N", "600"))
_orig_linhas, _orig_prep = l8_01.linhas, l8_01.PREPARO_DESTINO
DESTINOS = ("fonte_referencia_matmed", "edicao_referencia_matmed", "item_referencia_matmed", "preco_referencia_matmed",
            "historico_mescla_migracao")
# TAB 7: a fonte já existe com outro nome (mescla com conflito em toda linha: linha a linha, como antes)
PREP = _orig_prep + (";INSERT INTO fonte_referencia_matmed (codigo, descricao, tipo_fonte, criado_em) VALUES"
                     " ('matmed_7', 'Fonte anterior falsa', 'propria', UTC_TIMESTAMP(3))")


def _sem_hora(x):
    """O momento da carga (texto ISO no resumo da edição) difere entre as execuções: fora da comparação."""
    return re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", "<hora>", x) if isinstance(x, str) else x


def _linha(ins, t, **v):
    ins(t, [v.get(c) for c, _, _ in l8_01.COLS[t]])


def _linhas_mista(r, ins, repete, tabs=(4, 5, 6, 7), n=N):
    """Várias TAB próprias (4, 5, 6 sem nome, 7 com a fonte anterior divergente); a cada `repete` linhas, o código
    repete o anterior (outra data, preço divergente, às vezes outro nome: adoção do item com mescla); 1 em 9 com a data
    sentinela (vigência da carga, presumida); 1 em 50 sem preço (CHECK, recusa)."""
    esp = _orig_linhas(r, ins)
    for cod, nome in ((4, "Tabela propria falsa 4"), (5, "Tabela propria falsa 5"), (6, None), (7, "Tabela falsa 7")):
        _linha(ins, "TBCTRMEM", COD=cod, NOME=nome, REF_BRA="N", REF_SIMP="N", SITUACAO="A")
    d0 = datetime.date(2024, 1, 1)
    for i in range(n):
        tab = tabs[(i * len(tabs)) // n]
        rep = repete and i % repete == 1
        cod = 20000 + (i - 1 if rep else i)
        data = datetime.date(1899, 12, 30) if i % 9 == 4 else d0 + datetime.timedelta(days=i)
        valor = None if i % 50 == 7 else decimal.Decimal("%d.25" % (10 + i % 13))
        nome = "Item falso %d" % (i - 1 if rep and i % 2 else i)
        _linha(ins, "FCREFUND", TAB=tab, COD=cod, CLASSIF=1, COD_ALFA="A", DATA=data, VALOR=valor, NOME=nome,
               UNIDADE="UN", LABORA="Lab falso")
    return esp


class CheckEmPython(unittest.TestCase):
    def test_tres_valores(self):
        """A CHECK `algum preço` e a de domínio, avaliadas em Python com a lógica de três valores; o resto, no servidor."""
        alg = carga_mapa._check_tokens("`operacao` = 'exclusao' or `preco_fabrica` is not null or"
                                       " `preco_maximo_consumidor` is not null")
        ok = carga_mapa._check_avaliar
        self.assertIs(ok(alg, {"operacao": "inclusao", "preco_fabrica": None, "preco_maximo_consumidor": None}), False)
        self.assertIs(ok(alg, {"operacao": "inclusao", "preco_fabrica": None, "preco_maximo_consumidor": 1}), True)
        self.assertIsNone(ok(alg, {"operacao": None, "preco_fabrica": None, "preco_maximo_consumidor": None}))
        dom = carga_mapa._check_tokens("`operacao` in ('inclusao','alteracao','exclusao')")
        self.assertIs(ok(dom, {"operacao": "outra"}), False)
        self.assertIs(ok(dom, {"operacao": "inclusao"}), True)
        self.assertIs(ok(dom, {"operacao": "Inclusão"}), carga_mapa._NAO_SEI)  # igual só pela colação: no servidor
        self.assertIs(ok(carga_mapa._check_tokens("not (`v` >= 0)"), {"v": decimal.Decimal("-1")}), True)
        self.assertIsNone(carga_mapa._check_tokens("char_length(`x`) > 0"))
        self.assertIs(ok(carga_mapa._check_tokens("`a` = `b`"), {"a": carga_mapa._NAO_NULO, "b": 1}),
                      carga_mapa._NAO_SEI)  # id preenchido depois: comparação, no servidor
        per = carga_mapa._check_tokens("`fim` is null or `fim` >= `ini` or `p` between 0 and 100")
        self.assertIs(ok(per, {"fim": None, "ini": "x", "p": None}), True)  # OR curto: o lado incerto não importa
        self.assertIs(ok(per, {"fim": datetime.date(2020, 1, 1), "ini": datetime.date(2021, 1, 1),
                               "p": decimal.Decimal(101)}), False)
        self.assertIs(ok(per, {"fim": "x", "ini": 1, "p": 101}), carga_mapa._NAO_SEI)
        self.assertEqual(carga_mapa._check_padrao("'ativo'"), "ativo")
        js = carga_mapa._check_tokens("json_valid(`dados`)")
        self.assertIs(ok(js, {"dados": '{"a":1}'}), True)
        self.assertIsNone(ok(js, {"dados": None}))
        self.assertIs(ok(js, {"dados": '{"a":NaN}'}), carga_mapa._NAO_SEI)
        self.assertIs(carga_mapa._check_padrao("current_timestamp()"), carga_mapa._NAO_SEI)
        self.assertIs(ok(carga_mapa._check_tokens("`a` is not null"), {"a": carga_mapa._NAO_NULO}), True)


class LoteFcrefund(unittest.TestCase):
    def test_lote_igual_ao_linha_a_linha(self):
        """Casos difíceis: código repetido a cada 3 linhas (adoção do item linha a linha), sentinela, recusa, fonte
        anterior divergente e tabela sem nome."""
        self._rodar(lambda r, ins: _linhas_mista(r, ins, 3), "casos")

    def test_mistura_medida(self):
        """1 em 20 repete o código, duas tabelas com nome (o caso comum da origem): a medida do ganho."""
        res = self._rodar(lambda r, ins: _linhas_mista(r, ins, 20, (4, 5), 3 * N), "medida", 3 * N)
        self.assertGreater(res["novo"][2], 3 * N * 3 // 4)

    def _foto(self, cc, ctl, foto):
        with cc.cursor() as c:
            for tb in DESTINOS:
                c.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND"
                          " TABLE_NAME=%s AND COLUMN_NAME NOT IN ('criado_em', 'alterado_em', 'ocorrido_em') ORDER BY"
                          " ORDINAL_POSITION", (tb,))
                cols = [x[0] for x in c.fetchall()]
                if cols:
                    c.execute("SELECT %s FROM `%s` ORDER BY 1" % (", ".join("`%s`" % x for x in cols), tb))
                    foto[tb] = [tuple(_sem_hora(y) for y in x) for x in c.fetchall()]
            c.execute("SELECT tabela_origem, chave_original, entidade_destino, id_destino, hash_linha, hash_destino,"
                      " regra_recusa, gravidade_recusa FROM `%s`.conector_origem ORDER BY 1, 2, 3" % ctl)
            foto["conector_origem"] = [tuple(x) for x in c.fetchall()]
            c.execute("SELECT tabela_origem, chave_original, regra, gravidade, detalhe, quantidade FROM `%s`.pendencia"
                      " ORDER BY 1, 2, 3, 4, 5" % ctl)
            foto["pendencia"] = [tuple(x) for x in c.fetchall()]

    def _rodar(self, linhas, rot, nf=N):
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo("l8_01"))
        cls = carga_mapa.CargaMapa
        orig = {k: getattr(cls, k) for k in ("_tabela", "_esvaziar")}
        med = {}

        def tabela(self, p):
            if p["tabela"] != "FCREFUND" or "t" in med:
                return orig["_tabela"](self, p)
            med["blocos"], med["adiadas"], t0 = 0, -len(self._fila or ()), time.perf_counter()
            try:
                return orig["_tabela"](self, p)
            finally:
                med["t"] = time.perf_counter() - t0
                med["srv"] = self.cont.get("lote_check_no_servidor", 0)

        def esvaziar(self):
            if "blocos" in med and "t" not in med and self._fila and not self._esvaziando:
                med["blocos"] += 1 if med["adiadas"] + len(self._fila) > 0 else 0
                med["adiadas"] += len(self._fila)
            return orig["_esvaziar"](self)
        fotos, res = {}, {}
        nomes = ("CONECTOR_SEM_LOTE", "CONECTOR_GRAVADORES", "CONECTOR_V6B_TABELAS")
        ant = {k: os.environ.get(k) for k in nomes}
        os.environ["CONECTOR_GRAVADORES"] = "1"
        l8_01.linhas, l8_01.PREPARO_DESTINO = linhas, PREP
        cls._tabela, cls._esvaziar = tabela, esvaziar
        try:
            for modo, sem, v6b in (("novo", "", "TBMATMED,FCREFUND"), ("antes", "", "TBMATMED"),
                                   ("antigo", "1", "TBMATMED,FCREFUND")):
                os.environ["CONECTOR_SEM_LOTE"], os.environ["CONECTOR_V6B_TABELAS"] = sem, v6b
                fotos[modo] = {}
                med.clear()
                r = conferencia.conferir("l8_01", depois_da_primeira=lambda cc, f=fotos[modo]:
                                         self._foto(cc, ctl, f))
                res[modo] = (sorted(map(str, r["erros"])), med.get("t"), med.get("adiadas", 0), med.get("blocos", 0),
                             med.get("srv"))
        finally:
            l8_01.linhas, l8_01.PREPARO_DESTINO = _orig_linhas, _orig_prep
            for k, x in orig.items():
                setattr(cls, k, x)
            for k, x in ant.items():
                if x is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = x
        n = nf + 7
        print("M2 %s CHECK avaliadas no servidor (novo): %s" % (rot, res["novo"][4]))
        for modo in res:
            print("M2 " + rot + " %s: FCREFUND %d linhas em %.2f s (%.0f linhas/s); %d linhas adiadas em %d blocos" % (
                modo, n, res[modo][1], n / res[modo][1], res[modo][2], res[modo][3]))
        pend = {}
        for x in fotos["novo"]["pendencia"]:
            if x[0] == "FCREFUND":
                pend[x[2]] = pend.get(x[2], 0) + (x[5] or 1)
        print("M2 %s pendências da FCREFUND (novo): %s" % (rot, sorted(pend.items())))
        self.assertGreater(pend.get("adotado_existente", 0), nf // 2)  # a fonte (e o item repetido) adotados
        self.assertIn("mescla_conflito_origem_guardada", pend)  # fonte anterior divergente e item com outro nome
        self.assertGreater(res["novo"][2], nf // 2)  # a maior parte da FCREFUND vai ao bloco
        self.assertEqual(res["novo"][0], res["antigo"][0])
        for tb in fotos["novo"]:
            self.assertEqual(fotos["novo"][tb], fotos["antigo"][tb], tb)
            self.assertEqual(fotos["novo"][tb], fotos["antes"][tb], tb)
        return res


if __name__ == "__main__":
    unittest.main()
