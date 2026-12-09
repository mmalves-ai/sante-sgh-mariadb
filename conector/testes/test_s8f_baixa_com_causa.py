"""S8-F (refaz a DSO-C2): eco da reemissão e baixa "resolvida" sem a causa sumir.

1. Reemissão pelo motor (sem banco): a pendência que a conciliação refaz (`edicao_no_destino`,
   `apagada_aguarda_sincronizar`) só é reemitida pela linha ALTERADA no Importar (vai para `aguardam`, fora da busca de
   edição da conciliação: a edição real continua visível); a linha pulada igual não a reemite (exec 86, GECTRVMM: 31
   ecos com 0 edições na conciliação); `destino_retirado_pela_condicao` é fato da execução e nunca é reemitida.
2. Baixa (com banco: escrito, roda na esteira): a pendência de recusa cuja causa segue no controle (`conector_origem`
   viva com a mesma `regra_recusa`) nunca é resolvida; o reparo reabre só a mais recente. Caso medido em 09/12: 63
   recusas de 40 tabelas (PSBENEFI, PSBENCPL, PSATVASS, PSPLNASS...) só com pendência resolvida pelas execuções 53, 61
   e 63, parciais anteriores ao achado 148."""
import unittest

from sante_conector import carga, carga_mapa, controle, relatorio
from testes.test_pendencia_agregada import _carga
from testes.test_pendencia_cadeia import TEM_BANCO

T = "GECTRVMM"
AVISOS = {
    "k1": frozenset({("edicao_no_destino", "media"), ("parcelas_somadas_no_registro", "baixa")}),
    "k2": frozenset({("apagada_aguarda_sincronizar", "media"), ("segredo_aguarda_cofre", "media")}),
    "k3": frozenset({("destino_retirado_pela_condicao", "media"), ("conflito_origem_venceu", "media")})}


def _motor(cls, sinc):
    cg = _carga(cls)
    cg.sinc, cg.reprocessar, cg.vistas, cg._excluidas = sinc, False, {}, {}
    cg.cont = {"puladas_iguais": 0, "alteradas_aguardam": 0}
    cg.existente = {T: {"k1": (11, b"h1", None, None, None), "k2": (12, b"h2", None, None, None),
                        "k3": (13, b"h3", None, None, None)}}
    cg._avisos_ant = {T: dict(AVISOS)}
    return cg


def _regras(cg):
    cg._commit()
    return sorted((p[1], p[2]) for p in cg.pend if p[2] != "alteracao_aguarda_sincronizar")


class Reemissao(unittest.TestCase):
    def test_importar_linha_igual_nao_reemite_a_conciliacao_nem_o_fato_da_execucao(self):
        cg = _motor(carga.Carga, False)
        for k in ("k1", "k2", "k3"):
            self.assertEqual(cg._situacao(T, k, ("h" + k[1]).encode())[0], "igual")
        self.assertEqual(_regras(cg), [("k1", "parcelas_somadas_no_registro"), ("k2", "segredo_aguarda_cofre")])

    def test_importar_linha_alterada_mantem_a_edicao_real_visivel(self):
        cg = _motor(carga.Carga, False)
        for k in ("k1", "k2", "k3"):
            self.assertEqual(cg._situacao(T, k, b"outro")[0], "alterada")
        self.assertEqual(_regras(cg), [("k1", "edicao_no_destino"), ("k1", "parcelas_somadas_no_registro"),
                                       ("k2", "apagada_aguarda_sincronizar"), ("k2", "segredo_aguarda_cofre")])
        self.assertEqual(cg.cont["alteradas_aguardam"], 3)

    def test_sincronizar_linha_igual_sem_eco(self):
        cg = _motor(carga_mapa.CargaMapa, True)
        for k in ("k1", "k2", "k3"):
            self.assertEqual(cg._situacao(T, k, ("h" + k[1]).encode())[0], "igual")
        self.assertEqual(_regras(cg), [("k1", "parcelas_somadas_no_registro"), ("k2", "segredo_aguarda_cofre")])
        self.assertEqual(cg.cont["puladas_iguais"], 3)


    def test_paciente_alterado_reemite_a_edicao_do_endereco_e_o_igual_nao(self):
        """S8-FC (RF, ALTA): a subentidade do paciente alterado no Importar fica fora da conciliação (`pais_fora`); a
        edição real do endereço/telefone dela continua visível pela reemissão. O igual é conferido de novo: sem eco."""
        for somar, esperado in ((False, [("p1/endereco", "edicao_no_destino"), ("p1/endereco", "segredo_aguarda_cofre")]),
                                (True, [("p1/endereco", "segredo_aguarda_cofre")])):
            cg = _motor(carga.Carga, False)
            cg.SUBS = [("CEP", "endereco", "endereco_pessoa")]
            cg.existente = {"RICADPAC": {"p1/endereco": (21, b"he", b"r" * 16, None, None)}}
            cg._avisos_ant = {"RICADPAC": {"p1/endereco": frozenset({("edicao_no_destino", "media"),
                                                                     ("segredo_aguarda_cofre", "media")})}}
            cg._presente = lambda col, v: False  # sem a subentidade na linha: só a reemissão
            cg._subs_ja_carregadas("p1", {"CEP": None}, somar=somar, h=None)
            self.assertEqual(_regras(cg), esperado, somar)


