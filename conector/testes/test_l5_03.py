"""Fatia L5-03 (cadastros e administração): declarações planejadas, regras das colunas, descartes e coerência da imagem
sintética. Sem banco; só valores inventados. A carga e a conciliação rodam em `conector.sh conferir-fatia L5-03`."""
import csv
import datetime
import random
import unittest

from sante_conector import carga_mapa, mapa, sentinela
from sante_conector.sintetica_d import l5_03

TABELAS = {"TBOID", "TBTPMINISTCER", "TBTPACAOAUDIT", "TBALERTA"} | set(l5_03.TABELAS)
DESCARTES = {"TBTPPERM_RICADPAC": "mecanismo_do_produto"}  # com prova (provas.tsv, r5)
NA_IMAGEM = TABELAS | set(l5_03.CADEIA) | set(DESCARTES)  # r5: TBTPPERM_RICADPAC na imagem para a prova rodar


class Plano(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapa = mapa.carregar_execucao()
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(cls.mapa, NA_IMAGEM)}

    def cols(self, t, dt):
        return {c["destino"]: c for c in self.plano[t]["colunas"][dt]}

    def test_todas_as_tabelas_da_fatia_carregam(self):
        self.assertTrue(TABELAS <= set(self.plano), sorted(TABELAS - set(self.plano)))

    def test_destinos(self):
        d = {t: self.plano[t]["destinos"] for t in TABELAS}
        self.assertEqual(d["TBUSUCPL"], ["usuario_vinculo_profissional"])
        self.assertEqual(d["TBUSERCON"], d["TBUSERS_TBCONVEN"])
        self.assertEqual(d["CCCADCIR_EXCLUSAO"], ["registro_excluido"])
        self.assertEqual(d["TBLANTRILHASGH"], ["evento_auditoria_registro"])

    def test_descartes_com_causa_de_produto(self):
        with open(mapa.DIR_PACOTE / "declarado" / "sem_carga.tsv", encoding="utf-8") as f:
            sc = {r["tabela"]: r for r in csv.DictReader(f, delimiter="\t")}
        for t, causa in DESCARTES.items():
            self.assertEqual((sc[t]["situacao"], sc[t]["causa"]), ("descarte", causa))
            self.assertNotIn(t, self.mapa_decl())

    def mapa_decl(self):
        return {c["tabela"] for c in self.mapa["colunas_decl"]}

    def test_login_pela_chave_do_usuario(self):
        for t, col in [("TBUNIUSE", "usuario_unidade"), ("TBUSERCON", "usuario_fonte_pagadora"),
                       ("TBUSERS_TBPAPEL", "usuario_papel_seguranca"), ("TBLOCAL_TBUSERS", "usuario_local_atendimento"),
                       ("TBCABTRILHA", "evento_auditoria"), ("TBUSUCPL", "usuario_vinculo_profissional")]:
            refs = [c["referencia"] for c in self.plano[t]["colunas"][col] if c["destino"] == "usuario_id"]
            self.assertEqual(refs[0], "TBUSERS", t)
        # recusas-fase3: na trilha, o autor de reserva é o usuário do papel logado (concorrente, na ordem declarada)
        refs = [c["referencia"] for c in self.plano["TBCABTRILHA"]["colunas"]["evento_auditoria"]
                if c["destino"] == "usuario_id"]
        self.assertEqual(refs, ["TBUSERS", "TBUSERS_TBPAPEL>USUARIO>TBUSERS"])

    def test_adocao_sem_duplicar(self):
        self.assertEqual(self.plano["TBUSERS_TBCONVEN"]["opcoes"]["usuario_fonte_pagadora"]["adotar"],
                         ["usuario_id", "fonte_pagadora_id"])
        self.assertEqual(self.plano["TBUSERSCOMPL"]["opcoes"]["preferencia_usuario"]["adotar"], ["usuario_id"])
        # mesmo usuário e papel em outra ocupação: consolidado por adoção, nunca recusado pelo UNIQUE
        self.assertEqual(self.plano["TBUSERS_TBPAPEL"]["opcoes"]["usuario_papel_seguranca"]["adotar"],
                         ["usuario_id", "papel_seguranca_id"])

    def test_presuncoes_marcadas(self):
        for t, dt, dc in [("PRJUSTIF_IMP_EXPORTACAO", "exportacao_documento", "tipo_operacao"),
                          ("PRJUSTIF_IMP_EXPORTACAO", "exportacao_documento", "formato"),
                          ("TBLANTRILHASGH", "evento_auditoria_registro", "operacao"),
                          ("CCCADCIR_EXCLUSAO", "registro_excluido", "justificativa"),
                          ("SIPACAGD_EXCLUSAO", "registro_excluido", "justificativa")]:
            self.assertTrue(self.cols(t, dt)[dc]["coluna"].startswith("=~"), (t, dc))

    def test_documento_exportado_tipo_e_id(self):
        e = self.cols("PRJUSTIF_IMP_EXPORTACAO", "exportacao_documento")
        self.assertEqual(e["entidade_id"]["coluna"], "ID_TABELA")
        self.assertTrue(e["entidade"]["coluna"].startswith("#codigo_derivado:ID_PRTPASSINATURA:"))
        self.assertTrue({"ID_TABELA", "ID_PRTPASSINATURA"} <= set(self.plano["PRJUSTIF_IMP_EXPORTACAO"]["retrato"]))
        self.assertEqual(carga_mapa.codigo_derivado("2", 64, "doc_anterior_tipo_"),
                         ("doc_anterior_tipo_2", False))

    def test_cadeias(self):
        c = self.cols("TBUSERS_TBPAPEL", "usuario_papel_seguranca")["ocupacao_cbo_id"]
        self.assertEqual((c["depara"], [p.get("tabela") or p.get("coluna") for p in c["passos"]]),
                         ("cbo", ["TBCBOPRO", "ID_TBCBOSUS", "TBCBOSUS", "COD"]))
        # recusas-fase2 P1a: login e autor pelo profissional da inscrição (encadeada pela chave), não pelo cadastro
        # complementar (que dava pai_ambiguo com a mesma inscrição em duas empresas)
        e = self.cols("PRJUSTIF_IMP_EXPORTACAO", "exportacao_documento")
        self.assertEqual(e["usuario_id"]["passos"],
                         [{"tabela": "TBCBOPRO", "modo": "chave", "arg": None}, {"coluna": "ID_TBPROFIS"},
                          {"tabela": "TBPROFIS", "modo": "chave", "arg": None}, {"coluna": "ID_TBUSERS"},
                          {"tabela": "TBUSERS", "modo": "chave", "arg": None}])
        self.assertEqual(e["profissional_id"]["passos"], e["usuario_id"]["passos"][:3])
        self.assertEqual(self.cols("TBCABTRILHA", "evento_auditoria")["paciente_id"]["passos"][-1]["tabela"], "RICADPAC")
        self.assertEqual(self.cols("TBUSUCPL", "usuario_vinculo_profissional")["profissional_id"]["passos"][-1]["tabela"],
                         "TBPROFIS")

    def test_sequencia_por_pai(self):
        for t, dt in [("TBALERTA_TBOPCOES_TBEVENTOS", "alerta_gatilho"), ("TBLANTRALERTA", "evento_auditoria_alerta"),
                      ("TBLANTRILHASGH", "evento_auditoria_registro")]:
            self.assertTrue(self.cols(t, dt)["sequencia"]["coluna"].startswith("#seq:ID_TB"), t)

    def test_alerta_sexo_repeticao_e_faixa(self):
        a = self.cols("TBALERTA", "regra_alerta")
        self.assertEqual(a["sexo_aplicavel"]["valores"], {"F": "feminino", "M": "masculino"})
        self.assertEqual(a["repeticao"]["coluna"], "=~sempre")
        self.assertEqual(a["idade_maxima_anos"]["regra"], "inteiro_zero_nulo")
        self.assertEqual(a["mensagem"]["regra"], "texto_resumo:1000")

    def test_papel_inativo_termina_na_carga(self):
        v = self.cols("TBUSERS_TBPAPEL", "usuario_papel_seguranca")["vigencia_fim"]["valores"]
        self.assertEqual((v.get("0"), v.get("1")), ("@data_carga", ""))

    def test_segredo_e_indicadores_nunca_lidos(self):
        lidas = set(self.plano["TBUSUCPL"]["lidas"])
        self.assertFalse({"SENHA_SEC", "SENHA_CAN_NF"} & lidas)
        self.assertEqual(lidas, {"EMPRESA", "USUARIO", "ID_TBCBOPRO"})

    def test_tipo_acao_auditavel_uma_so_alimentadora(self):
        outras = sorted({c["tabela"] for c in self.mapa["colunas_decl"]
                         if (c.get("destino") or "").startswith("tipo_acao_auditavel.")} - {"TBTPACAOAUDIT"})
        self.assertEqual(outras, [], "combinar o espaço de código de tipo_acao_auditavel (L5-03.json)")


