"""Releitura das pendências anteriores e contagem das herdadas (recusas-fase3, R3b; importações 29 e 30).

- A reemissão lê só as execuções desde a última que CARREGOU a tabela (inclusive ela) e as posteriores que pararam no
  meio dela; a cadeia com 3 execuções dá o mesmo conjunto de avisos que a leitura da cadeia inteira.
- A leitura mostra a etapa "lendo as pendências anteriores de <destino> (N linhas)", com batimento, e devolve a tela à
  etapa da carga.
- A contagem das herdadas de uma tabela com a execução que a carregou é direta (sem subconsulta correlacionada); sem a
  marca, a exata tem teto e cai na aproximada.
Só dados falsos, sem banco."""
import unittest

from sante_conector import carga, continuar

T = "TFALSA"


class _CurPend:
    """Cursor falso: marca de tabela concluída e pendências em memória, filtradas pelos parâmetros da consulta."""

    def __init__(self, base, lote=None):
        self.base, self.lote, self.sqls, self._rs = base, lote, base.setdefault("sqls", []), []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.sqls.append(sql)
        if "conector_tabela_concluida" in sql:
            tab, eid = args
            es = [e for e, t, o in self.base["marcas"] if t == tab and o == "carregada" and e < eid]
            self._rs = [(max(es) if es else None,)]
        else:
            tab, desde, eid = args
            self._rs = [(k, r, g) for e, t, k, r, g, sit in self.base["pend"]
                        if t == tab and sit == "aberta" and desde <= e < eid and k not in (None, "*")]

    def fetchall(self):
        rs, self._rs = self._rs, []
        return rs

    def fetchmany(self, n):
        rs, self._rs = self._rs[:n], self._rs[n:]
        return rs


def _carga(base, eid=4, lote=None):
    cg = object.__new__(carga.Carga)
    cg.ctl, cg.eid, cg._avisos_ant = "`ctl`", eid, {}
    cg._c = lambda: _CurPend(base, lote)
    return cg


def _cadeia():
    """Execução 1: carga parcial (parou no meio); 2: carregou a tabela inteira e reemitiu as abertas da 1; 3: parou no
    meio e gravou um aviso novo de uma linha nova; a 4 relê."""
    pend = [(1, T, "a", "segredo_aguarda_cofre", "media", "aberta"), (1, T, "b", "pai_pendente", "media", "aberta"),
            (1, T, "z", "pai_pendente", "media", "resolvida"),
            (2, T, "a", "segredo_aguarda_cofre", "media", "aberta"), (2, T, "b", "pai_pendente", "media", "aberta"),
            (2, T, "c", "vigencia_sem_fonte", "alta", "aberta"), (2, "OUTRA", "a", "x", "baixa", "aberta"),
            (3, T, "a", "segredo_aguarda_cofre", "media", "aberta"), (3, T, "d", "pai_pendente", "media", "aberta")]
    return {"pend": pend, "marcas": [(2, T, "carregada"), (3, "OUTRA", "continuada")]}


