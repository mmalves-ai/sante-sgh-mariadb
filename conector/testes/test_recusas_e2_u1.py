"""recusas-e2 U1 (sobras da rodada T): a trava da referência gerada nunca some calada sem as FKs (aviso no stderr e
`preparar_fks` para quem planeja com conexão), e o de-para 'valores' não isenta o `ref:T` declarado em coluna FK
(grava o código, não o id). Sem banco: cursor falso e DDL mínimo em pasta temporária."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from sante_conector import carga_mapa, mapa
from sante_conector.carga import ErroCarga

from testes.test_recusas_e2_s1 import CHAVES, TABELAS, _Conexao, _mapa_ref_gerada


class AvisoSemFks(unittest.TestCase):
    def _planejar(self, m):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            plano = carga_mapa.planejar(m, {"FILHO", "PAI"}, frozenset())
        return plano, err.getvalue()

    def test_sem_fks_avisa_a_coluna_nao_conferida(self):
        plano, err = self._planejar(_mapa_ref_gerada("filho.pai_id"))
        self.assertTrue(plano)
        self.assertIn("AVISO planejar", err)
        self.assertIn("NÃO conferiu 1 coluna(s): FILHO.PAI -> filho.pai_id", err)

    def test_com_fks_sem_aviso(self):
        m = _mapa_ref_gerada("filho.codigo")
        m["fks_colunas"] = frozenset({("filho", "pai_id")})
        plano, err = self._planejar(m)
        self.assertTrue(plano)
        self.assertEqual(err, "")

    def test_coluna_que_a_trava_nao_olha_nao_avisa(self):  # sem regra explícita a trava nunca consulta as FKs
        _, err = self._planejar(_mapa_ref_gerada("filho.pai_id", regra="", depara=""))
        self.assertEqual(err, "")

    def test_preparar_fks_pelo_banco_e_pelo_esquema(self):
        m = _mapa_ref_gerada("filho.pai_id")
        cr = _Conexao([("filho", "pai_id")])
        carga_mapa.preparar_fks(m, cr)
        self.assertEqual(m["fks_colunas"], {("filho", "pai_id")})
        self.assertIn("DATABASE()", cr.cur.sql)
        with self.assertRaises(ErroCarga):
            carga_mapa.planejar(m, {"FILHO", "PAI"}, frozenset())
        m2 = _mapa_ref_gerada("filho.pai_id")
        cr2 = _Conexao([("filho", "pai_id")])
        carga_mapa.preparar_fks(m2, cr2, "cliente_x")
        self.assertIn("TABLE_SCHEMA=%s", cr2.cur.sql)
        self.assertEqual(m2["fks_colunas"], {("filho", "pai_id")})
        # sem conexão, com DDL ou com as FKs já presentes: nada
        for m3, cr3 in [(_mapa_ref_gerada("filho.pai_id"), None),
                        (dict(_mapa_ref_gerada("filho.pai_id"), ddl={"x": {}}), _Conexao([])),
                        (dict(_mapa_ref_gerada("filho.pai_id"), fks_colunas=frozenset()), _Conexao([("a", "b")]))]:
            antes = m3.get("fks_colunas")
            carga_mapa.preparar_fks(m3, cr3)
            self.assertEqual(m3.get("fks_colunas"), antes)

    def test_chamadores_com_conexao_preparam_as_fks(self):
        raiz = Path(__file__).resolve().parents[1] / "sante_conector"
        motor = (raiz / "motor.py").read_text(encoding="utf-8")
        i = motor.index("plano = carga_mapa.planejar(mapa_exec, carregar)")
        self.assertIn("carga_mapa.preparar_fks(mapa_exec, fc)", motor[i - 600:i])
        cont = (raiz / "continuar.py").read_text(encoding="utf-8")
        self.assertIn("carga_mapa.planejar(carga_mapa.preparar_fks(mapa.carregar_execucao(), conn, esquema)", cont)
        conf = (raiz / "conferencia.py").read_text(encoding="utf-8")
        self.assertIn("fks_colunas=frozenset(fks_modelo)", conf)


class ValoresNaoIsentaRefEmFk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # o mesmo DDL do S1 (CREATE de uma coluna por linha e a FK no ALTER dos chaves.sql, como nas migrações)
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name) / "db" / "migracoes" / "03_CAD"
        d.mkdir(parents=True)
        (d / "01_chaves.sql").write_text(CHAVES, encoding="utf-8")
        (d / "01_tabelas.sql").write_text(TABELAS, encoding="utf-8")
        cls.ddl = mapa.ler_ddl(Path(cls.tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _c(self, destino, via="ref:PAI"):
        return {"tabela": "FILHO", "coluna": "PAI", "destino": destino, "regra": "inteiro", "depara": "valores",
                "via": via}

    def test_ref_declarado_em_fk_com_valores_recusa(self):
        self.assertTrue(mapa._fk_destino(self.ddl, "filho.pai_id"))
        self.assertEqual(mapa.regra_desliga_referencia(self._c("filho.pai_id"), None, self.ddl), "inteiro")
        self.assertEqual(mapa.regra_desliga_referencia(self._c("filho.pai_id"), None,
                                                       frozenset({("filho", "pai_id")})), "inteiro")

    def test_valores_segue_isentando_fora_de_fk_ou_sem_ref(self):
        self.assertEqual(mapa.regra_desliga_referencia(self._c("filho.codigo"), None, self.ddl), "")
        self.assertEqual(mapa.regra_desliga_referencia(self._c("filho.pai_id", via=""), {"referencia": "PAI"},
                                                       self.ddl), "")
        g = {"referencia": "PAI", "depara": "valores"}  # referência gerada com o de-para gerado: isenta como antes
        self.assertEqual(mapa.regra_desliga_referencia(dict(self._c("filho.pai_id", via=""), depara=""), g,
                                                       self.ddl), "")
        # sem saber as FKs (sem DDL): isenta como antes (o aviso do planejar cobre o motor sem fonte)
        self.assertEqual(mapa.regra_desliga_referencia(self._c("filho.pai_id"), None, None), "")

    def test_mapa_real_sem_mudanca(self):
        raiz = Path(__file__).resolve().parents[2]
        ddl = mapa.ler_ddl(raiz)
        decl = mapa.ler_colunas_declaradas(str(Path(__file__).resolve().parents[1] / "mapa"))
        self.assertEqual(mapa.erros_regra_desliga_referencia(decl, [], ddl), [])


if __name__ == "__main__":
    unittest.main()
