"""Rodada L (L6), recusas da cauda da internação e do centro cirúrgico, pelo comportamento e com dados falsos:
a modalidade da internação vem do tipo de internação da TISS da clínica (nada presumido); a pré-internação numera
pela chave da origem; a agenda cirúrgica sem prontuário não liga pelo CPF (vínculo presumido) e entra sem o paciente,
com o nome informado e o aviso, só no migrado; a duração zero fica nula com o aviso; os catálogos-base da internação
(modalidade, tipo de troca, motivo neutro inativo) entram pela migração 07_INT/99zv_l6, aplicada duas vezes."""
import os
import unittest

from sante_conector import carga_mapa, mapa
from testes import apoio_migracao

MIG_INT = "db/migracoes/07_INT/99zv_l6_catalogos_internacao_tabelas.sql"
MIG_CC = "db/migracoes/08_CC/99zy_l6_agendamento_cirurgico_paciente_migrado_tabelas.sql"


class _Falso(carga_mapa.CargaMapa):
    def __init__(self):  # noqa: D401 - sem banco: só a condição de linha
        self.existente = {}
        self.subtipo = {}
        self._codigos = {}


def _plano(tabs):
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(tabs))}


class Mapa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano({"RICADINT", "RIPREINT", "CCAGENDA", "RITRFMED", "RITRANSF", "TBCLINICA", "RICADPAC"})

    def col(self, t, dt, dc):
        return [c for c in self.plano[t]["colunas"][dt] if c["destino"] == dc]

    def test_modalidade_pelo_tipo_tiss_da_clinica_sem_presumida(self):
        (c,) = self.col("RICADINT", "internacao", "modalidade_internacao_id")
        self.assertEqual(c["coluna"], "CLINICA")
        self.assertEqual(c["cod"], ("modalidade_internacao", "codigo_tiss"))
        self.assertEqual(c["passos"][-1].get("coluna"), "ID_TBTISSTPINTER")
        self.assertFalse(c.get("presumida"))

    def test_troca_de_medico_pelo_dado_trocado(self):
        (c,) = self.col("RITRFMED", "troca_internacao", "tipo_troca_internacao_id")
        self.assertEqual(c["coluna"], "=profissional_responsavel")

    def test_pre_internacao_numera_pela_chave(self):
        (c,) = self.col("RIPREINT", "agendamento_internacao", "numero")
        self.assertTrue(c["coluna"].startswith("#codigo_derivado:PRONT+TIPOPAC+OTMU:"))

    def test_agenda_sem_prontuario_nao_liga_pelo_cpf_e_guarda_o_nome(self):
        cs = self.col("CCAGENDA", "agendamento_cirurgico", "paciente_id")
        self.assertEqual([c["coluna"] for c in cs], ["PRONT"])  # sem o concorrente pelo CPF
        self.assertEqual(cs[0].get("pendencia_se_nulo"), "paciente_sem_cadastro_na_origem")
        (n,) = self.col("CCAGENDA", "agendamento_cirurgico", "paciente_informado")
        self.assertEqual(n["coluna"], "PACIENTE")
        g = _Falso()
        self.assertTrue(g._cond({"PRONT": 0}, n["se"]))  # sem prontuário: o nome entra
        self.assertTrue(g._cond({"PRONT": None}, n["se"]))
        self.assertFalse(g._cond({"PRONT": 123}, n["se"]))  # com prontuário: só o vínculo ao cadastro
        (d,) = self.col("CCAGENDA", "agendamento_cirurgico", "duracao_prevista_minutos")
        self.assertEqual(d.get("pendencia_se_nulo"), "duracao_nao_informada_na_origem")


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


def _valor(r, n):
    nome, tipo, ct = r
    if tipo == "enum":
        return ct[ct.index("'") + 1:].split("'")[0]
    if tipo == "date":
        return "2026-01-01"
    if tipo in ("datetime", "timestamp"):
        return "2026-01-01 00:00:00"
    if tipo in ("tinyint", "smallint", "int", "bigint", "decimal", "mediumint"):
        return 1 if tipo != "tinyint" else 0
    return "%s_%d" % (nome[:10], n)


