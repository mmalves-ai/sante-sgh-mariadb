"""Rodada L'' (L''3, 30/11/2026): decisões do orquestrador sobre o que ficou da L', pelo motor sobre linha falsa.
- Substituição sem troca (opção A): a origem registra como substituição o horário dispensado com o MESMO insumo do
  prescrito (802.111 de 1.531.745): o anterior fica nulo só no migrado, com o aviso substituicao_sem_troca_na_origem;
  a troca real grava o anterior (pelo medicamento ou, sem ele, pelo componente do horário) sem aviso.
- Hemocomponente sem cadastro (G2, 910 em 4 códigos): FK nula com o aviso e o código em hemocomponente_informado.
- R2-2: o código do adiantamento E/M não liga fornecedor. R2-3: a parcela aberta não grava baixa e não avisa.
- R2-8: o grupo do ajuste inclui o TIPO do título. R2-9: sem a incisão, a entrada na sala é o início da anestesia.
Os testes com banco das migrações 99zv_l3c ficam em MigracaoL3c (o orquestrador roda com o lock)."""
import datetime
import os
import re
import unittest

from sante_conector import carga_mapa, mapa
from testes import apoio_migracao
from testes.test_l1_prescricao import _Falso

_T = {"PREXTRATOITEM_SUBST", "PRPRESCHEMO", "MFADIFOR", "MFCONPAG", "MFDESACR", "CCCADCIR"}


class _Linha(dict):
    def __missing__(self, k):
        return None


class _Motor(_Falso):
    """Motor sem banco com uma origem falsa: `mundo` dá, por tabela do caminho, o valor da coluna do pai."""

    _estab = 1
    mundo = {}

    def _seguir(self, linha, nome, passos, pend=None, zero=False, _de=None):
        tabs = tuple(s.get("tabela") for s in passos if s.get("tabela"))
        if linha.get(nome) in (None, "", 0):
            return None, None, None
        if tabs in self.mundo:
            v = self.mundo[tabs]
            if v is None:
                return None, None, "pai_inexistente"
            if "coluna" in passos[-1]:
                return v, None, None
            return v, (tabs[-1], v), None
        if "coluna" in passos[-1]:
            return None, None, "pai_inexistente"
        return linha.get(nome), (tabs[-1] if tabs else "X", linha.get(nome)), None

    def _info(self, dt):
        i = super()._info(dt)
        return i | {k: (True, "varchar", 60, False, None) for k in i if k.endswith("_informado")}

    def _referencia_chave(self, t, chave, nome, tab, k):
        return 1000 + int(k), None, None


def _plano():
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(_T))}