class Desviadas(unittest.TestCase):
    """S8-FC (RF, MÉDIA): a linha desviada (J-8) fica fora da soma e da busca de edição do principal; a reemissão da
    linha igual não traz mais a `edicao_no_destino` (S8-F). A conciliação confere a edição nela no alternativo."""

    def setUp(self):
        from unittest import mock
        p = mock.patch.dict("os.environ", {"CONECTOR_ESTADO_MIN": "1000", "CONECTOR_X3": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_edicao_real_na_desviada_e_visivel_nos_dois_caminhos(self):
        from testes import test_j8_conciliacao_desvio as j8
        for fluxo in (False, True):
            pend = []
            r = j8.rodar(fluxo, editada=True, pend=pend)
            self.assertEqual([x for x in pend if x[2] == "edicao_no_destino"], [(j8.T, "k130", "edicao_no_destino")],
                             fluxo)
            self.assertEqual(r["alt"]["editados_no_destino"], 1, fluxo)
            self.assertTrue(r["princ"]["conferido"] and r["alt"]["conferido"], (fluxo, r))

    def test_desviada_alterada_na_origem_fica_com_a_reemissao(self):
        from testes import test_j8_conciliacao_desvio as j8
        for fluxo in (False, True):
            pend = []
            j8.rodar(fluxo, editada=True, pend=pend, aguardam={"princ": {"k130"}})
            self.assertFalse([x for x in pend if x[2] == "edicao_no_destino"], fluxo)

    def test_desviada_sem_edicao_e_conteudo_errado_continua_divergente(self):
        from testes import test_j8_conciliacao_desvio as j8
        for fluxo in (False, True):
            pend = []
            r = j8.rodar(fluxo, errada=True, pend=pend)
            self.assertFalse([x for x in pend if x[2] == "edicao_no_destino"], fluxo)
            self.assertFalse(r["alt"]["conferido"], fluxo)


class FiltroDaCausa(unittest.TestCase):
    """S8-FC (RF, MÉDIAS): a trava da causa só para a recusa que pede ação, por último no WHERE; o reparo com o
    mesmo filtro (nunca a agregada de gravidade baixa nem a FECHADA)."""

    def test_trava_por_ultimo_e_so_para_gravidade_que_pede_acao(self):
        sqls = []

        class Cur:
            rowcount = 0
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def execute(self, sql, args=None): sqls.append(sql)
        cn = type("Cn", (), {"cursor": lambda self: Cur()})()
        relatorio.resolver(cn, "ctl", 63)
        self.assertEqual(len(sqls), 1)
        self.assertTrue(sqls[0].endswith("AND o.excluido_em IS NULL))"), sqls[0][-200:])
        self.assertIn("p.gravidade NOT IN ('critica','alta','media')", sqls[0])
        for f in carga.FECHADAS:
            self.assertIn("'%s'" % f, sqls[0].rsplit("p.gravidade NOT IN", 1)[1])
        sqls.clear()
        relatorio.reabrir_com_causa_presente(cn, "ctl", ["TAB_P"])
        self.assertIn("r.gravidade IN ('critica','alta','media') AND r.regra NOT IN (", sqls[0])
        for r in carga.AGREGADAS | carga.FECHADAS:
            self.assertIn("'%s'" % r, sqls[0])


@unittest.skipUnless(TEM_BANCO, "precisa do MariaDB da rede interna")
class BaixaComCausa(unittest.TestCase):
    COD = "pq_s8f_baixa"

    def setUp(self):
        from sante_conector import banco
        self.root = banco.conectar(None, multi=True)
        self.cli, self.ctl = "cliente_" + self.COD, controle.nome_ctl(self.COD)
        with self.root.cursor() as c:
            for b in (self.cli, self.ctl):
                c.execute("DROP DATABASE IF EXISTS `%s`" % b)
            c.execute("CREATE DATABASE `%s`" % self.cli)
        controle.preparar(self.root, self.COD, self.cli)
        self.cn = banco.conectar(self.cli, autocommit=False)
        with self.cn.cursor() as c:
            # b1 segue recusada (1062) no controle; b2 foi aceita depois (sem regra_recusa): a causa sumiu
            c.executemany("INSERT INTO `%s`.conector_origem (tabela_origem, chave_original, entidade_destino,"
                          " id_destino, hash_linha, imagem_id, criado_em, regra_recusa, gravidade_recusa) VALUES"
                          " ('TAB_P',%%s,'beneficiario_plano',%%s,%%s,1,NOW(),%%s,%%s)" % self.ctl,
                          [("b1", None, b"\x01" * 16, "restricao_destino_1062", "critica"),
                           ("b2", 7, b"\x02" * 16, None, None)])
            c.executemany("INSERT INTO `%s`.pendencia (execucao_id, tabela_origem, chave_original, regra, gravidade,"
                          " situacao, criado_em) VALUES (%%s,'TAB_P',%%s,'restricao_destino_1062','critica',"
                          "'aberta',NOW())" % self.ctl, [(47, "b1"), (59, "b1"), (59, "b2")])
        self.cn.commit()

    def tearDown(self):
        self.cn.close()
        with self.root.cursor() as c:
            for b in (self.cli, self.ctl):
                c.execute("DROP DATABASE IF EXISTS `%s`" % b)
        self.root.close()

    def _sit(self):
        with self.cn.cursor() as c:
            c.execute("SELECT execucao_id, chave_original, situacao FROM `%s`.pendencia ORDER BY 1, 2" % self.ctl)
            return [tuple(x) for x in c.fetchall()]

    def test_pendencia_com_a_causa_presente_nao_e_baixada(self):
        relatorio.resolver(self.cn, self.ctl, 63)   # a 63 não repete nenhuma (não releu a tabela, ou eco perdido)
        self.cn.commit()
        self.assertEqual(self._sit(), [(47, "b1", "aberta"), (59, "b1", "aberta"), (59, "b2", "resolvida")])

    def test_baixa_e_fechada_seguem_a_regra_de_sempre(self):
        """S8-FC: a trava só vale para a recusa que pede ação; a de gravidade baixa e a FECHADA com a causa no controle
        são resolvidas por ausência como antes, e o reparo não as reabre."""
        with self.cn.cursor() as c:
            c.executemany("INSERT INTO `%s`.conector_origem (tabela_origem, chave_original, entidade_destino,"
                          " hash_linha, imagem_id, criado_em, regra_recusa, gravidade_recusa) VALUES"
                          " ('TAB_P',%%s,'beneficiario_plano',%%s,1,NOW(),%%s,%%s)" % self.ctl,
                          [("b3", b"\x03" * 16, "pai_pendente", "baixa"),
                           ("b4", b"\x04" * 16, carga.DESCARTADA_LIXO, "media")])
            c.executemany("INSERT INTO `%s`.pendencia (execucao_id, tabela_origem, chave_original, regra, gravidade,"
                          " situacao, criado_em) VALUES (59,'TAB_P',%%s,%%s,%%s,'aberta',NOW())" % self.ctl,
                          [("b3", "pai_pendente", "baixa"), ("b4", carga.DESCARTADA_LIXO, "media")])
        self.cn.commit()
        relatorio.resolver(self.cn, self.ctl, 63)
        self.cn.commit()
        self.assertEqual([x for x in self._sit() if x[1] in ("b3", "b4")], [(59, "b3", "resolvida"), (59, "b4", "resolvida")])
        self.assertEqual(relatorio.reabrir_com_causa_presente(self.cn, self.ctl, ["TAB_P"]), 0)

    def test_reparo_reabre_so_a_mais_recente_com_a_causa(self):
        with self.cn.cursor() as c:
            c.execute("UPDATE `%s`.pendencia SET situacao='resolvida', resolvida_execucao_id=61" % self.ctl)
        self.cn.commit()
        self.assertEqual(relatorio.reabrir_com_causa_presente(self.cn, self.ctl, ["TAB_P"]), 1)
        self.cn.commit()
        self.assertEqual(self._sit(), [(47, "b1", "resolvida"), (59, "b1", "aberta"), (59, "b2", "resolvida")])
        self.assertEqual(relatorio.reabrir_com_causa_presente(self.cn, self.ctl, ["TAB_P"]), 0)   # idempotente


if __name__ == "__main__":
    unittest.main()
