"""G3 (recusas f3, lista de referência de mat/med sem nome e com preço 0), com dados falsos e sem banco:
- sem nome: a descrição do item do espelho pelo código; sem item no espelho, a descrição presumida, com a pendência
  `semente_valor_presumido` visível na linha;
- preço 0 na linha sem nome é preço não informado (nulo): o item entra sem linha de preço (nunca 0 como preço), com a mesma pendência;
- a conferência da edição conta só as linhas de preço."""
import datetime
import types
import unittest

from sante_conector import semente_espelho

LIC = semente_espelho.licenciados()


class _Cur:
    def __init__(self, gravadas, itens):
        self.gravadas, self.itens, self.ult, self.rowcount = gravadas, itens, None, 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.ult = (sql, args)

    def nextset(self):
        return False

    def fetchall(self):
        sql, args = self.ult
        if sql.startswith("SELECT codigo_referencia, descricao FROM item_referencia_matmed"):
            return [(c, self.itens[c]) for c in args[1:] if c in self.itens]
        return [("edicao_espelho",), ("tabela_espelho",)]

    def fetchone(self):
        sql, args = self.ult
        if "COUNT(*)" in sql:  # linhas de preço gravadas na edição
            return (sum(1 for n in self.gravadas.get((args[0], args[1]), [])
                        if n["preco_fabrica"] is not None or n["preco_maximo_consumidor"] is not None),)
        return None


class _Cx:
    def __init__(self, cur):
        self.c = cur

    def cursor(self):
        return self.c

    def commit(self):
        pass


class _Lt:
    # ID, COD, NOME, VALOR, DATA (dados falsos)
    LINHAS = [(1, "100", "", "12,50", datetime.date(2025, 5, 1)),  # sem nome, item no espelho
              (2, "200", "", "3", datetime.date(2025, 5, 1)),  # sem nome, sem item no espelho: presumida
              (3, "300", None, "0", datetime.date(2025, 5, 1)),  # sem nome e preço 0: não informado
              (4, "400", "Outro falso", "7", datetime.date(2025, 5, 1))]

    def tabelas(self):
        return ["LR"]

    def chave_primaria(self, t):
        return ["ID"]

    def ler_tudo(self, t, colunas):
        todas = ["ID", "COD", "NOME", "VALOR", "DATA"]
        return colunas, iter([tuple(r[todas.index(c)] for c in colunas) for r in self.LINHAS])


DECL = {"simpro": {"fontes": [{"tabela": "LR", "campos": {"codigo": "COD", "descricao": "NOME", "tipo_produto": "=outro",
                                                           "preco_maximo_consumidor": "VALOR", "#edicao": "DATA",
                                                           "#vigencia": "DATA"}}]}}


def _lic(gravadas):
    def gerar(cat, nome, ed, vig, _a, validas, _b):
        gravadas[(cat, ed)] = list(validas)
        return "SQL", None
    return types.SimpleNamespace(LinhaInvalida=LIC.LinhaInvalida, FONTES={"simpro": ("matmed", "Simpro")},
                                 LAYOUTS=LIC.LAYOUTS, NORMALIZAR=LIC.NORMALIZAR, GERAR={"matmed": gerar},
                                 blocos=lambda cmds: [])


