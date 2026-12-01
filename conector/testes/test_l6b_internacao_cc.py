"""Rodada L' (L'6), internação e centro cirúrgico, pelo COMPORTAMENTO do motor sobre linhas sintéticas (R2-4: o teste
do texto do mapa não basta):
- a modalidade da internação sai da clínica da origem pela cadeia ref:TBCLINICA>ID_TBTISSTPINTER e o `cod:` acha a
  modalidade pelo código TISS (o id do tipo de internação da origem É o código TISS: 5 de 5 conferidos pelo nome);
- a pré-internação numera pela chave primária da origem RIPREINT (PRONT, TIPOPAC, OTMU, pelo RDB$RELATION_CONSTRAINTS);
- a entrada na sala é o menor entre o início da anestesia e a incisão (decisão L6-4, 137 com anestesia depois);
- a sequência repetida no ato é renumerada (próxima livre, aviso sequencia_renumerada) e a da origem fica em
  sequencia_origem só do migrado (G4, decisão L6-5; migração 08_CC/99zv_l6b aplicada duas vezes, só no container)."""
import os
import unittest

from sante_conector import carga_mapa, mapa

MIG = "db/migracoes/08_CC/99zv_l6b_ato_cirurgico_sequencia_origem_tabelas.sql"


def _plano(tabs):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(tabs))}


class _Leitor:
    def __init__(self, nomes, linhas):
        self.nomes, self.linhas = nomes, linhas

    def ler_tudo(self, tabela, colunas=None):
        idx = [self.nomes.index(c) for c in colunas]
        return colunas, iter([tuple(x[i] for i in idx) for x in self.linhas])


class _Falso(carga_mapa.CargaMapa):
    def __init__(self, pai=None, cod=None, leitor=None):  # noqa: D401 - sem banco: pai lido e código do destino
        self._origem_pai, self._cod, self._alt, self.destino = dict(pai or {}), {}, {}, dict(cod or {})
        self.existente, self.subtipo, self._codigos, self.lt = {}, {}, {}, leitor

    def _todas(self, sql, args=()):  # o SELECT id do `cod:` no destino: {(tabela, coluna, valor): [ids]}
        tab, col = sql.split("`")[1], sql.split("`")[3]
        return [(i,) for i in self.destino.get((tab, col, str(args[0])), [])]


