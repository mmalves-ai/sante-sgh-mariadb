"""C3 (F4 liberação, 2026-11-22): a inscrição no conselho (TBCBOPRO) não gravou nenhuma linha pelo mapa. A coluna
NOT NULL inscricao_conselho.profissional_id vem do profissional pela referência encadeada
`ref:TBCBOPRO>ID_TBPROFIS>TBPROFIS`, mas o ciclo (TBCBOPRO, TBFORNEC, TBPROFIS, TBUNIDAD) estava quebrado em
TBCBOPRO>TBPROFIS: a inscrição vinha ANTES do profissional (ordem 54 contra 798). Sem poder adiar (a coluna é NOT NULL,
fora das duas fases), toda linha dava pai_inexistente e depois 1048, com cascata no credenciamento, na lotação e na
especialidade do profissional. Não era o fork: com 1 ou N gravadores o pai simplesmente não estava carregado.

Causa corrigida no mapa (quebra invertida para TBPROFIS>TBCBOPRO em declarado/ciclos.tsv, pedido L5-04) e as
arestas que faltavam para referências por passos (declarado/dependencias.tsv). Este teste reproduz a causa com um mapa
sintético (ordem e ondas dos gravadores) e guarda a invariante no mapa real: toda referência a uma tabela que carrega
DEPOIS precisa ser adiável (duas fases) e o destino aceitar NULL; senão a linha daria pai_inexistente sempre."""
import re
import unittest
from pathlib import Path

from sante_conector import carga_mapa, mapa, paralelo


def _tab(t, ordem, chave="ID"):
    return {"tabela": t, "tabelas_destino": t.lower(), "ordem": str(ordem), "chave": chave}


def _col(t, coluna, destino, via=""):
    return {"tabela": t, "coluna": coluna, "destino": destino, "via": via, "regra": "", "depara": ""}


def _mapa_sintetico(quebra):
    """Inscrição (INSC) e profissional (PROF) em ciclo: INSC.ID_PROF (NOT NULL no destino, pela encadeada pela própria
    linha) e PROF.ID_INSC_RESP (sem coluna declarada). Ordem pelo mapa.ordenar com a quebra dada."""
    arestas = {("INSC", "PROF"), ("PROF", "INSC")}
    ordem, ciclos = mapa.ordenar(["INSC", "PROF"], arestas, {quebra}, lambda n: (0, n))
    assert not ciclos
    m = {"tabelas": [_tab(t, i) for i, t in enumerate(ordem, 1)],
         "deps": [{"tabela": f, "depende_de": p, "quebra": "duas_fases" if (f, p) == quebra else ""}
                  for f, p in sorted(arestas)],
         "colunas": [],
         "colunas_decl": [_col("INSC", "ID", "insc.profissional_id", "ref:INSC>ID_PROF>PROF"),
                          _col("INSC", "COD", "insc.numero"), _col("PROF", "NOME", "prof.nome")]}
    return m


_DDL = {"insc": {"create": "CREATE TABLE insc (\n  id BIGINT NOT NULL,\n  profissional_id BIGINT NOT NULL,\n"
                           "  numero VARCHAR(20) NULL\n);", "alter": []}}


def _pai_da_coluna(c, p):
    """(pai, adia) da referência da coluna, em todas as formas que gravam o id (ou uma coluna) do DESTINO do pai: simples
    `ref:T` (também na coluna especial `#item`/`#item2`/`#item@X` com a regra da referência), encadeada `ref:A>B>C`,
    alternativa `ref:T.K`, composta `ref:T(C1,C2)` e `ref:T.(K1,K2)=(C1,C2)`, pelo secundário `ref:T/<destino>` e a
    cópia de coluna `ref:T@coluna`. Os passos do meio e a encadeada terminada em COLUNA leem a ORIGEM (nada a
    esperar); o último passo de tabela lê o de-para/destino do pai. None: a coluna não referencia pai."""
    ps = c.get("passos")
    if ps:
        if "tabela" not in ps[-1]:
            return None
        return ps[-1]["tabela"], carga_mapa._passos_em_duas_fases(c, p)
    if c.get("regra") == "chave_origem" and c.get("referencia"):
        if carga_mapa._especial(c["coluna"]):  # a especial nunca é adiada (fase 2 só da coluna comum)
            return c["referencia"], False
        return c["referencia"], c["referencia"] in p["duas_fases"]
    return None


