"""V3-a2 (decisões 120 e 121, 2026-12-04): a marca de tabela concluída guarda a assinatura do mapa da tabela.

Na continuação (continuar.concluidas), a tabela marcada com a MESMA assinatura do mapa atual é pulada; com assinatura
DIFERENTE roda de novo (pelo hash; a pendência mapa_alterado_aguarda_reprocessar sai pela regra de sempre de
CargaMapa._tabelas_a_regravar); a marca antiga, sem assinatura (nula), segue a regra de antes. Controle simulado (sem
banco): o cursor responde às consultas que o motor faz, só com contagens e assinaturas sintéticas.
Decisão 120: plataforma.enfileirar_carga('completa') sobre importação pausada ou interrompida da mesma origem recusa,
salvo recomecar=True; o diferencial (continua a parada) e o Retomar não mudam.
"""
import contextlib
import unittest
from unittest import mock

from sante_conector import carga_mapa, continuar, controle, mapa, plataforma

CTL = "conector_ctl_teste"
SHA = "a" * 64
MAPA_ATUAL = {"colunas_decl": [{"tabela": "TA", "coluna": "X", "destino": "d_a.x"},
                               {"tabela": "TB", "coluna": "Y", "destino": "d_b.y"},
                               {"tabela": "TC", "coluna": "Z", "destino": "d_c.z"}],
              "valores": []}
MAPA_VELHO = {"colunas_decl": [{"tabela": "TB", "coluna": "Y", "destino": "d_b.outra"}], "valores": []}


def _plano():
    return [{"tabela": t, "destinos": ["d_" + t[-1].lower()], "colunas": {}, "duas_fases": set()}
            for t in ("TA", "TB", "TC")]


class _Cursor:
    def __init__(self, marcas):
        self.marcas, self.r = marcas, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=None):
        if "conector_tabela_concluida WHERE execucao_id" in sql:
            self.r = list(self.marcas)
        elif "FROM `%s`.imagem WHERE execucao_id" % CTL in sql:
            self.r = [(7, SHA)]
        elif "imagem_tabela WHERE imagem_id" in sql:
            self.r = [(t, 10) for t in ("TA", "TB", "TC")]
        elif "SELECT id, sha256, arquivo, tamanho_bytes" in sql:
            self.r = [(7, SHA, "arquivo.fdb", 100)]
        elif "SELECT imagem_id, tabela_origem, registros" in sql:
            self.r = [(7, t, 10) for t in ("TA", "TB", "TC")]
        elif "conector_origem" in sql:
            self.r = [(10,)]
        else:
            raise AssertionError("consulta inesperada: " + sql[:80])

    def fetchone(self):
        return self.r[0] if self.r else None

    def fetchall(self):
        return list(self.r)


class _Conn:
    def __init__(self, marcas):
        self.marcas = marcas

    def cursor(self):
        return _Cursor(self.marcas)


def _concluidas(marcas, assinaturas):
    with mock.patch.object(continuar, "base_declarada", return_value=None):
        return continuar.concluidas(_Conn(marcas), CTL, 47, _plano(), {t: 10 for t in ("TA", "TB", "TC")}, SHA,
                                    assinaturas=assinaturas)


class ContinuacaoPelaAssinatura(unittest.TestCase):
    def setUp(self):
        self.atual = {t: mapa.assinatura_pulo(MAPA_ATUAL, t) for t in ("TA", "TB", "TC")}

    def test_igual_pula_diferente_roda_nula_segue_regra_antiga(self):
        marcas = [("TA", self.atual["TA"]), ("TB", mapa.assinatura_pulo(MAPA_VELHO, "TB")), ("TC", None)]
        r = _concluidas(marcas, self.atual)
        self.assertEqual(r["tabelas"], {"TA", "TC"})          # igual pula; nula: regra de antes (marca + contagem)
        self.assertEqual(r["assinatura_mudou"], ["TB"])        # diferente roda de novo pelo hash
        self.assertEqual(r["assinaturas"], {"TA": self.atual["TA"], "TC": None})

    def test_sem_assinaturas_atuais_comportamento_de_antes(self):
        marcas = [("TA", "x" * 64), ("TB", None)]
        r = _concluidas(marcas, None)
        self.assertEqual(r["tabelas"], {"TA", "TB"})
        self.assertEqual(r["assinatura_mudou"], [])

    def test_assinatura_muda_quando_o_mapa_da_tabela_muda(self):
        self.assertNotEqual(mapa.assinatura_pulo(MAPA_VELHO, "TB"), self.atual["TB"])
        self.assertEqual(mapa.assinatura_pulo(MAPA_ATUAL, "TA"), self.atual["TA"])


