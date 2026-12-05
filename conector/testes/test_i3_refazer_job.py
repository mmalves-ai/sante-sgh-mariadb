"""I-3 (técnica de jobs, decisão 113): refazer um job já carregado SEM apagar, por CONECTOR_REFAZER=<tabelas>.

Sem banco: a variável põe a tabela na passada, liga o reprocesso, força a regravação no lugar mesmo com a assinatura
do mapa igual (J-9: correção só de código) e tira a tabela da divisão entre gravadores.
Com banco (container do conector): (1) a fatia `exemplo_i3` carregada com o mapa antigo, corrigida e refeita pelo
roteiro: mesmos ids, 1..n por requisição sem colisão (duas etapas) e o mesmo destino de uma carga do zero com o mapa
novo; (2) continuação: a marca sem assinatura (código anterior à decisão 121) confere a assinatura guardada pela R2c,
e a tabela de CONECTOR_REFAZER nunca é pulada."""
import copy
import os
import unittest
from unittest import mock

from sante_conector import carga, mapa, motor, paralelo
from testes.test_recusas_f3_r2c import _c, _cm


class Variavel(unittest.TestCase):
    def test_refazer_entra_na_passada_e_liga_o_reprocesso(self):
        env = {"CONECTOR_REFAZER": " TBCBOPRO, SILANEXA ,"}
        self.assertEqual(carga.refazer(env), {"TBCBOPRO", "SILANEXA"})
        self.assertTrue(carga.reprocessar_recusadas(env))
        self.assertFalse(carga.reprocessar_recusadas({}))
        _adiar, so, carregar = motor.tabelas_da_passada(["A", "SILANEXA", "TBCBOPRO", "PRCHKGERAL"],
                                                        dict(env, CONECTOR_SO="PRCHKGERAL"))
        self.assertEqual(carregar, {"SILANEXA", "TBCBOPRO", "PRCHKGERAL"})
        self.assertEqual(motor.tabelas_da_passada(["A", "B"], {})[2], {"A", "B"})

    def test_regrava_com_a_assinatura_igual_e_nao_divide(self):
        me = {"colunas_decl": [_c("T", "A", "x.a"), _c("U", "B", "y.b")], "valores": []}
        cm = _cm()
        cm.ctl, cm.cont, cm.pular, cm.reprocessar = "ctl", {}, (), True
        cm._garantir = lambda *a: None
        cm._todas = lambda sql, args=(): [(t, mapa.assinatura_tabela(me, t)) for t in "TU"]
        cm._pendencia = lambda *a, **k: None
        cm.mapa_exec, cm.plano = dict(me, remapear=[]), [{"tabela": "T"}, {"tabela": "U"}]
        self.assertEqual(cm._tabelas_a_regravar()[0], set())  # só código mudou: sem a variável, nada a regravar
        with mock.patch.dict(os.environ, {"CONECTOR_REFAZER": "U"}):
            self.assertEqual(cm._tabelas_a_regravar()[0], {"U"})
        cm._regravar = {"U"}
        self.assertEqual(paralelo.motivo_divisao(cm, {"tabela": "U", "chave": ["ID"]}, {"U": 10 ** 9})[0], False)


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


_ITENS = ("SELECT o.chave_original, ro.chave_original, x.sequencia, x.sequencia_origem, x.nome, x.id FROM exi_item x"
          " JOIN `{ctl}`.conector_origem o ON o.id_destino=x.id AND o.tabela_origem='EXI_ITE'"
          " JOIN `{ctl}`.conector_origem ro ON ro.id_destino=x.requisicao_id AND ro.tabela_origem='EXI_REQ'"
          " ORDER BY 1")


@unittest.skipUnless(os.path.exists("/opt/firebird/bin/isql") and _mariadb(),
                     "só no container do conector, com o MariaDB da rede interna")
