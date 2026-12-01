"""Rodada L' (L'4b, 30/11/2026): financeiro, o restante da L4, pelo motor sobre linha falsa. Dados falsos.
- Baixa do título a pagar (MFCONPAG): só grava com data de pagamento E valor pago > 0. Parcela aberta (sem DT_PGTO
  válida: 1.665 na origem, nenhuma com PAGO > 0) e parcela quitada por ajuste (PAGO 0: 60, todas com ajuste em
  MFDESACR) não têm movimento de caixa: a parcela grava (quitada_em, situação) e a baixa não, sem recusar a linha.
- Crédito da fonte pagadora (MFCCCONV) com convênio 0 liga ao convênio de chave 0 da origem (G1 `zero_e_chave`).
- Parcela a receber (MFCTAREC) repetida no título (3 pares na origem, sem duplicata exata): `#seq_livre` renumera a
  repetida e guarda a da origem em `sequencia_origem` (G4).
O CHECK relaxado só no migrado (14_FIN/99zv_l4b) é conferido pelo teste com banco (MigracaoNoBanco)."""
import datetime
import decimal
import os
import unittest

from sante_conector import carga_mapa, mapa
from testes.test_l1_prescricao import _Falso

from testes import apoio_migracao

_MIG_REL = "db/migracoes/14_FIN/99zv_l4b_financeiro_migrado_tabelas.sql"
_MIG = str(apoio_migracao.raiz() / _MIG_REL)  # /app no contêiner, a raiz do repositório no host


class _Motor(_Falso):
    """Motor sem banco, com a linha num grupo de título só dela (o agregado do grupo não importa aqui)."""
    _estab = 1

    def __init__(self, p):
        super().__init__(p)
        self._grp, self._grupos, self._cab = ("g", 1), (None, {}, {"g": ({}, {})}), {}
        for a in ("_origem_pai", "_alt", "_cod", "_unico", "_princ", "_col_dest", "_alt_lista", "_leit", "_filhos",
                  "_vig", "_esp", "_conv_desp", "_excluidas", "_estado"):
            setattr(self, a, {})
        self._linha = self._atualizar = self._desfeito = None
        self._vig_origem = False

    def _ler_pai(self, tab, cols):  # a origem falsa não tem pais: a referência fica sem par (pai_inexistente)
        return []

    def _resolver_cod(self, cod, x, pend):  # catálogo do destino falso: todo código existe
        return 1


class _Leitor:
    """Origem falsa da tabela inteira (o `#seq_livre` lê a tabela de uma vez, em _preparar_seq_livre)."""

    def __init__(self, nomes, linhas):
        self.nomes, self.linhas = nomes, linhas

    def ler_tudo(self, tabela, colunas=None):
        idx = [self.nomes.index(c) for c in colunas]
        return colunas, iter([tuple(x[i] for i in idx) for x in self.linhas])


class _Linha(dict):
    """Linha falsa da origem: coluna não dada é vazia."""

    def __missing__(self, k):
        return None


