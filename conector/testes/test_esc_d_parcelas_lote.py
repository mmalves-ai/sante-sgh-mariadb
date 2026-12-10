"""ESC-D (conciliacao-escritores): o mesmo lote dispensado em parcelas no mesmo movimento (GECTRVMM -> movimento_lote,
chave única movimento + lote). Antes, a 2ª parcela batia na chave única e ficava recusada (`restricao_destino_1062`,
31 linhas no ensaio_pc14); agora `somar_na_adocao:` no destino PRINCIPAL soma a quantidade no registro. Dados falsos,
sem banco: as linhas passam pelo `_tabela` do motor."""
import csv
import decimal
import os
import unittest
from unittest import mock

from sante_conector import carga_mapa, mapa

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa", "declarado", "colunas.d")
CHAVE = ["movimento_estoque_id", "lote_insumo_id"]


def _decl(arq, tab):
    with open(os.path.join(DECL, arq), encoding="utf-8") as f:
        return [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r["tabela"] == tab]


class _Cur:
    def __init__(self, banco):
        self.banco = banco

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):  # só o UPDATE da soma: `quantidade`=COALESCE(`quantidade`,0)+%s WHERE id=%s
        assert sql.startswith("UPDATE `movimento_lote` SET `quantidade`=COALESCE(`quantidade`,0)+%s"), sql
        q, rid = args
        self.banco[rid]["quantidade"] = (self.banco[rid]["quantidade"] or 0) + q
        self.banco["updates"] += 1


class _Motor(carga_mapa.CargaMapa):
    """CargaMapa falso: as `linhas` (chave, movimento, lote, quantidade) passam pelo `_tabela`; o destino é um dicionário
    com a chave única movimento + lote (a 2ª inserção com a mesma chave seria o 1062)."""

    def __init__(self, linhas, existente=None, sit=None):  # noqa: D401
        self._linhas, self._sit = linhas, sit or {}
        self.existente = {"T": dict(existente or {})}
        self.cont, self.origem, self.adiadas, self._fila = {"alteradas_aguardam": 0}, {}, [], []
        self._cab, self._avisos_ant, self.por_tabela, self.seq, self._bloco = set(), {}, {}, {}, None
        self._faixa_lim = self._salto = None
        self.sinc = False
        self.reg, self.pend_, self.recusas = [], [], []
        self.banco = {"updates": 0}
        self._ids_repetidos = lambda *a: {}
        self.ctl, self.outro, self.ctl_chaves, self.consultas = "ctl", set(), {}, []
        self.escritores = {}  # S9-M: {id do registro: tabelas da origem de OUTRAS linhas do controle nele}

    def _nome_ent(self, t, dt): return dt
    def _preparar(self, p): pass
    def _colisoes(self, p): return set()
    def _colisoes_maiusculo(self, p): return set()
    def _montar_grupos(self, p): self._grupos = None
    def _montar_leituras(self, p): pass
    def _preparar_completar(self, p): pass
    def _preparar_seq_livre(self, p): return None
    def _adiavel(self, p, adotar=False): return False
    def _nulas_duas_fases(self, p): return ()
    def _preparar_salto(self, *a): return None
    def _commit(self): pass
    def _desfazer_ligacao(self, *a): pass
    def _adocao_presumida(self, *a): return None
    def _desdobrado(self, p, dt): return False
    def _alvos_aplicar(self, p, linha, vals): return [], None
    def _pendencia(self, t, chave, regra, grav, *a, **k): self.pend_.append((chave, regra, grav))
    def _linha_nova(self, t, chave, ent, h, gravar): return gravar()
    def _ent_registrada(self, t, chave): return None
    def _linha_adiada(self, *a): raise AssertionError("bloco")
    def _c(self): return _Cur(self.banco)

    def _linhas_mapa(self, p):
        for ch, mov, lote, q in self._linhas:
            yield {"K": ch, "MOV": mov, "LOTE": lote, "QTDE": q}, ch

    def _situacao(self, t, chave, h):
        return self._sit.get(chave, ("nova", None))

    def _valores(self, p, linha, chave):
        v = {"movimento_estoque_id": linha["MOV"], "lote_insumo_id": linha["LOTE"], "quantidade": linha["QTDE"]}
        return ({"movimento_lote": [("", v)], "lote_insumo": []}, {"movimento_lote": [([], [])], "lote_insumo": []},
                [], None, [])

    def _todas(self, sql, args):
        self.consultas.append(sql)
        if sql.startswith("SELECT COUNT(*), COALESCE(SUM(tabela_origem NOT IN ("):
            mesmas, rid = args[:-3], args[-3]  # ESC-D2 (5): dono do registro pelo controle; S9-M: + as que complementam
            esc = self.escritores.get(rid, ())
            return [(sum(1 for _, _, r in self.reg if r == rid) + len(self.ctl_chaves.get(rid, ())) + len(esc),
                     (1 if rid in self.outro else 0) + sum(1 for x in esc if x not in mesmas))]
        if sql.startswith("SELECT chave_original FROM ctl.conector_origem WHERE entidade_destino=%s AND id_destino=%s"):
            return [(k,) for k in self.ctl_chaves.get(args[1], ()) if k != args[3]]
        if sql.startswith("SELECT id_destino FROM ctl.conector_origem WHERE tabela_origem=%s AND entidade_destino=%s"):
            return [(rid,) for rid, ks in self.ctl_chaves.items() if len(ks) > 1]  # PAR-A (3): GROUP BY do controle
        if sql.startswith("SELECT id FROM `movimento_lote` WHERE `movimento_estoque_id`=%s AND `lote_insumo_id`=%s"):
            return [(rid,) for rid, r in self.banco.items() if rid != "updates"
                    and (r["movimento_estoque_id"], r["lote_insumo_id"]) == tuple(args)][:2]
        if sql.startswith("SELECT `movimento_estoque_id`"):  # releitura do registro adotado (o resumo)
            r = self.banco[args[0]]
            return [tuple(r[c] for c in ("movimento_estoque_id", "lote_insumo_id", "quantidade"))]
        raise AssertionError(sql)

    def _gravar_ou_adotar(self, dt, v, *a, **k):
        if any((r["movimento_estoque_id"], r["lote_insumo_id"]) == (v["movimento_estoque_id"], v["lote_insumo_id"])
               for rid, r in self.banco.items() if rid != "updates"):
            raise AssertionError("1062: a chave única movimento + lote já existe")
        rid = 900 + len(self.banco)
        self.banco[rid] = dict(v)
        return rid, False

    def _recusar(self, *a):
        self.recusas.append(a)

    def _registrar(self, tab, chave, ent, rid, h, hd=None, recusa=None):
        self.reg.append((chave, ent, rid))
        self.existente.setdefault(tab, {})[chave] = (rid, h, hd, None, None)


