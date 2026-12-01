"""De-para compacto (carga única, T2): mesmo comportamento do dicionário e memória por linha medida.

Medida (1 M de linhas sintéticas, mesma forma da carga do zero: a chave lida vai a `vistas`, ao de-para e à origem):
o conjunto `existente` + `vistas` + `origem` com dicionários custava ~650 B por linha; com `DePara` e `ResumoOrigem`
tem de ficar em até 250 B. O teste usa 200 mil linhas (a mesma conta, em segundos); `CONECTOR_MEDIR_1M=1` mede 1 M."""
import gc
import hashlib
import os
import pickle
import random
import tracemalloc
import unittest

from sante_conector import paralelo
from sante_conector.depara_compacto import RESUMO_LEVE, DePara, ResumoOrigem, tabela


def _linha(i):
    h = hashlib.blake2b(str(i).encode(), digest_size=16).digest()
    hd = hashlib.sha256(str(i).encode()).digest()
    return h, hd


def _valor_ex(rnd, i):
    h, hd = _linha(i)
    regra = rnd.choice([None, None, "pai_pendente", "pai_inexistente"])
    return (None if regra else rnd.randrange(1, 1 << 40), h, rnd.choice([hd, hd, None]), regra,
            "critica" if regra else None)


def _medir(n, compacto):
    gc.collect()
    tracemalloc.start()
    a = tracemalloc.get_traced_memory()[0]
    vistas, existente, origem = {}, {}, {}
    for i in range(n):
        chave = str(1000000 + i)
        h, hd = _linha(i)
        vistas.setdefault("TAB", set()).add(chave)
        ex = tabela(existente, "TAB", DePara) if compacto else existente.setdefault("TAB", {})
        ex[chave] = (i + 1, h, hd, None, None)
        og = tabela(origem, "ent", ResumoOrigem) if compacto else origem.setdefault("ent", {})
        og[chave] = hd.hex()
        del chave, h, hd
    gc.collect()
    b = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    return (b - a) / n


def _leve(v):
    """M6: a filha recusada em cascata (`pai_pendente`, sem destino) é linha leve no DePara: o resumo da linha volta
    como RESUMO_LEVE (o verdadeiro está no conector_origem)."""
    if type(v) is tuple and len(v) == 5 and v[0] is None and v[2] is None and v[3] == "pai_pendente" \
            and type(v[1]) is bytes and len(v[1]) == 16:
        return (None, RESUMO_LEVE, None, v[3], v[4])
    return v


class _DictLeve(dict):
    """O dicionário de referência com a regra da linha leve do DePara (M6)."""
    def __setitem__(self, k, v):
        dict.__setitem__(self, k, _leve(v))

    def setdefault(self, k, v=None):
        if k in self:
            return self[k]
        self[k] = v
        return v

    def update(self, o):
        for k, v in o.items():
            self[k] = v