class FinanceiroL4b(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(),
                                                                 {"MFCONPAG", "MFCCCONV", "MFCTAREC"})}

    def _col(self, tab, dest, coluna):
        cs = [c for c in self.plano[tab]["colunas"][dest] if c["destino"] == coluna]
        self.assertEqual(len(cs), 1, (tab, dest, coluna))
        return cs[0]

    def _baixa(self, dt_pgto, pago):
        p = self.plano["MFCONPAG"]
        linha = _Linha({c["coluna"]: None for cs in p["colunas"].values() for c in cs if c.get("coluna")})
        linha.update(ID=1, PARC=1, VALOR=decimal.Decimal("100"), VENC=datetime.date(2024, 1, 10),
                     EMISSAO=datetime.date(2024, 1, 1), DT_PGTO=dt_pgto, PAGO=pago)
        vals, _campos, pend, recusa, _adiadas = _Motor(p)._valores(p, linha, "1")
        return vals, [r for r, _ in pend], recusa

    def test_parcela_paga_com_valor_grava_a_baixa(self):
        vals, _pend, recusa = self._baixa(datetime.date(2024, 1, 9), decimal.Decimal("100"))
        self.assertIsNone(recusa)
        self.assertTrue(vals.get("baixa_titulo"), vals.keys())

    def test_parcela_aberta_nao_grava_baixa_nem_recusa(self):
        for dt in (None, datetime.date(1899, 12, 30)):
            vals, _pend, recusa = self._baixa(dt, decimal.Decimal("0"))
            self.assertIsNone(recusa, dt)
            self.assertFalse(vals.get("baixa_titulo"), dt)
            self.assertTrue(vals.get("parcela_pagar"), dt)

    def test_quitada_por_ajuste_sem_valor_pago_nao_grava_baixa(self):
        for pago in (decimal.Decimal("0"), None):
            vals, pend, recusa = self._baixa(datetime.date(2024, 1, 9), pago)
            self.assertIsNone(recusa, pago)
            self.assertFalse(vals.get("baixa_titulo"), pago)
            self.assertTrue(vals.get("parcela_pagar"), pago)
            self.assertNotIn("secundario_sem_pai", pend)  # L''3 (R2-3): sem valor pago a baixa não é destino (destino_se), sem aviso

    def test_credito_com_convenio_zero_e_chave(self):
        self.assertTrue(self._col("MFCCCONV", "credito_fonte_pagadora", "fonte_pagadora_id").get("zero_e_chave"))
        col = self._col("MFCCCONV", "credito_fonte_pagadora", "fonte_pagadora_id")
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c._ler_pai = lambda tab, cols: [("0", ()), ("7", ())]
        c._referencia_chave = lambda t, ch, co, ref, k: (40, None, None) if k == "0" else \
            ((9, None, None) if k == "7" else (None, "pai_inexistente", "media"))
        self.assertEqual(c._referencia("MFCCCONV", "1", "COD", "TBCONVEN", 0, zero=True), (40, None, None))
        self.assertTrue(col.get("referencia"))

    def test_parcela_a_receber_repetida_renumera_e_guarda_a_da_origem(self):
        seq = self._col("MFCTAREC", "parcela_receber", "sequencia")
        self.assertEqual(seq["coluna"], "#seq_livre:EMPRESA+DEV+COD+DOC+SERIE:PARC")
        orig = self._col("MFCTAREC", "parcela_receber", "sequencia_origem")
        self.assertEqual(orig["coluna"], "PARC")
        m = _Motor(self.plano["MFCTAREC"])
        # L'''1 (Rq2-4): pela leitura da tabela inteira (_preparar_seq_livre); 2 títulos, um com a parcela 1 repetida
        nomes = ["ID", "EMPRESA", "DEV", "COD", "DOC", "SERIE", "PARC"]
        m.existente, m.lt = {}, _Leitor(nomes, [(1, 1, 5, 7, 100, "A", 1), (2, 1, 5, 7, 100, "A", 1),
                                                (3, 1, 5, 7, 100, "A", 2), (4, 1, 5, 7, 101, "A", 1)])
        prep = m._preparar_seq_livre(self.plano["MFCTAREC"])
        self.assertEqual(prep, {seq["coluna"]: {"2": (3, 1)}})  # a primeira fica; a repetida: maior do título + 1
        m._seq_livre = prep
        pend = []
        self.assertEqual(m._seq_livre_valor(seq["coluna"], {"PARC": 1}, "2", pend), 3)
        self.assertEqual(pend[0][0], "sequencia_renumerada")
        self.assertEqual(m._seq_livre_valor(seq["coluna"], {"PARC": 1}, "1", []), 1)  # a primeira: como veio
        self.assertEqual(m._seq_livre_valor(seq["coluna"], {"PARC": 1}, "4", []), 1)  # outro título: única

    def test_migracao_so_relaxa_no_migrado_e_e_repetivel(self):
        sql = open(_MIG, encoding="utf-8").read()
        for ck in ("ck_titulo_pagar_datas", "ck_titulo_receber_valores", "ck_parcela_receber_valores",
                   "ck_ajuste_titulo_valor"):
            self.assertIn("DROP CONSTRAINT IF EXISTS %s" % ck, sql)
        codigo = "\n".join(x for x in sql.splitlines() if not x.lstrip().startswith("--"))
        self.assertEqual(codigo.count("origem = 'migracao'"), 4)
        self.assertIn("ADD COLUMN IF NOT EXISTS sequencia_origem", sql)


