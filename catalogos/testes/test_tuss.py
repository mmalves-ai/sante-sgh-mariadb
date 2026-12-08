"""Carregador oficial das terminologias TUSS 18, 19, 20 e 22 (recusas-fase3 S3), o domínio "tipo de tabela" do
carregador tiss e as ocupações de edições anteriores do carregador sigtap, com arquivos sintéticos no formato oficial
(dados falsos). Roda no host: python3 -I -m unittest discover -s catalogos/testes -p 'test_tuss.py'"""
import importlib.util
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

CARREGADORES = Path(__file__).resolve().parents[1] / "carregadores"


def _mod(nome):
    esp = importlib.util.spec_from_file_location(f"carregador_{nome}_teste_tuss", CARREGADORES / f"{nome}.py")
    mod = importlib.util.module_from_spec(esp)
    esp.loader.exec_module(mod)
    return mod


NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
NSR = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def _xlsx(caminho, linhas, titulo=None):
    """Planilha no formato da ANS: aba CAPA e aba de dados, strings compartilhadas, cabeçalho 'Código do Termo'."""
    strings, idx = [], {}

    def s(v):
        if v not in idx:
            idx[v] = len(strings)
            strings.append(v)
        return idx[v]

    def cel(ref, v):
        if v is None:
            return ""
        if isinstance(v, int):
            return f'<c r="{ref}"><v>{v}</v></c>'
        return f'<c r="{ref}" t="s"><v>{s(v)}</v></c>'

    cab = ["Código do Termo", "Termo", "Modelo", "Fabricante", "Data de início de vigência",
           "Data de fim de vigência", "Registro Anvisa"]
    todas = [[titulo]] if titulo else [[None]]
    todas += [[None], cab] + linhas
    rows = []
    for n, ln in enumerate(todas, 1):
        rows.append(f'<row r="{n}">' + "".join(cel(f"{'ABCDEFG'[i]}{n}", v) for i, v in enumerate(ln)) + "</row>")
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {NS} {NSR}><sheets><sheet name="CAPA" sheetId="2" r:id="rId1"/>'
                                      f'<sheet name="Materiais 202609 parte1" sheetId="1" r:id="rId2"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {NS}><sheetData><row r="1">{cel("A1", "Capa")}</row>'
                                               '</sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", f'<worksheet {NS}><sheetData>{"".join(rows)}</sheetData></worksheet>')
        z.writestr("xl/sharedStrings.xml", f'<sst {NS}>' + "".join(f"<si><t>{v}</t></si>" for v in strings) + "</sst>")


