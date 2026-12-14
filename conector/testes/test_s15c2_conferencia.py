"""S15-C2 (conferência da execução 111, ensaio do zero): três falsas divergências, cada uma só sai com prova
linha a linha, nos dois caminhos (antigo e em fluxo, X-3), e o caso de perda real continua divergente.

1. Complemento com a coluna fora do `se:` (GESALDOKITRAS -> kit_rastreavel_item#2, 14.700): a linha não grava a coluna
   e guarda o resumo das outras; vale quando o resumo guardado é o do registro sem as colunas omitíveis.
2. `somar_no_complemento` (GEQTDELOTEVALLOTEDOCSAIDA -> movimento_lote#5, 5 registros de 2 parcelas): cada linha
   guarda o resumo com a própria parcela; vale quando as parcelas relidas da origem batem com cada resumo e somam o
   valor do registro.
3. Principal `por_pai` com item de rótulo vazio (`<chave>/<dt>`, PRRESPOSTA, 88): é item, não linha apagada; a linha
   realmente apagada na origem continua contada como apagada.
Só dado sintético, sem banco."""
import decimal
import hashlib
import unittest
from unittest import mock

from sante_conector import carga_mapa, conciliar_fluxo, mapa, paralelo
from sante_conector.carga_mapa import canon
from sante_conector.depara_compacto import ResumoOrigem
from testes.test_s15_p_adotadas import grupos as controle, rotear

T = "TORIG"
N = 1200


def resumo(*v):
    return hashlib.sha256("|".join(canon(x) for x in v).encode()).hexdigest()


def montar(ks, origem_de, linhas, dt, op, cols, grupos=(), por_id=None, extra=None, parcelas=None):
    vistas = paralelo.CompactoPartes(set())
    origem = paralelo.CompactoPartes(ResumoOrigem())
    for j, k in enumerate(ks):
        vistas.add(k)
        if origem_de(k) is not None:
            origem[k] = origem_de(k)
        if j % 500 == 499:
            vistas.despejar()
            origem.despejar()
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c.__dict__.update({"vistas": {T: vistas}, "origem": {dt: origem}, "aguardam": {},
                       "existente": {T: {k: (1, b"", None, None, None) for k in ks}}, "_excluidas": {T: set()},
                       "pular": set(), "ctl": "ctl"})
    pend = []
    c._pendencia = lambda t, k, r, g: pend.append((k, r))
    c._nome_ent = lambda t, d: d
    c._info = lambda d: {x["destino"]: (True,) for x in cols} | {"versao": (True,), "alterado_em": (True,)}
    if parcelas is not None:
        c._parcelas_origem = lambda t, orig, kk: {k: parcelas[k] for k in kk if k in parcelas}

    def todas(sql, args):
        if "co.chave_original IN (" in sql:  # S15-C2: a prova da coluna omitida (só as divergentes)
            # sem `extra` (S15-C1, a prova da mescla por outra tabela): nenhuma linha relida, nenhuma prova
            return [(k,) + tuple(extra[k]) for k in args[2:] if k in extra] if extra is not None else []
        if "WHERE id=%s" in sql:  # S15-C2: o registro somado
            return [tuple(por_id[args[0]])] if args[0] in por_id else []
        if "SELECT chave_original FROM" in sql:
            return []
        return list(linhas)
    ctl = controle(T, dt, list(grupos))  # S15-P: as consultas da adoção no controle falso
    c._todas, c._linhas_fluxo = rotear(ctl, todas, lambda sql, args: iter(todas(sql, args)))
    p = {"tabela": T, "destinos": [dt], "colunas": {dt: cols}, "duas_fases": set(), "opcoes": {dt: op}}
    return c, p, pend


def conciliar(c, p, fluxo, lidos):
    res = {}
    with mock.patch.object(conciliar_fluxo, "POR_BALDE", 97), mock.patch.object(conciliar_fluxo, "LOTE", 8):
        if fluxo:
            assert c._conciliar_em_fluxo(p)
            c._conciliar_tabela_fluxo(p, {T: lidos}, res)
        else:
            c._conciliar_tabela(p, {T: lidos}, res)
    return res[p["destinos"][0]]


COLS_KIT = [{"coluna": "A", "destino": "valor", "regra": "direta", "referencia": None, "depara": None},
            {"coluna": "B", "destino": "saldo", "regra": "direta", "referencia": None, "depara": None,
             "se": mapa.condicao("C=S")}]