def _literais(c, p, dt):
    """Valores que a coluna grava: o literal `=x`/`=~x`, os do de-para `valores`, os rótulos do `desdobrar` (`#rotulo`);
    None quando vem da origem (desconhecido antes da carga)."""
    n = c["coluna"]
    if n.startswith("=~"):
        return {n[2:]}
    if n.startswith("="):
        return {n[1:]}
    if c.get("depara") == "valores" and c.get("valores"):
        return {v for v in c["valores"].values() if v not in (None, "")}
    if n == "#rotulo":
        return {r for _, r in ((p.get("opcoes") or {}).get(dt) or {}).get("desdobrar") or ()} or None
    return None


def _produtores(plano):
    """{(destino, coluna): [(tabela da origem, literais ou None)]}."""
    prod = {}
    for p in plano:
        for dt, cs in p["colunas"].items():
            for c in cs:
                prod.setdefault((dt, c["destino"]), []).append((p["tabela"], _literais(c, p, dt)))
    return prod


def _buscas_no_destino(c, p, dt):
    """[(forma, tabela do destino, [(coluna, valores ou None)])]: buscas por código no DESTINO, que só acham o que já foi
    gravado: `cod:T.c` e `cod:T.(c1,c2)=(v1,v2)` (literal `=x` ou o valor da coluna), `cod_depois:T.fk` (pelo id
    achado) e o `@cod:T.c` das condições (`se:`, `pendencia_se:`, `redundante_se:`, `lixo_se:`)."""
    out, lit = [], _literais(c, p, dt)
    k = c.get("cod")
    if k:
        if len(k) == 3:
            out.append(("cod", k[0], [(col, {v[1:]} if v.startswith("=") else lit) for col, v in zip(k[1], k[2])]))
        else:
            out.append(("cod", k[0], [(k[1], lit)]))
    if c.get("cod_depois") and len(c["cod_depois"]) == 2:
        out.append(("cod_depois", c["cod_depois"][0], [(c["cod_depois"][1], None)]))
    conds = [c.get("se"), c.get("pendencia_se")] + list(c.get("redundante_se") or ()) + list(c.get("lixo_se") or ())
    for cd in conds:
        if cd and cd.get("cod"):
            out.append(("@cod", cd["cod"][0], [(cd["cod"][1], None)]))
    return out


def _conds_da_tabela(p):
    """Condições da tabela inteira e do destino (`so_se:`, `destino_se:`, `aplicar_em` com `se:`)."""
    out = list(p.get("filtros") or ())
    for o in (p.get("opcoes") or {}).values():
        out.append(o.get("se"))
        out.append((o.get("aplicar_em") or {}).get("se"))
    return [x for x in out if x]


def _semeados(raiz):
    """{tabela: {textos entre aspas dos INSERT do modelo}}: o catálogo que as migrações já semeiam (o `cod:` o acha
    antes de qualquer tabela da origem)."""
    out = {}
    for arq in sorted(Path(raiz, "db/migracoes").rglob("*.sql")):
        for m in re.finditer(r"INSERT\s+(?:IGNORE\s+)?INTO\s+`?(\w+)`?(.*?);\s*$", arq.read_text(errors="replace"), re.S | re.M | re.I):
            out.setdefault(m.group(1), set()).update(re.findall(r"'((?:[^'\\]|\\.)*)'", m.group(2)))
    return out