class Releitura(unittest.TestCase):
    def test_mesmo_conjunto_que_a_cadeia_inteira(self):
        base = _cadeia()
        cg = _carga(base)
        cg._reemitir_avisos(T, "\x00")
        sem_marca = dict(base, marcas=[])
        inteira = _carga(sem_marca)
        inteira._reemitir_avisos(T, "\x00")
        self.assertEqual(cg._avisos_ant[T], inteira._avisos_ant[T])
        self.assertEqual(set(cg._avisos_ant[T]), {"a", "b", "c", "d"})
        self.assertEqual(cg._desde_avisos(T), 2)  # a última que carregou, inclusive ela
        self.assertEqual(inteira._desde_avisos(T), 0)

    def test_le_so_desde_a_que_carregou(self):
        base = _cadeia()
        lidas = []
        cg = _carga(base)
        orig = _CurPend.execute

        def _exec(self, sql, args=()):
            orig(self, sql, args)
            if "conector_tabela_concluida" not in sql:
                lidas.append(len(self._rs))
        _CurPend.execute = _exec
        try:
            cg._reemitir_avisos(T, "\x00")
        finally:
            _CurPend.execute = orig
        self.assertEqual(lidas, [5])  # execuções 2 e 3 (a 1 não é relida)
        self.assertNotIn("GROUP BY", [s for s in base["sqls"] if "pendencia" in s and "concluida" not in s][0])

    def test_controle_sem_tabela_da_marca(self):
        import pymysql
        base = _cadeia()
        cg = _carga(base)

        class _Sem(_CurPend):
            def execute(self, sql, args=()):
                if "conector_tabela_concluida" in sql:
                    raise pymysql.err.ProgrammingError(1146, "tabela inexistente")
                return super().execute(sql, args)
        cg._c = lambda: _Sem(base)
        self.assertEqual(cg._desde_avisos(T), 0)

    def test_etapa_com_batimento(self):
        base = _cadeia()
        base["pend"] += [(3, T, "k%d" % i, "pai_pendente", "media", "aberta") for i in range(7)]
        telas = []
        cg = _carga(base)
        cg.LOTE_AVISOS_ANT = 3
        cg.progresso = carga.Batimento(lambda f, e: telas.append(e))
        cg.progresso.INTERVALO = 0
        cg.progresso(0.5, "carregando agenda")
        cg._rotulo_tab = (T, "agenda")
        cg._reemitir_avisos(T, "\x00")
        leitura = [e for e in telas if e.startswith("lendo")]
        self.assertEqual(leitura[0], "lendo as pendências anteriores de agenda (0 linhas)")
        self.assertIn("lendo as pendências anteriores de agenda (12 linhas)", leitura)
        self.assertGreater(len(leitura), 2)  # batimento entre os lotes
        self.assertEqual(telas[-1], "carregando agenda")  # a tela volta à etapa da carga
        self.assertEqual(cg.progresso.etapa, "carregando agenda")
        self.assertNotIn(T, "".join(telas))  # nunca o nome da origem na tela


class EtapaNoGravador(unittest.TestCase):
    """Gravador paralelo (sem Batimento): a etapa de leitura vai ao coordenador pelo canal, e a tela volta à da onda."""

    def test_etapa_chega_ao_coordenador(self):
        import unittest.mock
        from multiprocessing import Pipe
        from sante_conector import paralelo
        base = _cadeia()
        base["pend"] += [(3, T, "k%d" % i, "pai_pendente", "media", "aberta") for i in range(7)]
        pai, filho = Pipe()
        cg = _carga(base)
        cg.LOTE_AVISOS_ANT = 3
        cg.progresso = lambda *a: None  # como no gravador (paralelo._gravador)
        cg._etapa_envio = lambda texto: filho.send((0, "etapa", (texto,)))
        cg._rotulo_tab = (T, "agenda")
        with unittest.mock.patch.object(carga.Batimento, "INTERVALO", 0):
            cg._reemitir_avisos(T, "\x00")
        filho.send((2, "fim", (None,)))
        telas = []
        cm = type("CM", (), {})()
        cm.progresso = carga.Batimento(lambda f, e: telas.append(e))
        cm.progresso.INTERVALO = 3600  # sem o pulsar da onda: só as etapas do gravador
        cm.progresso(0.4, "carregando agenda (onda 1 de 2)")
        with unittest.mock.patch.object(paralelo.os, "waitpid"), unittest.mock.patch.object(paralelo, "_juntar"):
            paralelo._servir(cm, {pai: 12345}, [], lambda f: None)
        leitura = [e for e in telas if e.startswith("lendo")]
        self.assertEqual(leitura[0], "lendo as pendências anteriores de agenda (0 linhas)")
        self.assertIn("lendo as pendências anteriores de agenda (12 linhas)", leitura)
        self.assertEqual(telas[-1], "carregando agenda (onda 1 de 2)")  # volta à etapa da onda
        self.assertEqual(cm.progresso.etapa, "carregando agenda (onda 1 de 2)")
        self.assertNotIn(T, "".join(telas))


