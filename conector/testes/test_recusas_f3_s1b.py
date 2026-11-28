"""Recusas da carga, fase 3 (lote S1b, 28/11/2026): mecanismos do motor, com dados falsos e sem banco.
- condição `~sem_pai` (o pai da encadeada não existe na origem);
- `destino_se_sem_ref:` (secundário só quando a referência composta não acha o pai) e `exige:` (secundário sem a
  coluna exigida não grava, com `secundario_sem_pai`);
- `por_pai` sem pai: concorrente seguinte da mesma coluna decide; coluna anulável grava um item nulo;
- conflito de declaração: a mesma coluna concorrente do `por_pai` é aceita;
- semente do espelho com duas fontes no mesmo catálogo (edição comum: uma gravação, contagem = soma);
- município pela base de CEP da origem (CEP com mais de um código fica fora);
- local de estoque de migração por estabelecimento (só contagens)."""
import datetime
import unittest

from sante_conector import carga, carga_mapa, mapa, publicar_modelos, semente_espelho


def _cm(pai=None):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c._origem_pai = {("TBPAI", "MARCA"): pai or {}}
    return c


class SemPai(unittest.TestCase):
    def test_analisa_so_com_encadeada(self):
        cd = mapa.condicao("TAB>TBPAI>MARCA=~sem_pai")
        self.assertEqual(cd["valores"], ["~sem_pai"])
        self.assertIsNone(mapa.condicao("TAB=~sem_pai"))

    def test_casa_so_o_pai_inexistente(self):
        cd, pend = mapa.condicao("TAB>TBPAI>MARCA=~sem_pai"), []
        c = _cm({"1": "X", "2": None})
        self.assertTrue(c._cond({"TAB": 9}, cd, pend))   # sem pai na origem: casa, sem pendência
        self.assertFalse(c._cond({"TAB": 1}, cd, pend))  # pai achado: só pelos valores comuns
        self.assertFalse(c._cond({"TAB": 2}, cd, pend))  # pai achado com a coluna nula: não casa
        self.assertEqual(pend, [])
        cd2 = mapa.condicao("TAB>TBPAI>MARCA=X,~sem_pai")
        self.assertTrue(c._cond({"TAB": 1}, cd2, pend))
        self.assertTrue(c._cond({"TAB": 9}, cd2, pend))


class OpcoesDestino(unittest.TestCase):
    def test_se_sem_ref_e_exige(self):
        o = mapa.opcoes_destino([
            {"destino": "quarto.codigo", "via": "quarto;antes;destino_se_sem_ref:TBQ(BLOCO,QUARTO);adotar:codigo"},
            {"destino": "item.doc_id", "via": "item;exige:doc_id"}])
        self.assertEqual(o["quarto"]["se_sem_ref"]["passos"][0]["arg"], ["BLOCO", "QUARTO"])
        self.assertEqual(o["item"]["exige"], ["doc_id"])
        ruim = mapa.opcoes_destino([{"destino": "quarto.codigo", "via": "destino_se_sem_ref:TBQ"}])
        self.assertIn("invalida", ruim["quarto"]["se_sem_ref"])

    def test_sem_ref_pela_chave_composta(self):
        c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        c.existente = {"TBQ": {"1|101": (5, None, None, None, None), "1|102": (None, None, None, "x", "alta")}}
        spec = mapa.opcoes_destino([{"destino": "q.c", "via": "destino_se_sem_ref:TBQ(BLOCO,QUARTO)"}])["q"][
            "se_sem_ref"]
        self.assertFalse(c._sem_ref({"BLOCO": 1, "QUARTO": 101}, spec))  # pai gravado
        self.assertFalse(c._sem_ref({"BLOCO": 1, "QUARTO": 102}, spec))  # pai recusado: existe na origem
        self.assertTrue(c._sem_ref({"BLOCO": 1, "QUARTO": 999}, spec))   # quarto que não existe na origem
        self.assertFalse(c._sem_ref({"BLOCO": None, "QUARTO": None}, spec))

    def test_conflito_aceita_concorrente_do_por_pai(self):
        base = {"tabela": "T", "coluna": "PERG", "destino": "opc.campo_id", "_arquivo": "a.tsv"}
        self.assertEqual(mapa.conflitos_declarados([dict(base, via="ref:P.X;por_pai"), dict(base, via="ref:Q")]),
                         [])
        self.assertTrue(mapa.conflitos_declarados([dict(base, via="ref:P"), dict(base, via="ref:Q")]))

    def test_conflito_so_uma_concorrente_do_por_pai(self):
        base = {"tabela": "T", "coluna": "PERG", "destino": "opc.campo_id", "_arquivo": "a.tsv"}
        erros = mapa.conflitos_declarados([dict(base, via="ref:P.X;por_pai"), dict(base, via="ref:Q"),
                                           dict(base, via="ref:R")])
        self.assertEqual(len(erros), 1)
        self.assertIn("coluna declarada duas vezes", erros[0])


