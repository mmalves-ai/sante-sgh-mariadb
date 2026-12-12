"""S14-B1 (12/12/2026): via de uso INATIVA sem código (GETABVIA: 1 das 26 vias sem COD; a gêmea de mesma descrição,
com código, também está inativa, e o `adotar_ativo:descricao` só adotava a ativa: NULL no código, 1048). A linha
inativa sem a própria chave de adoção adota a ÚNICA linha de mesmo valor nas colunas do `adotar_ativo`, mesmo inativa
(redundante provado); duas ou mais seguem para a gravação (visível); a linha ativa nunca adota a inativa. Pelo plano
REAL do mapa (opções da via) e pelo `_gravar_ou_adotar` real, com o banco falso. Só dados falsos."""
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4


class _Banco:
    def __init__(self, ativas, todas):
        self.ativas, self.todas_ids, self.sql = ativas, todas, []

    def todas(self, sql, args=()):
        self.sql.append(sql)
        if "`descricao`" not in sql:  # a adoção pelo código: nenhuma via com o código (insere)
            return []
        return [(i,) for i in (self.ativas if "AND ativo" in sql else self.todas_ids)]


class ViaInativaSemCodigo(unittest.TestCase):
    def setUp(self):
        p = C4._plano("GETABVIA")
        self.op = p["opcoes"]["via_de_uso"]

    def _gravar(self, banco, v):
        cm = C4._mk({}, {})
        cm.info, cm.ctl, cm._linha, cm.cont = {}, "ctl", ("GETABVIA", "9"), {}
        cm._todas, cm._inserir = banco.todas, lambda dt, v: 555
        return cm._gravar_ou_adotar("via_de_uso", v, self.op["adotar"], ativo=self.op["adotar_ativo"],
                                    nulo=self.op.get("adotar_nulo") or ())

    def test_plano(self):
        self.assertEqual((self.op["adotar"], self.op["adotar_ativo"]), (["codigo"], ["descricao"]))

    def test_inativa_sem_codigo_adota_a_gemea_inativa_unica(self):
        b = _Banco([], [77])
        self.assertEqual(self._gravar(b, {"codigo": None, "descricao": "Via Falsa", "ativo": False}), (77, True))

    def test_gemea_ativa_continua_vencendo(self):
        b = _Banco([12], [12, 77])
        self.assertEqual(self._gravar(b, {"codigo": None, "descricao": "Via Falsa", "ativo": False}), (12, True))
        self.assertEqual(len(b.sql), 1)

    def test_duas_gemeas_inativas_ou_nenhuma_segue_para_gravacao(self):
        for ids in ([77, 78], []):
            b = _Banco([], ids)
            self.assertEqual(self._gravar(b, {"codigo": None, "descricao": "Via Falsa", "ativo": False}),
                             (555, False), ids)

    def test_ativa_ou_com_codigo_nunca_adota_a_inativa(self):
        for v in ({"codigo": None, "descricao": "Via Falsa", "ativo": True},
                  {"codigo": None, "descricao": "Via Falsa", "ativo": None},
                  {"codigo": "VF", "descricao": "Via Falsa", "ativo": False}):
            b = _Banco([], [77])
            r = self._gravar(b, v)
            self.assertNotEqual(r, (77, True), v)
            self.assertFalse(any("AND ativo" not in s and "`descricao`" in s for s in b.sql), v)


if __name__ == "__main__":
    unittest.main()