class _CurAgg:
    def __init__(self, falhar_teto=False):
        self.sqls, self.falhar = [], falhar_teto

    def execute(self, sql, args=()):
        self.sqls.append(sql)
        if self.falhar and sql.startswith("SET STATEMENT max_statement_time"):
            raise RuntimeError(continuar.ERRO_TETO, "teto")

    def fetchall(self):
        return [(T, "pai_pendente", "media", None, 3)]


class Herdadas(unittest.TestCase):
    def test_tabela_carregada_conta_direto(self):
        c = _CurAgg()
        r = continuar._agregar_tabela(c, "ctl", "COND_CADEIA", {T: [7]}, T, ("conciliacao_x",))
        self.assertEqual(r, [(T, "pai_pendente", "media", None, 3)])
        self.assertEqual(len(c.sqls), 1)
        sql = c.sqls[0]
        self.assertNotIn("EXISTS", sql)
        self.assertNotIn("COND_CADEIA", sql)
        self.assertIn("p.execucao_id=7", sql)
        self.assertIn("p.situacao='aberta'", sql)
        self.assertIn("p.amostra IS NULL", sql)
        self.assertIn("p.regra NOT IN ('conciliacao_x')", sql)

    def test_sem_marca_exata_com_teto(self):
        c = _CurAgg()
        continuar._agregar_tabela(c, "ctl", "COND_CADEIA", {T: [5, 6, 7]}, T)
        self.assertEqual(len(c.sqls), 1)
        self.assertTrue(c.sqls[0].startswith("SET STATEMENT max_statement_time=%d FOR SELECT"
                                             % continuar.TETO_HERDADAS_S))
        self.assertIn("COND_CADEIA", c.sqls[0])

    def test_teto_cai_na_aproximada(self):
        c = _CurAgg(falhar_teto=True)
        r = continuar._agregar_tabela(c, "ctl", "COND_CADEIA", {T: [5, 6, 7]}, T)
        self.assertEqual(r, [(T, "pai_pendente", "media", None, 3)])
        self.assertEqual(len(c.sqls), 2)
        self.assertIn("COUNT(DISTINCT p.chave_original)", c.sqls[1])
        self.assertIn("p.execucao_id IN (5,6,7)", c.sqls[1])
        self.assertNotIn("EXISTS", c.sqls[1])
        # a aproximada nunca passa por exata: a tabela fica marcada e há linha no log com "aproximada"
        import io
        from contextlib import redirect_stderr
        aprox, err = [], io.StringIO()
        with redirect_stderr(err):
            continuar._agregar_tabela(_CurAgg(falhar_teto=True), "ctl", "COND_CADEIA", {T: [5, 6, 7]}, T,
                                      aproximadas=aprox)
        self.assertEqual(aprox, [T])
        self.assertIn("aproximada", err.getvalue())
        self.assertIn(T, err.getvalue())
        aprox = []
        continuar._agregar_tabela(_CurAgg(), "ctl", "COND_CADEIA", {T: [5, 6, 7]}, T, aproximadas=aprox)
        self.assertEqual(aprox, [])  # a exata não marca

    def test_aproximada_vai_ao_resumo(self):
        cm = type("CM", (), {})()
        continuar._aproximadas(cm).append(T)
        self.assertEqual(cm.herdadas_aproximadas, [T])
        self.assertIs(continuar._aproximadas(cm), cm.herdadas_aproximadas)

    def test_outro_erro_sobe(self):
        class _C(_CurAgg):
            def execute(self, sql, args=()):
                raise RuntimeError(1146, "outro")
        with self.assertRaises(RuntimeError):
            continuar._agregar_tabela(_C(), "ctl", "COND", {T: [5, 6]}, T)


if __name__ == "__main__":
    unittest.main()