class _CM:
    def __init__(self, mapa_exec=None, pular_assinatura=None):
        self.ctl, self.eid, self.img, self.mapa_exec = CTL, 48, 8, mapa_exec
        self.pular_assinatura = pular_assinatura or {}
        self.linhas = []

    @contextlib.contextmanager
    def _c(self):
        cm = self

        class C:
            def executemany(self, sql, linhas):
                assert "assinatura_mapa" in sql
                cm.linhas.extend(linhas)
        yield C()

    def _commit(self):
        pass


class MarcaGuardaAssinatura(unittest.TestCase):
    def _marcar(self, cm, tabs, origem="carregada"):
        with mock.patch("sante_conector.pendencia_cadastro.ao_fim_das_tabelas"):
            continuar.marcar(cm, tabs, 3 if origem == "carregada" else None, origem)
        return {r[2]: r[5] for r in cm.linhas}

    def test_carregada_guarda_a_do_mapa_da_execucao(self):
        m = self._marcar(_CM(MAPA_ATUAL), ["TA", "TB"])
        self.assertEqual(m, {t: mapa.assinatura_pulo(MAPA_ATUAL, t) for t in ("TA", "TB")})

    def test_continuada_repete_a_herdada_e_carga_propria_fica_nula(self):
        self.assertEqual(self._marcar(_CM(MAPA_ATUAL, {"TA": "h" * 64}), ["TA", "TC"], "continuada"),
                         {"TA": "h" * 64, "TC": None})
        self.assertEqual(self._marcar(_CM(None), ["REALTA"]), {"REALTA": None})


class PendenciaDaTabelaQueRoda(unittest.TestCase):
    def test_tabela_nao_pulada_com_mapa_alterado_tem_a_pendencia(self):
        pend = []
        # R2c: _tabelas_a_regravar compara a assinatura das linhas declaradas (assinatura_tabela), não a do pulo
        guardadas = {"TB": mapa.assinatura_tabela(MAPA_VELHO, "TB"), "TA": mapa.assinatura_tabela(MAPA_ATUAL, "TA")}
        cm = mock.Mock(ctl="`%s`" % CTL, mapa_exec=MAPA_ATUAL, plano=_plano()[:2], pular={}, reprocessar=False,
                       cont={})
        cm._todas.return_value = list(guardadas.items())
        cm._pendencia.side_effect = lambda *a: pend.append(a)
        regravar, gravar = carga_mapa.CargaMapa._tabelas_a_regravar(cm)
        self.assertEqual(pend, [("TB", "*", "mapa_alterado_aguarda_reprocessar", "baixa")])
        self.assertEqual((regravar, gravar), (set(), {}))


class MigracaoDoControle(unittest.TestCase):
    def test_coluna_nova_e_alter_idempotente(self):
        st = [s for s in controle.DDL.format(b="`x`").split(";\n") if "conector_tabela_concluida" in s]
        self.assertTrue(any("CREATE TABLE IF NOT EXISTS" in s and "assinatura_mapa CHAR(64) NULL" in s for s in st))
        self.assertTrue(any(s.strip().startswith("ALTER TABLE") and "ADD COLUMN IF NOT EXISTS assinatura_mapa" in s
                            for s in st))


class _ConnPlat:
    def cursor(self):
        class C:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, args=None):
                self.r = (0,) if "COUNT(*)" in sql else (3,)  # nenhuma importação concluída; origem ativa 3

            def fetchone(self):
                return self.r
        return C()


