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

    def test_toda_migracao_do_cliente_e_aplicada(self):
        # O "criar novo cliente" aplica só */*_tabelas.sql e */*_chaves.sql: outro nome seria pulado sem aviso.
        raiz = Path(__file__).resolve().parents[2] / "db/migracoes"
        fora = [str(a.relative_to(raiz)) for a in raiz.rglob("*.sql")
                if not a.name.endswith(("_tabelas.sql", "_chaves.sql")) or a.parent.parent != raiz]
        self.assertEqual(fora, [])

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


    def test_c1099_codigos_esus_da_demografia(self):
        # C1-099 (decisão 113): códigos do LEDI e-SUS APS 8.7.5; sem código onde o e-SUS não tem; a situação de convívio
        # usa o código próprio, e a migração 99zv_c1099 preenche os bancos existentes com os mesmos valores.
        import re
        sem = {t: l for _, t, l in cs.ler_sementes()}
        ori = {l["codigo"]: l.get("codigo_esus") for l in sem["orientacao_sexual_declarada"]}
        self.assertEqual(ori, {"heterossexual": "148", "bissexual": "154", "gay": "196", "lesbica": "197",
                               "assexual": "198", "pansexual": "199", "outra": "155", "nao_declarado": None})
        ide = {l["codigo"]: l.get("codigo_esus") for l in sem["identidade_de_genero"]}
        self.assertEqual(ide, {"homem_transgenero": "149", "mulher_transgenero": "150", "travesti": "156",
                               "homem_cisgenero": "200", "mulher_cisgenero": "201", "nao_binario": "203",
                               "outra": "151", "nao_informada": None})
        fam = sem["situacao_convivio_familiar"]
        self.assertEqual(cs.chave("situacao_convivio_familiar"), "codigo")
        self.assertFalse(any("codigo_esus" in l for l in fam))
        self.assertTrue(all(re.fullmatch(r"[a-z][a-z0-9_]*", l["codigo"]) for l in fam))
        mig = (Path(__file__).resolve().parents[2]
               / "db/migracoes/03_CAD/99zv_c1099_codigos_esus_demografia_tabelas.sql").read_text(encoding="utf-8")
        blocos = {}
        for m in re.finditer(r"UPDATE (\w+)(.*?);", mig, re.S):
            mapa = dict(re.findall(r"WHEN '([^']+)' THEN '([^']+)'", m.group(2)))
            if mapa:  # o UPDATE que anula o código antigo da situação de convívio não tem mapa
                blocos[m.group(1)] = mapa
        self.assertEqual(blocos["situacao_convivio_familiar"], {l["descricao"]: l["codigo"] for l in fam})
        for tabela, mapa in (("orientacao_sexual_declarada", ori), ("identidade_de_genero", ide)):
            self.assertEqual(blocos[tabela], {c: e for c, e in mapa.items() if e is not None})

if __name__ == "__main__":
    unittest.main()
