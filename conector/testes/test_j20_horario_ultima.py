"""J-20 (decisões 141 e 142), pelo COMPORTAMENTO do motor com o plano real (L6-13) e dados falsos: PRCHKGERAL ->
horario_administracao, chave única (item, componente, instante):
- (141) a duplicata exata adota o registro já gravado sem diferença (nada no histórico da mescla);
- (142) a retificação faz valer o ÚLTIMO registro pela chave da origem (ultima_vence:ID, ordem numérica), inteiro,
  em qualquer ordem de leitura; as anteriores ficam no histórico da mescla;
- o componente que ficou NULL por referência não resolvida (pai pendente) nunca adota (colisão segue visível)."""
import datetime
import itertools
import sqlite3
import unittest
from unittest import mock

try:
    from testes.test_j14_alta_ultima import _Cur
except ImportError:
    from test_j14_alta_ultima import _Cur
from sante_conector import carga_mapa, mapa

T, DT = "PRCHKGERAL", "horario_administracao"
COMP = ("prescricao_item_material_id", "prescricao_item_medicamento_id", "prescricao_item_solucao_etapa_id",
        "prescricao_item_glicemia_id", "prescricao_item_procedimento_id", "prescricao_item_dieta_id",
        "prescricao_item_ventilacao_id", "prescricao_item_hemocomponente_id")
_PLANO = {}


class _CurNulo(_Cur):
    """`<=>` do MariaDB (NULA casa com NULA) como o `IS` do SQLite."""
    def execute(self, sql, args=()):
        return super().execute(sql.replace("<=>", " IS "), args)


def _op():
    if not _PLANO:
        _PLANO.update(carga_mapa.planejar(mapa.carregar_execucao(), {T})[0])
    return _PLANO["opcoes"][DT]


def _motor():
    cx = sqlite3.connect(":memory:")
    cx.executescript("""
        CREATE TABLE horario_administracao (id INTEGER PRIMARY KEY, prescricao_item_id INT, previsto_em TEXT,
            %s, quantidade_administrada NUMERIC, justificativa TEXT, origem TEXT DEFAULT 'migracao');
        CREATE TABLE historico_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            coluna TEXT, valor_origem TEXT, tabela_origem TEXT, chave_origem TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, coluna, tabela_origem, chave_origem));
        CREATE TABLE versao_mescla_migracao (id INTEGER PRIMARY KEY, tabela_destino TEXT, registro_id INT,
            tabela_origem TEXT, chave_origem TEXT, ordem TEXT, preenchidas TEXT, criado_em TEXT,
            UNIQUE (tabela_destino, registro_id, tabela_origem, chave_origem));""" % ", ".join("%s INT" % c for c in COMP))
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"cont": {}, "_criadas": {"historico_mescla_migracao", "versao_mescla_migracao"},
                       "_fila": None, "_esvaziando": False, "cr": mock.Mock(cursor=lambda: _CurNulo(cx)), "pends": []})
    c._info = lambda dt: {"origem": (True,)}
    c._pendencia = lambda t, k, regra, grav, *a, **kw: c.pends.append((t, k, regra, grav))

    def inserir(dt, v):
        cur = cx.cursor()
        cur.execute("INSERT INTO %s (%s) VALUES (%s)" % (dt, ", ".join(v), ", ".join("?" * len(v))), list(v.values()))
        return cur.lastrowid
    c._inserir = inserir
    return c, cx


# chave (ID) -> (medicamento_id, quantidade, justificativa); mesmo item e instante
VERSOES = {9: (5, 2, None), 10: (5, 3, "retificado"), 11: (5, 3, "retificado"), 7: (6, 1, None)}