class Regras(unittest.TestCase):
    def test_conversoes_da_fatia(self):
        a = sentinela.aplicar
        self.assertEqual(a("texto_nome", "  Alerta   nove ".encode("cp1252")), ("Alerta nove", None))
        self.assertEqual(a("texto", b"  Atributo\r\ncom quebra  "), ("Atributo\r\ncom quebra", None))
        self.assertEqual(a("booleano_sn", "X"), (None, "valor_fora_do_dominio"))
        self.assertEqual(a("data", datetime.date(1899, 12, 30)), (None, "data_sentinela"))
        self.assertEqual(a("inteiro_zero_nulo", 0), (None, None))
        self.assertEqual(a("texto_resumo:1000", ("palavra " * 150).encode("cp1252"))[1], "texto_resumido")


class Sintetica(unittest.TestCase):
    def test_esperado_coerente_com_as_linhas(self):
        cont = {}
        esp = l5_03.linhas(random.Random(1), lambda t, v: cont.__setitem__(t, cont.get(t, 0) + 1))
        self.assertEqual(set(esp), TABELAS)
        for t, e in esp.items():
            # R9: pai_pendente em coluna anulável é aviso numa linha gravada (`pai_pendente_gravado`), não recusa
            recusas = sum(n for k, n in e["pendencias"].items() if k.startswith(("restricao_destino_", "pai_pendente")))
            recusas -= e.get("pai_pendente_gravado", 0)
            self.assertEqual(cont[t], e["gravados"] + recusas, t)

    def test_ddl_da_fatia_e_das_cadeias(self):
        criadas = {l.split()[2] for l in l5_03.DDL.splitlines() if l.startswith("CREATE TABLE")}
        self.assertEqual(criadas, NA_IMAGEM | {"TBCBOSUS", "TBCONSPROF"})  # X-provas: conselho do OID (só origem)

    def test_dados_falsos(self):
        vals = []
        l5_03.linhas(random.Random(1), lambda t, v: vals.extend(x for x in v if isinstance(x, str)))
        logins = {x for x in vals if x.startswith("USR.")}
        self.assertTrue(logins <= {l5_03.A, l5_03.B, l5_03.C, l5_03.D, l5_03.Z})