def _plano(somar=True):
    op = {"somar_chave": list(CHAVE), "somar": ["quantidade"],
          "somar_fonte": {"quantidade": ("QTDE", "decimal")}} if somar else {}
    return {"tabela": "T", "destinos": ["movimento_lote", "lote_insumo"], "chave": ["K"], "lidas": ["K"],
            "opcoes": {"movimento_lote": op},
            "colunas": {"movimento_lote": [{"coluna": "MOV", "destino": "movimento_estoque_id"},
                                           {"coluna": "LOTE", "destino": "lote_insumo_id"},
                                           {"coluna": "QTDE", "destino": "quantidade"}],
                        "lote_insumo": []}}


class MapaDeclarado(unittest.TestCase):
    def test_gectrvmm_soma_na_chave_unica(self):
        op = mapa.opcoes_destino(_decl("L7-05.tsv", "GECTRVMM"))["movimento_lote"]
        self.assertEqual((op["somar_chave"], op["somar"]), (CHAVE, ["quantidade"]))
        self.assertEqual(op["somar_fonte"]["quantidade"], ("QTDE", "decimal"))


class ParcelasDoMesmoLote(unittest.TestCase):
    def test_parcelas_somam_num_registro(self):
        g = _Motor([("a", 1, 7, 2), ("b", 1, 7, 3), ("c", 1, 8, 4), ("d", 2, 7, 1)])
        g._tabela(_plano())
        regs = [r for k, r in g.banco.items() if k != "updates"]
        self.assertEqual(sorted((r["movimento_estoque_id"], r["lote_insumo_id"], r["quantidade"]) for r in regs),
                         [(1, 7, 5), (1, 8, 4), (2, 7, 1)])  # 2 + 3 no mesmo movimento e lote
        self.assertEqual(g.recusas, [])
        ids = {k: rid for k, _, rid in g.reg}
        self.assertEqual(ids["a"], ids["b"])  # as duas parcelas apontam o mesmo registro (concilia como adotadas)
        self.assertEqual(len({ids["a"], ids["c"], ids["d"]}), 3)
        self.assertIn(("b", "parcelas_somadas_no_registro", "baixa"), g.pend_)
        self.assertFalse(any(r == "parcelas_somadas_no_registro" for k, r, _ in g.pend_ if k != "b"))

    def test_sem_a_opcao_a_segunda_parcela_bate_na_chave_unica(self):
        g = _Motor([("a", 1, 7, 2), ("b", 1, 7, 3)])
        with self.assertRaisesRegex(AssertionError, "1062"):
            g._tabela(_plano(somar=False))

    def test_sem_movimento_nao_soma(self):  # pai pendente: a chave incompleta segue o caminho comum
        g = _Motor([("a", None, 7, 2)])
        g._tabela(_plano())
        self.assertEqual(g.banco["updates"], 0)
        self.assertEqual(len(g.banco), 2)


