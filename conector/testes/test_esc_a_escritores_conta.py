"""ESC-A (08/12/2026): conta_hospitalar com vários escritores. A conta (FCCTAEXT) é a dona da observação; o formulário
do órgão (FCDIAINT) só completa a conta pelo id e grava o diagnóstico informado na coluna própria do formulário
(conta_hospitalar_segurado.diagnostico_informado). Antes o diagnóstico vazio apagava a observação da conta (8.592 no
ensaio_pc14, exec 81) e a conciliação da conta dava `editados_no_destino`. Pelo COMPORTAMENTO do motor de colunas
(`_valores` sobre o plano real do mapa) e do UPDATE do complemento. Só dados falsos, sem banco."""
import unittest

from sante_conector import carga_mapa, mapa, sincronizar
try:
    from testes._motor_recusas_falso import motor, gravada
except ImportError:
    from _motor_recusas_falso import motor, gravada

COLS_CONTA = ["ID", "ANOPRO", "MESPRO", "TIPO_CTA", "COD"]


def _planos(*ts):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(ts))}


def _tipo(d):
    return "bigint" if d.endswith("_id") or d == "id" else "varchar"


def _rodar(cm, p, linha):
    cm.info = {dt: {c["destino"]: (False, _tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
               for dt in p["destinos"]}
    lin = dict.fromkeys(p["lidas"])
    lin.update(linha)
    vals, _, pend, rec, _ = cm._valores(dict(p, duas_fases=set()), lin, "1")
    return {dt: (dict(v[0][1]) if v else None) for dt, v in (vals or {}).items()}, rec


class _Banco:
    """Cursor falso: guarda os UPDATE do complemento."""

    def __init__(self):
        self.sql = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.sql.append((sql, tuple(args)))


class DonoPorColuna(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pl = _planos("FCCTAEXT", "FCDIAINT", "RICONTAS")

    def _escritores(self, t):
        return {c["destino"] for c in self.pl[t]["colunas"].get("conta_hospitalar", ())}

    def test_formulario_nao_escreve_coluna_da_conta(self):
        # o complemento só acha a conta (id); nenhuma coluna de dado da conta tem dois escritores
        self.assertEqual(self._escritores("FCDIAINT"), {"id"})
        self.assertIn("observacao", self._escritores("FCCTAEXT"))
        seg = {c["destino"]: c for c in self.pl["FCDIAINT"]["colunas"]["conta_hospitalar_segurado"]}
        self.assertEqual(seg["diagnostico_informado"]["coluna"], "DIAG")

    def test_diagnostico_vazio_nao_apaga_a_observacao(self):
        p = self.pl["FCDIAINT"]
        dados = {"FCCTAEXT": (COLS_CONTA, [(55, 2024, 5, "I", 123)]),
                 "RICONTAS": (["REG", "CONTA", "ANOPRO", "MESPRO", "COD", "MATRIC"], []),
                 "FCDIAEXT": (["ANOPRO", "MESPRO", "COD"], [])}  # S13-A: o número do segurado olha o externo
        cm = motor(dados=dados, existente={"FCCTAEXT": {"55": gravada(9055)}})
        cm._cod, cm.seq = {}, {"COD": 1}
        base = {"ANOPRO": 2024, "MESPRO": 5, "COD": 123, "CARGO": "AUX"}
        for diag in (None, "diagnóstico falso"):
            v, rec = _rodar(cm, p, dict(base, DIAG=diag))
            self.assertIsNone(rec)
            self.assertEqual(v["conta_hospitalar"], {"id": 9055})  # só o id: nada a gravar na conta
            self.assertEqual(v["conta_hospitalar_segurado"]["conta_hospitalar_id"], 9055)
            self.assertEqual(v["conta_hospitalar_segurado"]["diagnostico_informado"], diag)
            # o complemento sem coluna não emite UPDATE na conta (a observação do dono fica)
            b = _Banco()
            cm._c = lambda: b
            self.assertEqual(carga_mapa.CargaMapa._gravar_ou_adotar(cm, "conta_hospitalar", v["conta_hospitalar"],
                                                                    (), True), (9055, False))
            self.assertEqual(b.sql, [])


class SincronizarSemColuna(unittest.TestCase):
    """ESC-A2: no Sincronizar, o complemento só pelo id (ramo `complementa` do carga_mapa) não toca a conta."""

    def _cm(self):
        b = _Banco()

        class _Cm:
            sinc_res = {"atualizadas": 0}

            def _info(self, dt):
                return {"id": 1, "observacao": 1, "alterado_em": 1, "versao": 1}

            def _c(self):
                return b
        return _Cm(), b

    def test_so_id_sem_update_e_sem_contar(self):
        cm, b = self._cm()
        self.assertEqual(sincronizar.atualizar(cm, "conta_hospitalar", 9055, {"id": 9055}), 9055)
        self.assertEqual((b.sql, cm.sinc_res["atualizadas"]), ([], 0))

    def test_com_coluna_segue_atualizando(self):
        cm, b = self._cm()
        sincronizar.atualizar(cm, "conta_hospitalar", 9055, {"id": 9055, "observacao": "texto falso"})
        self.assertEqual(cm.sinc_res["atualizadas"], 1)
        self.assertEqual(len(b.sql), 1)
        self.assertIn("`versao`=`versao`+1", b.sql[0][0])

    def test_padrao_sem_valor_segue_atualizando(self):
        cm, b = self._cm()
        sincronizar.atualizar(cm, "conta_hospitalar", 9055, {"id": 9055}, ["situacao"])
        self.assertEqual(cm.sinc_res["atualizadas"], 1)
        self.assertIn("DEFAULT(`situacao`)", b.sql[0][0])


if __name__ == "__main__":
    unittest.main()
