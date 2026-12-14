"""S15-M (s15-conferencia): o complemento (`complementa`) nunca troca um valor preenchido por vazio, e o conflito de dois
valores válidos numa coluna que a tabela dona do registro também declara mantém o valor dela (o do complemento vai ao
`historico_mescla_migracao`, pendência `mescla_conflito_origem_guardada`). Caso medido no ensaio_pc15 (execução 111):
o item de conta com técnica "videolaparoscópica" (conta externa) e "sem técnica" (procedimento da recepção, que a
complementa) ficava com a técnica NULL. E o local de estoque de migração, que na carga do zero não existia (os
estabelecimentos só existem depois que a carga os grava). Dados falsos, sem banco: as linhas passam pelo `_tabela` e pelo
`_gravar_ou_adotar` reais do motor."""
import hashlib
import unittest
from unittest import mock

from sante_conector import carga_mapa, mapa, publicar_modelos
from testes.test_esc_d_parcelas_lote import _decl, _Motor

DT, COL, LOTE = "conta_hospitalar_item", "tecnica_termo_terminologia_id", "numero_lote"
COMPL, PAI = "REPROEXT", "FCLANEXT"


class _Cur:
    def __init__(self, g):
        self.g = g

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.g.sql.append(sql)
        if sql.startswith("UPDATE `%s` SET " % DT):
            cols = [x.split("`")[1] for x in sql[len("UPDATE `%s` SET " % DT):].split(" WHERE ")[0].split(", ")]
            for c, x in zip(cols, args):
                self.g.banco[args[-1]][c] = x
        elif sql.startswith("INSERT INTO historico_mescla_migracao"):
            self.g.historico.append(tuple(args))
        elif sql.startswith("CREATE TABLE IF NOT EXISTS ctl.complemento_preenchido"):
            pass
        elif sql.startswith("INSERT INTO ctl.complemento_preenchido"):
            self.g.marcas[tuple(args[:3])] = args[3]
        elif sql.startswith("DELETE FROM ctl.complemento_preenchido"):
            del self.g.marcas[tuple(args)]
        else:
            raise AssertionError(sql)


class _Item(_Motor):
    """Linhas do complemento (chave, id do item, técnica, lote); o item já existe no `banco` (gravado pela conta)."""

    def __init__(self, linhas, banco, pai_declara=(COL,), marcas=None, sinc=False):
        super().__init__([])
        self._cl = linhas
        self.banco = {k: dict(r) for k, r in banco.items()}
        self.marcas = dict(marcas or {})  # (destino, id, coluna) -> complemento dono do valor (controle)
        if sinc:  # Sincronizar: a linha do complemento mudou na origem
            self._atualizar = ()
        self.existente = {COMPL: {}}
        self.historico, self.sql = [], []
        self.plano = [{"tabela": PAI, "destinos": [DT], "colunas": {DT: [{"coluna": "X", "destino": c}
                                                                          for c in pai_declara]}}]

    def _c(self):
        return _Cur(self)

    def _garantir(self, *a):
        pass

    def _todas(self, sql, args):
        self.sql.append(sql)
        if sql.startswith("SELECT `") and (" FROM `%s` WHERE id=%%s" % DT) in sql:
            cols = [x.strip("` ") for x in sql[len("SELECT "):].split(" FROM ")[0].split(",")]
            r = self.banco.get(args[0])
            return [tuple(r[c] for c in cols)] if r else []
        if sql.startswith("SELECT id, `") and (" FROM `%s` WHERE id IN (" % DT) in sql:
            cols = [x.strip("` ") for x in sql[len("SELECT id, "):].split(" FROM ")[0].split(",")]
            return [(i,) + tuple(self.banco[i][c] for c in cols) for i in args if i in self.banco]
        if sql.startswith("SELECT registro_id, coluna, tabela_origem FROM ctl.complemento_preenchido"):
            return [(i, c, d) for (t, i, c), d in self.marcas.items() if t == args[0] and i in args[1:]]
        if sql.startswith("SELECT coluna, tabela_origem FROM ctl.complemento_preenchido"):
            return [(c, d) for (t, i, c), d in self.marcas.items() if (t, i) == tuple(args)]
        raise AssertionError(sql)

    def _info(self, dt):
        return {}

    def _linhas_mapa(self, p):
        for ch, rid, tec, lote in self._cl:
            yield {"K": ch, "ID": rid, "TEC": tec, "LOTE": lote}, ch

    def _valores(self, p, linha, chave):
        v = {"id": linha["ID"], COL: linha["TEC"], LOTE: linha["LOTE"]}
        return ({DT: [("", v)]}, {DT: [([COL, LOTE], [linha["TEC"], linha["LOTE"]])]}, [], None, [])

    _gravar_ou_adotar = carga_mapa.CargaMapa._gravar_ou_adotar

    def _registrar(self, tab, chave, ent, rid, h, hd=None, recusa=None):
        self.reg.append((chave, ent, rid, hd))


