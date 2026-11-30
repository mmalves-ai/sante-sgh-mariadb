"""Rodada G (G2, 30/11/2026): decisões de modelo da cauda do ensaio 7. Dados falsos.
- leito identificado dentro do quarto: unicidade (unidade, quarto, código) para o leito novo e o migrado (07_INT/99zx);
- lote TISS com o número reemitido na origem: entra com o número intacto e a ordem da emissão (`#grupo_seq@`), só o
  migrado com ordem > 1; o lote novo continua único (12_FAT/99zx);
- TBINTCRC: sem conta contábil (CTA_CONTABIL = 0) a linha é sem_conteudo_util ANTES do filtro de ato e diária."""
import os
import unittest

from sante_conector import carga_mapa, mapa

MIG_LEITO = "db/migracoes/07_INT/99zx_leito_codigo_por_quarto_tabelas.sql"
MIG_LOTE = "db/migracoes/12_FAT/99zx_lote_tiss_numero_reemitido_migrado_tabelas.sql"


def _cm():
    return carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)


def _plano(tab):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), {tab})}[tab]


class LoteReemitido(unittest.TestCase):
    NOME = "#grupo_seq@ID_TBCONVEN,NUM_LOTE"

    def test_plano_tem_a_ordem_da_emissao(self):
        p = _plano("FCTISSLOTEPROT")
        cols = {c["coluna"]: c["destino"] for c in p["colunas"]["lote_tiss"]}
        self.assertEqual(cols.get(self.NOME), "emissao_numero")
        self.assertIn("NUM_LOTE", cols)  # o número segue intacto

    def test_ordem_pela_chave_dentro_da_fonte_e_numero(self):
        c = _cm()
        c.subtipo = {}
        linhas = [({"ID": 1, "ID_TBCONVEN": 7, "NUM_LOTE": "100"}, None),
                  ({"ID": 2, "ID_TBCONVEN": 7, "NUM_LOTE": "101"}, None),
                  ({"ID": 3, "ID_TBCONVEN": 7, "NUM_LOTE": " 100 "}, None),  # reemitido em outra data
                  ({"ID": 4, "ID_TBCONVEN": 8, "NUM_LOTE": "100"}, None)]  # outra fonte: outro grupo
        c._linhas_mapa = lambda p: linhas
        p = {"chave": ["ID"], "destinos": ["lote_tiss"], "colunas": {"lote_tiss": [{"coluna": self.NOME}]}}
        c._montar_leituras(p)
        self.assertEqual([c._leitura(self.NOME, k, None, []) for k in ("1", "2", "3", "4")], [1, 1, 2, 1])


class ContaExternaSemConta(unittest.TestCase):
    def test_sem_conta_vence_o_filtro_de_ato(self):
        p, c = _plano("TBINTCRC"), _cm()
        base = {"CONV": 1, "GRUPO": 1, "SUBGRUPO": 1, "ITEM": 1, "TIPO_CONTA": "A", "TIPO_LANC": 0, "EMPRESA": 1}

        def regra(**kw):
            f = next((f for f in p["filtros"] if not c._cond(dict(base, **kw), f, [])), None)
            return f and f["regra"]
        self.assertEqual(regra(CTA_CONTABIL=0, TIPO_ATO=5, SUBTIPO_DIARIA=0), "sem_conteudo_util")
        self.assertEqual(regra(CTA_CONTABIL=0, TIPO_ATO=0, SUBTIPO_DIARIA=2), "sem_conteudo_util")
        self.assertEqual(regra(CTA_CONTABIL=0, TIPO_ATO=0, SUBTIPO_DIARIA=0), "sem_conteudo_util")
        # com conta: o ato específico continua esperando a dimensão (nunca gravado como se valesse para todos)
        self.assertEqual(regra(CTA_CONTABIL=31101, TIPO_ATO=5, SUBTIPO_DIARIA=0), "aguarda_dimensao_no_modelo")
        self.assertIsNone(regra(CTA_CONTABIL=31101, TIPO_ATO=0, SUBTIPO_DIARIA=0))


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


@unittest.skipUnless(os.path.isdir("/app/db/migracoes") and _mariadb(), "só no container do conector, com o MariaDB")
class NoBanco(unittest.TestCase):
    BANCO = "g2_modelo_teste"

    def _banco(self, tabela, mig):
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        with root.cursor() as c:
            c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
            c.execute("USE `%s`" % self.BANCO)
            c.execute(conferencia._sem_fk(ddl[tabela]["create"]))
        with open(os.path.join("/app", mig), encoding="utf-8") as f:
            sql = f.read()
        for _ in range(2):  # idempotente
            banco.aplicar_script(root, sql)
        return root

    def _fim(self, root):
        with root.cursor() as c:
            c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
        root.close()

    def test_leito_pelo_quarto(self):
        root = self._banco("leito_hospitalar", MIG_LEITO)
        try:
            ins = ("INSERT INTO leito_hospitalar (estabelecimento_id, unidade_internacao_id, acomodacao_id, codigo,"
                   " situacao_leito_id, criado_em, origem) VALUES (1, 1, %s, %s, 1, NOW(), %s)")
            with root.cursor() as c:
                c.execute(ins, (10, "A", "migracao"))
                c.execute(ins, (11, "A", "migracao"))  # mesmo código em outro quarto: leito real, entra
                c.execute(ins, (12, "A", "sistema"))
                for org in ("migracao", "sistema"):
                    with self.assertRaises(Exception):  # no mesmo quarto continua único, migrado ou novo
                        c.execute(ins, (10, "A", org))
                c.execute("SELECT COUNT(*) FROM leito_hospitalar")
                self.assertEqual(c.fetchone()[0], 3)
        finally:
            self._fim(root)

    def test_lote_reemitido(self):
        root = self._banco("lote_tiss", MIG_LOTE)
        try:
            ins = ("INSERT INTO lote_tiss (estabelecimento_id, fonte_pagadora_id, numero_lote, emissao_numero,"
                   " tipo_envio, tipo_guia, versao_padrao_tiss_id, gerado_em, criado_em, origem)"
                   " VALUES (1, 1, %s, %s, 'normal', 'consulta', 1, NOW(), NOW(), %s)")
            with root.cursor() as c:
                c.execute(ins, ("100", 1, "migracao"))
                c.execute(ins, ("100", 2, "migracao"))  # reemitido na origem: entra, número intacto
                c.execute(ins, ("200", 1, "sistema"))
                for num, ordem in (("100", 1), ("100", 3), ("200", 1), ("300", 2)):
                    with self.assertRaises(Exception):  # o lote novo segue único e nunca com ordem > 1
                        c.execute(ins, (num, ordem, "sistema"))
                with self.assertRaises(Exception):
                    c.execute(ins, ("100", 2, "migracao"))  # a mesma emissão duas vezes não entra
                c.execute("SELECT COUNT(*) FROM lote_tiss")
                self.assertEqual(c.fetchone()[0], 3)
        finally:
            self._fim(root)


if __name__ == "__main__":
    unittest.main()