class CompletaSobreImportacaoParada(unittest.TestCase):
    def _pedir(self, ultima, modo="completa", **kw):
        pedidos = []
        with mock.patch.object(plataforma, "_cliente", return_value={"id": 1}), \
                mock.patch.object(plataforma, "_ultima", return_value=ultima), \
                mock.patch.object(plataforma, "enfileirar",
                                  side_effect=lambda *a, **k: pedidos.append((a[2], k)) or 49):
            plataforma.enfileirar_carga(_ConnPlat(), "ensaio", modo, 7, **kw)
        return pedidos

    def test_pausada_ou_falhou_da_mesma_origem_recusa_sem_confirmacao(self):
        for estado in ("pausada", "falhou"):
            with self.assertRaisesRegex(plataforma.PlataformaErro, "use Retomar, ou confirme recomeçar do zero"):
                self._pedir({"id": 47, "estado": estado, "origem_id": 3})

    def test_recomecar_confirmado_e_os_outros_casos_seguem(self):
        p = self._pedir({"id": 47, "estado": "pausada", "origem_id": 3}, recomecar=True)
        self.assertEqual(p, [("importar", {"modo": "completa"})])
        for u in (None, {"id": 47, "estado": "concluida", "origem_id": 3}, {"id": 47, "estado": "pausada",
                                                                             "origem_id": 2}):
            self.assertEqual(self._pedir(u), [("importar", {"modo": "completa"})])

    def test_importacao_parada_que_nao_e_a_ultima_execucao_nao_trava(self):
        # revisão R-V3b (1): importação 2 pausada, depois um sincronizar 3 concluiu; o Retomar não alcança a 2, então a
        # completa não pode ficar recusada para sempre
        imp = {"id": 2, "estado": "pausada", "origem_id": 3}
        sinc = {"id": 3, "estado": "concluida", "origem_id": 3, "tipo": "sincronizar"}
        pedidos = []
        with mock.patch.object(plataforma, "_cliente", return_value={"id": 1}), \
                mock.patch.object(plataforma, "_ultima", side_effect=lambda cur, cid, tipo=None: imp if tipo else sinc), \
                mock.patch.object(plataforma, "enfileirar",
                                  side_effect=lambda *a, **k: pedidos.append((a[2], k)) or 49):
            plataforma.enfileirar_carga(_ConnPlat(), "ensaio", "completa", 7)
        self.assertEqual(pedidos, [("importar", {"modo": "completa"})])

    def test_diferencial_continua_a_parada_como_antes(self):
        p = self._pedir({"id": 47, "estado": "pausada", "origem_id": 3}, modo="diferencial")
        self.assertEqual(p, [("importar", {"continuar": True, "modo": "diferencial", "reprocessar": True})])


class AssinaturaPuloCobreOMapaInteiro(unittest.TestCase):
    """Revisão R-V3b (2): mudança em tabelas.tsv, dependencias.tsv ou no colunas.tsv gerado muda a assinatura do pulo;
    o motivo não muda; a assinatura da R2c (assinatura_tabela) segue só pelas linhas declaradas."""
    BASE = {"colunas_decl": [{"tabela": "TA", "coluna": "X", "destino": "d_a.x", "motivo": "m"}], "valores": [],
            "tabelas": [{"tabela": "TA", "chave": "ID", "destinos": "d_a", "motivo": "m"}],
            "deps": [{"tabela": "TA", "depende_de": "TB", "quebra": ""}],
            "colunas": [{"tabela": "TA", "coluna": "X", "destino": "d_a.x"}]}

    def _com(self, nome, campo, valor):
        import copy
        m = copy.deepcopy(self.BASE)
        m[nome][0][campo] = valor
        return m

    def test_mudanca_fora_das_declaradas_muda_o_pulo(self):
        a = mapa.assinatura_pulo(self.BASE, "TA")
        for nome, campo, valor in (("tabelas", "chave", "ID,SEQ"), ("tabelas", "destinos", "d_a;d_c"),
                                   ("deps", "depende_de", "TC"), ("colunas", "destino", "d_a.y")):
            m = self._com(nome, campo, valor)
            self.assertNotEqual(mapa.assinatura_pulo(m, "TA"), a, (nome, campo))
            self.assertEqual(mapa.assinatura_tabela(m, "TA"), mapa.assinatura_tabela(self.BASE, "TA"), (nome, campo))

    def test_motivo_e_outra_tabela_nao_mudam(self):
        a = mapa.assinatura_pulo(self.BASE, "TA")
        self.assertEqual(mapa.assinatura_pulo(self._com("tabelas", "motivo", "outro"), "TA"), a)
        m = self._com("tabelas", "motivo", "m")
        m["tabelas"].append({"tabela": "TZ", "chave": "K"})
        self.assertEqual(mapa.assinatura_pulo(m, "TA"), a)


if __name__ == "__main__":
    unittest.main()