class CaudaL3c(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()

    def _rodar(self, tab, mundo, **col):
        p = self.plano[tab]
        linha = _Linha({c["coluna"]: None for cs in p["colunas"].values() for c in cs if c.get("coluna")})
        linha.update(col)
        m = _Motor(p)
        m.mundo = mundo
        vals, _c, pend, recusa, _a = m._valores(p, linha, "1")
        return vals, [r for r, _ in pend], recusa

    def _cols(self, tab, dest, coluna):
        return [c for c in self.plano[tab]["colunas"][dest] if c["destino"] == coluna]

    # --- substituição sem troca (opção A)
    _MED = ("PRCHKGERAL", "PRPRESCMED")
    _GER = ("PRCHKGERAL", "PRITENSGERAL")

    def _subst(self, mundo, novo=7, **col):
        base = dict(ID_PRCHKGERAL=1, ID_GEITENS=novo, QTDE_DOSE=1, DATA_HORA_HISTORICO=datetime.datetime(2024, 1, 1))
        base.update(col)
        vals, pend, _r = self._rodar("PREXTRATOITEM_SUBST", mundo, **base)
        linhas = vals.get("substituicao_dispensacao") or []
        self.assertEqual(len(linhas), 1)
        return linhas[0][1].get("anterior_insumo_id"), pend

    def test_tres_caminhos_concorrentes_no_plano(self):
        cs = self._cols("PREXTRATOITEM_SUBST", "substituicao_dispensacao", "anterior_insumo_id")
        self.assertEqual(len(cs), 3)
        for c in cs:
            self.assertEqual(c.get("pendencia_se_nulo"), "substituicao_sem_troca_na_origem")
            self.assertIn("se", c)
            self.assertIn("pendencia_se", c)

    def test_medicamento_sem_troca_entra_sem_anterior_com_aviso(self):
        mundo = {self._MED + ("GEITENS",): 7, self._MED: 7, self._GER + ("GEITENS",): None, self._GER: None}
        ant, pend = self._subst(mundo)
        self.assertIsNone(ant)
        self.assertEqual(pend.count("substituicao_sem_troca_na_origem"), 1)

    def test_horario_sem_medicamento_sem_troca_entra_sem_anterior_com_aviso(self):
        mundo = {self._GER + ("GEITENS",): 7, self._GER: 7}
        ant, pend = self._subst(mundo)
        self.assertIsNone(ant)
        self.assertIn("substituicao_sem_troca_na_origem", pend)

    def test_troca_real_grava_anterior_sem_aviso(self):
        mundo = {self._MED + ("GEITENS",): 5, self._MED: 5, self._GER + ("GEITENS",): 7, self._GER: 7}
        ant, pend = self._subst(mundo)
        self.assertEqual(ant, 1005)
        self.assertNotIn("substituicao_sem_troca_na_origem", pend)

    def test_troca_sem_medicamento_pelo_componente_do_horario(self):
        mundo = {self._GER + ("GEITENS",): 5, self._GER: 5}
        ant, pend = self._subst(mundo)
        self.assertEqual(ant, 1005)
        self.assertNotIn("substituicao_sem_troca_na_origem", pend)

    # --- hemocomponente sem cadastro (G2)
    def test_hemocomponente_sem_cadastro_fica_nulo_com_codigo_e_aviso(self):
        cs = self._cols("PRPRESCHEMO", "prescricao_item_hemocomponente", "hemocomponente_id")
        self.assertEqual(cs[0].get("pendencia_se_nulo"), "hemocomponente_sem_cadastro_na_origem")
        mundo = {("PRHEMOTLAN",): None}
        vals, pend, _r = self._rodar("PRPRESCHEMO", mundo, ID_PRLANGERAL=1, CODALF_SITABPRO="HM01", QTDE_DOSE=1)
        item = vals["prescricao_item_hemocomponente"][0][1]
        self.assertIsNone(item.get("hemocomponente_id"))
        self.assertEqual(item.get("hemocomponente_informado"), "HM01")
        self.assertIn("hemocomponente_sem_cadastro_na_origem", pend)

    # --- R2-2: fornecedor só no adiantamento F
    def test_adiantamento_e_nao_liga_fornecedor(self):
        c = self._cols("MFADIFOR", "adiantamento", "empresa_fornecedora_id")[0]
        m = _Motor(self.plano["MFADIFOR"])
        self.assertTrue(m._cond({"TIPO_CREDOR": "F"}, c["se"]))
        for t in ("E", "M"):
            self.assertFalse(m._cond({"TIPO_CREDOR": t}, c["se"]), t)

    # --- R2-3: parcela aberta não grava baixa nem avisa
    def test_parcela_aberta_sem_baixa_e_sem_aviso(self):
        op = self.plano["MFCONPAG"]["opcoes"]["baixa_titulo"]
        cond = op["se"]  # destino_se:PAGO>0 (o plano guarda a condição do destino em `se`)
        self.assertEqual(op["exige"], ["data_pagamento", "valor_pago"])  # a paga sem data ainda avisa
        m = _Motor(self.plano["MFCONPAG"])
        for pago, grava in ((0, False), (None, False), ("0,00", False), (10, True)):
            self.assertEqual(m._cond({"PAGO": pago}, cond), grava, pago)

    # --- R2-8: grupo do ajuste com o TIPO
    def test_grupo_do_ajuste_inclui_tipo(self):
        cs = [c for c in self.plano["MFDESACR"]["colunas"]["ajuste_titulo"] if c["destino"] == "sequencia"]
        self.assertTrue(any("TIPO" in (c.get("coluna") or "").split(":")[1].split("+") for c in cs))

    # --- R2-9: anestesia sem incisão
    def test_sem_incisao_entrada_na_sala_e_a_anestesia(self):
        cs = self._cols("CCCADCIR", "ato_cirurgico", "entrada_sala_em")
        self.assertEqual(len(cs), 3)  # V-2 (decisão 101): toda concorrente tem condição (sem hora: nunca meia-noite)
        self.assertTrue(all("se" in c for c in cs))
        # L'''1 (R''-1): pelo motor; a incisão só concorre com a hora informada (sem ela daria a meia-noite)
        # (1000, 900) — incisão antes da anestesia — fica no test_v2_decisoes_100_102 pelo motor real: o _seguir falso
        # daqui devolve a mesma hora para toda cadeia e não distingue HORA_I de HORA_IA
        for ia, i, h in [(800, None, 8), (800, 900, 8), (None, 900, 9)]:
            vals, _p, rec = self._rodar("CCCADCIR", {("CCCADCIR",): i}, ID=1, DATA=datetime.date(2024, 1, 2),
                                        HORA_IA=ia, HORA_I=i, HORA_T=1100, HORA_TA=1130)
            self.assertIsNone(rec)
            self.assertEqual(vals["ato_cirurgico"][0][1]["entrada_sala_em"], datetime.datetime(2024, 1, 2, h), (ia, i))


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


@unittest.skipUnless(os.path.isdir("/app/db/migracoes") and _mariadb(), "só no container do conector, com o MariaDB")
class MigracaoL3c(unittest.TestCase):
    """Aplica as migrações 99zv_l3c duas vezes (idempotentes) e confere que só o migrado relaxa."""

    BANCO = "l3c_cauda_teste"
    ARQS = ("db/migracoes/06_PEP/99zv_l3c_hemocomponente_informado_tabelas.sql",
            "db/migracoes/11_SUP/99zv_l3c_substituicao_sem_troca_tabelas.sql",
            "db/migracoes/14_FIN/99zv_l4z_sequencia_origem_so_migrado_tabelas.sql")
    TABS = ("prescricao_item_hemocomponente", "substituicao_dispensacao", "ajuste_titulo", "parcela_receber")

    def test_aplica_duas_vezes_e_so_o_migrado_relaxa(self):
        from sante_conector import banco
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                # L'''1: na ordem do instalador (antes, as colunas das 99zv_l4a/l4b eram postas à mão e escondiam que a
                # trava da sequência rodava antes delas)
                apoio_migracao.montar(c, self.BANCO, self.TABS, alvo=self.ARQS)
                # só as travas destas migrações e a da origem ficam: as outras CHECK não interessam ao dado falso
                fica = {n for a in self.ARQS for n in re.findall(r"ADD CONSTRAINT (\w+) CHECK", apoio_migracao.ler(a))}
                for t in self.TABS:
                    for n in apoio_migracao.travas_de_tabela(c, self.BANCO, t):
                        if n not in fica and n != "ck_%s_origem" % t:
                            c.execute("ALTER TABLE `%s` DROP CONSTRAINT `%s`" % (t, n))
            for _ in range(2):  # idempotente
                for a in self.ARQS:
                    with open(os.path.join("/app", a), encoding="utf-8") as f:
                        banco.aplicar_script(root, f.read())
            with root.cursor() as c:
                def ins(tab, **v):
                    c.execute("SELECT COLUMN_NAME, DATA_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s"
                              " AND TABLE_NAME=%s AND IS_NULLABLE='NO' AND COLUMN_DEFAULT IS NULL AND EXTRA NOT LIKE"
                              " '%%auto_increment%%'", (self.BANCO, tab))
                    obrig = {r[0]: ("2026-01-01 00:00:00" if r[1] in ("datetime", "timestamp", "date") else
                                    1 if r[1] in ("tinyint", "smallint", "int", "bigint", "decimal") else "x")
                             for r in c.fetchall()}
                    obrig.update(v)
                    c.execute("INSERT INTO %s (%s) VALUES (%s)" % (tab, ",".join("`%s`" % k for k in obrig),
                                                                    ",".join(["%s"] * len(obrig))), list(obrig.values()))
                sd = "substituicao_dispensacao"
                ins(sd, origem="migracao", anterior_insumo_id=None, novo_insumo_id=7)  # sem troca, só no migrado
                ins(sd, origem="sistema", anterior_insumo_id=5, novo_insumo_id=7)
                for v in (dict(anterior_insumo_id=None), dict(anterior_insumo_id=7)):
                    with self.assertRaises(Exception):
                        ins(sd, origem="sistema", novo_insumo_id=7, **v)  # o novo continua exigindo a troca
                ph = "prescricao_item_hemocomponente"
                # um item da prescrição por linha (uq_prescricao_item_hemocomponente_item): a recusa é a da trava (4025)
                ins(ph, origem="migracao", hemocomponente_id=None, hemocomponente_informado="HM01", prescricao_item_id=1)
                ins(ph, origem="sistema", hemocomponente_id=3, hemocomponente_informado=None, quantidade=1,
                    prescricao_item_id=2)
                for i, v in enumerate((dict(origem="sistema", hemocomponente_informado="HM01"),
                                       dict(origem="migracao", hemocomponente_informado=None)), 3):
                    with self.assertRaises(Exception) as e:
                        ins(ph, hemocomponente_id=None, quantidade=1, prescricao_item_id=i, **v)
                    self.assertEqual(e.exception.args[0], 4025, v)
                for t in ("ajuste_titulo", "parcela_receber"):
                    ins(t, origem="migracao", sequencia_origem=2)
                    with self.assertRaises(Exception):
                        ins(t, origem="sistema", sequencia_origem=2)
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