class HorarioUltima(unittest.TestCase):
    def test_plano_adota_pela_chave_unica_e_ultima_vence_pela_chave(self):
        op = _op()
        self.assertEqual(sorted(op["adotar"]), sorted(("prescricao_item_id", "previsto_em") + COMP))
        self.assertEqual(sorted(op["adotar_nulo"]), sorted(COMP))
        self.assertEqual(op["ultima_vence"], "ID")
        self.assertLess(carga_mapa._ordem_versao(9, 9), carga_mapa._ordem_versao(10, 10))  # numérica, não texto

    def _passar(self, c, chaves):
        op = _op()
        for k in chaves:
            med, qt, js = VERSOES[k]
            v = {"prescricao_item_id": 1, "previsto_em": "2026-01-01 08:00:00", "quantidade_administrada": qt,
                 "justificativa": js}
            v.update({x: (med if x == "prescricao_item_medicamento_id" else None) for x in COMP})
            c._linha = (T, str(k))
            c._gravar_ou_adotar(DT, v, op["adotar"], nulo=op["adotar_nulo"],
                                ultima=carga_mapa._ordem_versao(k, str(k)), ordem_col=op["ultima_vence"])

    def test_duplicata_adota_e_retificacao_vale_a_ultima_em_qualquer_ordem(self):
        esperado = None
        for ordem in itertools.permutations(list(VERSOES)):
            c, cx = _motor()
            self._passar(c, ordem)
            reg = cx.execute("SELECT prescricao_item_medicamento_id, quantidade_administrada, justificativa"
                             " FROM horario_administracao ORDER BY 1").fetchall()
            hist = sorted(cx.execute("SELECT chave_origem, coluna FROM historico_mescla_migracao").fetchall())
            if esperado is None:
                esperado = (reg, hist)
            self.assertEqual((reg, hist), esperado, ordem)
        reg, hist = esperado
        self.assertEqual(reg, [(5, 3, "retificado"), (6, 1, None)])  # um por componente; vale a chave 11
        self.assertEqual(hist, [("9", "quantidade_administrada")])  # 10 = 11 (duplicata exata): nada guardado

    def test_componente_nulo_por_pendencia_nao_adota(self):
        op = _op()
        p = carga_mapa._PendCol(("pai_pendente", "media"))
        p.det = carga_mapa._detalhe_coluna("ID_PRITENSGLICEMIA", DT, "prescricao_item_glicemia_id", "num(6)")
        pnul = carga_mapa._nulos_por_pendencia([p, ("valor_presumido", "baixa")])
        self.assertEqual(pnul, {DT + ".prescricao_item_glicemia_id"})
        self.assertTrue(carga_mapa._adocao_barrada(op, DT, pnul))
        self.assertFalse(carga_mapa._adocao_barrada(op, DT, frozenset()))
        self.assertFalse(carga_mapa._adocao_barrada({"adotar_nulo": list(COMP)}, DT, pnul))  # sem ultima_vence: como antes


# CPE-E2: massa sintética (dados falsos) para o bloco x linha a linha.
# (ID, item, hora, componente medicamento, quantidade, justificativa, componente nulo por pendência)
MASSA = [(1, 1, 8, 5, 1, None, False), (2, 1, 14, 5, 1, None, False), (3, 1, 20, 5, 1, None, False),  # horas do dia
         (4, 2, 8, 6, 2, None, False), (5, 2, 8, 6, 2, None, False),            # duplicata exata (141)
         (6, 3, 8, 7, 1, None, False), (9, 3, 8, 7, 4, "retificado", False),    # retificação: vale o 9 (142)
         (7, 3, 8, 7, 2, None, False),
         (8, 4, 8, None, 1, None, False), (10, 4, 8, None, 3, None, True),      # sem componente por pendência
         (11, 4, 8, None, 5, None, False),                                      # sem componente na origem: adota
         (12, 5, 8, 9, 1, None, False), (13, 6, 8, 9, 1, None, False),         # sem colisão
         (14, 7, 8, None, 1, None, True), (15, 7, 8, None, 2, None, False)]     # barrada x NULL da origem (CPE-E3)          # sem colisão


class _CurLote(_CurNulo):
    def fetchmany(self, n):
        return self.c.fetchmany(n)


def _motor_ctl():
    c, cx = _motor()
    cx.execute("ATTACH ':memory:' AS ctl")
    cx.execute("CREATE TABLE ctl.conector_origem (tabela_origem TEXT, chave_original TEXT, entidade_destino TEXT,"
               " id_destino INT, excluido_em TEXT)")
    c.cr = mock.Mock(cursor=lambda *a: _CurLote(cx))
    c.ctl, c.chaves = "ctl", {T: ["ID"]}
    c._coluna_pai = lambda *a: (_ for _ in ()).throw(AssertionError("leu a coluna da origem inteira"))
    base = c._inserir

    def inserir(dt, v):
        ach = getattr(c, "_ad_chaves", None)
        if ach and dt in ach and c._ad_completa(dt, v, c._ad_lote[dt]):
            ach[dt].add(carga_mapa._chave_adocao([v[a] for a in c._ad_lote[dt]]))
        return base(dt, v)
    c._inserir = inserir
    return c, cx