def kit(fluxo, com_se=True, saldo_mudado=False, valor_mudado=False, omitida_com_se=False, sem_origem=False):
    """Item k<i>: com a condição fora na origem (i par, C=N) a linha guardou só o `valor`; com ela (i ímpar, C=S),
    valor|saldo."""
    ks = ["k%d" % i for i in range(N)]
    hoje = {k: ("v%d" % i, "s%d" % i) for i, k in enumerate(ks)}
    guardado = {k: resumo(hoje[k][0]) if i % 2 == 0 else resumo(*hoje[k]) for i, k in enumerate(ks)}
    origem = {k: {"C": "N" if i % 2 == 0 else "S"} for i, k in enumerate(ks)}
    if omitida_com_se:  # S15-C2C: o `se:` vale na origem, mas o motor deixou o saldo fora do resumo: perda real
        guardado["k3"] = resumo(hoje["k3"][0])
        hoje["k3"] = ("v3", "s-do-criador")
    if sem_origem:  # a linha não é achada na origem: o `se:` não se prova falso
        del origem["k4"]
    if saldo_mudado:  # a linha que GRAVOU o saldo e o saldo mudou depois: perda real
        hoje["k1"] = ("v1", "s1-outro")
    if valor_mudado:  # a linha com a condição fora e o valor que ela gravou mudou depois: perda real
        hoje["k2"] = ("v2-outro", "s2")
    cols = [dict(x) for x in COLS_KIT]
    if not com_se:
        del cols[1]["se"]
    linhas = [(k, hoje[k][0], hoje[k][1], 0) for k in ks]
    c, p, _ = montar(ks, guardado.get, linhas, "item", {"complementa": True}, cols, extra=hoje, parcelas=origem)
    return conciliar(c, p, fluxo, N)


COLS_SOMA = [{"coluna": "ID", "destino": "id", "regra": "direta", "referencia": None, "depara": None},
             {"coluna": "QTDE", "destino": "quantidade_liquida", "regra": "decimal", "referencia": None,
              "depara": None}]
OP_SOMA = {"complementa": True, "somar_compl": True, "somar": ["quantidade_liquida"],
           "somar_fonte": {"quantidade_liquida": ("QTDE", "decimal")}}


