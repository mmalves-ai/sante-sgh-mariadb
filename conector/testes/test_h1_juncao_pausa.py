"""H1 (carga-unica, ensaio 7, execução 39): junção em fluxo (cada parte da diferença do gravador entra no coordenador
ao chegar), a pausa que respondia a um gravador já saído (BrokenPipeError em `_servir`) e a trava que não via a base do
gravador recém-nascido nem a junção em curso. Sem banco: gravadores de mentira por fork e Pipe."""
import os
import types
import unittest
from multiprocessing.connection import Pipe

from sante_conector import paralelo


def _gravador(roteiro):
    """Processo filho que segue `roteiro(con)` e sai; devolve (canal do coordenador, pid)."""
    pai, filho = Pipe()
    pid = os.fork()
    if pid == 0:
        pai.close()
        try:
            roteiro(filho)
        finally:
            os._exit(0)
    filho.close()
    return pai, pid


class Pausa(unittest.TestCase):
    def test_gravador_que_pausou_depois_de_pedir_lote_adiantado(self):
        """Ensaio 7: o gravador pediu o próximo lote ("prox", adiantado), parou na pausa e saiu; a resposta ao "prox"
        dava BrokenPipeError e a pausa terminava em falha. Agora a resposta se perde e a pausa termina em pausada."""
        def roteiro(con):
            con.send((7, "prox", (99,)))
            con.send((0, "pausa", ("TABELA_X",)))
        pai, pid = _gravador(roteiro)
        os.waitpid(pid, 0)  # já saiu: o canal está fechado do lado dele antes da resposta
        try:
            self.assertEqual(paralelo._servir(None, {pai: pid}, [], lambda f: None), ["TABELA_X"])
        finally:
            pai.close()

    def test_envio_a_canal_fechado_nao_levanta(self):
        pai, filho = Pipe()
        filho.close()
        self.assertFalse(paralelo._enviar(pai, (1, True, None)))
        pai.close()
        self.assertFalse(paralelo._enviar(pai, (1, True, None)))

    def test_gravador_que_morreu_sem_fim_e_falha(self):
        pai, pid = _gravador(lambda con: None)
        try:
            with self.assertRaises(paralelo.GravadorFalhou) as cx:
                paralelo._servir(None, {pai: pid}, [], lambda f: None)
            self.assertIn("sem devolver o resultado", str(cx.exception))
        finally:
            pai.close()


class JuncaoEmFluxo(unittest.TestCase):
    def test_parte_entra_no_coordenador_ao_chegar(self):
        """A parte é juntada antes do "fim": o coordenador já a serve; o "fim" só fecha a junção."""
        def roteiro(con):
            con.send((0, "parte", ([("", "d", "put", "k", 5), ("", "n", "add", "c", 2)],)))
            con.send((0, "parte", ([("", "n", "add", "c", 3)],)))
            con.send((1, "compacto", ("d", "k")))
            r = con.recv()
            if r == (1, True, 5):
                con.send((0, "fim", ([],)))
            else:
                con.send((0, "erro", ("parte não juntada: %r" % (r,), "")))
        cm = types.SimpleNamespace(d={}, n={})
        pai, pid = _gravador(roteiro)
        try:
            self.assertEqual(paralelo._servir(cm, {pai: pid}, [], lambda f: None), [])
        finally:
            pai.close()
        self.assertEqual((cm.d, cm.n), ({"k": 5}, {"c": 5}))

    def test_partes_em_sequencia_iguais_a_diferenca_inteira(self):
        """Juntar parte a parte (com `upd` e `ext` partidos) dá o mesmo estado que juntar a diferença inteira."""
        ops = [("", "m", "upd", "t", {i: i * 2 for i in range(23)}), ("", "l", "ext", "t", list(range(17))),
               ("", "n", "add", "c", 4), ("", "m", "del", "u", None)]
        a = types.SimpleNamespace(m={"u": 1}, l={}, n={"c": 1})
        b = types.SimpleNamespace(m={"u": 1}, l={}, n={"c": 1})
        paralelo._juntar(a, ops)
        for parte in paralelo._partir(ops, 5):
            paralelo._juntar(b, parte)
        self.assertEqual(vars(a), vars(b))


class TravaH1(unittest.TestCase):
    def _trava(self, med):
        return paralelo.Trava(lambda: [101], limite=20000, medir=lambda ps: sum(med.get(p, 0) for p in ps))

    def test_base_do_recem_nascido_reservada_ate_crescer(self):
        med = {os.getpid(): 1000, 101: 100}
        t = self._trava(med)
        t.folga, t.base_grav = 0, 2048
        livre0 = t.livre()
        t.nascer("g", 101)
        self.assertEqual(livre0 - t.livre(), 2048)
        self.assertEqual(t.novos(5), min(5, int(t.livre() // 2048)))
        med[101] = 100 + 1500  # recebeu parte do estado: a reserva cai o que ele cresceu, a medida sobe o mesmo
        self.assertEqual(livre0 - t.livre(), 2048)
        t.reservar("g", 101, 2048 * 1024 / t.kb)  # tarefa de 2 GB: conta só o que ele crescer depois da base
        self.assertEqual(livre0 - t.livre(), 2048 + 2048)
        t.soltar("g")
        self.assertEqual(livre0 - t.livre(), 2048)
        t.soltar("g", tudo=True)
        self.assertEqual(livre0 - t.livre(), 1500)

    def test_juncao_reserva_o_que_o_coordenador_vai_crescer(self):
        med = {os.getpid(): 1000, 101: 9000}
        t = self._trava(med)
        t.folga = 0
        livre0 = t.livre()
        t.reservar_mb(("juncao", "g"), os.getpid(), 6000)
        self.assertEqual(livre0 - t.livre(), 6000)
        med[os.getpid()] = 4000  # juntou metade
        self.assertEqual(livre0 - t.livre(), 6000)
        t.soltar("g", tudo=True)
        self.assertEqual(livre0 - t.livre(), 3000)


    def test_duas_juncoes_no_mesmo_coordenador_nao_se_consomem(self):
        """Revisão H2-1: A e B reservam 6 GB cada no coordenador; A junta 6 GB; a falta de B continua inteira."""
        med = {os.getpid(): 1000, 101: 9000}
        t = self._trava(med)
        t.folga = 0
        livre0 = t.livre()
        t.reservar_mb(("juncao", "a"), os.getpid(), 6000)
        t.reservar_mb(("juncao", "b"), os.getpid(), 6000)
        self.assertEqual(livre0 - t.livre(), 12000)
        med[os.getpid()] = 7000  # A juntou tudo: a medida subiu 6000, a falta cai 6000 (a de B fica)
        self.assertEqual(livre0 - t.livre(), 12000)
        t.soltar("a", tudo=True)
        self.assertEqual(livre0 - t.livre(), 6000 + 6000)


    def test_base_do_nascimento_acompanha_o_coordenador(self):
        """Ensaio 7: um gravador nasceu com 3,4 GB com o coordenador em 4,7 GB; a base fixa de 2 GB reservava de menos."""
        med = {os.getpid(): 4700, 101: 100}
        t = self._trava(med)
        t.folga, t.base_grav = 0, 2048
        self.assertAlmostEqual(t.base(), 0.75 * 4700)
        livre0 = t.livre()
        t.nascer("g", 101)
        self.assertAlmostEqual(livre0 - t.livre(), 0.75 * 4700)
        med[os.getpid()] = 1000  # coordenador pequeno: vale o piso
        self.assertEqual(t.base(), 2048)


if __name__ == "__main__":
    unittest.main()