def _valores_cm(info, por_pai, conv):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c._info = lambda dt: info
    c._por_pai = por_pai
    c._converter = conv
    return c


class ValoresPorPaiEExige(unittest.TestCase):
    P = {"tabela": "T", "destinos": ["opc"], "opcoes": {"opc": {"por_pai": True}},
         "colunas": {"opc": [{"coluna": "PERG", "destino": "campo_id", "por_pai": True},
                             {"coluna": "PERG", "destino": "campo_id"},
                             {"coluna": "COD", "destino": "codigo"}]}}
    INFO = {"campo_id": (False, "bigint", None, False, None), "codigo": (True, "int", None, False, None)}

    def test_sem_pai_vai_ao_concorrente(self):
        c = _valores_cm(self.INFO, lambda *a: (None, ("pai_inexistente", "media")),
                        lambda t, ch, p, l, col, raw, pend, **k: (42 if col["coluna"] == "PERG" else 7, None, None))
        vals, _, pend, recusa, _ = c._valores(self.P, {"PERG": 1, "COD": 7}, "1")
        self.assertIsNone(recusa)
        self.assertEqual(vals["opc"], [("", {"campo_id": 42, "codigo": 7})])
        self.assertIn(("pai_inexistente", "media"), pend)

    def test_com_pai_o_concorrente_nao_e_avaliado(self):
        vistos = []

        def conv(t, ch, p, l, col, raw, pend, **k):
            vistos.append(col["coluna"])
            return 7, None, None
        c = _valores_cm(self.INFO, lambda *a: ([("10", [5]), ("11", [6])], None), conv)
        vals, _, pend, recusa, _ = c._valores(self.P, {"PERG": 1, "COD": 7}, "1")
        self.assertIsNone(recusa)
        self.assertEqual([v["campo_id"] for _, v in vals["opc"]], [5, 6])
        self.assertEqual(vistos, ["COD"])

    def test_sem_pai_coluna_anulavel_grava_nulo(self):
        p = {"tabela": "T", "destinos": ["map"], "opcoes": {"map": {"por_pai": True}},
             "colunas": {"map": [{"coluna": "ID", "destino": "entidade_id", "por_pai": True},
                                 {"coluna": "COD", "destino": "codigo"}]}}
        info = {"entidade_id": (True, "bigint", None, False, None), "codigo": (True, "int", None, False, None)}
        c = _valores_cm(info, lambda *a: (None, ("pai_inexistente", "media")), lambda *a, **k: (7, None, None))
        vals, _, pend, recusa, _ = c._valores(p, {"ID": 1, "COD": 7}, "1")
        self.assertIsNone(recusa)
        self.assertEqual(vals["map"], [(carga_mapa.POR_PAI_SEM_PAI, {"entidade_id": None, "codigo": 7})])
        self.assertEqual(pend, [("pai_inexistente", "baixa")])

    def test_sem_pai_sem_concorrente_e_nao_anulavel_recusa(self):
        p = {"tabela": "T", "destinos": ["opc"], "opcoes": {"opc": {"por_pai": True}},
             "colunas": {"opc": [{"coluna": "PERG", "destino": "campo_id", "por_pai": True}]}}
        c = _valores_cm(self.INFO, lambda *a: (None, ("pai_inexistente", "media")), lambda *a, **k: (7, None, None))
        self.assertEqual(c._valores(p, {"PERG": 1}, "1")[3], ("pai_inexistente", "media"))

    def test_exige_sem_a_coluna_nao_grava(self):
        p = {"tabela": "T", "destinos": ["mov", "item"], "opcoes": {"item": {"exige": ["doc_id"]}},
             "colunas": {"mov": [{"coluna": "Q", "destino": "qtd"}],
                         "item": [{"coluna": "DOC", "destino": "doc_id"}, {"coluna": "SEQ", "destino": "seq"}]}}
        info = {"qtd": (True, "int", None, False, None), "doc_id": (False, "bigint", None, False, None),
                "seq": (True, "int", None, False, None)}

        def conv(t, ch, p_, l, col, raw, pend, **k):
            if col["coluna"] == "DOC":
                pend.append(("pai_inexistente", "media"))
                return l["DOC"], None, None
            return 3, None, None
        c = _valores_cm(info, None, conv)
        vals, _, pend, recusa, _ = c._valores(p, {"Q": 1, "DOC": None, "SEQ": 1}, "1")
        self.assertIsNone(recusa)
        self.assertEqual(vals["item"], [])
        self.assertEqual(len(vals["mov"]), 1)
        self.assertEqual(pend, [("secundario_sem_pai", "media")])
        vals, _, pend, _, _ = c._valores(p, {"Q": 1, "DOC": 9, "SEQ": 1}, "1")
        self.assertEqual(vals["item"], [("", {"doc_id": 9, "seq": 3})])