class MotorL6b(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano({"RICADINT", "RIPREINT", "CCCADCIR", "CCLANCIR", "TBCLINICA", "CCSALAS", "RICADPAC"})

    def col(self, t, dt, dc):
        return [c for c in self.plano[t]["colunas"][dt] if c["destino"] == dc]

    def test_modalidade_resolve_pela_clinica_e_codigo_tiss(self):
        (c,) = self.col("RICADINT", "internacao", "modalidade_internacao_id")
        g = _Falso(pai={("TBCLINICA", "ID_TBTISSTPINTER"): {"7": 2, "8": 1, "9": None}},
                   cod={("modalidade_internacao", "codigo_tiss", "2"): [902], ("modalidade_internacao", "codigo_tiss", "1"): [901]})
        for clinica, esperado in ((7, 902), (8, 901)):
            pend = []
            v, alvo, pr = g._seguir({"CLINICA": clinica}, c["coluna"], c["passos"], pend)
            self.assertEqual((alvo, pr), (None, None))
            self.assertEqual(g._resolver_cod(c["cod"], v, pend), esperado)  # cirúrgica (2) e clínica (1) pela TISS
            self.assertEqual(pend, [])
        pend = []
        self.assertEqual(g._seguir({"CLINICA": 5}, c["coluna"], c["passos"], pend)[2], "pai_inexistente")  # visível
        pend = []
        v, _, pr = g._seguir({"CLINICA": 9}, c["coluna"], c["passos"], pend)  # clínica sem tipo TISS: nula, nunca presumida
        self.assertIsNone(g._resolver_cod(c["cod"], v, pend))
        g2 = _Falso(pai={("TBCLINICA", "ID_TBTISSTPINTER"): {"7": 6}}, cod={})
        pend = []
        v, _, _ = g2._seguir({"CLINICA": 7}, c["coluna"], c["passos"], pend)
        self.assertIsNone(g2._resolver_cod(c["cod"], v, pend))  # tipo sem modalidade semeada: aviso, nunca outra
        self.assertEqual(pend, [("codigo_inexistente_destino", "media")])

    def test_pre_internacao_numera_pela_chave_primaria_da_origem(self):
        (c,) = self.col("RIPREINT", "agendamento_internacao", "numero")
        _, cols, n, pre = c["coluna"].split(":")
        self.assertEqual(cols.split("+"), ["PRONT", "TIPOPAC", "OTMU"])  # = PK de RIPREINT na origem
        self.assertEqual(sorted(self.plano["RIPREINT"]["chave"]), sorted(["PRONT", "TIPOPAC", "OTMU"]))
        a = carga_mapa.codigo_derivado("123_1_0", int(n), pre)
        b = carga_mapa.codigo_derivado("123_2_0", int(n), pre)
        self.assertNotEqual(a, b)  # o mesmo paciente com outra pré-internação da origem: outro número
        self.assertEqual(a, carga_mapa.codigo_derivado("123_1_0", int(n), pre))  # sincronismo: o mesmo número

    def test_entrada_na_sala_e_o_menor_entre_anestesia_e_incisao(self):
        cs = self.col("CCCADCIR", "ato_cirurgico", "entrada_sala_em")
        # decisão 101 (V-2): a incisão entra primeiro só quando é antes da anestesia; senão a anestesia informada
        self.assertEqual([c["coluna"] for c in cs], ["#data_hora:DATA,HORA_I", "#data_hora:DATA,HORA_IA", "#data_hora:DATA,HORA_I"])
        g = _Falso(pai={("CCCADCIR", "HORA_IA"): {"1": "0800", "2": "0830", "3": "0900"}})
        se = cs[0]["se"]
        self.assertFalse(g._cond({"ID": 1, "HORA_I": "0830"}, se, []))  # anestesia antes: ela é a entrada (2ª)
        self.assertFalse(g._cond({"ID": 3, "HORA_I": "0900"}, se, []))  # igual: a anestesia
        self.assertTrue(g._cond({"ID": 2, "HORA_I": "0800"}, se, []))   # incisão antes da anestesia: a incisão

    def test_sequencia_repetida_no_ato_renumerada_e_original_guardada(self):
        p = self.plano["CCLANCIR"]
        (s,) = self.col("CCLANCIR", "ato_cirurgico_procedimento", "sequencia")
        (o,) = self.col("CCLANCIR", "ato_cirurgico_procedimento", "sequencia_origem")
        self.assertEqual(o["coluna"], "SEQ")
        nomes = ["ID", "ID_CCCADCIR", "SEQ"]
        g = _Falso(leitor=_Leitor(nomes, [(10, 1, 1), (11, 1, 1), (12, 1, 2), (13, 2, 1), (14, 1, 1)]))
        m = g._preparar_seq_livre(p)[s["coluna"]]
        self.assertEqual(m, {"11": (3, 1), "14": (4, 1)})  # a primeira fica; as repetidas: 3 e 4, sem colisão
        g._seq_livre = {s["coluna"]: m}
        pend = []
        self.assertEqual(g._seq_livre_valor(s["coluna"], {"SEQ": 1}, "11", pend), 3)
        self.assertEqual(pend[0][:2], ("sequencia_renumerada", "baixa"))
        self.assertEqual(g._seq_livre_valor(s["coluna"], {"SEQ": 1}, "10", []), 1)  # única: como veio


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


@unittest.skipUnless(os.path.isdir("/app/db/migracoes") and _mariadb(), "só no container do conector, com o MariaDB")
class MigracaoNoBanco(unittest.TestCase):
    BANCO = "l6b_ato_cirurgico_teste"

    def test_sequencia_origem_so_no_migrado_aplicada_duas_vezes(self):
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                c.execute(conferencia._sem_fk(ddl["ato_cirurgico_procedimento"]["create"]))
            with open(os.path.join("/app", MIG), encoding="utf-8") as f:
                sql = f.read()
            for _ in range(2):  # idempotente
                banco.aplicar_script(root, sql)
            with root.cursor() as c:
                c.execute("SELECT COLUMN_NAME, DATA_TYPE, COLUMN_TYPE FROM information_schema.COLUMNS WHERE"
                          " TABLE_SCHEMA=%s AND TABLE_NAME='ato_cirurgico_procedimento' AND IS_NULLABLE='NO' AND"
                          " COLUMN_DEFAULT IS NULL AND EXTRA NOT LIKE '%%auto_increment%%'", (self.BANCO,))
                obrig = [r for r in c.fetchall() if r[0] not in ("ato_cirurgico_id", "sequencia", "origem")]

                def ins(origem, seq, seq_origem):
                    cols = [r[0] for r in obrig] + ["ato_cirurgico_id", "sequencia", "origem", "sequencia_origem"]
                    vals = [("2026-01-01 00:00:00" if r[1] in ("datetime", "timestamp") else
                             1 if r[1] in ("tinyint", "smallint", "int", "bigint", "decimal") else "x") for r in obrig]
                    c.execute("INSERT INTO ato_cirurgico_procedimento (%s) VALUES (%s)" % (
                        ",".join("`%s`" % x for x in cols), ",".join(["%s"] * len(cols))), vals + [1, seq, origem, seq_origem])
                ins("migracao", 1, 1)
                ins("migracao", 2, 1)  # a repetida renumerada, com a da origem guardada
                with self.assertRaises(Exception):
                    ins("sistema", 3, 1)  # o dado novo não tem sequência da origem
                with self.assertRaises(Exception):
                    ins("migracao", 2, None)  # a unicidade (ato, sequência) segue para todos
                c.execute("SELECT COUNT(*), SUM(sequencia_origem = 1) FROM ato_cirurgico_procedimento")
                self.assertEqual(tuple(int(x) for x in c.fetchone()), (2, 2))
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