class SementeG3(unittest.TestCase):
    def test_validar_descricao_e_preco_zero(self):
        linhas = [("LR", "1", {"codigo": "100", "descricao": "", "tipo_produto": "outro",
                               "preco_maximo_consumidor": "5"}),
                  ("LR", "2", {"codigo": "200", "descricao": None, "tipo_produto": "outro",
                               "preco_maximo_consumidor": "5"}),
                  ("LR", "3", {"codigo": "300", "descricao": "", "tipo_produto": "outro",
                               "preco_maximo_consumidor": "0,00"}),
                  ("LR", "5", {"codigo": "500", "descricao": "Com nome", "tipo_produto": "outro",
                               "preco_maximo_consumidor": "0"}),
                  ("LR", "4", {"codigo": "", "descricao": "", "tipo_produto": "outro",
                               "preco_maximo_consumidor": "5"})]
        val, rec, _donos, fora, _pr = semente_espelho._validar(LIC, "matmed", linhas, {"100": "Descrição do espelho"})
        por = {v["codigo"]: v for v in val}
        self.assertEqual(por["100"]["descricao"], "Descrição do espelho")
        self.assertNotIn("_presumido", por["100"])
        self.assertEqual(por["200"]["descricao"], "Item sem descrição na origem (código 200)")
        self.assertTrue(por["200"]["_presumido"])
        self.assertIsNone(por["300"]["preco_maximo_consumidor"])  # nunca 0 como preço
        self.assertTrue(por["300"]["_preco_nao_informado"] and por["300"]["_presumido"])
        self.assertEqual(por["300"]["descricao"], "Item sem descrição na origem (código 300)")
        self.assertEqual(str(por["500"]["preco_maximo_consumidor"]), "0")  # com nome: como antes
        self.assertNotIn("_presumido", por["500"])
        self.assertEqual(fora, [("LR", "4", "obrigatoria_vazia")])  # sem código continua recusada
        self.assertEqual(semente_espelho._com_linha_de_preco(val), 3)

    def test_sem_descr_o_caminho_antigo_nao_muda(self):
        linhas = [("LR", "1", {"codigo": "100", "descricao": "", "tipo_produto": "outro",
                               "preco_maximo_consumidor": "5"})]
        _val, rec, _d, _f, _p = semente_espelho._validar(LIC, "matmed", linhas)
        self.assertEqual(rec, {"obrigatoria_vazia": 1})

    def test_sql_sem_linha_de_preco_para_item_sem_preco(self):
        corpo, _ = LIC.GERAR["matmed"]("simpro", "Simpro", "2025-05-01", "2025-05-01", None, [], False)
        texto = "\n".join(getattr(corpo, "comandos", [corpo]))
        self.assertIn("WHERE t.tipo_alteracao = 'exclusao' OR t.preco_fabrica IS NOT NULL OR "
                      "t.preco_maximo_consumidor IS NOT NULL", texto)
        with self.assertRaises(LIC.LinhaInvalida):  # o arquivo do fornecedor sem preço continua recusado
            LIC.NORMALIZAR["matmed"]({"codigo": "1", "descricao": "x", "tipo_produto": "outro"})

    def test_semear_presumidas_visiveis_e_conferencia_pelas_linhas_de_preco(self):
        gravadas = {}
        cur = _Cur(gravadas, {"100": "Descrição do espelho"})
        res = semente_espelho.semear(_Lt(), _Cx(cur), decl=DECL, lic=_lic(gravadas), chaves=True)
        ed = res["simpro"]["2025-05-01"]
        self.assertEqual((ed["validas"], ed["espelho"], ed["conferido"], ed["situacao"]), (4, 3, True, "semeada"))
        self.assertEqual((ed["presumidas"], ed["sem_preco_informado"]), (2, 1))
        # K3: a presumida está no espelho: coberta (descarte provado) e marcada para o aviso, nunca recusa
        self.assertEqual(sorted(res["_cobertos"]["LR"]), ["1", "2", "3", "4"])
        self.assertEqual(sorted(res["_presumidos"]["LR"]), ["2", "3"])
        self.assertEqual(res["_recusas_linhas"], {})
        self.assertEqual({v["codigo"]: v["descricao"] for v in gravadas[("simpro", "2025-05-01")]}["100"],
                         "Descrição do espelho")



class _Log:
    def __init__(self):
        self.linhas = []

    def linha(self, texto):
        self.linhas.append(texto)


class _Painel:  # o motor: Placar(ao_evento=Painel._evento) e Painel.log
    def __init__(self):
        self.log = _Log()

    def _evento(self, tipo, t):
        pass


class CargaK3(unittest.TestCase):
    """K3: a linha da origem coberta pela semente com valor presumido fecha como coberto_pelo_espelho com o aviso
    semente_valor_presumido; e a linha de tempo do preparo vai ao log da execução."""

    def _cm(self):
        from sante_conector import carga_mapa
        cm = object.__new__(carga_mapa.CargaMapa)
        cm.pend = []
        cm._pendencia = lambda t, ch, regra, grav, *a, **k: cm.pend.append((t, ch, regra, grav, k.get("recusa", False)))
        cm._cobertos_espelho = {"LR": {"1", "2"}}
        cm._presumidos_espelho = {"LR": {"2"}}
        cm._recusas_semente = {"LR": {"9": "semente_codigo_repetido"}}
        return cm

    def test_presumida_coberta_com_aviso_nunca_recusa(self):
        from sante_conector import carga
        cm, filtro = self._cm(), ("licenca_nao_comprovada", "baixa")
        self.assertEqual(cm._licenca_espelho("LR", "2", filtro), (carga.COBERTO_PELO_ESPELHO, "baixa"))
        self.assertIn(carga.COBERTO_PELO_ESPELHO, carga.FECHADAS)
        self.assertEqual(cm.pend, [("LR", "2", "semente_valor_presumido", "media", False)])
        cm.pend.clear()
        self.assertEqual(cm._licenca_espelho("LR", "1", filtro), (carga.COBERTO_PELO_ESPELHO, "baixa"))
        self.assertEqual(cm._licenca_espelho("LR", "9", filtro), ("semente_codigo_repetido", "media"))
        self.assertEqual(cm._licenca_espelho("LR", "7", filtro), filtro)
        self.assertEqual(cm.pend, [])

    def test_linha_de_tempo_do_preparo_no_log(self):
        from sante_conector import carga
        cm, painel = self._cm(), _Painel()
        cm.placar = carga.Placar(ao_evento=painel._evento)
        t = cm._tempo_preparo("semente do espelho", 0.0)
        self.assertGreater(t, 0)
        cm._tempo_preparo("fila começa", None)
        self.assertRegex(painel.log.linhas[0], r"^preparo do mapa: semente do espelho \d+\.\d s$")
        self.assertEqual(painel.log.linhas[1], "preparo do mapa: fila começa")
        cm.placar = None  # sem painel: nada, sem erro
        cm._tempo_preparo("x", 0.0)


if __name__ == "__main__":
    unittest.main()