def _rodar(ordem, bloco):
    """Cada linha como em `gravar` (carga_mapa): componente nulo por pendência grava a própria; a linha vai ao bloco
    quando `_ad_livre` (bloco) e, no bloco, `_gravar_ou_adotar` cria sem SELECT e sem versão; o controle é gravado."""
    op = _op()
    c, cx = _motor_ctl()
    c._ad_lote, c._ad_nulo = {DT: tuple(op["adotar"])}, {DT: frozenset(op["adotar_nulo"])}
    c._ad_carregar()
    no_bloco = []
    for k, item, hora, med, qt, js, pend in ordem:
        v = {"prescricao_item_id": item, "previsto_em": datetime.datetime(2026, 1, 1, hora),
             "quantidade_administrada": qt, "justificativa": js}
        v.update({x: (med if x == "prescricao_item_medicamento_id" else None) for x in COMP})
        c._linha = (T, str(k))
        pnul = frozenset({DT + ".prescricao_item_glicemia_id"}) if pend else frozenset()
        c._adiando = bloco and c._ad_livre({DT: [("", v)]}) and not carga_mapa._adocao_barrada(op, DT, pnul)
        if c._adiando:
            no_bloco.append(k)
        if carga_mapa._adocao_barrada(op, DT, pnul):
            rid, _ = c._gravar_ou_adotar(DT, v, None, False)
            c._marcar_barrada(DT, rid)
        else:
            rid, _ = c._gravar_ou_adotar(DT, v, op["adotar"], nulo=op["adotar_nulo"],
                                         ultima=carga_mapa._ordem_versao(k, str(k)), ordem_col=op["ultima_vence"])
        c._adiando = False
        cx.execute("INSERT INTO ctl.conector_origem VALUES (?, ?, ?, ?, NULL)", (T, str(k), DT, rid))
    reg = sorted(cx.execute("SELECT prescricao_item_id, previsto_em, prescricao_item_medicamento_id,"
                            " quantidade_administrada, justificativa FROM horario_administracao").fetchall(),
                 key=repr)
    hist = sorted(cx.execute("SELECT chave_origem, coluna, valor_origem FROM historico_mescla_migracao").fetchall())
    vers = cx.execute("SELECT registro_id, chave_origem, ordem, preenchidas FROM versao_mescla_migracao"
                      " WHERE ordem <> ?", (carga_mapa.CargaMapa._BARRADA,)).fetchall()
    por_reg = {}
    for r, ch, o, pr in vers:
        por_reg.setdefault(r, set()).add((ch, o, pr))
    ids = dict(cx.execute("SELECT chave_original, id_destino FROM ctl.conector_origem").fetchall())
    # versões dos registros com colisão (mais de uma chave da origem), pela chave da origem
    multi = {r for r in set(ids.values()) if list(ids.values()).count(r) > 1}
    versoes = sorted((tuple(sorted(x for x in por_reg.get(r, ()))) for r in multi))
    return reg, hist, versoes, sorted(no_bloco), len(vers)


