"""S9-B (10/12/2026): conflito falso `conflito_origem_venceu` quando o MAPA muda entre duas execuções.

Na exec 95 do ensaio (Sincronizar com reprocessar), o mapa do item da conta ganhou `percentual_reducao_acrescimo` e mudou
`percentual_cobranca`; o resumo atual do destino (`estado_destino`) passou a ser calculado pela lista nova de colunas e
diferia do `hash_destino` guardado (calculado pela lista antiga) em TODA linha: ~4,32 M conflitos sem edição nenhuma.
Agora a lista de colunas do resumo fica guardada com a assinatura do mapa (`conector_resumo_colunas`) e a linha cujo
resumo pela lista guardada ainda é o guardado não foi editada por fora. Testes pelo motor (`_destino_linhas`,
`estado_destino` e `conflito` reais; só o banco é falso)."""
import hashlib
import json
import re
import unittest

from sante_conector import carga_mapa, mapa, sincronizar

DT = "conta_hospitalar_item"


def _col(orig, dest):
    return {"coluna": orig, "destino": dest, "regra": "", "referencia": "", "depara": ""}


P_V1 = {"tabela": "FCLANEXT", "destinos": [DT], "duas_fases": set(),
        "colunas": {DT: [_col("QTDE", "quantidade"), _col("PERC", "percentual_cobranca")]}}
P_V2 = {"tabela": "FCLANEXT", "destinos": [DT], "duas_fases": set(),
        "colunas": {DT: [_col("QTDE", "quantidade"), _col("PERC", "percentual_cobranca"),
                         _col("REDACR", "percentual_reducao_acrescimo")]}}


class _C:
    def __init__(self, m):
        self.m = m

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        self.m.executados.append((sql, args))


class _Motor(carga_mapa.CargaMapa):
    """Motor com o banco em memória: destino `linhas` (id -> {coluna: valor}), controle com a chave original."""

    def __init__(self, linhas, guardadas=None, assinatura=None):
        self.linhas = linhas
        self.guardadas = guardadas or {}
        self.assinatura = assinatura
        self.ctl, self.eid = "ctl", 96
        self._criadas = set()
        self.pend, self.executados = [], []
        self.sinc_res = {"conflitos": 0, "conflitos_itens": []}
        self.existente = {"FCLANEXT": {}}
        self.plano = [P_V2]
        self.mapa_exec = {}

    def _info(self, dt):
        return {c: (True,) for c in ("id", "quantidade", "percentual_cobranca", "percentual_reducao_acrescimo",
                                     "versao", "alterado_em")}

    def _indice_destino(self, tabela, ent):
        return "chave"

    def _garantir(self, nome, ddl):
        self._criadas.add(nome)

    def _c(self):
        return _C(self)

    def _commit(self):
        pass

    def _pendencia(self, t, k, regra, grav, *a, **kw):
        self.pend.append((t, k, regra, grav))

    def _todas(self, sql, args=()):
        if "conector_resumo_colunas" in sql:
            return [(dt, json.dumps(c)) for dt, c in self.guardadas.items()]
        if "conector_mapa_assinatura" in sql:
            return [(self.assinatura,)] if self.assinatura else []
        sel = re.match(r"SELECT (?:STRAIGHT_JOIN )?(.*?) FROM ", sql).group(1).split(", ")
        if "WHERE id=" in sql:  # `conflito`: a linha do destino antes
            lin = self.linhas[args[0]]
            return [tuple(lin[c.strip("`")] for c in sel)]
        if "chave_original >" in sql:
            return []  # uma página só
        out = []
        for rid in sorted(self.linhas):
            lin = self.linhas[rid]
            r = []
            for c in sel:
                if c == "co.chave_original":
                    r.append("k%d" % rid)
                elif c.startswith("d.`"):
                    r.append(lin[c[3:-1]])
                else:  # a marca de editada (versao/alterado_em)
                    r.append(0)
            out.append(tuple(r))
        return out


def _hash_v1(m):
    """O `hash_destino` que a gravação pelo mapa v1 deixou: o resumo das colunas do v1."""
    return {k: hashlib.sha256(txt.encode()).digest()
            for k, txt, _ed, _b in m._destino_linhas(P_V1, DT, DT, True, paginado=True)}


def _destino():
    # o conector gravou pelo v1; a migração nova pôs a coluna (nula); nada foi editado por fora
    return {i: {"quantidade": i, "percentual_cobranca": 100, "percentual_reducao_acrescimo": None} for i in (1, 2, 3)}


