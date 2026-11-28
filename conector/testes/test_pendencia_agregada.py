"""Decisão 65 (27/11/2026): aviso de gravidade baixa que não pede ação do hospital vira UMA linha agregada por tabela,
regra e execução, com a quantidade e até 20 chaves de amostra; a pendência acionável segue linha a linha.

Motivo medido (execução 26 da ProntoCardio): 84% das linhas da tabela de auditoria deixavam a pendência baixa
`valor_presumido`, uma inserção por linha numa tabela de pendências de 233 milhões de linhas. Só dados falsos, sem
banco (o caminho com banco está em test_l9 e test_continuar)."""
import json
import unittest

from sante_conector import carga, carga_mapa

T = "TFALSA"


class _Cur:
    def __init__(self, con):
        self.con = con
        self.lastrowid = None
        self._result = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.con.sql.append((sql, tuple(args or ())))
        if sql.startswith("INSERT INTO `ctl`.pendencia (execucao_id, tabela_origem, chave_original, regra, gravidade,"
                          " detalhe, quantidade, amostra"):
            self.con.prox += 1
            self.lastrowid = self.con.prox
            self.con.agregadas[self.lastrowid] = list(args)
        elif sql.startswith("UPDATE `ctl`.pendencia SET quantidade=quantidade+"):
            n, am, rid = args
            self.rowcount = int(rid in self.con.agregadas)
            if self.rowcount:
                self.con.agregadas[rid][5] += n
                self.con.agregadas[rid][6] = am
        elif sql.startswith("INSERT INTO `ctl`.pendencia"):  # carga_mapa: INSERT de várias linhas, 5 campos cada
            a = list(args)
            self.con.por_linha.extend(tuple(a[i:i + 5]) for i in range(0, len(a), 5))

    def executemany(self, sql, linhas):
        self.con.por_linha.extend(linhas)

    def close(self):
        pass


class _Con:
    def __init__(self):
        self.sql, self.agregadas, self.por_linha, self.prox, self.commits = [], {}, [], 0, 0

    def cursor(self, *a):
        return _Cur(self)

    def commit(self):
        self.commits += 1


def _nova(cg, chave, regra, grav="baixa", **kw):
    """A linha `chave` é nova nesta execução (como depois de `_situacao`) e deixa a pendência."""
    cg._nova_atual = (T, chave)
    cg._pendencia(T, chave, regra, grav, **kw)


def _carga(cls=carga.Carga):
    cg = object.__new__(cls)
    cg.cr, cg.ctl, cg.eid = _Con(), "`ctl`", 7
    cg.pend, cg._buf, cg._diario, cg._reemitidas = [], [], [], {}
    if cls is carga_mapa.CargaMapa:
        cg._fila, cg._esvaziando = [], False
    return cg


