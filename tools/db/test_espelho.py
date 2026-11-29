"""Testes do espelho sem banco (revisor do G3, 29/11/2026): sementes das migrações e a recusa da FK para a semente.

uso: python3 -I tools/db/test_espelho.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import espelho  # noqa: E402

MIG = {
    "01_A/01_tabelas.sql": """
-- INSERT INTO comentada_linha (codigo) VALUES ('x');
/* INSERT INTO comentada_bloco (codigo) VALUES ('x'); */
# INSERT INTO comentada_cerquilha VALUES (1);
CREATE TEMPORARY TABLE conferencia (n INT);
INSERT INTO conferencia (n) VALUES (0);
INSERT INTO situacao (codigo, descricao) VALUES ('a', 'texto com -- e ; e /* dentro'), ('b', 'it''s');
INSERT INTO correcao_dados (paciente_id, valor) SELECT p.id, 1 FROM paciente p WHERE p.ativo;
""",
    "01_A/02_chaves.sql": """
INSERT INTO opcao (situacao_id, valor) SELECT s.id, x.v FROM situacao s JOIN (SELECT 'a' AS c, 1 AS v) x ON x.c = s.codigo;
INSERT IGNORE INTO tributo (codigo) SELECT 'IRRF' FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM tributo WHERE codigo = 'IRRF');
INSERT INTO inicio (marco) SELECT IFNULL(MAX(id), 0) FROM trilha HAVING NOT EXISTS (SELECT 1 FROM inicio);
INSERT INTO sequencia (estab_id, prox) SELECT e.id, COALESCE((SELECT MAX(n) FROM laudo l), 0) + 1 FROM estabelecimento e;
""",
}


class Sementes(unittest.TestCase):
    def test_so_insercao_que_deixa_linha_no_banco_novo(self):
        with tempfile.TemporaryDirectory() as d:
            for nome, texto in MIG.items():
                (Path(d) / "db/migracoes" / nome).parent.mkdir(parents=True, exist_ok=True)
                (Path(d) / "db/migracoes" / nome).write_text(texto, encoding="utf-8")
            self.assertEqual(espelho.tabelas_semeadas_por_migracao(Path(d)), {"situacao", "opcao", "tributo", "inicio"})

    def test_sem_comentarios_preserva_texto_entre_aspas(self):
        self.assertEqual(espelho.sem_comentarios("a -- x\nb 'c -- d' /* e */ f # g\n").split(), ["a", "b", "'c", "--",
                                                                                                  "d'", "f"])


class FkParaSemente(unittest.TestCase):
    def test_aplicar_recusa_tabela_copiada_com_fk_para_semente(self):
        respostas = {"select tabela from tabela_espelho order by id": [["item"], ["situacao"]],
                     "select tabela from tabela_espelho where catalogo='migracoes'": [["situacao"]]}
        orig = (espelho.existe, espelho.consulta, espelho._fks)
        espelho.existe = lambda b: True
        espelho.consulta = lambda b, t: respostas.get(t, [["item"], ["situacao"]])
        espelho._fks = lambda b: [("item", "situacao_id", "situacao", "id")]
        try:
            with self.assertRaises(SystemExit) as cm:
                espelho.aplicar("cliente_x", "espelho_x")
            self.assertIn("item.situacao_id -> situacao", str(cm.exception))
        finally:
            espelho.existe, espelho.consulta, espelho._fks = orig


if __name__ == "__main__":
    unittest.main()