def _plano():
    op = mapa.opcoes_destino(_decl("L8-06.tsv", COMPL))[DT]
    return op, {"tabela": COMPL, "destinos": [DT], "chave": ["K"], "lidas": ["K"], "opcoes": {DT: op},
                "colunas": {DT: [{"coluna": "ID_FCLANEXT", "destino": "id"}, {"coluna": "TECNICA", "destino": COL},
                                 {"coluna": "LOTE", "destino": LOTE}]}}


def _resumo(*xs):
    return hashlib.sha256("|".join(carga_mapa.canon(x) for x in xs).encode()).digest()


class Complemento(unittest.TestCase):
    def test_mapa_declara_o_complemento_da_conta(self):
        op, _ = _plano()
        self.assertTrue(op["complementa"])
        self.assertEqual(op["complementa_pai"], PAI)

    def test_vazio_do_complemento_nao_apaga_a_tecnica(self):
        _, p = _plano()  # o caso medido: conta com técnica 2, o procedimento "sem técnica" (NULL pelo `valores`)
        g = _Item([("r1", 501, None, "L9")], {501: {COL: 2, LOTE: None}})
        g._tabela(p)
        self.assertEqual(g.banco[501], {COL: 2, LOTE: "L9"})  # a técnica fica; o lote vazio é preenchido
        self.assertEqual(g.historico, [])  # vazio não é valor a guardar
        self.assertEqual(g.cont.get("complemento_vazio_mantido"), 1)
        self.assertNotIn(("r1", "mescla_conflito_origem_guardada", "baixa"), g.pend_)
        self.assertEqual(g.reg[-1][3], _resumo(2, "L9"))  # o resumo é o que ficou no registro (a conferência bate)

    def test_vazio_preenchido_pelo_complemento(self):
        _, p = _plano()  # o caso que já funcionava: conta sem técnica, o procedimento a informa
        g = _Item([("r1", 501, 1, None)], {501: {COL: None, LOTE: None}})
        g._tabela(p)
        self.assertEqual(g.banco[501], {COL: 1, LOTE: None})
        self.assertEqual(g.reg[-1][3], _resumo(1, None))

    def test_conflito_de_dois_validos_mantem_o_da_conta_e_guarda_o_outro(self):
        _, p = _plano()
        g = _Item([("r1", 501, 3, None)], {501: {COL: 2, LOTE: None}})
        g._tabela(p)
        self.assertEqual(g.banco[501][COL], 2)
        self.assertEqual([(h[0], h[1], h[2], h[4], h[5]) for h in g.historico], [(DT, 501, COL, COMPL, "r1")])
        self.assertEqual(g.historico[0][3], carga_mapa._valor_legivel(3))
        self.assertIn(("r1", "mescla_conflito_origem_guardada", "baixa"), g.pend_)
        self.assertEqual(g.cont.get("complemento_conflitos"), 1)
        self.assertEqual(g.reg[-1][3], _resumo(2, None))

    def test_mesmo_valor_nao_e_conflito(self):
        _, p = _plano()
        g = _Item([("r1", 501, 2, None)], {501: {COL: 2, LOTE: None}})
        g._tabela(p)
        self.assertEqual((g.banco[501][COL], g.historico, g.pend_), (2, [], []))

    def test_coluna_so_do_complemento_segue_a_ultima_linha(self):
        _, p = _plano()  # sem a coluna na tabela dona, o valor existente veio do próprio complemento: comportamento antigo
        g = _Item([("r1", 501, 2, "L1"), ("r2", 501, 2, "L2")], {501: {COL: 2, LOTE: None}})
        g._tabela(p)
        self.assertEqual(g.banco[501][LOTE], "L2")
        self.assertEqual(g.historico, [])

    def test_linha_sem_vazio_e_sem_coluna_da_dona_nao_le_o_destino(self):
        _, p = _plano()  # tabelas de milhões (ex.: 1,47 M linhas de complemento): nenhuma leitura a mais
        g = _Item([("r1", 501, 2, "L1")], {501: {COL: None, LOTE: None}}, pai_declara=())
        g._tabela(p)
        self.assertFalse([q for q in g.sql if q.startswith("SELECT")])
        self.assertEqual(g.banco[501], {COL: 2, LOTE: "L1"})

    def test_sem_a_correcao_o_vazio_apagaria(self):
        _, p = _plano()  # o defeito medido, reproduzido sem a preservação
        g = _Item([("r1", 501, None, None)], {501: {COL: 2, LOTE: None}})
        with mock.patch.object(carga_mapa.CargaMapa, "_complemento_preserva", lambda *a: {}):
            g._tabela(p)
        self.assertIsNone(g.banco[501][COL])

    def test_sincronizar_tambem_preserva(self):
        _, p = _plano()  # revisão S15-RM (5): pelo caminho do Sincronizar, não pelo código-fonte
        g = _Item([("r1", 501, None, "L9")], {501: {COL: 2, LOTE: None}}, sinc=True)
        g._tabela(p)
        self.assertEqual(g.banco[501], {COL: 2, LOTE: "L9"})

    def test_preenchido_pelo_complemento_segue_a_origem_dele_no_sincronizar(self):
        _, p = _plano()  # revisão S15-RM (1): a dona deixou vazio, o complemento preencheu (marca) e depois mudou
        g = _Item([("r1", 501, 1, None)], {501: {COL: None, LOTE: None}})
        g._tabela(p)
        self.assertEqual(g.marcas, {(DT, 501, COL): COMPL})
        s = _Item([("r1", 501, 3, None)], g.banco, marcas=g.marcas, sinc=True)
        s._tabela(p)
        self.assertEqual((s.banco[501][COL], s.historico, s.pend_), (3, [], []))
        self.assertEqual(s.reg[-1][3], _resumo(3, None))

    def test_ultimo_complemento_vence_o_outro_complemento(self):
        _, p = _plano()  # revisão S15-RM (1): dois complementos na mesma coluna da dona (REPROEXT e RIPROEXT)
        g = _Item([("r1", 501, 3, None)], {501: {COL: 1, LOTE: None}}, marcas={(DT, 501, COL): "RIPROEXT"})
        g._tabela(p)
        self.assertEqual((g.banco[501][COL], g.historico), (3, []))
        self.assertEqual(g.marcas, {(DT, 501, COL): COMPL})

    def test_limpeza_do_proprio_complemento_chega_ao_destino(self):
        _, p = _plano()  # revisão S15-RM (2): a origem do complemento dono do valor o limpou
        g = _Item([("r1", 501, None, None)], {501: {COL: 1, LOTE: "L1"}}, marcas={(DT, 501, COL): COMPL}, sinc=True)
        g._tabela(p)
        self.assertEqual(g.banco[501], {COL: None, LOTE: None})  # a coluna só do complemento também limpa
        self.assertEqual(g.marcas, {})
        self.assertEqual(g.reg[-1][3], _resumo(None, None))  # resumo da origem: destino diferente segue divergente

    def test_vazio_de_outro_complemento_nao_apaga(self):
        _, p = _plano()
        g = _Item([("r1", 501, None, None)], {501: {COL: 1, LOTE: None}}, marcas={(DT, 501, COL): "RIPROEXT"})
        g._tabela(p)
        self.assertEqual(g.banco[501][COL], 1)
        self.assertEqual(g.marcas, {(DT, 501, COL): "RIPROEXT"})

    def test_conflito_com_a_dona_continua_divergente_sem_o_historico(self):
        _, p = _plano()  # o valor mantido só vai ao resumo com o do complemento guardado (prova da conferência)
        g = _Item([("r1", 501, 3, None)], {501: {COL: 2, LOTE: None}})
        g._tabela(p)
        self.assertEqual(len(g.historico), 1)
        self.assertNotEqual(g.reg[-1][3], _resumo(3, None))

    def test_leitura_do_destino_em_lote_por_bloco(self):
        _, p = _plano()  # revisão S15-RM (3): 1 consulta por bloco, nenhuma por linha
        g = _Item([], {501: {COL: 2, LOTE: None}, 502: {COL: None, LOTE: None}})
        g.existente[PAI] = {"k1": (501, None, None), "k2": (502, None, None)}
        g._compl_alvo = g._compl_alvos(p)
        self.assertEqual(g._compl_alvo, {PAI: [(DT, [COL])]})
        g._compl_prefetch({PAI: ["k1", "k2", "k9"]})
        g.sql.clear()
        op = p["opcoes"][DT]
        v1, v2 = {"id": 501, COL: None, LOTE: "L"}, {"id": 502, COL: 4, LOTE: None}
        self.assertEqual(g._complemento_preserva(COMPL, "r1", DT, op, v1), {COL: 2})
        self.assertEqual(g._complemento_preserva(COMPL, "r2", DT, op, v2), {})
        self.assertFalse([q for q in g.sql if q.startswith("SELECT")])
        self.assertEqual(g.marcas, {(DT, 502, COL): COMPL})


