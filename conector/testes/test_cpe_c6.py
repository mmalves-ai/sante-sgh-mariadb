"""CPE-C6 (08/12/2026), pelo COMPORTAMENTO do motor sobre o plano real do mapa e linhas falsas:
1. o `pai_inexistente` da coluna que um `@id:` (senao) preenche só fica adiado quando o secundário criado marca
   `valor_presumido` (sem ele, o pai ausente ficaria sem sinal visível);
2. o cadastro de salas adota pela chave única (estabelecimento + código) a sala que o conector criou pelo ato
   (`adotar_implicito:`), substituindo-a (sem 1062; a situação `inativa` e a descrição presumida saem);
3. `texto_em_blob`: o byte de controle sai e o texto fica, com a pendência baixa `texto_controle_removido`; byte nulo
   em mais de 10% do conteúdo segue recusado. Só dados falsos."""
import contextlib
import copy
import unittest

from sante_conector import carga_mapa
try:
    from testes import test_cpe_c4_resultado as c4, test_cpe_c2_grupos as c2
except ImportError:
    import test_cpe_c4_resultado as c4
    import test_cpe_c2_grupos as c2


class PaiAdiadoSoComPresumido(c4.SalaAusenteDoCadastro):
    def test_secundario_sem_presumido_nao_adia_o_pai_inexistente(self):
        p = copy.deepcopy(self.p)
        for c in p["colunas"]["sala_cirurgica"]:
            if c["coluna"].startswith("=~"):
                c["coluna"] = "=" + c["coluna"][2:]  # a descrição deixa de ser presumida: nenhum sinal visível
        g = c4._PelaGravacao(self.cm, p, self._lin("X1"))
        self.assertEqual([dt for dt, _ in g.gravado], ["sala_cirurgica", "ato_cirurgico"])
        self.assertNotIn("valor_presumido", g.pend_)
        self.assertIn("pai_inexistente", g.pend_)  # o pai ausente fica visível

    def test_secundario_presumido_adia(self):
        g = c4._PelaGravacao(self.cm, self.p, self._lin("X1"))
        self.assertIn("valor_presumido", g.pend_)
        self.assertNotIn("pai_inexistente", g.pend_)


class _Banco:
    """sala_cirurgica e conector_origem falsos: só o que `_adotar_implicita` consulta e grava."""

    def __init__(self, origem, ligada_ao_cadastro=False):
        self.origem, self.ligada, self.sql = origem, ligada_ao_cadastro, []

    def todas(self, sql, args=()):
        if sql.startswith("SELECT id FROM `sala_cirurgica`"):
            return [(901,)] if args == (1, "X1") else []
        if sql.startswith("SELECT origem FROM"):
            return [(self.origem,)]
        if "conector_origem" in sql:
            return [(1,)] if self.ligada and args[2] == "CCSALAS" else []
        raise AssertionError(sql)

    @contextlib.contextmanager
    def c(self):
        b = self

        class _Cur:
            def execute(self, sql, args=()):
                b.sql.append((sql, list(args)))
        yield _Cur()


INFO = {"id": (False, "bigint", None, False, None), "estabelecimento_id": (False, "bigint", None, False, None),
        "codigo": (False, "varchar", None, False, None), "descricao": (False, "varchar", None, False, None),
        "descricao_resumida": (True, "varchar", None, False, None), "situacao": (False, "varchar", None, True, None),
        "origem": (False, "varchar", None, True, None), "criado_em": (False, "datetime", 3, False, None),
        "versao": (False, "int", None, True, None)}