class LinhaAgregada(unittest.TestCase):
    def test_baixa_informativa_vira_uma_linha_com_quantidade_e_amostra(self):
        cg = _carga()
        for lote in range(3):
            for i in range(30):
                _nova(cg, "%d-%d" % (lote, i), "valor_presumido")
            cg._commit()
        self.assertEqual(cg.pend, [])  # nunca na lista por linha
        self.assertEqual(cg.cr.por_linha, [])
        self.assertEqual(len(cg.cr.agregadas), 1)  # uma linha: a primeira gravação insere, as seguintes somam
        tab, chave, regra, grav, _, n, am = cg.cr.agregadas[1]
        self.assertEqual((tab, chave, regra, grav, n), (T, "*7", "valor_presumido", "baixa", 90))
        self.assertEqual(len(json.loads(am)), carga.AMOSTRA_AGREGADA)
        self.assertEqual(cg.pend_dobradas, {(T, "valor_presumido", "baixa", None): 90})  # o resumo conta 90
        self.assertEqual(cg._pend_total(), 90)

    def test_acionavel_e_recusa_seguem_linha_a_linha(self):
        cg = _carga()
        _nova(cg, "1", "pai_pendente", "media")
        _nova(cg, "2", "pai_inexistente", "media")
        _nova(cg, "3", "alteracao_aguarda_sincronizar")  # comanda o Sincronizar
        _nova(cg, "4", "telefone_invalido")  # pede correção do hospital
        _nova(cg, "5", "valor_presumido", "media")  # a mesma regra com outra gravidade
        _nova(cg, "6", "valor_presumido", recusa=True)  # regra que recusa a linha
        _nova(cg, "7", "sequencia_renumerada")  # detalhe diferente a cada linha: nunca agregada
        cg._nova_atual = (T, "outra")
        cg._pendencia(T, "8", "valor_presumido", "baixa")  # linha já vista (alterada, refeita): deduplicável
        cg._commit()
        self.assertEqual([p[1] for p in cg.cr.por_linha], ["1", "2", "3", "4", "5", "6", "7", "8"])
        self.assertEqual(cg.cr.agregadas, {})

    def test_mapa_grava_a_agregada_no_mesmo_commit(self):
        cg = _carga(carga_mapa.CargaMapa)
        _nova(cg, "1", "adotado_existente")
        _nova(cg, "2", "pai_pendente", "media")
        cg._commit()
        self.assertEqual(len(cg.cr.agregadas), 1)
        self.assertEqual([p[2] for p in cg.pend], ["pai_pendente"])
        self.assertEqual(cg._buf, [])
        self.assertEqual(cg.cr.commits, 1)

    def test_linha_desfeita_leva_a_agregada_junto(self):
        cg = _carga()
        _nova(cg, "1", "valor_presumido")
        marca = len(cg._buf)
        _nova(cg, "2", "valor_presumido")
        del cg._buf[marca:]  # _linha_nova: a linha recusada pela restrição do destino desfaz o buffer dela
        cg._commit()
        self.assertEqual(cg.pend_dobradas, {(T, "valor_presumido", "baixa", None): 1})
        self.assertEqual(json.loads(cg.cr.agregadas[1][6]), ["1"])

    def test_igual_nao_reemite_o_aviso_agregavel_antigo(self):
        cg = _carga(carga_mapa.CargaMapa)
        cg._avisos_ant = {T: {str(i): frozenset({("valor_presumido", "baixa"), ("segredo_aguarda_cofre", "media")})
                              for i in range(5)}}
        for i in range(5):
            cg._reemitir_avisos(T, str(i))
        cg._commit()
        # o agregável antigo fica aberto na execução em que nasceu (nem reemitido nem resolvido); a acionável segue
        self.assertFalse(cg.__dict__.get("pend_dobradas"))
        self.assertEqual([p[2] for p in cg.pend], ["segredo_aguarda_cofre"] * 5)
        self.assertEqual(cg.cr.agregadas, {})

    def test_aviso_antigo_agregado_nunca_volta_por_chave(self):
        sql = []

        class _C(_Cur):
            def execute(self, s, a=()):
                sql.append(s)

            def fetchall(self):
                return []

        cg = _carga()
        cg._avisos_ant = {}
        cg._c = lambda: _C(cg.cr)
        cg._reemitir_avisos(T, "1")
        self.assertIn("amostra IS NULL", [x for x in sql if "conector_tabela_concluida" not in x][0])


class LinhaJaVista(unittest.TestCase):
    def test_vista_nao_grava_o_agregavel_de_novo_e_a_desconhecida_segue_por_linha(self):
        cg = _carga()
        cg.existente = {T: {"v": (5, b"h", None, None, None)}}
        cg.vistas, cg._avisos_ant, cg.cont = {}, {T: {}}, {"puladas_iguais": 0, "alteradas_aguardam": 0}
        cg._situacao(T, "v", b"outro")  # alterada (Sincronizar): o agregável já está contado onde nasceu
        cg._pendencia(T, "v", "valor_presumido", "baixa")
        cg._pendencia(T, "v", "telefone_invalido", "baixa")  # pede ação: segue por linha
        cg._situacao(T, "n", b"h")  # nova
        cg._pendencia(T, "n", "valor_presumido", "baixa")
        cg._nova_atual = cg._vista_atual = None  # carregador especial, fora de `_situacao`
        cg._pendencia(T, "x", "valor_presumido", "baixa")
        cg._commit()
        self.assertEqual(sorted((p[1], p[2]) for p in cg.cr.por_linha),
                         [("v", "alteracao_aguarda_sincronizar"), ("v", "telefone_invalido"), ("x", "valor_presumido")])
        self.assertEqual(cg.pend_dobradas, {(T, "valor_presumido", "baixa", None): 1})  # só a nova


