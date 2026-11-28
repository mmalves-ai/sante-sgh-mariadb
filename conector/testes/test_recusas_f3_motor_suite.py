"""Recusas da carga, fase 3: correções do motor pedidas pela suíte do conector (dados falsos, sem banco).

- `pendencia_se_nulo` de coluna que um `@id:<secundário>` com `senao` ainda preenche: adiada (`adia`), registrada só
  se a coluna ficar nula (L6-15, leito com o quarto implícito);
- coluna `so_criacao` fora do resumo dos dois lados; a linha criada pelo `complementa_ou_cria` com o id gravado no
  resumo (L6-15, TBACOMODLEITO e TBLEITO);
- `senao_destino` descartado leva as pendências das colunas do alternativo (L7-06, GEUSERS e a trilha);
- adoção por `adotar:` sem mesclar constante nem presumida da declaração (L7-05, GELIMLOC e o local de estoque).
"""
import unittest
from unittest import mock

from sante_conector import carga_mapa


def _cm():
    c = object.__new__(carga_mapa.CargaMapa)
    c._info = lambda dt: {}
    c._atualizar = None
    c._converter = lambda t, chave, p, linha, col, valor, pend, **k: (valor, None, None)
    return c


def _plano(com_quarto=True):
    p = {"tabela": "T", "destinos": ["leito"] + (["quarto"] if com_quarto else []),
         "opcoes": {"leito": {"complementa": True, "cria": True}, "quarto": {"antes": True}},
         "colunas": {"leito": [
             {"coluna": "ID", "destino": "id"},
             {"coluna": "COD", "destino": "codigo"},
             {"coluna": "QUARTO", "destino": "quarto_id"},
             {"coluna": "@id:quarto", "destino": "quarto_id", "senao": True,
              "pendencia_se_nulo": "quarto_inexistente_na_origem"},
             {"coluna": "=1", "destino": "estabelecimento_id", "so_criacao": True}]}}
    if com_quarto:
        p["colunas"]["quarto"] = [{"coluna": "=~Quarto presumido", "destino": "nome"},
                                  {"coluna": "COD", "destino": "codigo"}]
    return p


class ValoresDaLinhaCriada(unittest.TestCase):
    linha = {"ID": None, "COD": "7", "QUARTO": None}

    def test_so_criacao_fora_do_resumo_e_id_criado(self):
        c = _cm()
        vals, campos, pend, recusa, _ = c._valores(_plano(), self.linha, "1")
        self.assertIsNone(recusa)
        (_, v), = vals["leito"]
        (nomes, cs), = campos["leito"]
        self.assertEqual(v.get("estabelecimento_id"), "1")       # vai no INSERT da linha criada
        self.assertNotIn("estabelecimento_id", nomes)             # fora do resumo (o _destino não a relê)
        self.assertNotIn("id", v)                                 # o id é do destino
        self.assertIs(cs[nomes.index("id")], carga_mapa._ID_CRIADO)  # trocado pelo id gravado antes do resumo
        self.assertIn(("pai_inexistente_criado", "baixa"), pend)

    def test_pendencia_se_nulo_adiada_com_o_secundario_a_gravar(self):
        c = _cm()
        _, _, pend, _, _ = c._valores(_plano(), self.linha, "1")
        x, = [y for y in pend if y[0] == "quarto_inexistente_na_origem"]
        self.assertTrue(getattr(x, "adia", False))
        self.assertEqual(x.col, ("leito", "quarto_id"))
        self.assertIn(("quarto", "nome"), c._fixas)               # presumida: fora da mescla da adoção
        self.assertNotIn(("quarto", "codigo"), c._fixas)          # lida da origem

    def test_pendencia_se_nulo_sem_secundario_fica_como_antes(self):
        c = _cm()
        _, _, pend, _, _ = c._valores(_plano(False), self.linha, "1")
        x, = [y for y in pend if y[0] == "quarto_inexistente_na_origem"]
        self.assertFalse(getattr(x, "adia", False))

    def test_destino_pula_so_criacao(self):
        c = _cm()
        c.ctl = "ctl"
        sqls = []
        c._todas = lambda sql, args=(): sqls.append(sql) or []
        p = _plano()
        p["duas_fases"] = set()
        for col in p["colunas"]["leito"]:
            col.setdefault("regra", "texto")
            col.setdefault("referencia", None)
            col.setdefault("depara", None)
        c._destino(p, "leito", "leito", True)
        self.assertIn("d.`codigo`", sqls[0])
        self.assertNotIn("estabelecimento_id", sqls[0])


def _pv(dest, regra="vigencia_sem_fonte", grav="baixa"):
    pend = [(regra, grav)]
    carga_mapa._marcar_destino(pend, 0, dest)
    return pend[0]