class RefazerNoBanco(unittest.TestCase):
    def _carga(self, mapa_inicial, corrigir_entre=False, interromper=None):
        from sante_conector import banco, conferencia, controle
        from sante_conector.sintetica_d import exemplo_i3 as ex
        ctl = controle.nome_ctl("cfexemplo_i3")
        antes = {}

        def corrigir(cc):  # roteiro: correção do mapa + CONECTOR_REFAZER (lido na construção da segunda carga)
            with cc.cursor() as c:
                c.execute(_ITENS.format(ctl=ctl))
                antes["itens"] = {r[0]: r[5] for r in c.fetchall()}
            ex.corrigir(ex.MAPA_TESTE)
            os.environ["CONECTOR_REFAZER"] = "EXI_ITE"
            if interromper:  # J-12: o estado da execução pausada depois da etapa temporária e de parte da regravação
                _pausada(cc, ctl, interromper)
        ex.MAPA_TESTE.clear()
        ex.MAPA_TESTE.update(copy.deepcopy(mapa_inicial))
        try:
            with mock.patch.dict(os.environ, {"CONECTOR_REFAZER": "", "CONECTOR_REPROCESSAR_RECUSADAS": ""}):
                r = conferencia.conferir("exemplo_i3", manter=True,
                                         depois_da_primeira=corrigir if corrigir_entre else None)
            cc = banco.conectar(r["cliente"], autocommit=True)
            try:
                with cc.cursor() as c:
                    c.execute(_ITENS.format(ctl=ctl))
                    itens = [tuple(x) for x in c.fetchall()]
                    c.execute("SELECT COUNT(*) FROM `%s`.conector_origem WHERE tabela_origem='EXI_ITE'"
                              " AND id_destino IS NULL" % ctl)
                    sem_destino = c.fetchone()[0]
                    c.execute("SELECT COUNT(*) FROM exi_item WHERE sequencia >= 65535 - 10")
                    antes["temporarios"] = c.fetchone()[0]
            finally:
                cc.close()
        finally:
            ex.MAPA_TESTE.clear()
            ex.MAPA_TESTE.update(copy.deepcopy(ex.ANTIGO))
            root = banco.conectar(None)
            try:
                with root.cursor() as c:
                    for b in ("cliente_cfexemplo_i3", ctl):
                        c.execute("DROP DATABASE IF EXISTS `%s`" % b)
            finally:
                root.close()
        if interromper:
            return r, antes.get("itens"), itens, sem_destino, antes["temporarios"]
        return r, antes.get("itens"), itens, sem_destino

    def test_refazer_regrava_no_lugar_igual_a_carga_do_zero(self):
        from sante_conector.sintetica_d import exemplo_i3 as ex
        r, ids_antes, itens, sem_destino = self._carga(ex.ANTIGO, corrigir_entre=True)
        self.assertFalse([e for e in r["erros"] if e.startswith("primeira") and "EXI_REQ" in e], r["erros"])
        self.assertEqual(len(ids_antes), 5, ids_antes)  # mapa antigo: o item repetido (12) colidiu e ficou recusado
        novo = copy.deepcopy(ex.ANTIGO)
        ex.corrigir(novo)
        _r0, _x, zero, sem_destino0 = self._carga(novo)
        self.assertEqual((sem_destino, sem_destino0), (0, 0))
        # mesmos ids: nenhuma linha carregada foi apagada nem recriada
        self.assertEqual({k: i for k, *_m, i in itens if k in ids_antes}, ids_antes)
        # 1..n por requisição, na ordem da chave da origem; a numeração da origem guardada
        self.assertEqual([x[:5] for x in itens], [("10", "1", 1, 2, "A"), ("11", "1", 2, 1, "B"), ("12", "1", 3, 1, "C"),
                                                  ("13", "1", 4, 3, "D"), ("20", "2", 1, 1, "E"), ("21", "2", 2, 5, "F")])
        self.assertEqual([x[:5] for x in itens], [x[:5] for x in zero])  # o mesmo destino da carga do zero

    def test_j12_continuacao_depois_da_etapa_temporaria_pausada_conclui(self):
        """J-12 (execução 49/50 do ensaio_pc14): o refazer pausado depois da etapa temporária e de k linhas regravadas
        (parte no temporário, parte no 1..n final) continua sem 'sem faixa temporária livre' e conclui igual."""
        from sante_conector.sintetica_d import exemplo_i3 as ex
        for k in (2, 4):  # k=2: a requisição 1 pela metade; k=4: a requisição 2 também começada
            with self.subTest(k=k):
                r, ids_antes, itens, sem_destino, temp = self._carga(ex.ANTIGO, corrigir_entre=True, interromper=k)
                self.assertFalse([e for e in r["erros"] if "faixa temporária" in e or "EXI_REQ" in e],
                                 r["erros"])
                novo = copy.deepcopy(ex.ANTIGO)
                ex.corrigir(novo)
                _r0, _x, zero, _s0 = self._carga(novo)
                self.assertEqual((sem_destino, temp), (0, 0))
                self.assertEqual({k2: i for k2, *_m, i in itens if k2 in ids_antes}, ids_antes)  # mesmos ids
                self.assertEqual([x[:5] for x in itens], [x[:5] for x in zero])  # 1..n por grupo, igual ao do zero


