"""carga-memoria D3: (1) texto só de espaços (CHAR/VARCHAR em branco na origem) é NULL nas regras de código/inteiro e no
de-para de valores (FCREFUND.COD_DESPESA_TISS no ensaio 5: 972.531 pendências valor_fora_do_dominio `txt(3)`, o
`str(b'')` da chave em bytes); (2) `_cabe_check` memoriza o resultado por tupla de valores das colunas da CHECK, com o
mesmo resultado e a mesma contagem `lote_check_no_servidor` sem memória. Só dados falsos."""
import datetime
import decimal
import random
import unittest

from sante_conector import carga_mapa, sentinela

try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import motor
except ImportError:
    from _motor_recusas_falso import motor


def _col(coluna, destino, **kw):
    return dict({"coluna": coluna, "destino": destino, "regra": "texto", "depara": "", "referencia": "",
                 "valores": None}, **kw)


class BrancoViraNulo(unittest.TestCase):
    def test_regras_de_codigo_e_inteiro(self):
        for r in sorted(sentinela.REGRAS_BRANCO_NULO):
            for v in ("", "   ", b"", b"   ", bytearray(b"  ")):
                self.assertEqual(sentinela.aplicar(r, v), (None, None), (r, v))
        self.assertEqual(sentinela.aplicar("inteiro_zero_nulo", 0), (None, None))
        self.assertEqual(sentinela.aplicar("inteiro_zero_nulo", 7), (7, None))
        self.assertEqual(sentinela.aplicar("inteiro_zero_nulo", "7"), ("7", None))  # não branco: igual a antes
        self.assertEqual(sentinela.aplicar("inteiro", 0), (0, None))
        self.assertEqual(sentinela.aplicar("inteiro_nao_negativo", -1), (None, "valor_fora_do_dominio"))

    def _valores(self, col, raw):
        cm = motor()
        cm.info = {"d": {"a": (True, "varchar", None, False, None)}}
        p = {"tabela": "T", "destinos": ["d"], "opcoes": {"d": {}}, "colunas": {"d": [col]}, "duas_fases": {"T"}}
        vals, _, pend, recusa, _ = cm._valores(p, {"COD": raw}, "1")
        return vals["d"][0][1]["a"], pend, recusa

    def test_de_para_do_codigo_de_despesa(self):
        """O par '' do de-para (valores.d/L8-01.tsv) recebe o branco em texto ou em bytes; o código em bytes casa."""
        dp = {"": "", "2": "medicamento", "8": "opme"}
        for raw in ("   ", b"   ", b"", "", None, 0):
            self.assertEqual(self._valores(_col("COD", "a", regra="inteiro_zero_nulo", valores=dp), raw),
                             (None, [], None), raw)
        for raw in (b"2", "2", 2, b"2  "):
            self.assertEqual(self._valores(_col("COD", "a", regra="inteiro_zero_nulo", valores=dp), raw),
                             ("medicamento", [], None), raw)
        v, pend, _ = self._valores(_col("COD", "a", regra="inteiro_zero_nulo", valores=dp), b"9")
        self.assertEqual((v, carga_mapa._pa(pend[0])), (None, ("valor_fora_do_dominio", "media", "COD>d.a:cod=9")))
        # de-para sem regra de código: o branco também é o par ''
        self.assertEqual(self._valores(_col("COD", "a", regra="chave_origem", valores=dp), b"  "), (None, [], None))


class _Cur:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


CLAUSULAS = [
    "`operacao` = 'exclusao' or `preco_fabrica` is not null or `preco_maximo_consumidor` is not null",
    "`operacao` in ('inclusao','alteracao','exclusao')",
    "char_length(`nome`) > 0",  # só no servidor
    "`fim` is null or `fim` >= `ini`",
    "`situacao` in ('ativo','inativo')",  # ausente da linha: o padrão literal
    "`criado` is not null",  # ausente com padrão expressão
]
NULO = {"situacao": ("'ativo'", "ativo"), "criado": ("current_timestamp()", carga_mapa._NAO_SEI)}