class ContinuidadeR5(unittest.TestCase):
    """ADR 0007 (17): o histórico de senhas entra com o resumo importado; o tipo do OID vem pelo nome do tipo."""
    def test_historico_senha_e_tipo_oid(self):
        m = mapa.carregar_execucao()
        d = {c["coluna"]: c for c in m["colunas_decl"] if c["tabela"] == "TBHISTSENHA" and c["destino"]}
        self.assertEqual(d["#senha_hash:SENHA:sha1"]["destino"], "historico_senha.hash_senha")
        todas = [c for c in m["colunas_decl"] if c["tabela"] == "TBHISTSENHA"]
        senha = [c for c in todas if c["coluna"] == "SENHA"]
        self.assertEqual([c["destino"] for c in senha], [""])  # lida, nunca numa coluna comum (não vacuo)
        retr = [c["coluna"] for c in todas if c["coluna"].startswith("#retrato")]
        self.assertTrue(retr and all("SENHA" not in r.split(":", 1)[1].split(",") and "*" not in r for r in retr))
        alg = [c for c in todas if c["destino"] == "historico_senha.algoritmo"]
        self.assertEqual([c["coluna"] for c in alg], ["=sha1_sal_externo", "=sha1"])
        self.assertIn("se:SALT", alg[0]["via"])
        o = [c for c in m["colunas_decl"] if c["tabela"] == "TBOID" and c["destino"] == "oid_icp.tipo_oid"]
        self.assertEqual([c["coluna"] for c in o], ["ID_TBTIPOOID", "=~outro"])
        self.assertIn("TBTPPERM_RICADPAC", {p["tabela"] for p in m["provas"]})


class TipoOidProvaLigadaAoDepara(unittest.TestCase):
    """X-provas (TBTIPOOID): a prova da lista só vale se cada rótulo do SQL tiver a sua linha no de-para da L5-03 com o
    mesmo valor do domínio; sem isso a prova fica verde e os OIDs entram como 'outro'. E o conselho do OID entra."""
    def test_cada_rotulo_da_prova_tem_par_no_depara(self):
        import re
        m = mapa.carregar_execucao()
        sql = {p["tabela"]: p for p in m["provas"]}["TBTIPOOID"]["sql"]
        pares = re.findall(r"SELECT\s+(\d+)\s+AS id,\s*'([^']*)'\s+AS rotulo,\s*'([^']*)'\s+AS dominio", sql)
        self.assertEqual([int(i) for i, _, _ in pares], list(range(1, 11)))
        dep = {}
        for v in m["valores"]:
            if (v["tabela"], v["coluna"], v["destino"]) == ("TBOID", "ID_TBTIPOOID", "oid_icp.tipo_oid"):
                dep.setdefault(v["valor_origem"], set()).add(v["valor_destino"])
        for _, rotulo, dominio in pares:
            self.assertEqual(dep.get(rotulo), {dominio}, rotulo)
        # os rótulos que o produto sabe classificar não podem cair em 'outro'
        self.assertEqual(sum(1 for _, _, d in pares if d != "outro"), 6)

    def test_conselho_do_oid_pelo_catalogo_oficial(self):
        m = mapa.carregar_execucao()
        c = [c for c in m["colunas_decl"] if c["tabela"] == "TBOID" and c["destino"] == "oid_icp.conselho_classe_id"]
        self.assertEqual([(x["coluna"], x["via"]) for x in c], [("ID_TBCONSPROF", "ref:TBCONSPROF>COD_CONSELHO_PROF")])
        plano = {p["tabela"]: p for p in carga_mapa.planejar(m, NA_IMAGEM | {"TBCONSPROF"})}
        self.assertIn("conselho_classe_id", {x["destino"] for x in plano["TBOID"]["colunas"]["oid_icp"]})


if __name__ == "__main__":
    unittest.main()