class TestTuss(unittest.TestCase):
    def setUp(self):
        self.tuss = _mod("tuss")
        self.dir = tempfile.TemporaryDirectory()
        self.d = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def test_numero_da_tabela_pelo_nome_do_arquivo(self):
        n = self.tuss.numero_tabela
        self.assertEqual(n("TUSS 19 - materiais e OPME - VERSÃO 202609_PARTE_2.xlsx"), "19")
        self.assertEqual(n("TUSS 22 - PROCEDIMENTOS - VERSÃO 202609.xlsx"), "22")
        self.assertIsNone(n("TUSS 64 - Envio de dados.xlsx"))
        self.assertIsNone(n("TUSS - Demais terminologias - VERSÃO 202609.xlsx"))

    def test_partes_juntas_repetido_vale_o_primeiro_e_descricao_completa(self):
        p1 = self.d / "TUSS 19 - materiais - VERSÃO 202609_PARTE_1.xlsx"
        p2 = self.d / "TUSS 19 - materiais - VERSÃO 202609_PARTE_2.xlsx"
        _xlsx(p1, [["70000001", "MATERIAL FALSO A", "MODELO X", "FABRICANTE Y", 42644, None, "123"],
                   ["70000002", "MATERIAL FALSO B", "NÃO SE APLICA", "FABRICANTE Z", 42644, 42000, None],
                   [None, "SEM CODIGO", None, None, None, None, None]])
        _xlsx(p2, [["70000001", "REPETIDO", None, None, 42644, None, None],
                   ["70000003", "MATERIAL FALSO C", None, None, "01/01/2020", "31/12/2020", None]])
        tabelas, avisos = self.tuss.ler([p2, p1])
        self.assertEqual(list(tabelas), ["19"])
        termos = {t[0]: t for t in tabelas["19"]}
        self.assertEqual(len(termos), 3)
        self.assertEqual(termos["70000001"][1], "MATERIAL FALSO A")
        self.assertEqual(termos["70000001"][2], "Modelo: MODELO X; Fabricante: FABRICANTE Y; Registro Anvisa: 123")
        self.assertEqual(termos["70000002"][2], "Fabricante: FABRICANTE Z")  # "não se aplica" fica de fora
        self.assertEqual(termos["70000001"][3], "2016-10-01")
        self.assertIsNone(termos["70000002"][4])  # fim antes do início: sem fim
        self.assertEqual(termos["70000003"][3:], ("2020-01-01", "2020-12-31"))
        texto = " ".join(avisos)
        self.assertIn("1 códigos repetidos", texto)
        self.assertIn("1 linhas sem código", texto)
        self.assertIn("1 termos com fim de vigência antes do início", texto)

    def test_sql_idempotente_preserva_item_do_hospital_e_inativa_o_que_saiu(self):
        termos = [("70000001", "MATERIAL FALSO A", None, "2016-10-01", None),
                  ("70000002", "MATERIAL O'FALSO", "Modelo: M", "2016-10-01", "2020-01-01"),
                  ("70000003", "MATERIAL FALSO C", None, "2016-10-01", "2999-12-31")]
        sql = "\n".join(self.tuss.gerar_sql([("19", iter(termos)), ("22", [])], "202609", "abc"))
        self.assertIn("'tiss_19'", sql)
        self.assertIn("'material_medicamento'", sql)
        self.assertIn("'tiss_22'", sql)
        self.assertIn("'procedimento'", sql)
        self.assertIn("O''FALSO", sql)
        self.assertEqual(sql.count("INSERT INTO termo_terminologia"), 1)  # a 22 sem termos não gera lote vazio
        self.assertIn("total_termos = 3", sql)
        self.assertIn("descricao = IF(item_hospital, descricao, VALUES(descricao))", sql)
        self.assertRegex(sql, r"UPDATE termo_terminologia SET ativo = FALSE.*NOT item_hospital AND ativo AND "
                              r"NOT \(versao_fonte <=> '202609'\)")
        self.assertEqual(sql.count("START TRANSACTION;"), sql.count("COMMIT;"))
        # ativo = sem fim de vigência ou com o fim hoje ou adiante (fim futuro: ainda vigente)
        self.assertIn("(@t, '70000001', 'MATERIAL FALSO A', NULL, @e, TRUE,", sql)
        self.assertIn("(@t, '70000002', 'MATERIAL O''FALSO', 'Modelo: M', @e, FALSE,", sql)
        self.assertIn("(@t, '70000003', 'MATERIAL FALSO C', NULL, @e, TRUE,", sql)

    def test_sem_registro_nada_carrega(self):
        self.tuss.REGISTRO = self.d / "registro.tsv"
        r = self.tuss.carregar("banco_inexistente")
        self.assertEqual(r["termo_terminologia"], 0)
        self.assertIn("não registrada", self.tuss.AVISOS[0])


class TestTissDominioTabela(unittest.TestCase):
    def test_tabelas_proprias_do_dominio_tipo_de_tabela(self):
        tiss = _mod("tiss")
        sql = tiss.gerar_sql({}, "202609", "abc")
        for num in ("00", "90", "98"):
            self.assertIn(f"'tiss_{num}'", sql)
        self.assertEqual(sql.count("INSERT INTO terminologia ("), 3)
        self.assertNotIn("termo_terminologia", sql)
        # o domínio inteiro é 00, 18, 19, 20, 22, 90 e 98: 18 a 22 vêm do tuss
        self.assertEqual(set(tiss.TABELAS_PROPRIAS) | set(_mod("tuss").TABELAS),
                         {"00", "18", "19", "20", "22", "90", "98"})


