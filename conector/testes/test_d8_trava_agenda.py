"""carga-memoria D8: a trava de memória no nível da agenda (sem processos, gravadores simulados).

- a projeção reserva o que as tarefas já entregues ainda vão crescer (lançamentos seguidos de tarefas grandes);
- quem espera memória não entra no ciclo de sincronizações do `distribuir` (contadas);
- quem espera acorda no fim de uma tarefa (relatar/sincronizar) e no `vigiar`; nada correndo, a maior vai;
- o gravador guarda o que a próxima tarefa usa (`_soltar_pos_tarefa` com `manter`) e solta a memória da CHECK."""
import os
import types
import unittest
from unittest import mock

from sante_conector import paralelo

KB = 0.5  # CONECTOR_MEMORIA_KB_LINHA padrão


class Con:
    def __init__(self, nome):
        self.nome, self.msgs = nome, []

    def send(self, m):
        self.msgs.append(m)

    def __repr__(self):
        return self.nome


def _agenda(ests, mem, limite=16384):
    """Agenda mínima: tabelas independentes com `ests` linhas; `mem` {pid: MB} é o privado medido (coordenador = 0)."""
    plano = [{"tabela": "T%d" % i, "destinos": ["d%d" % i]} for i in range(len(ests))]
    ag = object.__new__(paralelo._Agenda)
    ag.cm = types.SimpleNamespace(plano=plano, existente={}, progresso=lambda *a: None, divididas={})
    ag.contagens = {p["tabela"]: e for p, e in zip(plano, ests)}
    ag.fila = paralelo._Fila({}, len(ests), set(), lambda i: [(ests[i], (i, 0), i)])
    ag.vivos, ag.nasc, ag.eleg, ag.do_grav, ag.base, ag.sinc = {}, {}, {}, {}, {}, {}
    ag.trava = paralelo.Trava(lambda: ag.vivos.values(), limite=limite,
                              medir=lambda ps: sum(mem.get(p, 0) for p in ps))
    ag.pais = {i: set() for i in range(len(ests))}
    ag.tem, ag.n_depara, ag.refs = {}, {}, {}
    ag.pos, ag.nondas = {i: 0 for i in range(len(ests))}, 1
    ag.feitos, ag.completas, ag.seguidas, ag.seq, ag.somar, ag.banco = [0], set(), 0, 0, set(), set()
    ag.diario, ag.ociosos, ag.sincronizacoes, ag.a_pegar, ag.reusar = [], [], 0, set(), True
    ag.esperam, ag.segura, ag.repede = [], set(), set()
    ag.parado, ag.saindo, ag.encerrados = {}, set(), 0  # E1
    ag.nomes = {}  # ensaio 6: atributos que cada gravador já tem
    ag.n = 8
    ag.juntou = lambda con, vivo=False: ag.do_grav.update({con: []})
    ag._livre = lambda j: False
    ag.lancar = lambda k=None: None  # sem gravador novo (os vivos do teste bastam)
    cons = []
    for k in range(3):
        c = Con("G%d" % (k + 1))
        ag.vivos[c], ag.eleg[c], ag.do_grav[c], ag.sinc[c], ag.nasc[c] = 100 + k, frozenset(ag.fila.livres), [], 0, 0
        mem[100 + k] = 1000
        cons.append(c)
    return ag, cons


def _mb(linhas):
    return linhas * KB / 1024