class _SemVarredura(dict):
    """ESC-D2 (1): o de-para da tabela nunca é percorrido (a poda X-1 o tira da memória; percorrer é quadrático)."""
    def items(self):
        raise AssertionError("percorreu o de-para inteiro")


class SincronizarRefazASoma(unittest.TestCase):
    def _sinc(self, existente, ler_pai):
        g = _Motor([("a", 1, 7, decimal.Decimal("4"))], existente=existente, sit={"a": ("alterada", existente["a"])})
        g.existente["T"] = _SemVarredura(g.existente["T"])
        g.sinc, g.ctl_chaves = True, {55: ["a", "b"]}
        g._ler_pai = ler_pai
        with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
                mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
                mock.patch.object(carga_mapa.sincronizar_mod, "alvo", return_value=55), \
                mock.patch.object(carga_mapa.sincronizar_mod, "conflito", return_value=False), \
                mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", return_value=55) as at:
            g._tabela(_plano())
        return g, at

    def test_parcela_alterada_grava_a_soma_das_parcelas(self):
        existente = {"a": (55, b"x", b"y", None, None), "b": (55, b"x", b"y", None, None),
                     "a/lote_insumo": (55, b"x", b"y", None, None)}  # secundário de mesmo número: fora da soma
        g, at = self._sinc(existente, lambda t, cols: iter([("b", {"QTDE": decimal.Decimal("3")})]))
        self.assertEqual(at.call_args[0][1:3], ("movimento_lote", 55))
        self.assertEqual(at.call_args[0][3]["quantidade"], decimal.Decimal("7"))  # 4 (nova) + 3 (a outra parcela)
        self.assertIn(("a", "parcelas_somadas_no_registro", "baixa"), g.pend_)

    def test_outras_parcelas_pelo_controle_e_origem_so_das_parcelas(self):
        """ESC-D2 (1): uma consulta ao controle pelo id (índice entidade + id), sem percorrer o de-para; a leitura da
        origem guarda só as chaves com parcela (nunca as 2 M linhas da tabela na memória)."""
        existente = {"a": (55, b"x", b"y", None, None), "b": (55, b"x", b"y", None, None)}
        linhas = [("z%d" % i, {"QTDE": decimal.Decimal(1)}) for i in range(5000)] + [("b", {"QTDE": decimal.Decimal(3)})]
        g, at = self._sinc(existente, lambda t, cols: iter(linhas))
        self.assertEqual(at.call_args[0][3]["quantidade"], decimal.Decimal("7"))
        self.assertEqual(sum(1 for q in g.consultas if "WHERE entidade_destino=%s AND id_destino=%s" in q), 1)
        self.assertEqual(set(g._parcelas_lidas[("T", ("QTDE",))]), {"b"})  # nada das outras 5.000 linhas

    def test_idempotente(self):  # o mesmo Sincronizar duas vezes grava a mesma soma (nunca soma por cima)
        existente = {"a": (55, b"x", b"y", None, None), "b": (55, b"x", b"y", None, None)}
        somas = [self._sinc(existente, lambda t, cols: iter([("b", {"QTDE": decimal.Decimal("3")})]))[1]
                 .call_args[0][3]["quantidade"] for _ in range(2)]
        self.assertEqual(somas, [decimal.Decimal("7")] * 2)


