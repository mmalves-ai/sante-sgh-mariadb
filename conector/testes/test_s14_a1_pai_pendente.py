"""S14-A1 (12/12/2026): a linha recusada só por `pai_pendente` é tentada de novo na passada seguinte, mesmo com o hash
igual e sem CONECTOR_REPROCESSAR_RECUSADAS, no motor (Carga._situacao e CargaMapa._situacao, Importar e Sincronizar).
Caso real (agregado): lote_tiss_conta (FCCTAEXT_FCTISSLOTEPROT), recusada com pai_pendente crítica quando a conta
estava recusada (4025, exec 59); a conta gravou na exec 61, mas a filha, igual na origem, era pulada como "igual" e a
pendência seguia aberta desde a exec 62. A cascata de pai filtrado com prova (gravidade baixa) continua pulada, e as
outras recusas também (continuidade, ADR 0006). Só dados falsos.
S14-A1C (corretor): o `existente` é carregado como na carga real, pelo `_depara_inteiro` (DePara, que guarda a cascata
leve, com `RESUMO_LEVE`) e pelo `_depara_ler` do `DeParaBloco`; a recusa em cascata desta execução (sem a leitura do
banco) e a chave revista na mesma execução não são retentadas."""
import types
import unittest
from unittest import mock

from sante_conector import carga, carga_mapa, depara_bloco
from sante_conector.depara_compacto import DePara, e_leve

H = bytes(range(16))
# o que o conector_origem guarda (chave, id_destino, hash_linha, hash_destino, regra, gravidade)
LINHAS = [("cascata", None, H, None, "pai_pendente", "critica"),
          ("cascata_media", None, H, None, "pai_pendente", "media"),
          ("cascata_filtro", None, H, None, "pai_pendente", "baixa"),
          ("outra", None, H, None, "valor_fora_do_dominio", "media"),
          ("lixo", None, H, None, carga.DESCARTADA_LIXO, "baixa"),
          ("ok", 7, H, bytes(32), None, None)]


class _Cur:
    def __init__(self):
        self.res = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def close(self):
        pass

    def execute(self, sql, args=()):
        ks = set(args[1:]) if "IN (" in sql else None
        self.res = [r for r in LINHAS if ks is None or r[0] in ks]

    def fetchall(self):
        r, self.res = self.res, []
        return r

    fetchmany = lambda self, n: self.fetchall()  # noqa: E731


def _carga(cls, sinc=None, reprocessar=False, bloco=False):
    c = cls.__new__(cls)
    c.reprocessar, c.vistas, c.pend, c._buf, c._reemitidas = reprocessar, {}, [], [], {}
    c.cont = {"puladas_iguais": 0, "alteradas_aguardam": 0}
    c._avisos_ant = {"T": {}}
    c.cr, c.ctl, c._c = None, "ctl", _Cur
    if bloco:
        d = depara_bloco.DeParaBloco("T", lambda ks: c._depara_ler("T", ks), lambda: c._depara_inteiro("T"),
                                     lambda: len(LINHAS))
        d.prefetch([r[0] for r in LINHAS])
    else:
        d = c._depara_inteiro("T")
        assert isinstance(d, DePara)
    c.existente = {"T": d}
    if sinc is not None:
        c.sinc, c._excluidas = sinc, {}
    return c


class PaiPendenteRetentado(unittest.TestCase):
    def setUp(self):
        if not hasattr(carga.pymysql, "connections"):  # pymysql de teste sem o módulo das conexões
            p = mock.patch.object(carga.pymysql, "connections", types.SimpleNamespace(Connection=type("C", (), {})),
                                  create=True)
            p.start()
            self.addCleanup(p.stop)

    def _casos(self, cls, sinc=None, bloco=False):
        c = _carga(cls, sinc, bloco=bloco)
        if not bloco:
            self.assertTrue(e_leve(c.existente["T"]["cascata"]))                    # o de-para inteiro a guarda leve
        self.assertEqual(c._situacao("T", "cascata", H), ("nova", None))        # o pai pode ter entrado
        self.assertEqual(c._situacao("T", "cascata_media", H), ("nova", None))
        self.assertEqual(c.pend, [])                                               # nada reemitido: recalculada
        # pai filtrado com prova: fica. No Sincronizar com o de-para inteiro a filha leve não tem o resumo verdadeiro e
        # já era relida como recusada que mudou (recusadas_retentadas, anterior à S14; 1 linha baixa no controle pc14)
        leve_sinc = bool(sinc) and not bloco
        self.assertEqual(c._situacao("T", "cascata_filtro", H)[0], "nova" if leve_sinc else "igual")
        self.assertEqual(c._situacao("T", "outra", H)[0], "igual")              # outra recusa: continuidade
        self.assertEqual(c._situacao("T", "lixo", H)[0], "igual")
        self.assertEqual(c._situacao("T", "ok", H)[0], "igual")                 # gravada: nunca relida
        # a cascata reemitida vai ao buffer agregado (decisão 89), nunca à lista por chave
        self.assertEqual([p[2] for p in c.pend], ["valor_fora_do_dominio"])
        self.assertEqual((c.cont["pai_pendente_retentadas"], c.cont["puladas_iguais"]), (2, 3 if leve_sinc else 4))
        self.assertNotIn("recusadas_reprocessadas", c.cont)
        # retentada uma vez por execução: ainda recusada (de novo leve no de-para), a chave revista é a mesma recusa
        c.existente["T"]["cascata"] = (None, H, b"d" * 32, "pai_pendente", "critica")
        self.assertEqual(c._situacao("T", "cascata", H)[0], "igual")
        self.assertEqual(c.cont["pai_pendente_retentadas"], 2)
        # a releitura por bloco não a marca de novo
        c._depara_ler("T", ["cascata"])
        self.assertEqual(c._situacao("T", "cascata", H)[0], "igual")
        self.assertEqual(c.cont["pai_pendente_retentadas"], 2)
        return c

    def test_cascata_desta_execucao_nao_e_retentada(self):
        c = _carga(carga.Carga)
        c.existente["T"]["nova_cascata"] = (None, H, None, "pai_pendente", "critica")  # recusada agora, sem leitura
        self.assertEqual(c._situacao("T", "nova_cascata", H)[0], "igual")
        self.assertNotIn("pai_pendente_retentadas", c.cont)

    def test_carga_propria_de_para_em_bloco(self):
        self._casos(carga.Carga, bloco=True)

    def test_carga_pelo_mapa_em_bloco(self):
        self._casos(carga_mapa.CargaMapa, sinc=False, bloco=True)

    def test_carga_propria(self):
        self._casos(carga.Carga)

    def test_carga_pelo_mapa_importar(self):
        self._casos(carga_mapa.CargaMapa, sinc=False)

    def test_carga_pelo_mapa_sincronizar(self):
        self._casos(carga_mapa.CargaMapa, sinc=True)

    def test_com_reprocessar_conta_como_reprocesso(self):
        c = _carga(carga_mapa.CargaMapa, sinc=True, reprocessar=True)
        self.assertEqual(c._situacao("T", "cascata", H), ("nova", None))
        self.assertEqual(c.cont.get("recusadas_reprocessadas"), 1)
        self.assertNotIn("pai_pendente_retentadas", c.cont)


if __name__ == "__main__":
    unittest.main()