class ReservaDaProjecao(unittest.TestCase):
    def test_lancamentos_seguidos_de_grandes_sem_estourar(self):
        mem = {os.getpid(): 1000}
        ag, (g1, g2, g3) = _agenda([10_000_000] * 3, mem)  # ~4883 MB cada; 4000 MB medidos; 15360 de teto
        self.assertEqual(ag.proxima(g1, None, 1), 0)
        self.assertEqual(ag.proxima(g2, None, 2), 1)  # 4000 + 4883 (reservado de G1) + 4883 <= 15360
        self.assertIs(ag.proxima(g3, None, 3), paralelo._OCIOSO)  # sem a reserva, caberia: 4000 + 4883 <= 15360
        self.assertEqual(ag.esperam, [(g3, 3)])
        # projeção nunca passa do teto: medido + o que falta crescer
        self.assertLessEqual(sum(mem.values()) + _mb(20_000_000), 15360)
        mem[100] += 3000  # G1 cresceu 3000 dos 4883: a reserva cai na mesma medida (livre igual)
        self.assertAlmostEqual(ag.trava.livre(), 15360 - 4000 - 2 * _mb(10_000_000), places=3)
        mem[100] += 5000  # cresceu além da projeção: a reserva some (não fica negativa)
        self.assertAlmostEqual(ag.trava.livre(), 15360 - 12000 - _mb(10_000_000), places=3)

    def test_sem_trava_cede_todas(self):
        mem = {os.getpid(): 1000}
        ag, gs = _agenda([10_000_000] * 3, mem, limite=0)
        self.assertEqual([ag.proxima(g, None, k) for k, g in enumerate(gs)], [0, 1, 2])


    def test_seguida_reserva_a_projecao(self):
        """D10: a pequena seguinte no mesmo gravador (`_Fila.seguir`) reserva a projeção dela até o fim, como a pegada."""
        mem = {0: 0}
        ag, (g1, _g2, _g3) = _agenda([1000, 400_000], mem)
        ag.fila.espera = lambda i: True
        ag.fila.relatar = lambda i: False
        ag.fila.seguir = lambda i, base, feitas: 1
        ag._pais_no_coordenador = lambda *a: None
        ag._liberadas = lambda con: None
        ag._texto = lambda i: ""
        self.assertEqual(ag.proxima(g1, 0), 1)
        self.assertIn(g1, ag.trava.reservas)
        self.assertAlmostEqual(ag.trava.reservas[g1][0], _mb(400_000))


class EsperaSemCiclo(unittest.TestCase):
    def test_espera_nao_sincroniza_no_distribuir_e_acorda_no_fim(self):
        mem = {os.getpid(): 1000}
        ag, (g1, g2, g3) = _agenda([20_000_000, 10_000_000, 9_000_000], mem)  # 9766, 4883, 4395 MB
        self.assertEqual(ag.proxima(g1, None, 1), 0)
        self.assertIs(ag.proxima(g2, None, 2), paralelo._OCIOSO)  # 4000 + 9766 + 4883 > 15360
        self.assertIs(ag.proxima(g3, None, 3), paralelo._OCIOSO)
        self.assertEqual({c for c, _ in ag.esperam}, {g2, g3})
        for _ in range(20):  # outras junções: o distribuir não acorda quem espera memória
            ag.distribuir()
            ag.vigiar()  # G1 corre: ninguém acorda
        self.assertEqual((g2.msgs, g3.msgs, ag.sincronizacoes), ([], [], 0))
        mem[100] += 9766  # G1 cresceu o projetado
        r = ag.proxima(g1, 0, 4)  # fim da tarefa: relata e acorda quem espera (ainda sem memória: G1 não soltou)
        self.assertEqual((r, g2.msgs, g3.msgs), (paralelo._JUNTAR, [], []))
        mem[100] = 1000  # soltou antes da diferença
        ag.sincronizar(g1)  # sincroniza: quem espera tenta de novo, direto com a tarefa (sem sincronizar)
        self.assertEqual(ag.sincronizacoes, 1)
        self.assertEqual(g2.msgs, [(2, True, 1)])
        self.assertEqual(g3.msgs, [(3, True, 2)])  # 4000 + 4883 + 4395 <= 15360
        self.assertEqual(ag.esperam, [])
        self.assertIs(ag.proxima(g1, None, 5), paralelo._OCIOSO)  # nada pegável: ocioso (o vigiar termina no fim)

    def test_nada_correndo_pega_a_maior(self):
        mem = {os.getpid(): 1000}
        ag, (g1, g2, g3) = _agenda([40_000_000, 30_000_000], mem)  # nenhuma cabe (19531 e 14648 MB)
        ag.esperam = []
        self.assertEqual(ag.proxima(g1, None, 1), 0)  # nada correndo: a maior vai (a carga nunca para)
        self.assertIs(ag.proxima(g2, None, 2), paralelo._OCIOSO)
        self.assertIs(ag.proxima(g3, None, 3), paralelo._OCIOSO)
        ag.vigiar()
        self.assertEqual((g2.msgs, g3.msgs), ([], []))  # G1 corre
        ag.fila.relatar(0)  # G1 terminou e foi embora (fechou): todos os vivos parados, nada correndo
        ag._esquecer(g1)
        del ag.vivos[g1]
        ag.vigiar()
        self.assertEqual(g2.msgs, [(2, True, 1)])  # o primeiro que espera pega a maior pronta
        self.assertEqual(g3.msgs, [])  # nada mais pronto: fica ocioso
        self.assertEqual(ag.trava.espera, 2)