@unittest.skipUnless(os.path.isdir("/app/db/migracoes") and _mariadb(), "só no container do conector, com o MariaDB")
class MigracaoNoBanco(unittest.TestCase):
    BANCO = "l6_internacao_cc_teste"

    def test_catalogos_e_agenda_migrada_aplicadas_duas_vezes(self):
        from sante_conector import banco
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                # as tabelas como o instalador as deixa (o CREATE e as migrações anteriores do domínio, como a 04 do
                # CC que cria paciente_informado); depois as duas migrações da L6 inteiras, duas vezes (idempotentes)
                apoio_migracao.montar(c, self.BANCO, ["modalidade_internacao", "tipo_troca_internacao",
                                                      "motivo_troca_leito", "agendamento_cirurgico"],
                                      alvo=(MIG_INT, MIG_CC))
            for m in (MIG_INT, MIG_CC):
                sql = apoio_migracao.ler(m)
                for _ in range(2):  # idempotente
                    banco.aplicar_script(root, sql)
            with root.cursor() as c:
                c.execute("SELECT COUNT(*) FROM modalidade_internacao WHERE codigo_tiss IN ('1','2','3','4','5')")
                self.assertEqual(c.fetchone()[0], 5)
                c.execute("SELECT COUNT(*) FROM tipo_troca_internacao WHERE codigo = dado_trocado")
                self.assertEqual(c.fetchone()[0], 4)
                c.execute("SELECT COUNT(*), SUM(ativo) FROM motivo_troca_leito WHERE codigo = 'migracao'")
                self.assertEqual(tuple(int(x) for x in c.fetchone()), (1, 0))  # neutro, nunca oferecido
                c.execute("SELECT id FROM modalidade_internacao WHERE codigo_tiss = %s", (2,))  # o valor da origem
                self.assertEqual(len(c.fetchall()), 1)
                livres = ("paciente_id", "paciente_informado", "duracao_prevista_minutos", "origem", "situacao",
                          "sala_cirurgica_id", "inicio_previsto_em", "canal_solicitacao", "numero", "fonte_pagadora_id")
                c.execute("SELECT COLUMN_NAME, DATA_TYPE, COLUMN_TYPE FROM information_schema.COLUMNS WHERE"
                          " TABLE_SCHEMA=%s AND TABLE_NAME='agendamento_cirurgico' AND IS_NULLABLE='NO' AND"
                          " COLUMN_DEFAULT IS NULL AND EXTRA NOT LIKE '%%auto_increment%%'", (self.BANCO,))
                obrig = [r for r in c.fetchall() if r[0] not in livres]
                seq = iter(range(1, 100))

                def ins(origem, paciente, nome, duracao, sala=1, situacao="realizado"):
                    n = next(seq)
                    cols = [r[0] for r in obrig] + ["numero", "origem", "paciente_id", "paciente_informado",
                                                    "duracao_prevista_minutos", "sala_cirurgica_id", "situacao",
                                                    "inicio_previsto_em", "fonte_pagadora_id"]
                    vals = [_valor(r, n) for r in obrig] + ["n%d" % n, origem, paciente, nome, duracao, sala,
                                                             situacao, "2026-01-01 08:00:00", 1]
                    # fonte pagadora preenchida: o tipo de cobertura falso é o primeiro do enum (convênio), e a
                    # ck_agendamento_cirurgico_fonte das migrações de base exige a fonte para ele
                    c.execute("INSERT INTO agendamento_cirurgico (%s) VALUES (%s)" % (
                        ",".join("`%s`" % x for x in cols), ",".join(["%s"] * len(cols))), vals)
                ins("migracao", None, "Nome informado", 60)  # sem prontuário: entra só no migrado, com o nome
                ins("migracao", 1, None, 3)  # 1 a 4 minutos: como veio, só no migrado
                ins("migracao", 1, None, None, situacao="agendado")  # duração zero da origem: nula, com o aviso
                ins("sistema", 1, None, 60)
                for args in (("migracao", None, None, 60), ("sistema", None, "Nome", 60), ("sistema", 1, None, 3),
                             ("sistema", 1, None, None, 1, "agendado")):
                    with self.assertRaises(Exception, msg=repr(args)):
                        ins(*args)  # o novo segue exigindo paciente, duração 5..1440 e duração para agendar
                c.execute("SELECT COUNT(*), SUM(paciente_id IS NULL) FROM agendamento_cirurgico")
                self.assertEqual(tuple(int(x) for x in c.fetchone()), (4, 1))
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