def _refs_para_depois(plano, ddl, semeados=None):
    """[(tabela, destino.coluna, pai, motivo)]: referência a pai que carrega depois. Motivos:
    - `pai_inexistente`: a carga não pode adiar (fora das duas fases), em qualquer forma da referência;
    - `duas_fases_em_not_null`: adia para coluna NOT NULL (o INSERT sem ela é recusado);
    - `codigo_inexistente_destino`: `cod:`/`cod_depois:`/`@cod:` procura no destino uma linha que uma tabela de
      ordem POSTERIOR grava (o literal procurado só por ela, sem semente no modelo; ou o valor da origem);
    - `sem_ref_depois`: `destino_se_sem_ref:T(..)` decide pela existência do pai T ainda não carregado."""
    pos = {p["tabela"]: i for i, p in enumerate(plano)}
    prod = _produtores(plano)
    sem = semeados or {}
    ruins = []
    for p in plano:
        t, aqui = p["tabela"], pos[p["tabela"]]
        for dt, cs in p["colunas"].items():
            for c in cs:
                alvo = "%s.%s" % (dt, c["destino"])
                r = _pai_da_coluna(c, p)
                if r and r[0] != t and r[0] in pos and pos[r[0]] > aqui:
                    pai, adia = r
                    if not adia:
                        ruins.append((t, alvo, pai, "pai_inexistente"))
                    elif _not_null(ddl, dt, c["destino"]):
                        ruins.append((t, alvo, pai, "duas_fases_em_not_null"))
                buscas = _buscas_no_destino(c, p, dt)
                for cd in _conds_da_tabela(p):
                    if cd.get("cod") and cd.get("coluna") == c["coluna"]:
                        buscas.append(("@cod", cd["cod"][0], [(cd["cod"][1], None)]))
                for _, tab, pares in buscas:
                    for u in _produtor_depois(tab, pares, prod, pos, t, sem):
                        ruins.append((t, alvo, u, "codigo_inexistente_destino"))
        for dt, o in (p.get("opcoes") or {}).items():
            sr = (o.get("se_sem_ref") or {}).get("passos")
            if sr and sr[0].get("tabela") in pos and sr[0]["tabela"] != t and pos[sr[0]["tabela"]] > aqui:
                ruins.append((t, dt, sr[0]["tabela"], "sem_ref_depois"))
    return sorted(set(ruins))


def _pais_lidos(plano, semeados=None):
    """{(filho, frozenset(pais))}: a carga do filho LÊ o que um dos pais gravou, e com N gravadores um deles precisa
    terminar numa onda anterior. Referência em todas as formas (sem a fase 2) e `destino_se_sem_ref:`: o próprio pai.
    `cod:`/`cod_depois:`/`@cod:` pelo valor da origem: cada tabela que grava a coluna pela origem. Pelo literal: uma
    das que gravam o literal (nenhuma se o filho o grava ou o modelo o semeia)."""
    prod, sem, pares = _produtores(plano), semeados or {}, set()
    for p in plano:
        t = p["tabela"]
        for dt, cs in p["colunas"].items():
            for c in cs:
                r = _pai_da_coluna(c, p)
                if r and r[0] != t and not r[1]:
                    pares.add((t, frozenset([r[0]])))
                for _, tab, bs in _buscas_no_destino(c, p, dt):
                    for col, vals in bs:
                        quem = prod.get((tab, col), ())
                        if vals is None:
                            pares |= {(t, frozenset([u])) for u, lit in quem if u != t and lit is None}
                            continue
                        for v in vals:
                            gr = {u for u, lit in quem if lit and v in lit}
                            if gr and t not in gr and v not in sem.get(tab, ()):
                                pares.add((t, frozenset(gr)))
        for o in (p.get("opcoes") or {}).values():
            sr = (o.get("se_sem_ref") or {}).get("passos")
            if sr and sr[0].get("tabela") and sr[0]["tabela"] != t:
                pares.add((t, frozenset([sr[0]["tabela"]])))
    return pares


