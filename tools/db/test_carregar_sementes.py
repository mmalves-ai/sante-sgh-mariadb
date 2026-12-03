"""Testes sem banco da conferência dos CHECKs antes da carga das sementes (C2-023: a semente de situacao_marcacao
falhava no CHECK ck_situacao_marcacao_significado dos clientes sem a migração 05_AGE/93).

uso: python3 -I tools/db/test_carregar_sementes.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import carregar_sementes as cs  # noqa: E402

ANTIGO = ("`significado` in ('aguardando','confirmada','chegou','em_atendimento','realizada','cancelada','falta',"
          "'bloqueada')")
NOVO = ANTIGO[:-1] + ",'nao_informada')"
SEMENTES = [("05_agenda.json", "situacao_marcacao", [
    {"codigo": "aguardando", "significado": "aguardando"},
    {"codigo": "nao_informada_origem", "significado": "nao_informada"},
])]


class Checks(unittest.TestCase):
    def test_lista_do_check(self):
        self.assertEqual(cs.lista_do_check("`acao` in ('leitura','escrita')"), ("acao", {"leitura", "escrita"}))
        self.assertEqual(cs.lista_do_check("(`x` IN ('d''agua'))"), ("x", {"d'agua"}))
        self.assertIsNone(cs.lista_do_check("`cor` is null or `cor` regexp '^#'"))
        self.assertIsNone(cs.lista_do_check("`valida_ate` > `valida_desde`"))

    def test_banco_atras_da_migracao(self):
        erros = cs.fora_do_check([("situacao_marcacao", "ck_situacao_marcacao_significado", ANTIGO)], SEMENTES)
        self.assertEqual(erros, ["05_agenda.json: situacao_marcacao.significado = 'nao_informada' fora do CHECK "
                                 "ck_situacao_marcacao_significado do banco"])

    def test_banco_em_dia(self):
        checks = [("situacao_marcacao", "ck_situacao_marcacao_significado", NOVO),
                  ("situacao_marcacao", "ck_situacao_marcacao_cor", "`cor` is null or `cor` regexp '^#'"),
                  ("outra", "ck_outra", "`significado` in ('x')")]
        self.assertEqual(cs.fora_do_check(checks, SEMENTES), [])

    def test_sementes_reais_cabem_nos_checks_das_migracoes(self):
        # Os CHECKs de lista declarados nas migrações (a última definição de cada nome vale) aceitam as sementes.
        import re
        raiz = Path(__file__).resolve().parents[2] / "db/migracoes"
        ultimo: dict[str, tuple[str, str]] = {}
        padrao = re.compile(r"CONSTRAINT\s+(ck_\w+)\s+CHECK\s*\((\w+\s+IN\s*\([^()]*\))\)", re.I)
        tabela = re.compile(r"(?:CREATE TABLE|ALTER TABLE)\s+(?:IF NOT EXISTS\s+)?`?(\w+)`?", re.I)
        for arq in sorted(raiz.glob("*/*.sql")):
            atual = None
            for linha in arq.read_text(encoding="utf-8").splitlines():
                t = tabela.search(linha)
                if t:
                    atual = t.group(1)
                for nome, clausula in padrao.findall(linha):
                    if atual:
                        ultimo[nome] = (atual, clausula)
        checks = [(t, nome, c) for nome, (t, c) in ultimo.items()]
        erros = cs.fora_do_check(checks, cs.ler_sementes())
        self.assertEqual(erros, [])


if __name__ == "__main__":
    unittest.main()