class MarcasDaLinha(unittest.TestCase):
    def test_recusada_antes_conta_como_nova(self):
        k = (T, "1")
        self.assertEqual(carga._marcas_linha(T, "1", None), (k, None))
        self.assertEqual(carga._marcas_linha(T, "1", (None, b"h", None, "pai_inexistente", "media")), (k, None))
        self.assertEqual(carga._marcas_linha(T, "1", (9, b"h", None, None, None)), (None, k))
        self.assertEqual(carga._marcas_linha(T, "1", (None, b"h", None, None, None)), (None, k))  # sem destino

    def test_cadeia_da_carga_propria_pelo_pular(self):
        from sante_conector import continuar, controle
        vistos = []

        def cadeia(c, ctl, e, *a):
            vistos.append(e)
            return [e, e - 1]
        cg = _carga()
        cg.pular = {"RICADPAC": 5}
        orig = controle.cadeia_cur
        controle.cadeia_cur = cadeia
        try:
            self.assertEqual(continuar._ids_anteriores(None, cg), [4, 5])
        finally:
            controle.cadeia_cur = orig
        self.assertEqual(vistos, [5])


class LinhaSumida(unittest.TestCase):
    def test_update_sem_linha_grava_outra_sem_perder_a_contagem(self):
        cg = _carga()
        _nova(cg, "1", "valor_presumido")
        cg._commit()
        del cg.cr.agregadas[1]  # (nunca esperado) a linha agregada saiu
        _nova(cg, "2", "valor_presumido")
        cg._commit()
        self.assertEqual([v[5] for v in cg.cr.agregadas.values()], [1])
        self.assertEqual(cg.pend_dobradas, {(T, "valor_presumido", "baixa", None): 2})


class Consolidar(unittest.TestCase):
    def test_uma_linha_por_chave_no_fim(self):
        feitos = []

        class _C(_Cur):
            def execute(self, s, a=()):
                feitos.append((s.split()[0], tuple(a)))

            def fetchall(self):
                return [(10, T, "valor_presumido", "baixa", None, 4, json.dumps(["a", "b"])),
                        (11, T, "adotado_existente", "baixa", None, 2, json.dumps(["x"])),
                        (12, T, "valor_presumido", "baixa", None, 3, json.dumps(["b", "c"]))]

        cg = _carga()
        cg.pend_dobradas = {(T, "valor_presumido", "baixa", None): 7, (T, "adotado_existente", "baixa", None): 2,
                            ("OUTRA", "pai_pendente", "media", None): 1}
        cg._c = lambda: _C(cg.cr)
        self.assertEqual(cg.consolidar_agregadas(), 1)
        sel = [a for s, a in feitos if s == "SELECT"]
        self.assertEqual(len(sel), 1)  # uma consulta por tabela com agregada, pela chave '*<execução>'
        self.assertEqual((sel[0][0], sel[0][-2:]), (T, ("*7", 7)))
        upd = [a for s, a in feitos if s == "UPDATE"]
        self.assertEqual(upd, [(7, json.dumps(["a", "b", "c"]), 10)])
        self.assertEqual([s for s, _ in feitos], ["SELECT", "UPDATE", "DELETE"])
        self.assertEqual(cg._agreg[(T, "valor_presumido", "baixa", None)][0], 10)  # o aviso seguinte soma na que ficou


class DeParaEmFluxo(unittest.TestCase):
    def test_leitura_em_blocos_com_regra_compartilhada(self):
        linhas = [("k%d" % i, None if i % 2 else i, b"\x01" * 16, None, "regra_x" if i % 2 else None,
                   "alta" if i % 2 else None) for i in range(120001)]
        lidos = []

        class _C(_Cur):
            def execute(self, s, a=()):
                self.resto = list(linhas)

            def fetchmany(self, n):
                lidos.append(n)
                bloco, self.resto = self.resto[:n], self.resto[n:]
                return [(k, i, bytearray(h), hd, "".join(r) if r else r, g) for k, i, h, hd, r, g in bloco]

        cg = _carga()
        cg.existente = {}
        cg._c = lambda: _C(cg.cr)
        cg._carregar_existente(T)
        ex = cg.existente[T]
        self.assertEqual(len(ex), 120001)
        self.assertEqual(lidos, [50000, 50000, 50000, 50000])  # nunca a tabela inteira de uma vez
        self.assertEqual(ex["k2"], (2, b"\x01" * 16, None, None, None))
        self.assertIs(ex["k1"][3], ex["k3"][3])  # um objeto por regra, não um por linha


class Paralelo(unittest.TestCase):
    def test_gravador_soma_e_nao_herda_as_linhas_do_coordenador(self):
        from sante_conector import paralelo
        self.assertIn("pend_dobradas", paralelo._CONTADORES)  # dois gravadores com a mesma chave nova: somam
        self.assertIn("_agreg", paralelo._FORA)


if __name__ == "__main__":
    unittest.main()