class LocalMigracao(unittest.TestCase):
    def _plano(self, presume):
        cols = [{"coluna": "ANO", "destino": "local_estoque_id"}]
        if presume:
            cols.append({"coluna": "=~migracao", "destino": "local_estoque_id", "cod": ("local_estoque", "codigo")})
        return {"tabela": "T", "destinos": ["movimento_estoque"], "colunas": {"movimento_estoque": cols}}

    def test_tabela_que_presume_o_local_o_garante_uma_vez(self):
        g = _Item([], {})
        with mock.patch.object(publicar_modelos, "criar_locais_migracao", return_value=1) as criar:
            g._local_migracao(self._plano(False))
            self.assertEqual(criar.call_count, 0)
            g._local_migracao(self._plano(True))
            g._local_migracao(self._plano(True))
        self.assertEqual(criar.call_count, 1)
        self.assertEqual(g.cont.get("locais_migracao_criados"), 1)

    def test_local_vem_antes_das_linhas_da_tabela(self):
        src = __import__("inspect").getsource(carga_mapa.CargaMapa._tabela)
        self.assertLess(src.index("self._local_migracao(p)"), src.index("self._preparar(p)"))

    def test_criacao_concorrente_inofensiva(self):
        feitos = []

        class C:
            def execute(self, sql, args=()):
                feitos.append(sql)
                self.r = [(0,)] if "origem <> 'migracao'" in sql else ([(7,)] if sql.startswith("SELECT e.id") else [])

            def fetchall(self):
                return self.r

        self.assertEqual(publicar_modelos.criar_locais_migracao(C()), 1)
        self.assertIn("ON DUPLICATE KEY UPDATE id = id", feitos[-1])


if __name__ == "__main__":
    unittest.main()