class NovosPelaMenorSoma(unittest.TestCase):
    def test_menor_soma(self):
        ag = types.SimpleNamespace(trava=paralelo.Trava(lambda: [], limite=1, medir=lambda ps: 0))
        cands = [(10, 5000.0), (1_000_000, 0.0)]
        self.assertEqual(min(cands, key=lambda x: ag.trava.mb(*x)), (1_000_000, 0.0))


class SoltarManter(unittest.TestCase):
    def test_mantem_o_que_a_proxima_usa_e_solta_a_check(self):
        ant = os.environ.get("CONECTOR_ESTADO_MIN")
        os.environ["CONECTOR_ESTADO_MIN"] = "20"
        ant_so = set(paralelo._SO_CACHE)
        try:
            cm = types.SimpleNamespace()
            cm.existente = paralelo._DeParaSobDemanda([], lambda t: None)
            for t in ("PAI", "OUTRO"):
                dict.__setitem__(cm.existente, t, {"k%d" % i: i for i in range(30)})
            cm._origem_pai = {("PAI", "C"): {i: i for i in range(30)}, ("OUTRO", "C"): {i: i for i in range(30)}}
            cm._memo_check = {("d1", "c1"): ((), {i: 1 for i in range(30)}), ("d2", "c2"): ((), {1: 1})}
            paralelo._SO_CACHE.clear()
            paralelo._SO_CACHE.update({"PAI", "OUTRO"})
            soltos = paralelo._soltar_pos_tarefa(cm, "MINHA", {"MINHA", "PAI"}, frozenset({"d1"}))
            self.assertEqual(soltos, {"OUTRO"})
            self.assertTrue(dict.__contains__(cm.existente, "PAI"))  # a parte seguinte não relê o pai grande
            self.assertEqual(list(cm._origem_pai), [("PAI", "C")])
            self.assertEqual(list(cm._memo_check), [("d1", "c1")])  # a do destino seguinte fica
            paralelo._soltar_pos_tarefa(cm, "MINHA")
            self.assertEqual(cm._memo_check, {})
            self.assertFalse(dict.__contains__(cm.existente, "PAI"))
        finally:
            paralelo._SO_CACHE.clear()
            paralelo._SO_CACHE.update(ant_so)
            os.environ.pop("CONECTOR_ESTADO_MIN", None) if ant is None else \
                os.environ.__setitem__("CONECTOR_ESTADO_MIN", ant)

    def test_n_depara_pela_diferenca(self):
        ag = types.SimpleNamespace(cm=types.SimpleNamespace(plano=[{"tabela": "P"}, {"tabela": "Q"}, {"tabela": "R"}],
                                                            existente={"Q": {1: 1, 2: 2}}),
                                   contagens={"P": 9_000_000, "Q": 50, "R": 70}, n_depara={"P": 7_000_000})
        ag._linhas = lambda j: paralelo._Agenda._linhas(ag, j)
        self.assertEqual([paralelo._Agenda._n_depara(ag, j) for j in range(3)], [7_000_000, 2, 70])



