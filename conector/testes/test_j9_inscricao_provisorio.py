"""J-9: inscricao_conselho perdia 452 linhas na execução 48 (origem 2.095, destino 1.643, sem recusa). O atendimento cria
o profissional PROVISÓRIO pela chave da inscrição (TBCBOPRO) antes da tabela; como o principal do mapa é a inscrição, a
linha real achava a chave ocupada pelo profissional, ficava 'alterada' e nunca era gravada. Agora o provisório fica sob a
chave própria `<chave>/profissional` (padrão das secundárias): a inscrição grava na chave da linha, o atendimento segue
ligado ao mesmo profissional, e a segunda passada sem mudança é 'igual'. O provisório antigo (sob a chave da linha) é
movido para a chave própria no controle e na memória. Só dado sintético, sem banco."""
import unittest

from sante_conector import carga, carga_mapa
from testes.test_recusas_f3_r3a import _Grava

T = "TBCBOPRO"
HZ = carga.HASH_ZERO


def _plano():
    return {"tabela": T, "destinos": ["inscricao_conselho"], "chave": ["ID"], "lidas": ["ID", "CONTA"],
            "opcoes": {}, "colunas": {"inscricao_conselho": []}, "duas_fases": set()}


def _valores():
    return ({"inscricao_conselho": [("", {"numero": "123", "profissional_id": 40})]},
            {"inscricao_conselho": [([], [])]}, [], None, [])


class _Insc(_Grava):
    """Uma linha de TBCBOPRO pelo `_tabela`, com a `_situacao` verdadeira do motor (contra `existente`)."""

    def __init__(self, existente):  # noqa: D401
        super().__init__(_valores)
        self.existente = {T: dict(existente)}
        self.vistas, self.sql, self.ctl = {}, [], "ctl"
        self.cont["puladas_iguais"] = 0

    def _linhas_mapa(self, p):
        yield {"ID": 7, "CONTA": None}, "7"

    _situacao = carga.Carga._situacao
    _chave_provisorio = carga.Carga._chave_provisorio

    def _retentar(self, tab, ant, chave=None): return False
    def _cobertura_desfeita(self, *a): return False
    def _reemitir_avisos(self, *a, **k): pass

    def _c(self):
        dono = self

        class _Cur:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def execute(self, sql, args=None): dono.sql.append((sql.split()[1], args))
        return _Cur()


class _L3(carga.Carga):
    """O atendimento do L3 pedindo o profissional pela chave da inscrição (sem banco)."""

    def __init__(self, existente=None):  # noqa: D401
        self.existente = {T: dict(existente or {})}
        self.cont, self.pend_, self.reg, self.criados = {"provisorios": 0}, [], [], 0

    def _inserir(self, tab, v):
        self.criados += tab == "profissional"
        return 500 + self.criados

    def _pendencia(self, tab, chave, regra, grav, *a, **k): self.pend_.append((tab, chave, regra))

    def _registrar(self, tab, chave, ent, rid, h, hd=None, recusa=None):
        self.reg.append((tab, chave, ent, rid))
        self.existente.setdefault(tab, {})[chave] = (rid, h, hd, None, None)


class J9InscricaoProvisorio(unittest.TestCase):
    def test_provisorio_sob_chave_propria(self):
        c = _L3()
        pid = c._profissional(7)
        self.assertEqual(c.reg, [(T, "7/profissional", "profissional", pid)])
        self.assertEqual(c.pend_, [(T, "7/profissional", "cadastro_provisorio_a_completar")])
        self.assertNotIn("7", c.existente[T])  # a chave da linha fica livre para a inscrição
        self.assertEqual(c._profissional(7), pid)  # o segundo atendimento liga ao mesmo profissional
        self.assertEqual(c.criados, 1)
        # a fonte pagadora (principal do mapa = fonte_pagadora) continua sob a chave da linha (completada por ela)
        self.assertEqual(c._chave_provisorio("TBCONVEN", "3"), "3")

    def test_inscricao_grava_e_liga_ao_profissional(self):
        c = _L3()
        pid = c._profissional(7)  # o atendimento antes da tabela
        g = _Insc(c.existente[T])
        g._tabela(_plano())
        self.assertEqual(g.ins, ["inscricao_conselho"])  # gravada, não 'alterada'
        self.assertEqual(g.reg, [(T, "7", "inscricao_conselho", 901)])
        self.assertNotIn("alteracao_aguarda_sincronizar", g.pend_)
        self.assertEqual(g.existente[T]["7/profissional"][:2], (pid, HZ))  # o vínculo do atendimento fica
        c.existente[T] = g.existente[T]
        self.assertEqual(c._profissional(7), pid)  # o atendimento seguinte acha o mesmo profissional, não a inscrição
        # segunda passada sem mudança: 'igual', nada gravado nem registrado
        g2 = _Insc(g.existente[T])
        g2._tabela(_plano())
        self.assertEqual((g2.ins, g2.reg), ([], []))
        self.assertEqual(g2.cont.get("puladas_iguais"), 1)
        self.assertNotIn("alteracao_aguarda_sincronizar", g2.pend_)

    def test_provisorio_antigo_sob_a_chave_da_linha_e_movido(self):
        antigo = {"7": (40, HZ, None, None, None)}
        self.assertEqual(_L3(antigo)._profissional(7), 40)  # antes da tabela: o atendimento acha o antigo
        g = _Insc(antigo)
        g._tabela(_plano())
        self.assertEqual(g.ins, ["inscricao_conselho"])
        self.assertEqual(g.reg, [(T, "7", "inscricao_conselho", 901)])
        self.assertEqual(g.existente[T]["7/profissional"][0], 40)
        # registro e pendência do provisório passam para a chave própria no controle
        self.assertEqual([(t, a[0], a[2]) for t, a in g.sql],
                         [("ctl.conector_origem", "7/profissional", "7"), ("ctl.pendencia", "7/profissional", "7")])
        self.assertEqual(g.cont["provisorios_movidos"], 1)
        c = _L3(g.existente[T])
        self.assertEqual(c._profissional(7), 40)  # depois: pela chave própria, mesmo id
        self.assertEqual(c.criados, 0)


if __name__ == "__main__":
    unittest.main()