class _Lt:
    def __init__(self, tabs):
        self.tabs = tabs

    def tabelas(self):
        return list(self.tabs)

    def colunas(self, t):
        return [{"nome": n} for n in self.tabs[t][0]]

    def ler_tudo(self, t, colunas=None):
        nomes, linhas = self.tabs[t]
        idx = [nomes.index(c) for c in colunas]
        return list(colunas), iter([[r[i] for i in idx] for r in linhas])


class _Inval(Exception):
    pass


class _Lic:
    FONTES = {"brasindice": ("matmed", "Exemplo")}
    LAYOUTS = {"matmed": {"obrigatorias": ["codigo"], "opcionais": ["descricao", "preco_maximo_consumidor",
                                                                 "preco_fabrica", "tipo_produto"]}}
    LinhaInvalida = _Inval

    def __init__(self):
        self.gravadas = []

        def norm(r):
            if not r["codigo"]:
                raise _Inval("codigo_ausente")
            return dict(r, _chave=r["codigo"])
        self.NORMALIZAR = {"matmed": norm}
        self.GERAR = {"matmed": self._gerar}

    def _gerar(self, cat, nome, ed, vig, _a, validas, _b):
        self.gravadas.append((ed, len(validas)))
        return "SQL", None

    @staticmethod
    def blocos(cmds):
        return cmds


class _Cur:
    def __init__(self, lic):
        self.lic, self.r = lic, []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        if "information_schema.tables" in sql:
            self.r = [(t,) for t in semente_espelho.CLIENTE_MATMED]
        elif sql.startswith("SELECT COUNT(*) FROM preco_referencia_matmed"):
            self.r = [(sum(n for e, n in self.lic.gravadas if e == args[1]),)]
        elif sql.startswith("SELECT MIN("):
            self.r = [(None,)]
        else:
            self.r = []

    def fetchone(self):
        return self.r[0] if self.r else None

    def fetchall(self):
        return self.r

    def nextset(self):
        return False


class _Cx:
    def __init__(self, lic):
        self.lic = lic

    def cursor(self):
        return _Cur(self.lic)

    def commit(self):
        pass


