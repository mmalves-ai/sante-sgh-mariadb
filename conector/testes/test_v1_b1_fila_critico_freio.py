"""Plano antifrágil da carga, rodada B1+V1 (dados sintéticos, sem banco).

V1: a fila (`paralelo._Fila`) dá primeiro a pronta com a maior cadeia de trabalho restante (`caminho_critico`); numa
simulação com relógio (grafo e tempos sintéticos), a duração total cai e a ordem pai antes de filho e a exclusão dos
conflitos continuam valendo. Sem `pesos`, a ordem é a de antes (a maior pronta).
B1: o freio de memória (`paralelo.Freio`) com leitura simulada: aciona acima do limite, solta só abaixo do limiar menor
(histerese), não abre tarefa nova com outra em curso, abre quando a memória desce e não trava com tudo parado."""
import os
import tempfile
import types
import unittest

from sante_conector import paralelo


def _fila(refs, total, linhas, pesos=None, conflitos=None):
    return paralelo._Fila(refs, total, set(), lambda i: [(linhas.get(i, 1), (i, 0), i)], conflitos, None, pesos)


def simular(fila, dur, n, gate=None, ao_abrir=None):
    """Relógio de eventos: n gravadores; cada livre pega da fila (`gate()` True = não abrir nada novo agora); o fim de
    uma tarefa relata, junta e prepara as filhas. Devolve (duração total, [(tabela, início, fim)])."""
    t, correndo, feito = 0.0, {}, []
    while not fila.acabou():
        while len(correndo) < n and not (gate is not None and gate(t, correndo)):
            r = fila.pegar()
            if r is None:
                break
            i = r[0][0]
            correndo[i] = (t, t + dur[i])
            if ao_abrir is not None:
                ao_abrir(i, t, correndo)
        if not correndo:
            raise AssertionError("simulação travou com tarefas prontas e nada correndo")
        i = min(correndo, key=lambda k: (correndo[k][1], k))
        ini, t = correndo.pop(i)
        fila.relatar(i)
        _, novas = fila.juntar([i])
        fila.preparar(novas)
        feito.append((i, ini, t))
    return t, feito


class CaminhoCritico(unittest.TestCase):
    def test_peso_mais_a_maior_cadeia_de_dependentes(self):
        suc = {0: {1, 2}, 1: {3}, 2: {3}, 3: set()}
        self.assertEqual(paralelo.caminho_critico(suc, {0: 1, 1: 10, 2: 2, 3: 5}, 4), {0: 16, 1: 15, 2: 7, 3: 5})

    def test_pesos_em_segundos_pelo_ritmo_medido_ou_padrao(self):
        plano = [{"tabela": "A"}, {"tabela": "B"}]
        p = paralelo.pesos_fila(plano, {"A": 5000, "B": 5000}, {"A": 500})
        self.assertEqual(p, {0: 10.0, 1: 5000 / paralelo.ritmo_padrao()})

    def test_sem_pesos_a_ordem_de_antes(self):
        f = _fila({1: {0}}, 4, {0: 1, 2: 50, 3: 40})
        self.assertEqual([f.pegar()[1] for _ in range(3)], [2, 3, 0])

    def test_pequena_com_filha_longa_vai_primeiro_e_a_duracao_cai(self):
        # 0 pequena -> 1 enorme (caminho crítico); 2..7 médias independentes; 2 gravadores
        refs, total = {1: {0}}, 8
        linhas = {0: 10, 1: 5, 2: 50, 3: 50, 4: 50, 5: 50, 6: 50, 7: 50}
        dur = {0: 1, 1: 100, 2: 20, 3: 20, 4: 20, 5: 20, 6: 20, 7: 20}
        antes, _ = simular(_fila(refs, total, linhas), dur, 2)
        depois, feito = simular(_fila(refs, total, linhas, pesos=dur), dur, 2)
        self.assertEqual((antes, depois), (161.0, 120.0))
        self.assertEqual(feito[0][0], 0)  # a pequena de que a enorme depende abriu primeiro
        self.assertEqual(sorted(i for i, _, _ in feito), list(range(total)))  # as mesmas tarefas, todas uma vez

    def test_grafo_sintetico_maior_pai_antes_de_filho_e_conflito(self):
        # 40 tabelas: cadeias aleatórias determinísticas, tempos variados; 3 e 4 em conflito (nunca juntas)
        import random
        rnd = random.Random(12)
        total = 40
        refs = {i: {j for j in range(i) if rnd.random() < 0.06} for i in range(total)}
        dur = {i: float(rnd.choice([1, 2, 3, 5, 8, 60, 120])) for i in range(total)}
        linhas = {i: rnd.randint(1, 1000) for i in range(total)}
        conf = {3: {4}, 4: {3}}

        def com(pesos):
            f = _fila(refs, total, linhas, pesos, conf)
            abertos = []
            fim, feito = simular(f, dur, 6, ao_abrir=lambda i, t, c: abertos.append(set(c)))
            pos = {i: (a, b) for i, a, b in feito}
            for i, ds in refs.items():  # pai antes de filho: o filho abre só depois do fim de todos os pais
                for d in ds:
                    self.assertLessEqual(pos[d][1], pos[i][0])
            self.assertFalse(any({3, 4} <= s for s in abertos))
            return fim
        antes, depois = com(None), com(dur)
        self.assertLessEqual(depois, antes)
        self.assertGreaterEqual(depois, max(paralelo.caminho_critico(
            {j: {i for i in range(total) if j in refs[i]} for j in range(total)}, dur, total).values()))


