"""S9-RA/S9-AC: comportamento do SQL gerado por tools/obra/reparo_s9a_avisos_ausencia.py, rodado num SQLite em memória
(dialeto traduzido: crase do banco, alias do UPDATE, <=> e UTC_TIMESTAMP). Prova que só reabre o aviso cuja tabela
nenhuma execução releu depois da resolvedora e que a ocorrência posterior é casada sem o detalhe, como o resolvedor."""
import importlib.util
import os
import re
import sqlite3
import unittest

_P = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "obra", "reparo_s9a_avisos_ausencia.py")
_spec = importlib.util.spec_from_file_location("reparo_s9a", _P)
reparo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reparo)


def _sqlite(sql):
    sql = sql.replace("`ctl`.", "").replace("<=>", "IS").replace("UTC_TIMESTAMP(3)", "'agora'")
    sql = sql.replace("UPDATE pendencia p SET", "UPDATE pendencia AS p SET")
    cab, resto = sql.split(" WHERE ", 1)
    return re.sub(r"\bp\.(\w+)=", r"\1=", cab) + " WHERE " + resto


class ReparoAvisosAusencia(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(
            "CREATE TABLE pendencia (id INTEGER PRIMARY KEY, execucao_id INT, tabela_origem TEXT, chave_original TEXT,"
            " regra TEXT, detalhe TEXT, gravidade TEXT, situacao TEXT, resolvida_execucao_id INT, amostra INT,"
            " alterado_em TEXT, versao INT DEFAULT 0);"
            "CREATE TABLE conector_tabela_concluida (execucao_id INT, tabela_origem TEXT, origem TEXT);")

    def _pend(self, i, ex, tab, regra="valor_fora_do_dominio", det="d1", sit="resolvida", res=53, grav="media"):
        self.db.execute("INSERT INTO pendencia (id, execucao_id, tabela_origem, chave_original, regra, detalhe,"
                        " gravidade, situacao, resolvida_execucao_id) VALUES (?,?,?,?,?,?,?,?,?)",
                        (i, ex, tab, "k%d" % i, regra, det, grav, sit, res))

    def _rodar(self, excluir=()):
        sql = "\n".join(l for l in reparo.gerar("ctl", ["53"], {"agregada_baixa"}, excluir).splitlines()
                        if not l.startswith("--"))
        cmds = [c for c in sql.split(";") if c.strip()]
        self.assertEqual(len(cmds), 1)
        for cmd in cmds:
            self.db.execute(_sqlite(cmd.strip()))
        return dict(self.db.execute("SELECT id, situacao FROM pendencia"))

    def test_so_reabre_sem_releitura_posterior_e_casa_sem_detalhe(self):
        self._pend(1, 48, "A")                      # nada releu A depois: reabre
        self._pend(2, 48, "B")                      # exec 70 carregou B depois e o aviso não voltou: fica resolvida
        self._pend(3, 48, "C")                      # 53 carregou C: a resolução valeu
        self._pend(4, 48, "D")                      # há ocorrência posterior com detalhe diferente: fica resolvida
        self.db.execute("INSERT INTO pendencia (id, execucao_id, tabela_origem, chave_original, regra, detalhe,"
                        " gravidade, situacao) VALUES (5, 60, 'D', 'k4', 'valor_fora_do_dominio', 'd2', 'media',"
                        " 'aberta')")
        self._pend(6, 48, "E", regra="agregada_baixa", grav="baixa")   # agregada baixa (decisão 65): fica
        self.db.executemany("INSERT INTO conector_tabela_concluida VALUES (?,?,?)",
                            [(70, "B", "carregada"), (53, "C", "carregada"), (40, "A", "carregada"),
                             (71, "A", "pulada")])
        sit = self._rodar()
        self.assertEqual(sit, {1: "aberta", 2: "resolvida", 3: "resolvida", 4: "resolvida", 5: "aberta",
                               6: "resolvida"})
        self.assertEqual(self._rodar(), sit)        # idempotente

    def test_regra_que_passou_a_agregada_nao_reabre(self):
        """S9-A2C: o aviso antigo 'media' por linha de quantidade/velocidade/volume não informados (agora baixos e
        agregados, carga_mapa.GRAVIDADE_PSN) não se reabre como média por linha; as outras regras da tabela, sim."""
        from sante_conector import carga, carga_mapa
        for i, r in enumerate(sorted(carga_mapa.GRAVIDADE_PSN), 1):
            self._pend(i, 48, "PRVELOCINFUSAO", regra=r)            # media, por linha, resolvida pela 53 parcial
        self._pend(9, 48, "PRVELOCINFUSAO")                          # valor_fora_do_dominio: reabre
        sql = reparo.gerar("ctl", ["53"], carga.AGREGADAS, carga_mapa.GRAVIDADE_PSN)
        for cmd in [c for c in "\n".join(l for l in sql.splitlines() if not l.startswith("--")).split(";")
                    if c.strip()]:
            self.db.execute(_sqlite(cmd.strip()))
        self.assertEqual(dict(self.db.execute("SELECT id, situacao FROM pendencia")),
                         {1: "resolvida", 2: "resolvida", 3: "resolvida", 9: "aberta"})
        # sem a exclusão (o reparo anterior), as três se reabririam: o teste prova a exclusão
        self.db.execute("UPDATE pendencia SET situacao='resolvida', resolvida_execucao_id=53")
        self.assertEqual(set(self._rodar().values()), {"aberta"})


if __name__ == "__main__":
    unittest.main()