class DonoDoRegistro(unittest.TestCase):
    def test_outro_escritor_segue_1062(self):
        """ESC-D2 (5): o registro com a mesma chave criado por OUTRA tabela da origem não recebe a soma."""
        g = _Motor([("a", 1, 7, 2), ("b", 1, 7, 3)])
        g.outro = {901}  # o registro do 1º escritor também é apontado por outra tabela no controle
        with self.assertRaisesRegex(AssertionError, "1062"):
            g._tabela(_plano())
        self.assertEqual(g.banco["updates"], 0)

    def _complemento(self, g, pai="T"):
        """S9-M: no plano, a tabela C que só complementa o registro de `pai` (como GEQTDELOTEVALLOTEDOCSAIDA)."""
        g.plano = [_plano(), {"tabela": "C", "destinos": ["movimento_lote"],
                              "opcoes": {"movimento_lote": {"complementa": True, "complementa_pai": pai}}}]

    def test_complemento_da_mesma_tabela_nao_e_outro_escritor(self):
        """S9-M (movimento_lote 1062 das execs 81 e 93): o registro criado por uma linha desta tabela e já complementado
        pela tabela C (ref: a esta) recebe a parcela da outra linha (o mesmo movimento e o mesmo lote do destino):
        soma, sem 1062; antes, a C contava como outro escritor e a linha ficava recusada a cada Sincronizar."""
        g = _Motor([("b", 1, 7, 3)])
        g.banco[901] = {"movimento_estoque_id": 1, "lote_insumo_id": 7, "quantidade": 2}
        g.ctl_chaves = {901: ["a"]}  # a parcela da execução anterior
        g.escritores = {901: ["C"]}  # a linha da C que complementa o registro (quantidade líquida)
        self._complemento(g)
        g._tabela(_plano())
        self.assertEqual(g.recusas, [])
        self.assertEqual(g.banco[901]["quantidade"], 5)  # 2 + 3
        self.assertEqual([r for k, _, r in g.reg if k == "b"], [901])
        self.assertIn(("b", "parcelas_somadas_no_registro", "baixa"), g.pend_)

    def test_complemento_de_outra_tabela_segue_1062(self):
        """S9-M: a C que complementa OUTRA tabela (não esta) segue como outro escritor: 1062 visível, nada somado."""
        g = _Motor([("b", 1, 7, 3)])
        g.banco[901] = {"movimento_estoque_id": 1, "lote_insumo_id": 7, "quantidade": 2}
        g.ctl_chaves, g.escritores = {901: ["a"]}, {901: ["C"]}
        self._complemento(g, pai="OUTRA")
        with self.assertRaisesRegex(AssertionError, "1062"):
            g._tabela(_plano())
        self.assertEqual(g.banco[901]["quantidade"], 2)

    def test_registro_fora_do_controle_segue_1062(self):  # existia antes da migração: ninguém da tabela o criou
        g = _Motor([("b", 1, 7, 3)])
        g.banco[50] = {"movimento_estoque_id": 1, "lote_insumo_id": 7, "quantidade": 9}
        with self.assertRaisesRegex(AssertionError, "1062"):
            g._tabela(_plano())
        self.assertEqual(g.banco[50]["quantidade"], 9)

    def test_parcela_nao_vira_adotada(self):  # ESC-D2 (6)
        g = _Motor([("a", 1, 7, 2), ("b", 1, 7, 3)])
        g._tabela(_plano())
        self.assertFalse(any(r == "adotado_existente" for _, r, _ in g.pend_))
        self.assertNotIn("adotadas", g.cont)
        self.assertEqual(g.cont.get("parcelas_somadas"), 1)