class TestDeParaCompacto(unittest.TestCase):
    def _comparar(self, cls, valor, n_ops=6000):
        rnd = random.Random(7)
        d, c = (_DictLeve() if cls is DePara else {}), cls()
        chaves = [str(i) for i in range(400)] + ["a/1", "", "x" * 30]
        for _ in range(n_ops):
            k = rnd.choice(chaves)
            op = rnd.randrange(9)
            if op < 3:
                v = valor(rnd, rnd.randrange(10 ** 6))
                d[k] = v
                c[k] = v
            elif op == 3:
                self.assertEqual(d.pop(k, "nada"), c.pop(k, "nada"))
            elif op == 4:
                if k in d:
                    del d[k]
                    del c[k]
                else:
                    with self.assertRaises(KeyError):
                        del c[k]
            elif op == 5:
                v = valor(rnd, rnd.randrange(10 ** 6))
                self.assertEqual(d.setdefault(k, v), c.setdefault(k, v))
            elif op == 6:
                self.assertEqual(d.get(k), c.get(k))
                self.assertEqual(k in d, k in c)
            elif op == 7:
                if k in d:
                    self.assertEqual(d[k], c[k])
                else:
                    with self.assertRaises(KeyError):
                        c[k]
            else:
                outro = {rnd.choice(chaves): valor(rnd, rnd.randrange(10 ** 6)) for _ in range(5)}
                d.update(outro)
                c.update(outro)
            self.assertEqual(len(d), len(c))
        d = dict(d)  # o dicionário puro: a comparação com o DePara (subclasse de dict) usa a do DePara
        self.assertEqual(list(d.items()), list(c.items()))  # mesma ordem de inserção
        self.assertEqual(list(d), list(c))
        self.assertEqual(list(d.values()), list(c.values()))
        self.assertEqual(set(d.keys()), set(c.keys()))
        self.assertTrue(c == d and d == c and not (c != d))
        self.assertEqual(dict(c), d)
        p = pickle.loads(pickle.dumps(c, protocol=pickle.HIGHEST_PROTOCOL))
        self.assertIs(type(p), cls)
        self.assertEqual(list(p.items()), list(d.items()))
        cp = paralelo.Compacto(c).abrir()
        self.assertEqual(list(cp.items()), list(d.items()))
        self.assertEqual(list(c.copy().items()), list(d.items()))
        f = type(c)(x for x in c.items() if x[0] < "2")  # filtro da tabela dividida (paralelo._delta)
        self.assertEqual(dict(f), {k: v for k, v in d.items() if k < "2"})
        self.assertIsInstance(c, dict)

    def test_de_para_igual_ao_dicionario(self):
        def valor(rnd, i):
            if rnd.random() < 0.05:  # fora do formato: guardado como veio
                return rnd.choice([(i, b"curto", None, None, None), ("RECUSADO",), None, [i], (True, b"x" * 16,
                                                                                               None, None, None)])
            return _valor_ex(rnd, i)
        self._comparar(DePara, valor)

    def test_origem_igual_ao_dicionario(self):
        def valor(rnd, i):
            r = rnd.random()
            if r < 0.04:
                return rnd.choice(["", "sem_resumo_gravado", "RECUSADO", "AB" * 32, ("x", 1)])
            return _linha(i)[1].hex()
        self._comparar(ResumoOrigem, valor)

    def test_valores_exatos(self):
        h, hd = _linha(1)
        d = DePara()
        d["1"] = (None, h, None, "pai_pendente", "critica")
        d["2"] = (-5, h, hd, None, None)
        self.assertEqual(d["1"], (None, RESUMO_LEVE, None, "pai_pendente", "critica"))  # M6: linha leve
        d["4"] = (None, h, None, "pai_inexistente", "critica")  # a recusa que não é cascata guarda o resumo
        self.assertEqual(d["4"], (None, h, None, "pai_inexistente", "critica"))
        self.assertEqual(d["2"], (-5, h, hd, None, None))
        self.assertIs(type(d["2"][1]), bytes)
        self.assertEqual(d.get("3", (None,)), (None,))
        self.assertFalse(DePara())
        self.assertTrue(d)

    def test_copia_nao_muda_o_original(self):
        import copy
        rnd = random.Random(5)
        ex = DePara({str(i): _valor_ex(rnd, i) for i in range(50)})
        og = ResumoOrigem({str(i): _linha(i)[1].hex() for i in range(50)})
        ref_ex, ref_og = dict(ex.items()), dict(og.items())
        h, hd = _linha(999)
        for c in (ex.copy(), copy.copy(ex)):
            c["0"] = (77, h, hd, None, None)
            c["novo"] = (78, h, None, None, None)
            del c["1"]
            self.assertEqual(c["0"], (77, h, hd, None, None))
        for c in (og.copy(), copy.copy(og)):
            c["0"] = hd.hex()
            c["novo"] = hd.hex()
        self.assertEqual(dict(ex.items()), ref_ex)
        self.assertEqual(dict(og.items()), ref_og)
        self.assertEqual(pickle.loads(pickle.dumps(ex, protocol=pickle.HIGHEST_PROTOCOL)), ref_ex)
        self.assertEqual(pickle.loads(pickle.dumps(og, protocol=pickle.HIGHEST_PROTOCOL)), ref_og)
        self.assertEqual(copy.deepcopy(ex), ref_ex)

    def test_tabela_no_rastreado(self):
        r = paralelo._Rastreado()
        paralelo._ATIVO[0] = True
        try:
            t = tabela(r, "X", DePara)
            t["k"] = (1, _linha(1)[0], None, None, None)
            self.assertIs(tabela(r, "X", DePara), t)
            self.assertIn("X", r.ant)
        finally:
            paralelo._ATIVO[0] = False

    def test_memoria_por_linha(self):
        n = 1000000 if os.environ.get("CONECTOR_MEDIR_1M") == "1" else 200000
        compacto = _medir(n, True)
        print("de-para compacto: %d linhas, %.0f B por linha (existente+vistas+origem)" % (n, compacto))
        if os.environ.get("CONECTOR_MEDIR_1M") == "1":
            print("dicionários: %.0f B por linha" % _medir(n, False))
        self.assertLessEqual(compacto, 250)


if __name__ == "__main__":
    unittest.main()
