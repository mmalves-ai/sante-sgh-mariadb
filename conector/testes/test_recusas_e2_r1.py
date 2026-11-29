"""recusas-e2 R1: referência simples junto de regra explícita. O motor só resolve a referência simples com a regra
`chave_origem` (posta por `planejar` quando a declaração não traz regra); com outra regra (inteiro, inteiro_zero_nulo,
texto...) gravava o código cru da origem como id, sem aviso (2.378 FK 1452 no ensaio 2, MFCTAREC DEV=C). Agora o
verificar_mapa recusa a linha e o motor recusa o plano. Mapa sintético, sem banco."""
import unittest

from sante_conector import carga_mapa, mapa
from sante_conector.carga import ErroCarga

DDL = {"filho": {"colunas": ["id", "pai_id", "codigo"], "create": "CREATE TABLE filho (\n id bigint,\n pai_id bigint,\n"
                 " codigo int,\n CONSTRAINT fk_filho_pai FOREIGN KEY (pai_id) REFERENCES pai (id)\n);", "fks": []}}


def _decl(coluna, destino, regra="", via=""):
    return {"tabela": "FILHO", "coluna": coluna, "destino": destino, "regra": regra, "depara": "", "via": via}


def _mapa(*cols, geradas=(), ddl=None):
    m = {"tabelas": [{"tabela": "FILHO", "tabelas_destino": "filho", "ordem": "2", "chave": "ID"},
                     {"tabela": "PAI", "tabelas_destino": "pai", "ordem": "1", "chave": "ID"}],
         "colunas": list(geradas), "colunas_decl": [_decl("ID", "filho.codigo", "inteiro")] + list(cols), "deps": [],
         "valores": []}
    if ddl is not None:
        m["ddl"] = ddl
    return m


class RegraDesligaReferencia(unittest.TestCase):
    def test_toda_regra_explicita_com_ref_simples_recusada(self):
        for regra in ("inteiro", "inteiro_zero_nulo", "texto", "codigo_char"):
            m = _mapa(_decl("PAI", "filho.pai_id", regra, "ref:PAI"))
            erros = mapa.erros_regra_desliga_referencia(m["colunas_decl"], m["colunas"], DDL)
            self.assertEqual(len(erros), 1, regra)
            self.assertIn("FILHO.PAI -> filho.pai_id", erros[0])
            with self.assertRaises(ErroCarga) as e:  # o motor recusa no preparo do plano, nunca grava cru
                carga_mapa.planejar(m, {"FILHO", "PAI"}, frozenset())
            self.assertIn("FILHO.PAI", str(e.exception))

    def test_sem_regra_ou_chave_origem_ou_encadeada_passa(self):
        for c in (_decl("PAI", "filho.pai_id", "", "ref:PAI"), _decl("PAI", "filho.pai_id", "chave_origem", "ref:PAI"),
                  _decl("PAI", "filho.pai_id", "inteiro", "ref:PAI.COD")):
            m = _mapa(c)
            self.assertEqual(mapa.erros_regra_desliga_referencia(m["colunas_decl"], m["colunas"], DDL), [])
            (p,) = carga_mapa.planejar(m, {"FILHO", "PAI"}, frozenset())
            (col,) = [x for x in p["colunas"]["filho"] if x["destino"] == "pai_id"]
            self.assertTrue(col.get("passos") or col["regra"] == "chave_origem")

    def test_referencia_gerada_com_regra_so_recusada_em_chave_estrangeira(self):
        g = [{"tabela": "FILHO", "coluna": "PAI", "referencia": "PAI", "regra": "chave_origem", "depara": ""}]
        fk = _mapa(_decl("PAI", "filho.pai_id", "inteiro"), geradas=g, ddl=DDL)
        self.assertEqual(len(mapa.erros_regra_desliga_referencia(fk["colunas_decl"], g, DDL)), 1)
        self.assertRaises(ErroCarga, carga_mapa.planejar, fk, {"FILHO", "PAI"}, frozenset())
        cod = _mapa(_decl("PAI", "filho.codigo", "inteiro"), geradas=g, ddl=DDL)  # o código da origem por decisão
        self.assertEqual(mapa.erros_regra_desliga_referencia(cod["colunas_decl"], g, DDL), [])

    def test_mapa_real_sem_regra_que_desliga_referencia(self):
        d = mapa.carregar_execucao()  # no container não há DDL: a ref:T declarada (a recusa da FK gerada é do verificar)
        self.assertEqual(mapa.erros_regra_desliga_referencia(d["colunas_decl"], d["colunas"], {}), [])
        self.assertTrue(carga_mapa.planejar(d, {r["tabela"] for r in d["tabelas"]}, frozenset()))


if __name__ == "__main__":
    unittest.main()