class MesmaTransacao(unittest.TestCase):
    def test_update_da_soma_e_registro_no_mesmo_cursor_sem_commit(self):
        """ESC-D2 (7): o UPDATE da soma e o INSERT no controle vão pela mesma conexão, sem commit entre os dois (o
        SAVEPOINT da linha e o commit do lote valem para os dois)."""
        log = []

        class Cur:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def execute(self, sql, args=()): log.append(sql.split()[0] + (" ctl" if "conector_origem" in sql else ""))
            def fetchall(self):
                return [(1, 0)] if log[-1] == "SELECT ctl" else [(902,)]

        class Con:
            def cursor(self, *a): return Cur()
            def commit(self): log.append("COMMIT")

        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c.cr, c.ctl, c.img, c._fila, c._esvaziando, c._adiando = Con(), "ctl", 1, [], False, False
        c.existente, c._diario, c.cont = {}, [], {}
        c._pendencia = lambda *a, **k: None
        op = _plano()["opcoes"]["movimento_lote"]
        rid = c._somar_na_adocao("T", "b", "movimento_lote",
                                 {"movimento_estoque_id": 1, "lote_insumo_id": 7, "quantidade": 3}, op,
                                 "parcelas_somadas_no_registro")
        c._registrar("T", "b", "movimento_lote", rid, b"h", b"d")
        self.assertEqual(rid, 902)
        self.assertEqual(log, ["SELECT", "SELECT ctl", "UPDATE", "INSERT ctl"])  # nenhum COMMIT no meio


class ExclusaoDeParcela(unittest.TestCase):
    """ESC-D2 (4): parcela apagada na origem sai da soma; o registro só é marcado excluído sem parcela restante."""

    def _marcar(self, restantes, excluir=True):
        from sante_conector import sincronizar
        sqls = []

        class Cur:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def execute(self, sql, args=()): sqls.append((sql, tuple(args)))

        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c.ctl, c.sinc_res, c._fila, c._esvaziando, c.plano = "ctl", {}, [], False, [_plano()]
        c._c = lambda: Cur()
        c._info = lambda dt: {"excluido_em": 1}
        c._nome_ent = lambda t, dt: dt

        def todas(sql, args=()):
            if sql.startswith("SELECT id, entidade_destino"):
                return [(11, "movimento_lote", 55)]
            if sql.startswith("SELECT chave_original FROM ctl.conector_origem WHERE entidade_destino"):
                self.assertEqual(args, ("movimento_lote", 55, "T", 11))
                return [(k,) for k in restantes]
            if sql.startswith("SELECT o.chave_original"):
                return []
            raise AssertionError(sql)
        c._todas = todas
        c._ler_pai = lambda t, cols: iter([("b", {"QTDE": decimal.Decimal("3")}), ("c", {"QTDE": decimal.Decimal("2")}),
                                           ("a", {"QTDE": decimal.Decimal("4")})])
        with mock.patch.object(sincronizar, "ligado_ao_espelho", return_value=False):
            sincronizar._marcar(c, "T", "a", excluir)
        self.cm = c
        return sqls, c.sinc_res

    def test_parcela_apagada_reduz_a_soma(self):
        sqls, res = self._marcar(["b", "c"])
        dest = [x for x in sqls if x[0].startswith("UPDATE `movimento_lote`")]
        self.assertEqual(dest, [("UPDATE `movimento_lote` SET `quantidade`=%s WHERE id=%s", (decimal.Decimal(5), 55))])
        self.assertTrue(any("conector_origem SET excluido_em" in x[0] for x in sqls))  # só a parcela sai do controle
        self.assertEqual(res.get("parcelas_resomadas"), 1)

    def test_ultima_parcela_marca_excluido(self):
        sqls, _ = self._marcar([])
        self.assertTrue(any(x[0].startswith("UPDATE `movimento_lote` SET excluido_em") for x in sqls))
        self.assertFalse(any("`quantidade`" in x[0] for x in sqls))

    def test_reativada_volta_a_soma(self):
        sqls, _ = self._marcar(["b"], excluir=False)
        self.assertIn(("UPDATE `movimento_lote` SET `quantidade`=%s WHERE id=%s", (decimal.Decimal(7), 55)), sqls)


    def test_reativada_sem_parcela_restante_refaz_a_soma(self):
        """PAR-A (1): A e B apagadas (o registro guardava A+B) e A volta: o registro volta a ser só A, e ativo."""
        sqls, res = self._marcar([], excluir=False)
        self.assertIn(("UPDATE `movimento_lote` SET `quantidade`=%s WHERE id=%s", (decimal.Decimal(4), 55)), sqls)
        self.assertTrue(any(x[0].startswith("UPDATE `movimento_lote` SET excluido_em=NULL") for x in sqls))
        self.assertEqual(res.get("parcelas_resomadas"), 1)


