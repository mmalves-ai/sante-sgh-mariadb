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
