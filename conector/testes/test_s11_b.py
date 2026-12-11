"""S11-B (11/12/2026): cauda de recusas de atendimento, agenda, cirurgia, sangue e prescrição, pelo COMPORTAMENTO do
motor de colunas (`_valores` sobre o plano real do mapa), com os TIPOS REAIS da origem (catálogo da cópia: RICTRLOC.REG
INTEGER; REPACAGD.NOME/CRM texto, vazio e não nulo nas 4 linhas medidas). Só dados falsos."""
import datetime
import os
import unittest

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4

D = datetime.date


def _valores(cm, p, **linha):
    lin = C4._linha(p, **linha)
    cm.info = {dt: {c["destino"]: (False, C4._tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
               for dt in p["destinos"]}
    vals, _, pend, _, _ = cm._valores(dict(p, duas_fases=set()), lin, "k1")
    return {dt: (dict(x[0][1]) if x else None) for dt, x in (vals or {}).items()}, [x[0] for x in pend]


class OcupacaoOrfaDaInternacao(unittest.TestCase):
    def test_internacao_inexistente_entra_nula_com_o_aviso(self):
        """2 períodos de 2020 com o número de internação que não existe na origem: entram (o CHECK da 07_INT/99zz_s11b
        aceita a internação nula só no migrado) com internação NULL e pai_inexistente aberto; nunca descartados."""
        dados = {"RICTRLOC": (["REG"], []), "RICADINT": (["REG", "ALTA", "HORASAI"], []),
                 "RILEITOS": (["ID", "BLOCO", "ACOMOD", "LEITO"], []), "RIACOMOD": (["BLOCO", "ACOMOD"], []),
                 "RIBLOCOS": (["BLOCO"], [])}
        cm = C4._mk(dados, {}, chaves={"RICADINT": ["REG"]})
        p = C4._plano("RICTRLOC")
        cm._fim_proxima = {}
        v, pend = _valores(cm, p, REG=77, ENTRADA=D(2020, 3, 1), HORAENT="1000", SAIDA=D(2020, 3, 2), HORASAI="0900")
        self.assertIsNone(v["ocupacao_leito"]["internacao_id"])
        self.assertIn("pai_inexistente", pend)
        self.assertNotIn("descartada_lixo", pend)
        self.assertNotIn("descartada_redundante", pend)

    def test_migracao_so_aceita_nula_no_migrado(self):
        import pathlib
        sql = (pathlib.Path(__file__).resolve().parents[2] / "db/migracoes/07_INT"
               / "99zz_s11b_ocupacao_leito_migrada_sem_internacao_tabelas.sql").read_text()
        self.assertIn("CHECK (internacao_id IS NOT NULL OR origem = 'migracao')", sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS ck_ocupacao_leito_internacao_informada", sql)



@unittest.skipUnless(os.path.isdir("/app/sante_conector") and os.path.isdir("/app/db/migracoes"),
                     "só no container do conector, com o MariaDB")
class OcupacaoOrfaNoBanco(unittest.TestCase):
    """S11-BC (revisão): no banco de teste, com o DDL real da ocupação de leito (07_INT/99zz_s11b aplicada duas vezes,
    idempotente): a ocupação migrada entra com internação NULL e a do sistema (ou da integração) é recusada pelo CHECK
    ck_ocupacao_leito_internacao_informada (4025). Sem dado real. Escrito, não rodado (BRIEF: só no container)."""
    BANCO = "s11b_ocupacao_orfa_teste"

    def test_migrada_entra_com_internacao_nula_e_a_do_sistema_recusa(self):
        import pymysql
        from sante_conector import banco, conferencia, mapa
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)["ocupacao_leito"]
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                c.execute(conferencia._sem_fk(ddl["create"]))
                for _ in range(2):  # idempotente
                    for a in ddl["alter"]:
                        if "FOREIGN KEY" not in a:
                            c.execute(a)
                ins = ("INSERT INTO ocupacao_leito (estabelecimento_id, internacao_id, leito_hospitalar_id,"
                       " unidade_internacao_id, acomodacao_id, data_hora_inicio, data_hora_fim, situacao, origem,"
                       " criado_em) VALUES (1, NULL, 1, 1, 1, '2020-03-01 10:00', '2020-03-02 09:00', 'encerrada', %s,"
                       " UTC_TIMESTAMP(3))")
                c.execute(ins, ("migracao",))
                c.execute("SELECT COUNT(*) FROM ocupacao_leito WHERE internacao_id IS NULL AND origem = 'migracao'")
                self.assertEqual(c.fetchone()[0], 1)
                for origem in ("sistema", "integracao"):
                    with self.assertRaises(pymysql.err.OperationalError) as e:
                        c.execute(ins, (origem,))
                    self.assertEqual(e.exception.args[0], 4025, origem)
                c.execute("SELECT COUNT(*) FROM ocupacao_leito")
                self.assertEqual(c.fetchone()[0], 1)
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


class MarcacaoDeAgendaSemNome(unittest.TestCase):
    def test_agenda_de_nome_vazio_recriada_inativa_com_nome_presumido(self):
        dados = {"REPACAGD": (["ID"], []), "REAGENDA": (["NOME", "CRM", "duracao_horario_minutos"], []),
                 "REPACAGI": (["NOME", "CRM", "DATA", "HORA", "SITUACAO"], [])}
        cm = C4._mk(dados, {}, chaves={"REAGENDA": ["NOME", "CRM"], "REPACAGI": ["NOME", "CRM", "DATA", "HORA"]})
        cm.deparas = {}
        p = C4._plano("REPACAGD")
        v, pend = _valores(cm, p, ID=9, NOME="", CRM="", DATA=D(2021, 6, 1), HORA="0930")
        ag = v.get("agenda_servico")
        self.assertIsNotNone(ag)
        self.assertEqual(ag["nome"], "Agenda não identificada na origem")
        self.assertEqual(str(ag["ativo"]), "0")
        self.assertIn("valor_presumido", pend)
        self.assertIsNotNone(v.get("horario_agenda"))  # o horário também é recriado (a chave vazia não acha horário)

    def test_vazio_ausente_so_onde_declarado(self):
        from sante_conector import mapa
        c = mapa._parse_cond("~NOME>REAGENDA.NOME>NOME?vazio=ausente") if hasattr(mapa, "_parse_cond") else None
        if c is not None:
            self.assertTrue(c.get("vazio_ausente") and c.get("negar"))
        dados = {"REAGENDA": (["NOME", "CRM"], [])}
        cm = C4._mk(dados, {}, chaves={"REAGENDA": ["NOME", "CRM"]})
        p = C4._plano("REPACAGD")
        se = p["opcoes"]["agenda_servico"]["se"]
        self.assertTrue(cm._cond({"NOME": "  "}, se, []))
        sem = dict(se, vazio_ausente=False)
        self.assertFalse(cm._cond({"NOME": "  "}, sem, []))  # sem a marca: como antes (a chave vazia não vale)

    def test_agenda_com_nome_segue_o_nome_derivado(self):
        dados = {"REPACAGD": (["ID"], []), "REAGENDA": (["NOME", "CRM", "duracao_horario_minutos"], []),
                 "REPACAGI": (["NOME", "CRM", "DATA", "HORA", "SITUACAO"], [])}
        cm = C4._mk(dados, {}, chaves={"REAGENDA": ["NOME", "CRM"], "REPACAGI": ["NOME", "CRM", "DATA", "HORA"]})
        cm.deparas = {}
        p = C4._plano("REPACAGD")
        v, _ = _valores(cm, p, ID=9, NOME="CLINICA X", CRM="1", DATA=D(2021, 6, 1), HORA="0930")
        self.assertTrue(v["agenda_servico"]["nome"].startswith("Agenda excluída na origem - "))


class ChecagemSalva(unittest.TestCase):
    def test_salvo_e_pendente_no_de_para(self):
        import csv
        import os
        f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mapa", "declarado", "valores.d",
                         "L6-07.tsv")
        with open(f, encoding="utf-8") as fh:
            r = {x[3]: x[4] for x in csv.reader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)
                 if x[:3] == ["PRSITUACAOCHECAGEM", "NOME", "situacao_checagem.categoria"]}
        self.assertEqual({r.get(n) for n in ("Salvo", "SALVO", "salvo")}, {"pendente"})


if __name__ == "__main__":
    unittest.main()