class _LeitorFiltrado:
    """Origem falsa de 2 M linhas: só a leitura filtrada pelas chaves é permitida (PAR-A (2))."""
    def __init__(self, linhas):
        self.linhas, self.filtradas = linhas, []

    def tabelas(self):
        self.n_tabelas = getattr(self, "n_tabelas", 0) + 1
        return ["T"]

    def colunas(self, t):  # ANO e DOC inteiros; LOTE texto (VARCHAR)
        return [{"nome": "ANO", "codigo_tipo": 8, "escala": 0}, {"nome": "DOC", "codigo_tipo": 8, "escala": 0},
                {"nome": "LOTE", "codigo_tipo": 37, "escala": 0}, {"nome": "QTDE", "codigo_tipo": 16, "escala": -2}]

    def ler_tudo(self, *a, **k):
        raise AssertionError("releu a tabela inteira")

    def ler_por_valores(self, t, col, vals, colunas=None, lote=1000):
        self.filtradas.append((col, sorted(vals)))
        return colunas, iter([tuple(d.get(c) for c in colunas) for d in self.linhas
                              if tuple(d[c] for c in col) in vals])


class ParcelasSoQuandoPrecisa(unittest.TestCase):
    """PAR-A (2) e (3): a releitura da origem é só das chaves que faltam; o controle só é consultado no registro com
    parcela."""

    def _sinc(self, linhas, existente, ctl, alvos, lt=None, chave=("ANO", "DOC"), antes=None):
        g = _Motor(linhas, existente=existente, sit={k: ("alterada", existente[k]) for k, *_ in linhas})
        g.sinc, g.ctl_chaves = True, ctl
        if antes:
            antes(g)
        if lt is not None:
            g.lt, g.chaves = lt, {"T": list(chave)}
        else:
            g._ler_pai = lambda t, cols: iter([("b", {"QTDE": decimal.Decimal("3")})])
        with mock.patch.object(carga_mapa.sincronizar_mod, "suporta", return_value=True), \
                mock.patch.object(carga_mapa.sincronizar_mod, "estado_destino"), \
                mock.patch.object(carga_mapa.sincronizar_mod, "alvo", side_effect=alvos), \
                mock.patch.object(carga_mapa.sincronizar_mod, "conflito", return_value=False), \
                mock.patch.object(carga_mapa.sincronizar_mod, "atualizar", side_effect=alvos) as at:
            g._tabela(_plano())
        return g, at

    def test_falta_lida_so_pelas_chaves(self):
        """Dois grupos de parcelas, cada um descoberto depois do outro: cada falta lê só as linhas da chave dela
        (filtradas na origem pela coluna inteira), nunca a tabela inteira de novo."""
        e = (0, b"x", b"y", None, None)
        lt = _LeitorFiltrado([{"ANO": 2026, "DOC": d, "QTDE": decimal.Decimal(q)} for d, q in
                              ((10, 4), (20, 3), (30, 5), (40, 2))] +
                             [{"ANO": 2026, "DOC": 1000 + i, "QTDE": decimal.Decimal(1)} for i in range(3000)])
        g, at = self._sinc([("2026|10", 1, 7, decimal.Decimal("4")), ("2026|30", 2, 7, decimal.Decimal("5"))],
                           {k: e for k in ("2026|10", "2026|20", "2026|30", "2026|40")},
                           {55: ["2026|10", "2026|20"], 56: ["2026|30", "2026|40"]}, [55, 56], lt)
        self.assertEqual([c[0][3]["quantidade"] for c in at.call_args_list], [decimal.Decimal(7)] * 2)
        self.assertEqual(lt.filtradas, [(("ANO", "DOC"), [(2026, 20)]), (("ANO", "DOC"), [(2026, 40)])])
        self.assertEqual(set(g._parcelas_lidas[("T", ("QTDE",))]), {"2026|20", "2026|40"})
        self.assertEqual(lt.n_tabelas, 1)  # PAR-A2 (4): a lista das tabelas lida uma vez

    def test_lote_texto_com_zero_a_esquerda(self):
        """PAR-A2 (1): LOTE é texto: o lote "0123" nunca vira o inteiro 123 no filtro (a parcela seria perdida da
        soma sem aviso); filtra só pelas colunas de tipo inteiro e confere a chave inteira."""
        e = (0, b"x", b"y", None, None)
        lt = _LeitorFiltrado([{"ANO": 2026, "DOC": 10, "LOTE": lote, "QTDE": decimal.Decimal(q)}
                              for lote, q in (("0123", 4), ("0124", 3), ("123", 9))])
        g, at = self._sinc([("2026|10|0123", 1, 7, decimal.Decimal("4"))], {"2026|10|0123": e, "2026|10|0124": e},
                           {55: ["2026|10|0123", "2026|10|0124"]}, [55], lt, ("ANO", "DOC", "LOTE"))
        self.assertEqual(at.call_args[0][3]["quantidade"], decimal.Decimal(7))  # 4 + 3, nunca o lote "123"
        self.assertEqual(lt.filtradas, [(("ANO", "DOC"), [(2026, 10)])])

    def test_reativada_depois_do_cache_soma_na_atualizacao(self):
        """PAR-A2 (2): ordem "GROUP BY em cache (sem o registro), reativação, atualização": a atualização seguinte
        grava a soma das parcelas, nunca só a dela por cima da soma."""
        ex = ExclusaoDeParcela()
        ex._marcar(["b"], excluir=False)
        novas = ex.cm._parcelas_novas
        self.assertIn(55, novas["T"])

        def antes(g):
            g._parcelas_rep, g._parcelas_novas = {"T": set()}, novas
        g, at = self._sinc([("a", 1, 7, decimal.Decimal("4"))], {"a": (55, b"x", b"y", None, None)},
                           {55: ["a", "b"]}, [55], antes=antes)
        self.assertEqual(at.call_args[0][3]["quantidade"], decimal.Decimal("7"))  # 4 + 3 (b)

    def test_registro_sem_parcela_nao_consulta_o_controle(self):
        """A linha atualizada cujo registro tem uma parcela só não consulta o controle nem a origem (a fila do bloco
        não se esvazia por ela): grava o próprio valor."""
        g, at = self._sinc([("a", 1, 7, decimal.Decimal("4"))], {"a": (55, b"x", b"y", None, None)},
                           {55: ["a"]}, [55])
        self.assertEqual(at.call_args[0][3]["quantidade"], decimal.Decimal("4"))
        self.assertFalse(any("WHERE entidade_destino=%s AND id_destino=%s" in q for q in g.consultas))
        self.assertEqual(sum(1 for q in g.consultas if "GROUP BY id_destino" in q), 1)  # um GROUP BY por tabela

    def test_grupo_formado_na_execucao_conta(self):
        """A 2ª parcela que soma no registro nesta execução põe o registro no conjunto dos que têm parcela."""
        g = _Motor([("a", 1, 7, decimal.Decimal("4")), ("b", 1, 7, decimal.Decimal("3"))])
        g._tabela(_plano())
        rid = g.reg[0][2]
        self.assertIn(rid, g._parcelas_novas["T"])
        self.assertEqual(g.banco[rid]["quantidade"], decimal.Decimal("7"))