class TestSigtapHistorico(unittest.TestCase):
    def test_ocupacoes_de_edicao_anterior_so_as_ausentes(self):
        sig = _mod("sigtap")
        with tempfile.TemporaryDirectory() as d:
            def pacote(nome, ocup, uso):
                with zipfile.ZipFile(Path(d) / nome, "w") as z:
                    z.writestr("tb_ocupacao.txt", "\r\n".join(f"{c}{n:<150}" for c, n in ocup).encode("cp1252"))
                    z.writestr("rl_procedimento_ocupacao.txt",
                               "\r\n".join(f"0101010010{c}200801" for c in uso).encode("cp1252"))
                return Path(d) / nome
            velho = pacote("TabelaUnificada_200801.zip", [("999901", "OCUPACAO FALSA ANTIGA"),
                                                          ("999902", "OCUPACAO FALSA VIGENTE"),
                                                          ("999903", "OUTRA FALSA ANTIGA")], ["999901"])
            meio = pacote("TabelaUnificada_201001.zip", [("999903", "OUTRA FALSA NOME NOVO")], [])
            futuro = pacote("TabelaUnificada_203001.zip", [("999904", "DO FUTURO")], [])
            r = sig.ocupacoes_historicas([velho, futuro, meio], {"999902"}, "202611")
        self.assertEqual(r, [("999903", "OUTRA FALSA NOME NOVO", False, "201001"),
                             ("999901", "OCUPACAO FALSA ANTIGA", True, "200801")])

    def test_ocupacao_cbo_sus_com_letra_entra(self):
        """CPE-C3: o CBO-SUS de edição antiga com letra (família de 4 dígitos + letra + dígito, ex.: 2235C1) é oficial
        no pacote histórico e entra como os numéricos; código fora do formato fica fora."""
        sig = _mod("sigtap")
        with tempfile.TemporaryDirectory() as d:
            nome = Path(d) / "TabelaUnificada_200801.zip"
            with zipfile.ZipFile(nome, "w") as z:
                z.writestr("tb_ocupacao.txt", "\r\n".join(f"{c}{n:<150}" for c, n in [
                    ("9999Z1", "OCUPACAO FALSA COM LETRA"), ("99X999", "FORA DO FORMATO")]).encode("cp1252"))
                z.writestr("rl_procedimento_ocupacao.txt", b"")
            r = sig.ocupacoes_historicas([nome], set(), "202611")
        self.assertEqual(r, [("9999Z1", "OCUPACAO FALSA COM LETRA", False, "200801")])

    def test_procedimentos_revogados_so_os_ausentes_mais_novo_primeiro(self):
        """CPE-C: procedimento revogado em uso (equivalência da CIHA) vem do pacote histórico mais novo que o tem;
        o que está no vigente, o sem nome e o de pacote mais novo que o vigente ficam fora."""
        sig = _mod("sigtap")
        with tempfile.TemporaryDirectory() as d:
            def pacote(nome, procs):
                linhas = [f"{c}{n:<250}2I99999999000099999999{'':>40}" for c, n in procs]
                with zipfile.ZipFile(Path(d) / nome, "w") as z:
                    z.writestr("tb_procedimento.txt", "\r\n".join(linhas).encode("cp1252"))
                return Path(d) / nome
            velho = pacote("TabelaUnificada_200801.zip", [("0999999991", "PROC FALSO ANTIGO"),
                                                          ("0999999992", "PROC FALSO VIGENTE"),
                                                          ("0999999993", "OUTRO NOME VELHO"),
                                                          ("0999999995", "")])
            meio = pacote("TabelaUnificada_201605_v1605180923.zip", [("0999999993", "OUTRO NOME NOVO")])
            futuro = pacote("TabelaUnificada_203001.zip", [("0999999994", "DO FUTURO")])
            r = sig.procedimentos_historicos([velho, futuro, meio], {"0999999992"}, "202611")
        self.assertEqual([(x["proc"], x["nome"], x["sexo"], x["cplx"], x["idmax"], hc, seg) for x, hc, seg in r],
                         [("0999999993", "OUTRO NOME NOVO", "I", "2", "9999", "200801", None),  # CPE-C5: início no mais antigo
                          ("0999999991", "PROC FALSO ANTIGO", "I", "2", "9999", "200801", "201605")])
        # revisão CPE-C2: a vigência do revogado termina na véspera do pacote histórico seguinte que já não o traz
        self.assertEqual(sig.vespera("201605"), "2016-04-30")
        self.assertEqual(sig.vespera("202301"), "2022-12-31")


if __name__ == "__main__":
    unittest.main()
