"""carga-velocidade K1: exclusão mútua em vez de precedência na fila (`paralelo.ondas`, `paralelo._Fila`).

Grafo sintético (sem banco):
- a regra de trava (uma tabela complementa/adota o destino que a outra referencia por chave estrangeira) sai de `refs`
  para `conflitos`; as ondas não mudam; com CONECTOR_FILA_PRECEDENCIA=1 (sem `conflitos`) volta à precedência;
- duas tabelas em conflito nunca correm juntas, e qualquer uma pode ir primeiro;
- as pequenas do mesmo destino seguem no mesmo gravador (`seguir`), na ordem do plano, só com o que dependem juntado no
  nascimento dele ou feito por ele; sem `grupo` (modo precedência), nada segue."""
import unittest

from sante_conector import paralelo


def _fila(refs, total, conflitos=None, grupo=None, grandes=None):
    grandes = grandes or {}
    return paralelo._Fila(refs, total, set(), lambda i: [(grandes.get(i, 1), (i, 0), i)], conflitos, grupo)


class Conflitos(unittest.TestCase):
    # 0 cria x; 1 complementa x; 2 grava y, com chave estrangeira para x
    # L1: B acha o pai pelo de-para de C (`ref:C` simples): a ordem entre A e B não muda o resultado
    REF_C = {"coluna": "X", "destino": "x_id", "regra": "chave_origem", "referencia": "C"}
    PLANO = [{"tabela": "C", "destinos": ["x"]},
             {"tabela": "A", "destinos": ["x"], "opcoes": {"x": {"complementa": True}}},
             {"tabela": "B", "destinos": ["y"], "colunas": {"y": [REF_C]}}]
    FKS = {"y": {"x"}}

    def _com_b(self, *cols):
        return self.PLANO[:2] + [{"tabela": "B", "destinos": ["y"], "colunas": {"y": list(cols)}}]

    def test_so_pelo_depara_e_conflito_senao_precedencia(self):
        # L1: busca do pai no banco (cod:, @id:, referência encadeada, espelho) ou sem saber como acha: precedência
        casos = {"cod": dict(self.REF_C, cod=("x", "codigo")), "cod_depois": dict(self.REF_C, cod_depois=("x", "c")),
                 "passos": {"coluna": "X", "destino": "x_id", "regra": "chave_origem", "referencia": "C>K>C",
                            "passos": [{"tabela": "C"}]},
                 "espelho": dict(self.REF_C, espelho={"catalogo": "tuss"}),
                 "@id": {"coluna": "@id:x", "destino": "x_id", "regra": "", "referencia": ""}}
        for nome, col in casos.items():
            plano = self._com_b(self.REF_C, col) if nome != "passos" else self._com_b(col)
            refs, conf = {}, {}
            self.assertEqual(paralelo.ondas(plano, {}, self.FKS, refs, conf), [[0], [1], [2]], nome)
            self.assertEqual(conf, {}, nome)
            self.assertEqual(refs[2], {0, 1}, nome)
        for nome, plano in (("sem colunas", self._com_b()),
                            ("ref de tabela fora do plano", self._com_b(dict(self.REF_C, referencia="Z"))),
                            ("regra sem de-para", self._com_b(dict(self.REF_C, regra="inteiro")))):
            refs, conf = {}, {}
            paralelo.ondas(plano, {}, self.FKS, refs, conf)
            self.assertEqual(conf, {}, nome)
            self.assertIn(1, refs[2], nome)
        refs, conf = {}, {}  # cod: em outra tabela (não o pai) não atrapalha
        paralelo.ondas(self._com_b(self.REF_C, dict(self.REF_C, cod=("w", "codigo"))), {}, self.FKS, refs, conf)
        self.assertEqual(conf, {1: {2}, 2: {1}})

    def test_trava_vira_conflito_e_as_ondas_nao_mudam(self):
        antes, refs0 = paralelo.ondas(self.PLANO, {}, self.FKS, {}), {}
        paralelo.ondas(self.PLANO, {}, self.FKS, refs0)
        self.assertEqual(refs0, {0: set(), 1: {0}, 2: {0, 1}})  # CONECTOR_FILA_PRECEDENCIA=1 / ondas: precedência
        refs, conf = {}, {}
        self.assertEqual(paralelo.ondas(self.PLANO, {}, self.FKS, refs, conf), antes)
        self.assertEqual(antes, [[0], [1], [2]])
        self.assertEqual(refs, {0: set(), 1: {0}, 2: {0}})
        self.assertEqual(conf, {1: {2}, 2: {1}})

    def test_conflito_nao_roda_junto_em_qualquer_ordem(self):
        for primeiro, segundo in ((0, 1), (1, 0)):
            f = _fila({}, 3, {0: {1}, 1: {0}}, grandes={primeiro: 10, segundo: 5, 2: 1})
            self.assertEqual(f.pegar()[1], primeiro)
            self.assertTrue(f.bloqueada(segundo))
            self.assertEqual(f.pegar()[1], 2)  # a sem conflito passa
            self.assertIsNone(f.pegar())  # o outro do par espera a relatada
            self.assertEqual(f.pegaveis(), set())
            f.relatar(primeiro)  # commitada: sem trava
            self.assertEqual(f.pegar()[1], segundo)
        f = _fila({}, 2, {0: {1}, 1: {0}}, grandes={0: 10})
        self.assertEqual(f.pegar(frozenset({(1, 0)}))[1], 1)  # a menor vai primeiro quando o gravador só a vê
        self.assertIsNone(f.pegar())

    def test_sem_conflito_e_a_fila_de_antes(self):
        f = _fila({1: {0}}, 2)
        f.pegar()
        f.relatar(0)
        self.assertIsNone(f.pegar())
        self.assertEqual(f.juntar([0]), ([0], [1]))