class LeitorPorCombinacao(unittest.TestCase):
    def test_tupla_de_colunas_em_blocos(self):
        """PAR-A (2): `ler_por_valores` com tupla de colunas lê só as combinações exatas, em blocos de parâmetros."""
        from sante_conector import leitor
        lt, log = leitor.Leitor.__new__(leitor.Leitor), []
        lt._select = lambda t, cols: (cols, ", ".join(cols))
        lt.consultar = lambda sql, params=None: log.append((sql, list(params))) or iter(())
        list(lt.ler_por_valores("T", ("ANO", "DOC"), [(2026, i) for i in range(5)], colunas=["ANO", "DOC"], lote=4)[1])
        self.assertEqual([len(p) for _, p in log], [4, 4, 2])
        self.assertIn('("ANO" = ? AND "DOC" = ?) OR ("ANO" = ? AND "DOC" = ?)', log[0][0])
        self.assertEqual(log[2][1], [2026, 4])


class SinalDoBloco(unittest.TestCase):
    def test_sinal_nao_sobra_com_excecao(self):
        """PAR-A (4): exceção no `_adiavel` não deixa o sinal `_adiavel_somar` para a próxima tabela."""
        class M(_Motor):
            def _adiavel(self, p, adotar=False):
                assert self.__dict__.get("_adiavel_somar") is True
                raise RuntimeError("queda")
        g = M([("a", 1, 7, decimal.Decimal("4"))])
        with self.assertRaises(RuntimeError):
            g._tabela(_plano())
        self.assertNotIn("_adiavel_somar", g.__dict__)