class FreioMemoria(unittest.TestCase):
    def _freio(self, mem, alto=100, baixo=80):
        log, relogio = [], [0.0]
        f = paralelo.Freio(ler=lambda: mem[0], alto=alto, baixo=baixo, log=log.append, relogio=lambda: relogio[0])
        return f, log, relogio

    def test_histerese_log_e_tempo_freado(self):
        mem = [50.0]
        f, log, rel = self._freio(mem)
        self.assertTrue(f.ligado)
        self.assertFalse(f.frear())
        mem[0] = 120
        self.assertTrue(f.frear())
        self.assertIn("freio de memória: aguardando (120 MiB)", log)
        rel[0], mem[0] = 30.0, 90  # abaixo do alto, acima do baixo: continua freado
        self.assertTrue(f.frear())
        rel[0], mem[0] = 50.0, 70
        self.assertFalse(f.frear())
        self.assertEqual((f.total_s(), f.vezes, f.resumo()["freado_s"]), (50.0, 1, 50.0))

    def test_sem_cgroup_desligado_e_no_log(self):
        f, log, _ = self._freio([None])
        self.assertFalse(f.ligado)
        self.assertFalse(f.frear())
        self.assertIn("freio de memória: desligado (cgroup do contêiner ilegível)", log)

    def test_le_o_cgroup_com_a_troca(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(paralelo.ler_cgroup_mib(d))
            with open(os.path.join(d, "memory.current"), "w") as a:
                a.write("%d\n" % (3 * 1048576))
            self.assertEqual(paralelo.ler_cgroup_mib(d), 3.0)
            with open(os.path.join(d, "memory.swap.current"), "w") as a:
                a.write("%d\n" % 1048576)
            self.assertEqual(paralelo.ler_cgroup_mib(d), 4.0)
            # revisão: com memory.stat, conta só a memória anônima (o cache de disco do current não conta)
            with open(os.path.join(d, "memory.stat"), "w") as a:
                a.write("anon %d\nfile %d\ninactive_file %d\n" % (2 * 1048576, 9 * 1048576, 8 * 1048576))
            self.assertEqual(paralelo.ler_cgroup_mib(d), 3.0)

    def test_agenda_nao_abre_com_outra_em_curso_e_abre_sem_nada_em_curso(self):
        mem = [120.0]
        f, _, _ = self._freio(mem)
        fila = _fila({}, 3, {0: 3, 1: 2, 2: 1})
        ag = types.SimpleNamespace(freio=f, fila=fila)
        self.assertFalse(paralelo._Agenda._freado(ag))  # nada em curso: abre mesmo acima (não trava)
        self.assertEqual(f.acima, 1)
        fila.pegar()
        self.assertTrue(paralelo._Agenda._freado(ag))  # uma em curso: espera
        mem[0] = 60
        self.assertFalse(paralelo._Agenda._freado(ag))  # desceu: abre

    def test_simulacao_nao_abre_acima_do_limite_e_nao_trava(self):
        # memória = 10 + 30 por tarefa correndo; limite 70, solta abaixo de 50; 6 gravadores, 12 tarefas independentes
        f, log, _ = self._freio([0.0], alto=70, baixo=50)
        correndo_ref = [{}]
        f.ler = lambda: 10.0 + 30 * len(correndo_ref[0])
        fila = _fila({}, 12, {i: 1 for i in range(12)})
        ag = types.SimpleNamespace(freio=f, fila=fila)
        abertos_acima = []

        def gate(t, correndo):
            correndo_ref[0] = correndo
            return paralelo._Agenda._freado(ag)

        def ao_abrir(i, t, correndo):
            if len(correndo) > 1 and f.freado:
                abertos_acima.append(i)
        fim, feito = simular(fila, {i: 1.0 + i % 3 for i in range(12)}, 6, gate=gate, ao_abrir=ao_abrir)
        self.assertEqual(len(feito), 12)
        self.assertEqual(abertos_acima, [])
        self.assertTrue(any("aguardando" in x for x in log))
        # tudo acima do limite desde o começo: sem nada em curso abre uma de cada vez, sem travar
        f2, _, _ = self._freio([999.0])
        fila2 = _fila({}, 4, {i: 1 for i in range(4)})
        ag2 = types.SimpleNamespace(freio=f2, fila=fila2)
        fim2, feito2 = simular(fila2, {i: 1.0 for i in range(4)}, 6, gate=lambda t, c: paralelo._Agenda._freado(ag2))
        self.assertEqual((fim2, len(feito2), f2.acima), (4.0, 4, 4))


if __name__ == "__main__":
    unittest.main()