class SementeDuasFontes(unittest.TestCase):
    def test_edicao_comum_uma_gravacao_contagem_soma(self):
        decl = {"brasindice": {"fontes": [
            {"tabela": "TA", "campos": {"codigo": "COD", "#edicao": "DATA", "#vigencia": "DATA"}},
            {"tabela": "TB", "campos": {"codigo": "COD", "preco_maximo_consumidor": "VALOR", "#edicao": "DATA",
                                        "#vigencia": "DATA"}}]}}
        d1, d2 = datetime.date(2024, 1, 1), datetime.date(2024, 2, 1)
        lt = _Lt({"TA": (["COD", "DATA"], [["A1", d1], ["A2", d1]]),
                  "TB": (["COD", "VALOR", "DATA"], [["B1", 1, d1], ["B2", 2, d2], [None, 3, d2]])})
        lic = _Lic()
        res = semente_espelho.semear(lt, _Cx(lic), decl=decl, lic=lic)
        self.assertEqual(sorted(lic.gravadas), [("2024-01-01", 3), ("2024-02-01", 1)])
        self.assertEqual(res["brasindice"]["2024-01-01"]["validas"], 3)
        self.assertTrue(res["brasindice"]["2024-01-01"]["conferido"])
        self.assertEqual(res["brasindice"]["2024-02-01"]["recusadas"], {"codigo_ausente": 1})

    def test_declaracao_agrupa_fontes(self):
        decl = semente_espelho.ler_declaracao()
        self.assertEqual([f["tabela"] for f in decl["brasindice"]["fontes"]], ["TBVLRMEM", "FCREFUND"])
        self.assertEqual([f["tabela"] for f in decl["simpro"]["fontes"]], ["TBVLRMEM", "FCREFUND"])
        self.assertEqual(decl["brasindice"]["tabela"], "TBVLRMEM")  # a primeira fonte segue como antes
        self.assertEqual(semente_espelho.erros_declaracao({"brasindice": decl["brasindice"]}, _Lic()), [])
        self.assertEqual(semente_espelho.fontes({"tabela": "X", "campos": {"codigo": "A"}}),
                         [{"tabela": "X", "campos": {"codigo": "A"}}])


class CepDaBaseDaOrigem(unittest.TestCase):
    def test_so_os_pedidos_e_sem_ambiguidade(self):
        c = carga.Carga.__new__(carga.Carga)
        c.lt = _Lt({"TBSUSCEP": (["CEP", "IBGE"], [["01001000", 355030], ["01001000", 355030], ["2002000", 330455],
                                                    ["03003000", 355030], ["03003000", 350950], ["04004000", None]])})
        r = c._cep_base_origem({"01001000", "02002000", "03003000", "04004000"})
        self.assertEqual(r, {"01001000": "355030", "02002000": "330455"})
        self.assertEqual(c._cep_base_origem(set()), {})
        c.lt = _Lt({})
        self.assertEqual(c._cep_base_origem({"01001000"}), {})

    def test_municipio_pelo_codigo_de_seis(self):
        self.assertEqual(carga.municipio_ibge("355030", {"3550308": 9}, {"355030": 9}), 9)
        self.assertEqual(carga.MUNICIPIO_PELA_BASE_CEP, "municipio_pelo_cep_da_base_do_hospital")