def soma(fluxo, sem_parcela=False, registro_mudado=False, com_opcao=True):
    """Registro r com as parcelas k<2r> (2,5) e k<2r+1> (1,25): cada linha guardou id|parcela; o registro tem 3,75."""
    ks = ["k%d" % i for i in range(N)]
    parc = {k: {"QTDE": decimal.Decimal("2.500") if i % 2 == 0 else decimal.Decimal("1.25")}
            for i, k in enumerate(ks)}
    rid = {k: 100000 + i // 2 for i, k in enumerate(ks)}
    guardado = {k: resumo(rid[k], parc[k]["QTDE"]) for k in ks}
    total = {r: decimal.Decimal("3.750") for r in set(rid.values())}
    if registro_mudado:  # o registro mudou depois das duas parcelas (fora da soma): perda real
        total[100003] = decimal.Decimal("3.70")
    linhas = [(k, rid[k], total[rid[k]], 0) for k in ks]
    if sem_parcela:  # a parcela não é achada na origem: sem prova
        del parc["k8"]
    c, p, _ = montar(ks, guardado.get, linhas, "lote", OP_SOMA if com_opcao else {"complementa": True}, COLS_SOMA,
                     grupos=[(k, rid[k]) for k in ks], por_id={r: (r, t) for r, t in total.items()}, parcelas=parc)
    return conciliar(c, p, fluxo, N)


COLS_PP = [{"coluna": "V", "destino": "valor", "regra": "direta", "referencia": None, "depara": None}]


def por_pai(fluxo, apagada=False):
    """Linha k<i>: a de i múltiplo de 10 sem pai tem um item de rótulo vazio (`k<i>/opcao`); as outras, dois itens
    (`k<i>/opcao/<pai>`). `apagada`: a linha k0 (de item vazio) sumiu da origem (Sincronizar)."""
    ks = ["k%d" % i for i in range(N)]
    vivas = ks[1:] if apagada else ks
    linhas, origem = [], {}
    for i, k in enumerate(ks):
        linhas.append((k, "l%d" % i, 0))  # a linha (id do primeiro item)
        if i % 10 == 0:
            linhas.append((k + "/opcao", "i%d" % i, 0))
            origem[k] = resumo("i%d" % i)
        else:
            for pai in ("7", "8"):
                linhas.append((k + "/opcao/" + pai, "i%d-%s" % (i, pai), 0))
                origem[k + "/" + pai] = resumo("i%d-%s" % (i, pai))
    if apagada:
        origem.pop("k0")
    c, p, pend = montar(vivas, lambda k: None, linhas, "opcao", {"por_pai": True}, COLS_PP)
    org = paralelo.CompactoPartes(ResumoOrigem())
    for k, v in origem.items():
        org[k] = v
    c.origem = {"opcao": org}
    return conciliar(c, p, fluxo, len(vivas)), pend


class S15C2Conferencia(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict("os.environ", {"CONECTOR_ESTADO_MIN": "1000", "CONECTOR_X3": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_kit_coluna_fora_do_se_fecha_com_prova(self):
        for fluxo in (False, True):
            r = kit(fluxo)
            self.assertTrue(r["conferido"], (fluxo, r))
            self.assertEqual(r["provadas_complemento"], N // 2, fluxo)

    def test_kit_sem_o_se_no_mapa_diverge_como_na_execucao_111(self):
        for fluxo in (False, True):
            r = kit(fluxo, com_se=False)
            self.assertFalse(r["conferido"], fluxo)
            self.assertEqual(r["provadas_complemento"], 0)

    def test_kit_saldo_gravado_e_mudado_continua_divergente(self):
        for fluxo in (False, True):
            r = kit(fluxo, saldo_mudado=True)
            self.assertFalse(r["conferido"], fluxo)
            self.assertEqual(r["provadas_complemento"], N // 2, fluxo)

    def test_kit_valor_gravado_e_mudado_continua_divergente(self):
        for fluxo in (False, True):
            r = kit(fluxo, valor_mudado=True)
            self.assertFalse(r["conferido"], fluxo)
            self.assertEqual(r["provadas_complemento"], N // 2 - 1, fluxo)

    def test_kit_se_verdadeiro_e_coluna_omitida_continua_divergente(self):
        for fluxo in (False, True):
            r = kit(fluxo, omitida_com_se=True)
            self.assertFalse(r["conferido"], fluxo)
            self.assertEqual(r["provadas_complemento"], N // 2, fluxo)

    def test_kit_linha_sem_origem_continua_divergente(self):
        for fluxo in (False, True):
            r = kit(fluxo, sem_origem=True)
            self.assertFalse(r["conferido"], fluxo)
            self.assertEqual(r["provadas_complemento"], N // 2 - 1, fluxo)

    def test_soma_das_parcelas_fecha_com_prova(self):
        for fluxo in (False, True):
            r = soma(fluxo)
            self.assertTrue(r["conferido"], (fluxo, r))
            self.assertEqual((r["provadas_complemento"], r["adotadas_coerentes"]), (N, 0), fluxo)

    def test_soma_sem_a_opcao_diverge_como_na_execucao_111(self):
        for fluxo in (False, True):
            self.assertFalse(soma(fluxo, com_opcao=False)["conferido"], fluxo)

    def test_soma_registro_mudado_continua_divergente(self):
        for fluxo in (False, True):
            r = soma(fluxo, registro_mudado=True)
            self.assertFalse(r["conferido"], fluxo)
            self.assertEqual(r["provadas_complemento"], N - 2, fluxo)

    def test_soma_parcela_nao_achada_continua_divergente(self):
        for fluxo in (False, True):
            r = soma(fluxo, sem_parcela=True)
            self.assertFalse(r["conferido"], fluxo)
            self.assertEqual(r["provadas_complemento"], N - 2, fluxo)

    def test_por_pai_item_de_rotulo_vazio_nao_e_apagado(self):
        for fluxo in (False, True):
            (r, pend) = por_pai(fluxo)
            self.assertTrue(r["conferido"], (fluxo, r))
            self.assertEqual(r["apagados_na_origem"], 0, fluxo)
            self.assertEqual(r["registros_destino"], N // 10 + 2 * (N - N // 10), fluxo)
            self.assertFalse([x for x in pend if x[1] == "apagada_aguarda_sincronizar"], fluxo)

    def test_por_pai_linha_apagada_de_verdade_continua_apagada(self):
        for fluxo in (False, True):
            (r, pend) = por_pai(fluxo, apagada=True)
            self.assertEqual(r["apagados_na_origem"], 1, fluxo)
            self.assertEqual([x for x in pend if x[1] == "apagada_aguarda_sincronizar"],
                             [("k0", "apagada_aguarda_sincronizar")], fluxo)

    def test_antigo_e_fluxo_mesmo_resultado(self):
        for f in (kit, soma):
            a, b = f(False), f(True)
            for x in ("conferido", "provadas_complemento", "registros_destino"):
                self.assertEqual(a[x], b[x], (f.__name__, x))


if __name__ == "__main__":
    unittest.main()