def _falso(tipo):
    t = tipo.lower()
    if t.startswith(("datetime", "timestamp")):
        return "2020-01-01 00:00:00"
    if t.startswith("date"):
        return "2020-01-01"
    if t.startswith("time"):
        return "00:00:00"
    if t.startswith(("enum", "set")):
        return t[t.index("'") + 1:t.index("'", t.index("'") + 1)]
    if t.startswith(("int", "bigint", "smallint", "tinyint", "mediumint", "decimal", "double", "float")):
        return 1
    if t.startswith("json") or "longtext" in t:
        return "{}"
    return "x"


class MigracaoNoBanco(unittest.TestCase):
    """Com banco (o orquestrador roda): as tabelas como o instalador as deixa (14_FIN na ordem real), a migração da
    L'4b reaplicada (idempotente); o migrado de valor zero e o lançado antes da emissão entram; o registro novo continua
    recusado; o valor negativo segue recusado também no migrado."""
    BANCO = "l4b_financeiro_teste"
    # tabela: (trava da L'4b, {coluna: valor} que só o migrado pode ter, {coluna: valor} recusado para todos)
    CASOS = {"titulo_pagar": ("ck_titulo_pagar_datas", {"data_emissao": "2020-02-01", "data_lancamento": "2020-01-01"},
                              None),
             "titulo_receber": ("ck_titulo_receber_valores", {"valor_bruto": 0}, {"valor_bruto": -1}),
             "parcela_receber": ("ck_parcela_receber_valores", {"valor": 0}, {"valor": -1}),
             "ajuste_titulo": ("ck_ajuste_titulo_valor", {"valor": 0}, {"valor": -1})}

    def test_migrado_entra_e_novo_continua_recusado(self):
        try:
            import pymysql
            from sante_conector import banco
            root = banco.conectar(None, multi=True)
        except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
            self.skipTest("sem banco")
        try:
            with root.cursor() as c:
                apoio_migracao.montar(c, self.BANCO, list(self.CASOS), alvo=(_MIG_REL,))
                c.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s AND"
                          " TABLE_NAME='parcela_receber' AND COLUMN_NAME='sequencia_origem'", (self.BANCO,))
                self.assertEqual(c.fetchone()[0], 1)
                for t, (ck, so_migrado, nunca) in self.CASOS.items():
                    nomes = apoio_migracao.travas_de_tabela(c, self.BANCO, t)
                    self.assertIn(ck, nomes, t)
                    for n in nomes:  # só a trava da L'4b interessa ao dado falso
                        if n != ck:
                            c.execute("ALTER TABLE `%s` DROP CONSTRAINT `%s`" % (t, n))
                    c.execute("SELECT COLUMN_NAME, COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s"
                              " AND TABLE_NAME=%s AND IS_NULLABLE='NO' AND COLUMN_DEFAULT IS NULL AND EXTRA NOT LIKE"
                              " '%%auto_increment%%' AND EXTRA NOT LIKE '%%GENERATED%%'", (self.BANCO, t))
                    base = {k: _falso(v) for k, v in c.fetchall()}

                    def ins(extra, origem):
                        linha = dict(base, **extra)
                        linha["origem"] = origem
                        c.execute("INSERT INTO `%s` (%s) VALUES (%s)" % (
                            t, ",".join("`%s`" % k for k in linha), ",".join(["%s"] * len(linha))), list(linha.values()))
                        c.execute("DELETE FROM `%s`" % t)

                    ins(so_migrado, "migracao")  # o migrado entra
                    ins({}, "sistema")  # o dado falso comum entra para todos
                    with self.assertRaises(pymysql.err.OperationalError) as e:
                        ins(so_migrado, "sistema")  # o novo continua recusado
                    self.assertEqual(e.exception.args[0], 4025, t)
                    if nunca:
                        with self.assertRaises(pymysql.err.OperationalError):
                            ins(nunca, "migracao")
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