def _produtor_depois(tab, pares, prod, pos, t, sem):
    """Tabelas de ordem posterior a `t` que gravam a linha que a busca (tab, [(coluna, valores)]) procura no destino.
    Valor da origem (None): toda tabela posterior que grava a coluna pela origem. Literais: cada um precisa de uma
    tabela que o grave até `t` (inclusive) ou da semente do modelo; senão, as posteriores que o gravam."""
    aqui = pos[t]
    escritas = {}  # tabela -> [(coluna, literais)]
    for col, _ in pares:
        for u, lit in prod.get((tab, col), ()):
            escritas.setdefault(u, {}).setdefault(col, []).append(lit)
    ruins = set()
    for col, vals in pares:
        if vals is None:
            ruins |= {u for u, cols in escritas.items() if u != t and pos[u] > aqui
                      and all(any(x is None for x in cols.get(cc, [])) for cc, _ in pares)}
            continue
        for v in vals:
            if v in sem.get(tab, ()):
                continue
            grava = {u for u, cols in escritas.items() if any(x and v in x for x in cols.get(col, []))}
            if not any(pos[u] <= aqui for u in grava):
                ruins |= grava
    return sorted(ruins)


def _not_null(ddl, tabela, coluna):
    x = (ddl or {}).get(tabela)
    if not x:
        return False
    ultima = None
    for txt in [x["create"]] + x["alter"]:
        for m in re.finditer(r"(?:^|\b(?:ADD|MODIFY) COLUMN (?:IF NOT EXISTS )?)\s*`?%s`?\s+\w+[^\n]*" % re.escape(coluna),
                             txt, re.M):
            ultima = m.group(0)
    return bool(ultima) and "NOT NULL" in ultima.upper()


class Sintetico(unittest.TestCase):
    def test_quebra_antiga_poe_o_filho_antes_do_pai(self):
        """A causa: quebrada no filho (INSC>PROF), a inscrição vem antes e a encadeada NOT NULL não acha o pai, com
        1 gravador (ordem do plano) e com N (ondas)."""
        m = _mapa_sintetico(("INSC", "PROF"))
        plano = carga_mapa.planejar(m, {"INSC", "PROF"}, excluir=frozenset())
        self.assertEqual([p["tabela"] for p in plano], ["INSC", "PROF"])
        # a encadeada termina em PROF, que está nas duas fases de INSC, mas a coluna é NOT NULL: a carga não adia
        # (pode_adiar pela nulidade do destino) e procura o pai já gravado, que não existe
        self.assertEqual(_refs_para_depois(plano, _DDL), [("INSC", "insc.profissional_id", "PROF", "duas_fases_em_not_null")])
        ond = paralelo.ondas(plano, m)
        self.assertEqual(ond, [[0], [1]])  # N gravadores: INSC numa onda antes do PROF

    def test_quebra_invertida_carrega_o_pai_antes(self):
        m = _mapa_sintetico(("PROF", "INSC"))
        plano = carga_mapa.planejar(m, {"INSC", "PROF"}, excluir=frozenset())
        self.assertEqual([p["tabela"] for p in plano], ["PROF", "INSC"])
        self.assertEqual(_refs_para_depois(plano, _DDL), [])
        ond = paralelo.ondas(plano, m)
        w = {plano[i]["tabela"]: k for k, o in enumerate(ond) for i in o}
        self.assertLess(w["PROF"], w["INSC"])  # gravadores: o profissional termina numa onda anterior

    def test_not_null_pelo_ddl(self):
        ddl = {"insc": dict(_DDL["insc"], alter=[])}
        self.assertTrue(_not_null(ddl, "insc", "profissional_id"))
        self.assertFalse(_not_null(ddl, "insc", "numero"))
        ddl["insc"]["alter"].append("ALTER TABLE insc MODIFY COLUMN profissional_id BIGINT NULL;")
        self.assertFalse(_not_null(ddl, "insc", "profissional_id"))