class BlocoIgualLinhaALinha(unittest.TestCase):
    """CPE-E2: `ultima_vence:ID` no bloco (linha sem adoção possível) dá o mesmo resultado da gravação linha a linha em
    qualquer ordem de leitura: mesmos horários, mesmo histórico da mescla e mesmas versões dos registros com colisão;
    a linha sem colisão vai ao bloco sem gravar versão."""
    def test_bloco_igual_linha_a_linha(self):
        import random
        rnd = random.Random(20)
        ordens = [list(MASSA), list(reversed(MASSA))] + [rnd.sample(MASSA, len(MASSA)) for _ in range(30)]
        primeira = None
        for ordem in ordens:
            lin = _rodar(ordem, False)
            blo = _rodar(ordem, True)
            self.assertEqual(lin[:3], blo[:3], [x[0] for x in ordem])
            self.assertEqual(lin[3], [])
            # primeira de cada chave única vai ao bloco (horas diferentes do mesmo dia não colidem); a 2ª linha a linha
            vistas, esperado = set(), []
            for k, item, hora, med, _q, _j, pend in ordem:
                if (item, hora, med) not in vistas and not pend:
                    esperado.append(k)
                vistas.add((item, hora, med))
            self.assertEqual(blo[3], sorted(esperado))
            self.assertLess(blo[4], lin[4])  # bloco: versão só dos registros com colisão
            self.assertEqual(lin[0], primeira[0] if primeira else lin[0], "ordem muda os registros (CPE-E3)")
            primeira = primeira or lin
        reg, hist, versoes = lin[:3]
        self.assertEqual(len(reg), 11)  # + o par barrada x NULL da origem: dois registros em qualquer ordem  # 13 linhas: duplicata e retificações adotadas; pendência grava a própria
        self.assertIn((3, "2026-01-01 08:00:00", 7, 4, "retificado"), [(a, str(b)[:19], c, d, e) for a, b, c, d, e in reg])
        self.assertIn(("6", "quantidade_administrada", "1"), hist)
        self.assertIn(("7", "quantidade_administrada", "2"), hist)

    def test_plano_vai_ao_bloco_pela_chave(self):
        op = _op()
        self.assertEqual(_PLANO["chave"], ["ID"])
        c, _cx = _motor_ctl()
        self.assertTrue(c._ultima_pela_chave(T, op))
        self.assertFalse(c._ultima_pela_chave(T, dict(op, ultima_vence="DATA_HORA_CHECAR")))

    def test_hora_do_dia_na_chave_de_adocao(self):
        k = carga_mapa._chave_adocao
        self.assertNotEqual(k([datetime.datetime(2026, 1, 1, 8)]), k([datetime.datetime(2026, 1, 1, 14)]))
        self.assertEqual(k([datetime.datetime(2026, 1, 1, 8, 0, 0, 500)]), k([datetime.datetime(2026, 1, 1, 8)]))
        self.assertEqual(k([datetime.date(2026, 1, 1)]), k([datetime.datetime(2026, 1, 1)]))

    def test_chaves_compactas(self):
        k = carga_mapa._chave_adocao
        ja = carga_mapa._ChavesAdocao([hash(k([1, "a"])), hash(k([2, "b"]))], False)
        self.assertIn(k([1, "A"]), ja)
        self.assertNotIn(k([3, "c"]), ja)
        self.assertNotIn(None, ja)
        ja.add(k([3, "c"]))
        self.assertIn(k([3, "c"]), ja)
        ja.add(None)
        self.assertIn(None, ja)
        c, cx = _motor_ctl()
        cx.executemany("INSERT INTO horario_administracao (prescricao_item_id, previsto_em) VALUES (?, ?)",
                       [(i, "x") for i in range(30)])
        c._ad_lote, c._ad_nulo = {DT: ("prescricao_item_id",)}, {DT: frozenset()}
        with mock.patch.object(carga_mapa, "_AD_COMPACTO", 10):
            c._ad_carregar()
        self.assertIsInstance(c._ad_chaves[DT], carga_mapa._ChavesAdocao)
        self.assertTrue(all(k([i]) in c._ad_chaves[DT] for i in range(30)))
        self.assertNotIn(k([31]), c._ad_chaves[DT])


    def test_carregar_le_tudo_com_chaves_repetidas(self):
        """Revisão CPE-E3 (1): o primeiro bloco do cursor só com chaves repetidas não encerra a leitura."""
        k = carga_mapa._chave_adocao
        c, cx = _motor_ctl()
        cx.executemany("INSERT INTO horario_administracao (prescricao_item_id, previsto_em) VALUES (?, ?)",
                       [(1, "x")] * 12 + [(i, "x") for i in range(2, 30)])
        c._ad_lote, c._ad_nulo = {DT: ("prescricao_item_id",)}, {DT: frozenset()}
        with mock.patch.object(carga_mapa, "_AD_COMPACTO", 10):
            c._ad_carregar()
        self.assertTrue(all(k([i]) in c._ad_chaves[DT] for i in range(1, 30)))

    def test_legado_sem_chave_excluida(self):
        """Revisão CPE-E3 (3): a chave excluída da origem (exclusão lógica) não entra nas versões reconstruídas."""
        c, cx = _motor_ctl()
        cx.executemany("INSERT INTO ctl.conector_origem VALUES (?, ?, ?, ?, ?)",
                       [(T, "5", DT, 1, None), (T, "6", DT, 1, "2026-01-01"), (T, "7", DT, 1, None)])
        vers = c._versoes_legado(DT, 1, T, "7", [], "ID")
        self.assertEqual([x[1] for x in vers], ["5"])


if __name__ == "__main__":
    unittest.main()