class CadastroAdotaSalaImplicita(unittest.TestCase):
    def setUp(self):
        self.p = c4._plano("CCSALAS")

    def _cm(self, banco):
        cm = c4._mk({}, {})
        cm.info, cm.ctl, cm._linha, cm.cont = {"sala_cirurgica": INFO}, "ctl", ("CCSALAS", "9"), {}
        cm._todas, cm._c, cm._inserir = banco.todas, banco.c, lambda dt, v: 555
        return cm

    def test_mapa_declara_e_tira_do_bloco(self):
        self.assertEqual(self.p["opcoes"]["sala_cirurgica"]["adotar_implicito"], ["estabelecimento_id", "codigo"])
        self.assertFalse(c4._mk({}, {})._adiavel(self.p, adotar=True))

    def test_principal_passa_a_chave_da_implicita(self):
        class G(c4._PelaGravacao):
            def _gravar_ou_adotar(self, dt, v, *a, **k):
                self.kw = k
                return super()._gravar_ou_adotar(dt, v, *a, **k)
        g = G(c4._mk({}, {}), self.p, c4._linha(self.p, COD="X1", NOME="Sala 1"))
        self.assertEqual(g.kw.get("implicito"), ["estabelecimento_id", "codigo"])

    def test_sala_criada_pelo_ato_e_adotada_e_substituida(self):
        b = _Banco("migracao")
        cm = self._cm(b)
        v = {"estabelecimento_id": 1, "unidade_cirurgica_id": 5, "codigo": "X1", "descricao": "Sala 1"}
        self.assertEqual(cm._gravar_ou_adotar("sala_cirurgica", v, None, implicito=["estabelecimento_id", "codigo"]),
                         (901, True))
        (sql, args), = b.sql
        self.assertIn("`descricao`=%s", sql)
        self.assertIn("`situacao`=DEFAULT(`situacao`)", sql)  # a `inativa` da implícita sai
        self.assertIn("`descricao_resumida`=DEFAULT(`descricao_resumida`)", sql)
        for fixa in ("origem", "criado_em", "versao", "id`="):
            self.assertNotIn("`%s" % fixa if fixa.endswith("=") else "`%s`=" % fixa, sql)
        self.assertEqual(args[-1], 901)
        self.assertEqual(cm.cont["implicitas_adotadas"], 1)

    def test_sala_do_produto_ou_do_proprio_cadastro_nao_e_adotada(self):
        v = {"estabelecimento_id": 1, "codigo": "X1", "descricao": "Sala 1"}
        for b in (_Banco("sistema"), _Banco("migracao", ligada_ao_cadastro=True)):
            cm = self._cm(b)
            self.assertEqual(cm._gravar_ou_adotar("sala_cirurgica", v, None, implicito=["estabelecimento_id", "codigo"]),
                             (555, False))  # insere como antes (a chave repetida do próprio cadastro: 1062)
            self.assertEqual(b.sql, [])

    def test_sem_a_opcao_insere(self):
        b = _Banco("migracao")
        self.assertEqual(self._cm(b)._gravar_ou_adotar("sala_cirurgica", {"estabelecimento_id": 1, "codigo": "X1"},
                                                       None), (555, False))


class ObservacaoComByteDeControle(unittest.TestCase):
    def test_texto_fica_sem_o_byte_com_pendencia_baixa(self):
        p = c2._plano("PRITEMRECEITA")
        cm = c2.motor()
        cm.subtipo = {"OBSERVACAO": 0}
        crus = "Tomar após\x01 o almoço".encode("cp1252")
        v, pend, rec = c2._rodar(cm, p, "receita_medica_item", {"POSOLOGIA": "1 comprimido", "QUANTIDADE": "1 caixa",
                                                                "OBSERVACAO": crus}, {"observacao"})
        self.assertIsNone(rec)
        self.assertEqual(v.get("observacao"), "Tomar após o almoço")
        self.assertIn("texto_controle_removido", pend)
        self.assertEqual(carga_mapa.GRAVIDADE_REGRA["texto_controle_removido"], "baixa")

    def test_binario_de_verdade_segue_recusado(self):
        p = c2._plano("PRITEMRECEITA")
        cm = c2.motor()
        cm.subtipo = {"OBSERVACAO": 0}
        v, pend, rec = c2._rodar(cm, p, "receita_medica_item", {"POSOLOGIA": "1 comprimido", "QUANTIDADE": "1 caixa",
                                                                "OBSERVACAO": b"PK\x00\x00\x01\x00ab"}, {"observacao"})
        self.assertIsNone(v.get("observacao"))
        self.assertIn("valor_fora_do_dominio", pend)


if __name__ == "__main__":
    unittest.main()
