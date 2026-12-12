"""S14-A1 (12/12/2026): a linha recusada só por `pai_pendente` é tentada de novo na passada seguinte, mesmo com o hash
igual e sem CONECTOR_REPROCESSAR_RECUSADAS, no motor (Carga._situacao e CargaMapa._situacao, Importar e Sincronizar).
Caso real (agregado): lote_tiss_conta (FCCTAEXT_FCTISSLOTEPROT), recusada com pai_pendente crítica quando a conta
estava recusada (4025, exec 59); a conta gravou na exec 61, mas a filha, igual na origem, era pulada como "igual" e a
pendência seguia aberta desde a exec 62. A cascata de pai filtrado com prova (gravidade baixa) continua pulada, e as
outras recusas também (continuidade, ADR 0006). Só dados falsos."""
import unittest

from sante_conector import carga, carga_mapa


def _carga(cls, sinc=None, reprocessar=False):
    c = cls.__new__(cls)
    c.reprocessar, c.vistas, c.pend, c._buf, c._reemitidas = reprocessar, {}, [], [], {}
    c.cont = {"puladas_iguais": 0, "alteradas_aguardam": 0}
    c._avisos_ant = {"T": {}}
    c.existente = {"T": {"cascata": (None, b"h", None, "pai_pendente", "critica"),
                         "cascata_media": (None, b"h", None, "pai_pendente", "media"),
                         "cascata_filtro": (None, b"h", None, "pai_pendente", "baixa"),
                         "outra": (None, b"h", None, "valor_fora_do_dominio", "media"),
                         "lixo": (None, b"h", None, carga.DESCARTADA_LIXO, "baixa"),
                         "ok": (7, b"h", b"d", None, None)}}
    if sinc is not None:
        c.sinc, c._excluidas = sinc, {}
    return c


class PaiPendenteRetentado(unittest.TestCase):
    def _casos(self, cls, sinc=None):
        c = _carga(cls, sinc)
        self.assertEqual(c._situacao("T", "cascata", b"h"), ("nova", None))        # o pai pode ter entrado
        self.assertEqual(c._situacao("T", "cascata_media", b"h"), ("nova", None))
        self.assertEqual(c.pend, [])                                               # nada reemitido: recalculada
        self.assertEqual(c._situacao("T", "cascata_filtro", b"h")[0], "igual")     # pai filtrado com prova: fica
        self.assertEqual(c._situacao("T", "outra", b"h")[0], "igual")              # outra recusa: continuidade
        self.assertEqual(c._situacao("T", "lixo", b"h")[0], "igual")
        self.assertEqual(c._situacao("T", "ok", b"h")[0], "igual")                 # gravada: nunca relida
        # a cascata reemitida vai ao buffer agregado (decisão 89), nunca à lista por chave
        self.assertEqual([p[2] for p in c.pend], ["valor_fora_do_dominio"])
        self.assertEqual((c.cont["pai_pendente_retentadas"], c.cont["puladas_iguais"]), (2, 4))
        self.assertNotIn("recusadas_reprocessadas", c.cont)

    def test_carga_propria(self):
        self._casos(carga.Carga)

    def test_carga_pelo_mapa_importar(self):
        self._casos(carga_mapa.CargaMapa, sinc=False)

    def test_carga_pelo_mapa_sincronizar(self):
        self._casos(carga_mapa.CargaMapa, sinc=True)

    def test_com_reprocessar_conta_como_reprocesso(self):
        c = _carga(carga_mapa.CargaMapa, sinc=True, reprocessar=True)
        self.assertEqual(c._situacao("T", "cascata", b"h"), ("nova", None))
        self.assertEqual(c.cont.get("recusadas_reprocessadas"), 1)
        self.assertNotIn("pai_pendente_retentadas", c.cont)


if __name__ == "__main__":
    unittest.main()