class SenaoDestinoDescartado(unittest.TestCase):
    dts = ["local_usuario", "trilha"]
    p = {"opcoes": {"local_usuario": {"senao_destino": {"destino": "trilha", "coluna": "usuario_id"}}},
         "colunas": {"local_usuario": [], "trilha": []}}

    def test_alternativo_descartado_leva_as_pendencias_dele(self):
        vals = {"local_usuario": [("", {"usuario_id": 5})], "trilha": [("", {"entidade_id": 5})]}
        campos = {"local_usuario": [([], [])], "trilha": [([], [])]}
        principal = _pv("local_usuario", "valor_presumido")
        pend = [principal, _pv("trilha")]
        self.assertIsNone(carga_mapa.CargaMapa._senao_destino(self.p, self.dts, vals, campos, pend, None))
        self.assertEqual(vals["trilha"], [])
        self.assertEqual(pend, [("valor_presumido", "baixa")])   # a do principal fica
        self.assertIs(pend[0], principal)

    def test_com_o_gatilho_a_pendencia_do_alternativo_fica(self):
        vals = {"local_usuario": [("", {"usuario_id": 5})], "trilha": [("", {"entidade_id": 5})]}
        campos = {"local_usuario": [([], [])], "trilha": [([], [])]}
        pend = [_pv("trilha")]
        r = carga_mapa.CargaMapa._senao_destino(self.p, self.dts, vals, campos, pend, ("aplicar_em_sem_linha", "media"))
        self.assertEqual(r, ("local_usuario", "trilha"))
        self.assertEqual(pend, [("vigencia_sem_fonte", "baixa"), ("destino_alternativo", "baixa")])

    def test_marcar_destino_preserva_a_coluna(self):
        pend = [("pai_inexistente", "media")]
        carga_mapa._marcar_coluna(pend, 0, "local_usuario", "usuario_id")
        carga_mapa._marcar_destino(pend, 0, "local_usuario")
        self.assertEqual((pend[0].col, pend[0].dest), (("local_usuario", "usuario_id"), "local_usuario"))
        self.assertEqual(tuple(pend[0]), ("pai_inexistente", "media"))


class AdocaoSemMesclarConstante(unittest.TestCase):
    def _cm(self, atual):
        c = object.__new__(carga_mapa.CargaMapa)
        c.cont, c._linha, c._criadas = {}, ("GELIMLOC", "9"), {"historico_mescla_migracao"}
        exec_, pend = [], []
        cur = mock.MagicMock()
        cur.__enter__.return_value.execute = lambda sql, args=(): exec_.append((sql, args))
        c._c = lambda: cur

        def todas(sql, args=()):
            if "LIMIT 2" in sql:
                return [(41,)]
            cols = sql[len("SELECT "):sql.index(" FROM")].replace("`", "").split(", ")
            return [tuple(atual[k] for k in cols)]
        c._todas = todas
        c._pendencia = lambda *a: pend.append(a)
        return c, exec_, pend

    def test_constante_e_presumida_diferentes_nao_viram_historico(self):
        atual = {"estabelecimento_id": 1, "codigo": "12", "nome": "Almoxarifado", "tipo": "central", "ativo": 1}
        c, exec_, pend = self._cm(atual)
        v = {"estabelecimento_id": 1, "codigo": "12", "nome": "Local de estoque sem cadastro na origem",
             "tipo": "outro", "ativo": 0, "origem": "migracao"}
        fixas = {("local_estoque", "nome"), ("local_estoque", "tipo"), ("local_estoque", "ativo")}
        self.assertEqual(c._gravar_ou_adotar("local_estoque", v, ["estabelecimento_id", "codigo"], fixas=fixas),
                         (41, True))
        self.assertEqual(exec_, [])
        self.assertEqual(pend, [])
        self.assertNotIn("mescla_conflitos", c.cont)

    def test_coluna_da_origem_em_conflito_segue_guardada(self):
        atual = {"estabelecimento_id": 1, "codigo": "12", "nome": "Almoxarifado", "tipo": "central", "ativo": 1}
        c, exec_, pend = self._cm(atual)
        v = {"estabelecimento_id": 1, "codigo": "12", "nome": "Farmácia central", "tipo": "outro"}
        c._gravar_ou_adotar("local_estoque", v, ["estabelecimento_id", "codigo"],
                            fixas={("local_estoque", "tipo")})
        self.assertEqual([a[2] for _, a in exec_], ["nome"])     # só a lida da origem vai ao histórico
        self.assertEqual(pend, [("GELIMLOC", "9", "mescla_conflito_origem_guardada", "baixa")])
        self.assertEqual(c.cont["mescla_conflitos"], 1)


if __name__ == "__main__":
    unittest.main()