class OciosoTermina(unittest.TestCase):
    """E1: o gravador parado (ocioso ou esperando memória) há CONECTOR_GRAVADOR_OCIOSO_S termina (resposta None);
    fica pelo menos um vivo; antes do tempo, nada; negativo desliga; a pausa e o fim seguem como antes."""

    def _tres_parados(self, mem):
        ag, (g1, g2, g3) = _agenda([20_000_000, 10_000_000, 9_000_000], mem)
        self.assertEqual(ag.proxima(g1, None, 1), 0)
        self.assertIs(ag.proxima(g2, None, 2), paralelo._OCIOSO)  # esperam memória
        self.assertIs(ag.proxima(g3, None, 3), paralelo._OCIOSO)
        return ag, g1, g2, g3

    def test_parado_alem_do_tempo_termina_e_o_correndo_fica(self):
        mem = {os.getpid(): 1000}
        ag, g1, g2, g3 = self._tres_parados(mem)
        t0 = paralelo.time.monotonic()
        with mock.patch.object(paralelo.time, "monotonic", lambda: t0 + 29):
            ag.vigiar()
        self.assertEqual((g2.msgs, g3.msgs), ([], []))  # 29 s < 30 s: histerese
        with mock.patch.object(paralelo.time, "monotonic", lambda: t0 + 31):
            ag.vigiar()
            ag.vigiar()  # uma vez só
        self.assertEqual((g2.msgs, g3.msgs, g1.msgs), ([(2, True, None)], [(3, True, None)], []))
        self.assertEqual((ag.saindo, ag.esperam, ag.encerrados), ({g2, g3}, [], 2))
        ag._esquecer(g2)  # o "fim" dele (fechou): sai de `saindo` e de `parado`
        self.assertEqual((ag.saindo, set(ag.parado)), ({g3}, {g3}))

    def test_fica_um_vivo(self):
        mem = {os.getpid(): 1000}
        ag, g1, g2, g3 = self._tres_parados(mem)
        ag.fila.relatar(0)
        ag._esquecer(g1)
        del ag.vivos[g1]
        ag.fila.pegaveis = lambda *a: set()  # nada pronto, mas ainda não é o fim (sem o ramo de fim do vigiar)
        with mock.patch.dict(os.environ, {"CONECTOR_GRAVADOR_OCIOSO_S": "0"}):
            ag.parado[g3] = (3, 0.0)
            ag._encerrar_ociosos()
            ag._encerrar_ociosos()
        self.assertEqual(ag.encerrados, 1)  # o mais antigo (G3) sai; G2 fica: a carga nunca fica sem gravador
        self.assertEqual((g3.msgs, g2.msgs), ([(3, True, None)], []))

    def test_negativo_desliga(self):
        mem = {os.getpid(): 1000}
        ag, g1, g2, g3 = self._tres_parados(mem)
        with mock.patch.dict(os.environ, {"CONECTOR_GRAVADOR_OCIOSO_S": "-1"}), \
                mock.patch.object(paralelo.time, "monotonic", lambda: 1e12):
            ag.vigiar()
        self.assertEqual((g2.msgs, g3.msgs, ag.encerrados), ([], [], 0))

    def test_ociosa_vinda_da_espera_conta_o_tempo_desde_a_espera(self):
        mem = {os.getpid(): 1000}
        ag, g1, g2, g3 = self._tres_parados(mem)
        antes = dict(ag.parado)
        ag.fila.pegaveis = lambda *a: set()
        ag._acordar()  # nada pegável: passam a ociosos com o mesmo pedido
        self.assertEqual({c for c, _ in ag.ociosos}, {g2, g3})
        self.assertEqual(ag.parado, antes)


if __name__ == "__main__":
    unittest.main()