def _plano_formas(coluna, destino, via, extra=(), opcoes_p=""):
    """Filho FILHO (ordem 1) com uma coluna declarada pela forma dada e o pai PAI (ordem 2, depois), sem aresta."""
    m = {"tabelas": [_tab("FILHO", 1), _tab("PAI", 2)], "deps": [], "colunas": [],
         "colunas_decl": [_col("FILHO", "NOME", "filho.nome"), _col("FILHO", coluna, destino, via), *extra,
                          _col("PAI", "COD", "pai.codigo", opcoes_p), _col("PAI", "NOME", "pai.nome")]}
    return carga_mapa.planejar(m, {"FILHO", "PAI"}, excluir=frozenset())


class Formas(unittest.TestCase):
    """T3 (2026-11-28): o verificador cobre TODAS as formas de referência do mapa, não só a simples e os passos."""
    ESPERA = [
        ("simples", "ID_PAI", "filho.pai_id", "ref:PAI", "pai_inexistente"),
        ("encadeada A>B>C", "ID_X", "filho.pai_id", "ref:XX>ID_PAI>PAI", "pai_inexistente"),
        ("alternativa", "COD_PAI", "filho.pai_id", "ref:PAI.COD", "pai_inexistente"),
        ("composta", "A", "filho.pai_id", "ref:PAI(A,B)", "pai_inexistente"),
        ("alternativa composta", "A", "filho.pai_id", "ref:PAI.(COD,NOME)=(A,B)", "pai_inexistente"),
        ("secundário", "ID_PAI", "filho.pai_id", "ref:PAI/pai_sec", "pai_inexistente"),
        ("cópia de coluna", "ID_PAI", "filho.pai_codigo", "ref:PAI@codigo", "pai_inexistente"),
        ("#item", "#item", "filho.pai_id", "ref:PAI", "pai_inexistente"),
        ("cod: pelo valor", "COD_PAI", "filho.pai_id", "cod:pai.codigo", "codigo_inexistente_destino"),
        ("cod: composto", "COD_PAI", "filho.pai_id", "cod:pai.(codigo,nome)=(valor,=x)", "codigo_inexistente_destino"),
        ("@cod: na condição", "COD_PAI", "filho.pai_cod", "se:COD_PAI@cod:pai.codigo", "codigo_inexistente_destino"),
    ]

    def test_cada_forma_com_o_pai_depois(self):
        for nome, col, dest, via, motivo in self.ESPERA:
            with self.subTest(nome):
                extra = [_col("FILHO", "ITEM", "filho.pai_id", "desdobrar:ID_PAI=um")] if col == "#item" else []
                plano = _plano_formas(col, dest, via, extra)
                self.assertEqual([p["tabela"] for p in plano], ["FILHO", "PAI"])
                ruins = _refs_para_depois(plano, {})
                self.assertIn(("FILHO", dest, "PAI", motivo), ruins, ruins)
                self.assertIn(("FILHO", frozenset(["PAI"])), _pais_lidos(plano))

    def test_encadeada_terminada_em_coluna_le_so_a_origem(self):
        self.assertEqual(_refs_para_depois(_plano_formas("ID_PAI", "filho.nome2", "ref:PAI>NOME"), {}), [])

    def test_cod_literal_semeado_ou_gravado_pelo_proprio_filho(self):
        plano = _plano_formas("=k", "filho.pai_id", "cod:pai.codigo", opcoes_p="")
        self.assertEqual(_refs_para_depois(plano, {}), [])  # o PAI grava COD da origem, nunca o literal `k`
        m = {"tabelas": [_tab("FILHO", 1), _tab("PAI", 2)], "deps": [], "colunas": [],
             "colunas_decl": [_col("FILHO", "=k", "filho.pai_id", "cod:pai.codigo"), _col("FILHO", "NOME", "filho.nome"),
                              _col("PAI", "=k", "pai.codigo"), _col("PAI", "NOME", "pai.nome")]}
        plano = carga_mapa.planejar(m, {"FILHO", "PAI"}, excluir=frozenset())
        self.assertEqual(_refs_para_depois(plano, {}), [("FILHO", "filho.pai_id", "PAI", "codigo_inexistente_destino")])
        self.assertEqual(_refs_para_depois(plano, {}, {"pai": {"k"}}), [])  # semeado pelo modelo
        m["colunas_decl"].append(_col("FILHO", "=k", "pai.codigo"))
        plano = carga_mapa.planejar(m, {"FILHO", "PAI"}, excluir=frozenset())
        self.assertEqual(_refs_para_depois(plano, {}), [])  # o próprio filho grava (adota) o literal

    def test_destino_se_sem_ref(self):
        plano = _plano_formas("A", "filho_sec.nome", "filho_sec;destino_se_sem_ref:PAI(A,B)")
        self.assertIn(("FILHO", "filho_sec", "PAI", "sem_ref_depois"), _refs_para_depois(plano, {}))

    def test_semeados_do_modelo(self):
        self.assertIn("internacao", self.__class__._sem().get("tipo_conta", set()))

    @staticmethod
    def _sem():
        raiz = Path("/app") if Path("/app/db/migracoes").is_dir() else mapa.RAIZ
        return _semeados(raiz)


class MapaReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = mapa.carregar_execucao()
        cls.plano = carga_mapa.planejar(cls.m, {r["tabela"] for r in cls.m["tabelas"]})
        # No container o modelo está em /app/db/migracoes (mapa.RAIZ resolve para "/", sem DDL): sem a raiz certa o
        # DDL vinha vazio, a checagem de NOT NULL falhava e a invariante das referências passava sem olhar nada.
        raiz = Path("/app") if Path("/app/db/migracoes").is_dir() else mapa.RAIZ
        cls.ddl = mapa.ler_ddl(raiz)
        cls.semeados = _semeados(raiz)

    def test_ddl_do_modelo_lido(self):
        self.assertIn("inscricao_conselho", self.ddl)
        self.assertGreater(len(self.ddl), 100)

    def test_profissional_antes_da_inscricao_e_dos_filhos(self):
        pos = {p["tabela"]: i for i, p in enumerate(self.plano)}
        for t in ("TBCBOPRO", "TBCBOPRO_TBCONVEN", "TBCBOPRO_TBUNIDAD", "TBMEDESP"):
            self.assertLess(pos["TBPROFIS"], pos[t], t)
        self.assertLess(pos["TBCBOPRO"], pos["TBCBOPRO_TBCONVEN"])
        insc = {c["destino"]: c for c in self.plano[pos["TBCBOPRO"]]["colunas"]["inscricao_conselho"]}
        self.assertFalse(carga_mapa._passos_em_duas_fases(insc["profissional_id"], self.plano[pos["TBCBOPRO"]]))
        self.assertTrue(_not_null(self.ddl, "inscricao_conselho", "profissional_id"))

    def test_ondas_dos_gravadores(self):
        ond = paralelo.ondas(self.plano, self.m)
        w = {self.plano[i]["tabela"]: k for k, o in enumerate(ond) for i in o}
        for t in ("TBCBOPRO", "TBCBOPRO_TBCONVEN", "TBCBOPRO_TBUNIDAD", "TBMEDESP"):
            self.assertLess(w["TBPROFIS"], w[t], t)

    def test_pai_numa_onda_anterior_em_todas_as_formas(self):
        """N gravadores: o pai lido pelo filho (qualquer forma, também o `cod:`) termina numa onda anterior."""
        ond = paralelo.ondas(self.plano, self.m)
        w = {self.plano[i]["tabela"]: k for k, o in enumerate(ond) for i in o}
        ruins = sorted((f, sorted(ps)) for f, ps in _pais_lidos(self.plano, self.semeados)
                       if f in w and any(x in w for x in ps) and not any(x in w and w[x] < w[f] for x in ps))
        self.assertEqual(ruins, [])

    def test_nenhuma_referencia_a_pai_que_carrega_depois(self):
        self.assertEqual(_refs_para_depois(self.plano, self.ddl, self.semeados), [])


if __name__ == "__main__":
    unittest.main()