class ResolverEnderecos(unittest.TestCase):
    """Integração do CEP da base da origem em _resolver_enderecos (dados falsos; gravação e registro simulados)."""

    @staticmethod
    def _l(cep):
        return {"CEP": cep, "IBGE": None, "ENDERECO": "Rua Falsa", "NUMERO": 1, "COMPL": None, "BAIRRO": "Centro"}

    def _carga(self, base_cep, por_cep, por_faixa):
        c = carga.Carga.__new__(carga.Carga)
        c.municipio, c.municipio6 = {"3550308": 9, "3304557": 7}, {"355030": 9, "330455": 7}
        c._evidencia_cep = lambda: (por_cep, por_faixa)
        c._cep_base_origem = lambda ceps: {k: v for k, v in base_cep.items() if k in ceps}
        c.gravados, c.pend, c.recusas, c.notas, c.origem = [], [], [], [], {}
        c._gravar_endereco = lambda chave, l, pfid, h, cep, mun, ibge, sub: (
            c.gravados.append((chave, cep, mun, ibge)), sub("endereco", "endereco_pessoa", 1, (cep, ibge)))
        c._pendencia = lambda t, k, regra, grav: c.pend.append((k, regra, grav))
        c._linha_nova = lambda t, k, ent, h, fazer: fazer()
        c._recusar = lambda t, k, ent, h, regra, grav: c.recusas.append((k, regra, grav))
        c._registrar = lambda *a: None
        c._anotar_pessoa = lambda pfid, notas: c.notas.append((pfid, len(notas)))
        c._commit = lambda: None
        return c

    def test_base_da_origem_vence_a_evidencia(self):
        c = self._carga({"01001000": "355030"}, {"01001000": 7}, {"01001": 7})
        c._enderecos_adiados = [("P1", self._l("01001000"), 11, b"h")]
        c._resolver_enderecos()
        self.assertEqual(c.gravados, [("P1", "01001000", 9, "355030")])
        self.assertEqual(c.pend, [("P1/endereco", carga.MUNICIPIO_PELA_BASE_CEP, "baixa")])
        self.assertEqual(c.recusas, [])

    def test_sem_base_segue_cep_depois_faixa_depois_nota(self):
        c = self._carga({}, {"02002000": 7}, {"03003": 9})
        c._enderecos_adiados = [("P2", self._l("02002000"), 12, b"h"), ("P3", self._l("03003999"), 13, b"h"),
                                ("P4", self._l("04004000"), 14, b"h")]
        c._resolver_enderecos()
        self.assertEqual([(g[0], g[2]) for g in c.gravados], [("P2", 7), ("P3", 9)])
        self.assertEqual([p[1] for p in c.pend], ["municipio_estimado_pelo_cep",
                                                  "municipio_estimado_pela_faixa_do_cep"])
        self.assertEqual(c.recusas, [("P4/endereco", "endereco_sem_cep_ou_municipio", "media")])
        self.assertEqual(c.notas, [(14, 1)])

    def test_codigo_da_base_sem_municipio_no_catalogo_segue_a_evidencia(self):
        c = self._carga({"05005000": "999999"}, {"05005000": 7}, {})
        c._enderecos_adiados = [("P5", self._l("05005000"), 15, b"h")]
        c._resolver_enderecos()
        self.assertEqual([(g[2], g[3]) for g in c.gravados], [(7, "")])
        self.assertEqual([p[1] for p in c.pend], ["municipio_estimado_pelo_cep"])


class _CurLocal:
    def __init__(self, st):
        self.st, self.r = st, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args=()):
        if "information_schema" in sql:
            self.r = [(1,)]
        elif "origem <> 'migracao'" in sql:
            self.r = [(self.st["ocupado"],)]
        elif sql.startswith("SELECT e.id"):
            self.r = [(e,) for e in self.st["estab"] if e not in self.st["com_local"]]
        elif sql.startswith("INSERT INTO local_estoque"):
            self.st["com_local"].add(args[0])
            self.r = []

    def fetchall(self):
        return self.r


class _CxLocal:
    def __init__(self, st):
        self.st = st

    def cursor(self):
        return _CurLocal(self.st)

    def commit(self):
        pass

    def rollback(self):
        pass


class LocalMigracao(unittest.TestCase):
    def test_um_por_estabelecimento_idempotente(self):
        st = {"estab": [1, 2], "com_local": set(), "ocupado": 0}
        self.assertEqual(publicar_modelos.garantir_local_migracao(_CxLocal(st)), {"locais_criados": 2})
        self.assertEqual(publicar_modelos.garantir_local_migracao(_CxLocal(st)), {"locais_criados": 0})

    def test_codigo_de_outra_origem_falha(self):
        st = {"estab": [1], "com_local": set(), "ocupado": 1}
        with self.assertRaises(publicar_modelos.LocalMigracaoOcupado):
            publicar_modelos.garantir_local_migracao(_CxLocal(st))


if __name__ == "__main__":
    unittest.main()