def _pausada(cc, ctl, k):
    """O que a execução pausada deixa: a etapa temporária (teto - posição do id no grupo) em toda linha ligada e as k
    primeiras linhas (na ordem da chave da origem) já regravadas com o 1..n final da correção."""
    lig = ("FROM exi_item x JOIN `%s`.conector_origem o ON o.id_destino=x.id AND o.tabela_origem='EXI_ITE'" % ctl)
    with cc.cursor() as c:
        c.execute("UPDATE exi_item d JOIN (SELECT x.id, ROW_NUMBER() OVER (PARTITION BY x.requisicao_id ORDER BY x.id)"
                  " rn %s) r ON r.id=d.id SET d.sequencia = 65535 - r.rn + 1" % lig)
        c.execute("SELECT x.id, x.requisicao_id %s ORDER BY CAST(o.chave_original AS UNSIGNED) LIMIT %d" % (lig, k))
        pos = {}
        for i, req in c.fetchall():
            pos[req] = pos.get(req, 0) + 1
            c.execute("UPDATE exi_item SET sequencia=%s WHERE id=%s", (pos[req], i))
    cc.commit()


@unittest.skipUnless(_mariadb(), "só no container do conector, com o MariaDB")
class ContinuacaoI3(unittest.TestCase):
    from testes.test_continuar import RegraConcluidas as _R
    COD = "f4i3_cont"
    setUp, tearDown, _x, _imagem, _origem, _marcar = (_R.setUp, _R.tearDown, _R._x, _R._imagem, _R._origem,
                                                     _R._marcar)

    def test_marca_sem_assinatura_confere_a_guardada_e_refazer_nunca_pula(self):
        from sante_conector import continuar
        cont = {"A": 1, "B": 1, "C": 1}
        i8 = self._imagem(8, "b" * 64, cont)
        self._origem([("A", "1", i8), ("B", "1", i8), ("C", "1", i8)])
        self._marcar(8, i8, ["A", "B", "C"])  # marcas sem assinatura (código anterior à decisão 121)
        for t, a in (("A", "x"), ("B", "velha")):  # C sem assinatura guardada: não se sabe, roda
            self._x("INSERT INTO {b}.conector_mapa_assinatura (tabela_origem, assinatura, execucao_id, criado_em)"
                    " VALUES (%s, %s, 8, UTC_TIMESTAMP(3))", (t, a))
        self.root.commit()
        plano = [{"tabela": t, "destinos": ["dest_" + t.lower()]} for t in "ABC"]
        pulo, decl = {t: "p" for t in "ABC"}, {"A": "x", "B": "nova", "C": "z"}
        r = continuar.concluidas(self.root, self.ctl, 8, plano, cont, {"b" * 64}, assinaturas=pulo,
                                 assinaturas_decl=decl)
        self.assertEqual((r["tabelas"], set(r["assinatura_mudou"])), ({"A"}, {"B", "C"}))
        with mock.patch.dict(os.environ, {"CONECTOR_REFAZER": "A"}):
            r = continuar.concluidas(self.root, self.ctl, 8, plano, cont, {"b" * 64}, assinaturas=pulo,
                                     assinaturas_decl=decl)
        self.assertEqual(r["tabelas"], set())
        # sem as assinaturas declaradas (chamador antigo), a marca sem assinatura vale como antes
        self.assertEqual(continuar.concluidas(self.root, self.ctl, 8, plano, cont, {"b" * 64},
                                              assinaturas=pulo)["tabelas"], {"A", "B", "C"})


if __name__ == "__main__":
    unittest.main()