def _sincronizar(m, p):
    """O caminho do Sincronizar numa linha que mudou na origem: resumo do destino e, por linha, o conflito."""
    sincronizar.estado_destino(m, p, [DT])
    v = {"quantidade": None, "percentual_cobranca": 100, "percentual_reducao_acrescimo": 0}
    for rid in sorted(m.linhas):
        v["quantidade"] = rid
        sincronizar.conflito(m, "FCLANEXT", "k%d" % rid, DT, rid, None, dict(v))
    return [x for x in m.pend if x[2] == "conflito_origem_venceu"]


class ConflitoFalsoPorMapaMudado(unittest.TestCase):
    def _motor(self, **kw):
        m = _Motor(_destino(), **kw)
        m.existente["FCLANEXT"] = {k: (int(k[1:]), None, h) for k, h in _hash_v1(m).items()}
        return m

    def test_mapa_mudado_sem_edicao_externa_zero_conflitos(self):
        m = self._motor(guardadas={DT: ["quantidade", "percentual_cobranca"]})
        self.assertEqual(_sincronizar(m, P_V2), [])
        self.assertEqual(m.sinc_res["conflitos"], 0)
        self.assertEqual(m._estado, {})

    def test_mapa_mudado_com_edicao_externa_um_conflito(self):
        m = self._motor(guardadas={DT: ["quantidade", "percentual_cobranca"]})
        m.linhas[2]["quantidade"] = 7  # editada no destino por fora depois da última gravação do conector
        conf = _sincronizar(m, P_V2)
        self.assertEqual([x[1] for x in conf], ["k2"])
        self.assertEqual(m.sinc_res["conflitos"], 1)
        self.assertIn("quantidade", m.sinc_res["conflitos_itens"][0]["colunas"])

    def test_sem_a_correcao_o_mapa_mudado_dava_conflito_em_toda_linha(self):
        # a lista guardada igual à atual (como era antes de S9-B: só a lista nova): as 3 linhas viram conflito
        m = self._motor(guardadas={DT: ["quantidade", "percentual_cobranca", "percentual_reducao_acrescimo"]})
        self.assertEqual(len(_sincronizar(m, P_V2)), 3)

    def test_linha_ja_regravada_pelo_mapa_novo_numa_execucao_que_caiu_nao_e_conflito(self):
        m = self._motor(guardadas={DT: ["quantidade", "percentual_cobranca"]})
        novo = {k: hashlib.sha256(t.encode()).digest()
                for k, t, _e, _b in m._destino_linhas(P_V2, DT, DT, True, paginado=True)}
        m.existente["FCLANEXT"]["k1"] = (1, None, novo["k1"])
        self.assertEqual(_sincronizar(m, P_V2), [])

    def test_mapa_mudado_sem_lista_guardada_nao_verificavel_uma_pendencia_baixa(self):
        orig = mapa.assinatura_declarada
        mapa.assinatura_declarada = lambda me, t: "nova"
        try:
            m = self._motor(assinatura="antiga")
            self.assertEqual(_sincronizar(m, P_V2), [])
        finally:
            mapa.assinatura_declarada = orig
        self.assertEqual([x[1:] for x in m.pend], [("*", sincronizar.REGRA_SEM_BASE, "baixa")])

    def test_mapa_igual_sem_lista_guardada_continua_vendo_a_edicao(self):
        orig = mapa.assinatura_declarada
        mapa.assinatura_declarada = lambda me, t: "igual"
        try:
            m = _Motor(_destino(), assinatura="igual")
            m.existente["FCLANEXT"] = {k: (int(k[1:]), None, hashlib.sha256(t.encode()).digest())
                                       for k, t, _e, _b in m._destino_linhas(P_V2, DT, DT, True, paginado=True)}
            m.linhas[3]["percentual_cobranca"] = 50
            self.assertEqual([x[1] for x in _sincronizar(m, P_V2)], ["k3"])
        finally:
            mapa.assinatura_declarada = orig

    def test_coluna_guardada_que_o_destino_nao_tem_mais_nao_verificavel(self):
        m = self._motor(guardadas={DT: ["quantidade", "coluna_removida"]})
        self.assertEqual(_sincronizar(m, P_V2), [])
        self.assertEqual([x[2] for x in m.pend], [sincronizar.REGRA_SEM_BASE])

    def test_gravar_resumo_colunas_guarda_a_lista_do_mapa_atual(self):
        m = _Motor(_destino())
        sincronizar.gravar_resumo_colunas(m, {"FCLANEXT"})
        ins = [a for s, a in m.executados if "conector_resumo_colunas" in s]
        self.assertEqual(ins, [("FCLANEXT", DT, json.dumps(
            ["quantidade", "percentual_cobranca", "percentual_reducao_acrescimo"]), 96)])


if __name__ == "__main__":
    unittest.main()