class PequenasDoMesmoDestino(unittest.TestCase):
    # 0, 1 e 2 pequenas do destino d (ligadas entre si pela regra do mesmo destino); 3 de outro destino; 2 lê a 3
    REFS = {1: {0}, 2: {0, 1, 3}}
    GRUPO = {0: "d", 1: "d", 2: "d", 3: "e"}

    def test_seguem_no_mesmo_gravador_na_ordem_do_plano(self):
        f = _fila(self.REFS, 4, grupo=self.GRUPO, grandes={3: 5})
        self.assertEqual(f.pegar()[1], 3)
        self.assertEqual(f.pegar()[1], 0)
        f.relatar(0)
        self.assertTrue(f.espera(0))
        self.assertEqual(f.seguir(0, set(), [0]), 1)  # o estado de 0 está no gravador
        self.assertIsNone(f.pegar())
        f.relatar(1)
        self.assertIsNone(f.seguir(1, set(), [0, 1]))  # 2 depende da 3, não juntada no nascimento: devolve o estado
        f.relatar(3)
        f.juntar([3])
        self.assertEqual(f.juntar([0, 1]), ([0, 1], [2]))
        f.preparar([2])
        self.assertEqual(f.pegar()[1], 2)
        f.relatar(2)
        f.juntar([2])
        self.assertTrue(f.acabou())

    def test_segue_com_a_dependencia_juntada_no_nascimento(self):
        f = _fila(self.REFS, 4, grupo=self.GRUPO)
        f.pegar(frozenset({(3, 0)}))
        f.relatar(3)
        f.juntar([3])
        f.pegar()
        f.relatar(0)
        base = set(f.feitas)  # gravador nascido depois da junção da 3
        self.assertEqual(f.seguir(0, base, [0]), 1)
        f.relatar(1)
        self.assertEqual(f.seguir(1, base, [0, 1]), 2)
        f.relatar(2)
        self.assertEqual(f.juntar([0, 1, 2]), ([0, 1, 2], []))
        self.assertTrue(f.acabou())

    def test_nao_segue_com_conflito_correndo_nem_sem_grupo(self):
        f = _fila(self.REFS, 4, conflitos={1: {3}, 3: {1}}, grupo=self.GRUPO, grandes={3: 5})
        f.pegar()
        f.pegar()
        f.relatar(0)
        self.assertIsNone(f.seguir(0, set(), [0]))  # 3 (em conflito com 1) correndo
        f = _fila(self.REFS, 4)  # CONECTOR_FILA_PRECEDENCIA=1: sem grupo
        f.pegar()
        f.relatar(0)
        self.assertIsNone(f.seguir(0, set(), [0]))