class Bloco(unittest.TestCase):
    def _cm(self):
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c._autoinc = {"movimento_lote": True, "lote_insumo": True}
        return c

    def test_chave_da_soma_vira_chave_do_bloco(self):
        c = self._cm()
        self.assertTrue(c._adiavel(_plano(), adotar=True))
        self.assertEqual(c._ad_lote, {"movimento_lote": tuple(CHAVE)})
        c._ad_chaves = {"movimento_lote": {carga_mapa._chave_adocao([1, 7])}}
        self.assertFalse(c._ad_livre({"movimento_lote": [("", {"movimento_estoque_id": 1, "lote_insumo_id": 7})]}))
        self.assertTrue(c._ad_livre({"movimento_lote": [("", {"movimento_estoque_id": 1, "lote_insumo_id": 8})]}))

    def test_divisao_por_faixa_fica_linha_a_linha(self):
        self.assertFalse(self._cm()._adiavel(_plano(), adotar=False))

    def test_sincronizar_em_bloco(self):
        """ESC-D2 (3): no Sincronizar (sem as adoções em bloco) o principal que soma segue em bloco; só a chave já no
        destino vai linha a linha; a chave nova do registro atualizado entra nas chaves do bloco."""
        c = self._cm()
        c._adiavel_somar = True
        self.assertTrue(c._adiavel(_plano(), adotar=False))
        self.assertEqual(c._ad_lote, {"movimento_lote": tuple(CHAVE)})
        c._ad_chaves = {"movimento_lote": set()}
        c._ad_chave_nova("movimento_lote", {"movimento_estoque_id": 1, "lote_insumo_id": 9})
        self.assertFalse(c._ad_livre({"movimento_lote": [("", {"movimento_estoque_id": 1, "lote_insumo_id": 9})]}))
        self.assertTrue(c._ad_livre({"movimento_lote": [("", {"movimento_estoque_id": 2, "lote_insumo_id": 9})]}))


class PlanoReal(unittest.TestCase):
    """ESC-D2 (2 e 3): pelo mapa real, a GECTRVMM COM a opção de soma segue na poda X-1/X-2 e em bloco (carga e
    Sincronizar); a soma no SECUNDÁRIO continua fora da poda, como antes."""

    def test_gectrvmm_na_poda_e_no_bloco(self):
        me = mapa.carregar_execucao()
        pres = {t["tabela"] for t in me.get("tabelas", [])} | {"GECTRVMM"}
        p = next(x for x in carga_mapa.planejar(me, pres) if x["tabela"] == "GECTRVMM")
        self.assertEqual(p["opcoes"]["movimento_lote"]["somar_chave"], CHAVE)  # o plano tem a opção
        self.assertFalse(carga_mapa.CargaMapa._x1_fora(p))
        for sinal, adotar in ((False, True), (True, False)):  # carga; Sincronizar
            c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
            c._autoinc = {d: True for d in p["destinos"]}
            c._adiavel_somar = sinal
            self.assertTrue(c._adiavel(p, adotar=adotar), (sinal, adotar))
            self.assertEqual(c._ad_lote.get("movimento_lote"), tuple(CHAVE))

    def test_soma_no_secundario_segue_fora_da_poda(self):
        p = _plano()
        p["opcoes"] = {"lote_insumo": p["opcoes"]["movimento_lote"]}
        self.assertTrue(carga_mapa.CargaMapa._x1_fora(p))
        self.assertFalse(carga_mapa.CargaMapa._x1_fora(_plano()))


if __name__ == "__main__":
    unittest.main()