def _motor_check():
    cm = motor()
    cm.cr = type("Cr", (), {"cursor": lambda s: _Cur()})()
    cm.cont = {}
    cm._meta_check = {"d": ([(cl, carga_mapa._check_tokens(cl)) for cl in CLAUSULAS], NULO)}
    cm.servidor = 0

    def sem_esvaziar(sql, args):
        cm.servidor += 1
        if "char_length" in sql:
            return [(1 if args[0] is None or len(str(args[0])) > 0 else 0,)]
        return [(1,)]
    cm._sem_esvaziar = sem_esvaziar
    return cm


class MemoriaDaCheck(unittest.TestCase):
    def test_mesmo_resultado_e_contagem(self):
        rnd = random.Random(3)
        d0 = datetime.date(2024, 1, 1)
        linhas = []
        for _ in range(3000):
            v = {"operacao": rnd.choice(["inclusao", "exclusao", "outra", None]),
                 "preco_fabrica": rnd.choice([None, decimal.Decimal("1.50"), decimal.Decimal("1.5"), 1, True, "1"]),
                 "preco_maximo_consumidor": rnd.choice([None, 2]),
                 "nome": rnd.choice(["", "x", None]),
                 "fim": rnd.choice([None, d0, d0 + datetime.timedelta(days=2)]), "ini": d0 + datetime.timedelta(1)}
            if rnd.random() < 0.3:
                del v["nome"]
            linhas.append((v, rnd.choice([set(), {"ini"}])))
        com, sem = _motor_check(), _motor_check()
        r_com = [com._cabe_check("d", v, t) for v, t in linhas]
        r_sem = []
        for v, t in linhas:
            sem.__dict__.pop("_memo_check", None)
            r_sem.append(sem._cabe_check("d", v, t))
        self.assertEqual(r_com, r_sem)
        self.assertEqual(com.cont, sem.cont)
        self.assertIn(True, r_com)
        self.assertIn(False, r_com)
        self.assertLess(com.servidor, sem.servidor // 3)  # poupa as idas ao servidor (o padrão expressão segue indo)

    def test_medida(self):
        """19 CHECK avaliáveis em Python por linha (como na TBMATMED), valores repetidos: o custo por linha."""
        import time
        cm = _motor_check()
        cl = [c for c in CLAUSULAS if "char_length" not in c and "criado" not in c] * 5
        cm._meta_check = {"d": ([(c, carga_mapa._check_tokens(c)) for c in cl[:19]], NULO)}
        rnd = random.Random(1)
        ls = [{"operacao": "inclusao", "preco_fabrica": decimal.Decimal(rnd.choice(["1.5", "2.5", "3"])),
               "preco_maximo_consumidor": None, "fim": None, "ini": 1} for _ in range(20000)]
        t = time.perf_counter()
        com = [cm._cabe_check("d", v, set()) for v in ls]
        a = time.perf_counter() - t
        t = time.perf_counter()
        sem = []
        for v in ls:
            cm.__dict__.pop("_memo_check", None)
            sem.append(cm._cabe_check("d", v, set()))
        b = time.perf_counter() - t
        self.assertEqual(com, sem)
        print("D3 medida _cabe_check (19 CHECK): com memória %.4f ms/linha, sem %.4f ms/linha"
              % (a / len(ls) * 1e3, b / len(ls) * 1e3))

    def test_padrao_expressao_nao_memoriza(self):
        cm = _motor_check()
        cm._meta_check = {"d": ([("`criado` > `x`", carga_mapa._check_tokens("`criado` > `x`"))], NULO)}
        for _ in range(3):
            self.assertTrue(cm._cabe_check("d", {"x": 1}, set()))
        self.assertEqual(cm.servidor, 3)


if __name__ == "__main__":
    unittest.main()