class LinhaDoLog(unittest.TestCase):
    def test_linha_no_log_do_painel_e_sem_painel_nada(self):
        class Log:
            linhas = []

            def linha(self, t):
                self.linhas.append(t)

        class Painel:
            log = Log()

            def evento(self, *a):
                pass

        class Placar:
            ao_evento = Painel().evento

        cm = type("Cm", (), {"placar": Placar()})()
        paralelo._linha_log(cm, "preparo da fila: matriz 0.1 s, fks_banco 0.0 s, ondas 0.0 s")
        self.assertEqual(Log.linhas, ["preparo da fila: matriz 0.1 s, fks_banco 0.0 s, ondas 0.0 s"])
        paralelo._linha_log(type("Cm", (), {})(), "x")  # sem painel: nada, sem erro
        self.assertEqual(len(Log.linhas), 1)

if __name__ == "__main__":
    unittest.main()


class CondicaoComCod(unittest.TestCase):
    """Revisão L3: condição com @cod: no filho devolve a precedência (a busca no banco depende da ordem)."""

    def test_cod_na_condicao_volta_a_precedencia(self):
        from sante_conector import paralelo
        plano = [{"tabela": "PAI", "destinos": ["pai"], "colunas": {"pai": []}},
                 {"tabela": "FILHO", "destinos": ["filho"],
                  "colunas": {"filho": [{"coluna": "X", "destino": "pai_id", "referencia": "PAI", "regra": "chave_origem",
                                         "se": "@cod:pai.codigo=X"}]}}]
        idx = {"PAI": 0, "FILHO": 1}
        self.assertFalse(paralelo._ordem_indiferente(plano, idx, {"pai": {0}}, {"filho": {"pai"}}, 1, "pai"))


class SemColunaParaOPai(unittest.TestCase):
    """V7 (L1+): com as colunas no plano e nenhuma podendo apontar para o pai, a chave fica NULL: ordem indiferente."""

    def _ind(self, *cols):
        from sante_conector import paralelo
        plano = [{"tabela": "PAI", "destinos": ["pai"], "colunas": {"pai": []}},
                 {"tabela": "OUTRA", "destinos": ["grupo"], "colunas": {"grupo": []}},
                 {"tabela": "FILHO", "destinos": ["filho"], "colunas": {"filho": list(cols)}}]
        idx = {"PAI": 0, "OUTRA": 1, "FILHO": 2}
        return paralelo._ordem_indiferente(plano, idx, {"pai": {0}, "grupo": {1}}, {"filho": {"pai", "grupo"}}, 2, "pai")

    def test_sem_coluna_para_o_pai_e_indiferente(self):
        nome = {"coluna": "NOME", "destino": "descricao", "regra": "texto", "referencia": ""}
        grupo = {"coluna": "@id:grupo", "destino": "grupo_id", "regra": "", "referencia": ""}
        ref_outra = {"coluna": "G", "destino": "grupo_id", "regra": "chave_origem", "referencia": "OUTRA"}
        self.assertTrue(self._ind(nome, grupo, ref_outra))
        from unittest import mock
        import os
        with mock.patch.dict(os.environ, {"CONECTOR_L1_SEM_COLUNA": "0"}):  # a regra anterior
            self.assertFalse(self._ind(nome, grupo))
        for col in ({"coluna": "P", "destino": "pai_id", "regra": "inteiro", "referencia": ""},  # o nome do pai
                    {"coluna": "P", "destino": "dono_id", "regra": "inteiro", "referencia": ""},  # id cru
                    {"coluna": "P", "destino": "dono_id", "regra": "inteiro", "referencia": "PAI"},  # sem de-para
                    {"coluna": "P", "destino": "x", "regra": "", "referencia": "PAI>K>NOME"}):  # encadeada pelo pai
            self.assertFalse(self._ind(nome, col), col)
        self.assertFalse(self._ind())  # sem colunas: não se sabe
