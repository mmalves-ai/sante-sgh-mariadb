"""Rodada J (J-2b, decisão 118 do dono): os materiais (PRITENSGERAL) e as características da dieta (PRCARACTLAN) do item
de PROTOCOLO (o pai desviado a protocolo_prescricao_item pela J-2) gravam no componente do item de protocolo
(protocolo_prescricao_item_componente), ligados ao id do item de protocolo; o filho do item de PRESCRIÇÃO segue no
destino de antes; o filho de pai recusado segue pai_pendente. Decisão 119: o item de protocolo vindo de procedimento
fica com o tipo 'procedimento'. Linhas SINTÉTICAS (valores inventados, nenhum dado real), pelo motor (CargaMapa).
J-2c (revisão, decisão 122): o `senao_destino` só vai ao bloco na tabela da lista CONECTOR_SENAO_BLOCO_TABELAS (padrão
vazio) e com destino adotado; com banco (só no container): bloco = linha a linha para a PRITENSGERAL desviada, a
característica pelo desvio REAL da PRPRESCDIETA liga ao item de protocolo, e a migração aplicada duas vezes.
"""
import os
import unittest

from sante_conector import carga_mapa, mapa

PROT = "protocolo_prescricao_item"
COMP = "protocolo_prescricao_item_componente"
FILHOS = {"PRITENSGERAL": ("prescricao_item_material", "prescricao_item_id", "PRLANGERAL", "ID_PRLANGERAL"),
          "PRCARACTLAN": ("prescricao_item_dieta_caracteristica", "prescricao_item_dieta_id", "PRPRESCDIETA",
                          "ID_PRPRESCDIETA")}
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _arq(rel):
    """Caminho de `rel` (relativo à raiz do repositório) no host ou no container do conector, que monta conector/ em
    /app e db/migracoes em /app/db/migracoes (I-1: sem isso o teste dava FileNotFoundError no container)."""
    p = os.path.join(RAIZ, rel)
    if os.path.exists(p):
        return p
    return os.path.join("/app", rel[len("conector/"):] if rel.startswith("conector/") else rel)


def _plano():
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(FILHOS) | {"PRPRESCMED"})}


class _Prop:
    def gravidade_pai(self, *a):
        return "media"


class _Motor(carga_mapa.CargaMapa):
    """Sem banco: o de-para (`existente`) e o desvio vêm prontos."""

    def __init__(self, existente, desvio):  # noqa: D401
        self.existente, self._desvio, self._cod, self.prop = existente, desvio, {}, _Prop()

    def _todas(self, *a, **k):
        raise AssertionError("sem banco")


def _pend(regra, dt=None, dc=None, dest=None):
    x = carga_mapa._PendCol((regra, "baixa" if regra == "pai_desviado" else "media"))
    x.col, x.dest, x.det, x.val = ((dt, dc) if dt else None), dest, None, None
    return x


class ComponenteDoItemDeProtocolo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()

    def test_declarado(self):
        for t, (dt, dc, ref, _) in FILHOS.items():
            p = self.plano[t]
            self.assertEqual(p["destinos"][0], dt, t)                       # o principal de antes
            self.assertEqual(p["opcoes"][dt]["senao_destino"], {"destino": COMP, "coluna": dc}, t)
            liga = [c for c in p["colunas"][COMP] if c["destino"] == "protocolo_prescricao_item_id"]
            self.assertEqual([(c["referencia"], c["pai_em"]) for c in liga], [(ref, PROT)], t)
        self.assertIn("unidade_prescricao", carga_mapa._usados_pelo(self.plano["PRITENSGERAL"], COMP))
        self.assertEqual(carga_mapa._usados_pelo(self.plano["PRPRESCMED"], PROT), set())  # a J-2 não muda

    def _motor(self, ref):
        ex = {ref: {"70": (900, b"", b"", None, None), "71": (41, b"", b"", None, None),
                    "72": (None, b"", b"", "regra_qualquer", "media")}}
        return _Motor(ex, {ref: {"70": PROT}})

    def _ref(self, m, p, dt, dc, ref, nome, cpai):
        m._sd_cols = frozenset((d, o["senao_destino"]["coluna"]) for d, o in p["opcoes"].items()
                               if (o or {}).get("senao_destino"))
        m._pai_em = {(d, c["destino"]): c["pai_em"] for d in p["destinos"] for c in p["colunas"][d] if c.get("pai_em")}
        m._col_atual = (dt, dc, nome, cpai, False)
        return m._referencia_chave(p["tabela"], "1", nome, ref, cpai)

    def test_referencia_pelo_motor(self):
        for t, (dt, dc, ref, nome) in FILHOS.items():
            p, m = self.plano[t], self._motor(ref)
            r = lambda d, c, k: self._ref(m, p, d, c, ref, nome, k)  # noqa: E731
            self.assertEqual(r(dt, dc, "70"), (None, "pai_desviado", "baixa"), t)    # o principal segue o pai
            self.assertEqual(r(COMP, "protocolo_prescricao_item_id", "70"), (900, None, None), t)  # liga ao protocolo
            self.assertEqual(r(dt, dc, "71"), (41, None, None), t)                   # item de prescrição: como antes
            self.assertEqual(r(dt, dc, "72"), (None, "pai_pendente", "media"), t)    # pai recusado: como antes
            self.assertEqual(r(COMP, "protocolo_prescricao_item_id", "72"), (None, "pai_pendente", "media"), t)
            m._pai_em = {}  # sem `pai_em:` a guarda da J-2 vale (nunca liga ao id do alternativo)
            m._col_atual = (COMP, "protocolo_prescricao_item_id", nome, "70", False)
            self.assertEqual(m._referencia_chave(t, "1", nome, ref, "70"), (None, "pai_pendente", "media"), t)

    def _vals(self, p, dt, dc, pai):
        v = {d: [] for d in p["destinos"]}
        c = {d: [] for d in p["destinos"]}
        for d in p["destinos"]:
            v[d], c[d] = [("", {"x": 1})], [([], [])]
        v[dt][0][1][dc] = pai
        return v, c

    def test_destino_pelo_motor(self):
        for t, (dt, dc, _, _) in FILHOS.items():
            p = self.plano[t]
            dts = p["destinos"]
            v, c = self._vals(p, dt, dc, None)                               # filho de item de protocolo
            pend = [_pend("pai_desviado", dt, dc), _pend("valor_presumido", dest=dt)]
            self.assertEqual(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, pend, None), (dt, COMP), t)
            self.assertEqual(v[dt], [], t)                                   # nunca no item de prescrição
            self.assertTrue(v[COMP], t)                                      # grava no componente
            if "unidade_prescricao" in dts:
                self.assertTrue(v["unidade_prescricao"], t)                  # a unidade que o componente usa fica
            self.assertEqual([x[0] for x in pend], ["destino_alternativo"], t)
            v, c = self._vals(p, dt, dc, 41)                                 # filho de item de prescrição
            self.assertIsNone(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, [], None), t)
            self.assertEqual(v[COMP], [], t)                                 # o componente nunca é tocado
            self.assertEqual(v[dt][0][1][dc], 41, t)
            v, c = self._vals(p, dt, dc, None)                               # pai recusado: a recusa segue
            self.assertIsNone(carga_mapa.CargaMapa._senao_destino(p, dts, v, c, [], ("pai_pendente", "media")), t)
            self.assertEqual(v[COMP], [], t)

    def test_colunas_lidas_nao_mudam(self):
        with open(_arq("conector/testes/dados_j2_lidas.txt"), encoding="utf-8") as f:
            antes = dict(x.rstrip("\n").split("\t", 1) for x in f if x.strip())
        for t in FILHOS:
            self.assertEqual(" ".join(sorted(self.plano[t]["lidas"])), antes[t], t)


class Decisao119(unittest.TestCase):
    def test_procedimento_fica_procedimento(self):
        with open(_arq("conector/mapa/declarado/colunas.d/L6-12.tsv"), encoding="utf-8") as f:
            linhas = [x.split("\t") for x in f]
        self.assertIn(["PRPRESCPROCED", "=procedimento", PROT + ".tipo_item"], [x[:3] for x in linhas])
        p = {x["tabela"]: x for x in carga_mapa.planejar(mapa.carregar_execucao(), {"PRPRESCPROCED"})}["PRPRESCPROCED"]
        self.assertIn(("=procedimento", "tipo_item"), [(c["coluna"], c["destino"]) for c in p["colunas"][PROT]])


class Migracao(unittest.TestCase):
    def test_tabela_idempotente(self):
        with open(_arq("db/migracoes/06_PEP/99zw_j2b_componente_item_protocolo_tabelas.sql"),
                  encoding="utf-8") as f:
            sql = f.read()
        self.assertIn("CREATE TABLE IF NOT EXISTS %s" % COMP, sql)
        self.assertIn("REFERENCES protocolo_prescricao_item (id)", sql)
        self.assertIn("CHECK (tipo_componente IN ('material','caracteristica_dieta'))", sql)


class ForaDoBloco(unittest.TestCase):
    """J-2c (decisão 122): a tabela com `senao_destino` fora da lista explícita fica linha a linha; a lista vazia de
    destinos adotados nunca abre o bloco (o `all([])` não vale)."""

    def setUp(self):
        self.ant = os.environ.get("CONECTOR_SENAO_BLOCO_TABELAS")

    def tearDown(self):
        if self.ant is None:
            os.environ.pop("CONECTOR_SENAO_BLOCO_TABELAS", None)
        else:
            os.environ["CONECTOR_SENAO_BLOCO_TABELAS"] = self.ant

    def test_lista_explicita(self):
        p = _plano()["PRITENSGERAL"]
        os.environ.pop("CONECTOR_SENAO_BLOCO_TABELAS", None)
        self.assertTrue(carga_mapa._fora_do_bloco(p))                         # padrão vazio: linha a linha
        os.environ["CONECTOR_SENAO_BLOCO_TABELAS"] = "TBMATMED,PRCARACTLAN"
        self.assertTrue(carga_mapa._fora_do_bloco(p))                         # fora da lista: linha a linha
        os.environ["CONECTOR_SENAO_BLOCO_TABELAS"] = "TBMATMED,PRITENSGERAL"
        self.assertFalse(carga_mapa._fora_do_bloco(p))                        # na lista, unidade usada pelo alternativo

    def test_sem_adotado_nao_abre(self):
        plano = _plano()
        os.environ["CONECTOR_SENAO_BLOCO_TABELAS"] = "PRCARACTLAN,PRITENSGERAL"
        t = "PRCARACTLAN"                                                    # nenhum destino adotado
        self.assertFalse([d for d, o in plano[t]["opcoes"].items() if (o or {}).get("adotar")], t)
        self.assertTrue(carga_mapa._fora_do_bloco(plano[t]), t)
        p = dict(plano["PRITENSGERAL"])                                      # adotado que o alternativo não usa
        p["colunas"] = dict(p["colunas"])
        p["colunas"][COMP] = [c for c in p["colunas"][COMP] if not c["coluna"].startswith("@id:")]
        self.assertTrue(carga_mapa._fora_do_bloco(p))

    def test_adiavel_pelo_motor(self):
        """O `_adiavel` da tabela fora da lista volta False antes de olhar os destinos (linha a linha)."""
        p = _plano()["PRITENSGERAL"]
        m = _Motor({}, {})
        m._fk_para = lambda *a: False
        m._autoinc = {d: True for d in p["destinos"]}
        os.environ.pop("CONECTOR_SENAO_BLOCO_TABELAS", None)
        self.assertFalse(m._adiavel(p, True))
        self.assertEqual(m._ad_lote, {})


# --- com banco (só no container do conector, com o MariaDB): escritos na J-2c, rodados pelo orquestrador ---

def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


NO_BANCO = os.path.isdir("/app/db/migracoes") and _mariadb()
FOTO = ("protocolo_prescricao_item", COMP, "prescricao_item_material", "prescricao_item_dieta",
        "prescricao_item_dieta_caracteristica", "unidade_prescricao")


def _linhas_com_protocolo(orig):
    """A fatia L6-12 mais o item 9 de PROTOCOLO (sem prescrição nem planejamento, com protocolo: o desvio real da
    J-2), a dieta 4 dele com duas características, os materiais 6 e 7 dele (unidades UN e ML, adotadas) e o material 8
    de item de prescrição DEPOIS deles (a ordem dos ids no bloco). Valores inventados."""
    from sante_conector.sintetica_d import l6_12

    def linhas(r, ins):
        esp = orig(r, ins)

        def linha(t, **v):
            ins(t, [v.get(c) for c, _ in l6_12._colunas(t)])
        linha("PRLANGERAL", ID=9, ID_PRTPLAN=1, ID_PRFREQUENCIA=1, ID_GETABVIA="VO", ID_PRPROTGERAL=1,
              ID_TBCBOPRO_LANCAMENTO=301, OBS_ENFERMAGEM="Cuidado do protocolo", DATA_HORA_INCLUSAO=l6_12._h(0))
        linha("PRPRESCDIETA", ID=4, ID_PRLANGERAL=9, ID_TBDIETAS=1, ID_PRVIAADMIN=1, QTDE_DOSE=l6_12.D("150.000"),
              ID_TBUNICON_UNI_PRESC="ML", ID_PRTPINFUSAO=1)
        for car, resp in ((1, "Liquida"), (2, "Sem sal")):
            linha("PRCARACTLAN", ID_PRCARACTDIE=car, ID_PRPRESCDIETA=4, RESPOSTA=resp, ID_PRUNIDRESPOSTA=1)
        for i, item, unid in ((6, 9, "UN"), (7, 9, "ML"), (8, 2, "UN")):
            linha("PRITENSGERAL", ID=i, ID_PRLANGERAL=item, ID_GEITENS=2, QTDE_DOSE=l6_12.D("1.000"),
                  ID_TBUNICON_UNI_PRESC=unid, ITEM_KIT="N", IMPRIMIR_FOLHA_SALA="S", DOSE_EXTRA_ANTIMICROBIANO="N",
                  OBS_ENFERMAGEM="Material protocolo %d" % i)
        return esp
    return linhas


def _foto(cc, ctl, foto):
    with cc.cursor() as c:
        for tb in FOTO:
            c.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND"
                      " TABLE_NAME=%s AND COLUMN_NAME NOT IN ('criado_em', 'alterado_em') ORDER BY ORDINAL_POSITION",
                      (tb,))
            cols = [x[0] for x in c.fetchall()]
            foto[tb + "#colunas"] = cols
            c.execute("SELECT %s FROM `%s` ORDER BY 1" % (", ".join("`%s`" % x for x in cols), tb))
            foto[tb] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT tabela_origem, chave_original, entidade_destino, id_destino, hash_linha, hash_destino,"
                  " regra_recusa, gravidade_recusa FROM `%s`.conector_origem ORDER BY 1, 2, 3" % ctl)
        foto["conector_origem"] = [tuple(x) for x in c.fetchall()]
        c.execute("SELECT tabela_origem, chave_original, regra, gravidade, detalhe, quantidade FROM `%s`.pendencia"
                  " ORDER BY 1, 2, 3, 4, 5" % ctl)
        foto["pendencia"] = [tuple(x) for x in c.fetchall()]


_CADEIA = ("PRLANGERAL", "PRITENSGERAL", "PRPRESCDIETA", "PRCARACTLAN")  # tabelas do item de protocolo (I-4)


@unittest.skipUnless(NO_BANCO, "só no container do conector, com o MariaDB")
class BlocoIgualLinhaALinha(unittest.TestCase):
    """Três cargas da fatia L6-12 com o item de protocolo: `lista` (CONECTOR_SENAO_BLOCO_TABELAS=PRITENSGERAL, a
    PRITENSGERAL no bloco), `padrao` (lista vazia) e `antigo` (CONECTOR_SEM_LOTE=1). As três dão a mesma foto: ids,
    ordem, unidade adotada, conector_origem e pendências; e a característica da dieta desviada liga ao item de
    protocolo (o desvio REAL da PRPRESCDIETA, pelo motor inteiro)."""

    @classmethod
    def setUpClass(cls):
        from sante_conector import conferencia, controle, sintetica
        from sante_conector.sintetica_d import l6_12
        ctl = controle.nome_ctl("cf" + sintetica.nome_modulo("l6_12"))
        klass = carga_mapa.CargaMapa
        o_adiavel, o_linhas, o_prep = klass._adiavel, l6_12.linhas, l6_12.PREPARO_DESTINO
        no_bloco = {}

        def adiavel(self, p, *a, **k):
            r = o_adiavel(self, p, *a, **k)
            if r and p["tabela"] == "PRITENSGERAL":
                no_bloco[cls._modo] = no_bloco.get(cls._modo, 0) + 1
            return r
        nomes = ("CONECTOR_SEM_LOTE", "CONECTOR_SENAO_BLOCO_TABELAS", "CONECTOR_GRAVADORES")
        ant = {n: os.environ.get(n) for n in nomes}
        fotos, erros = {}, {}
        # o id da dieta da prescrição longe do id do item de protocolo: a ligação à linha errada apareceria
        l6_12.linhas = _linhas_com_protocolo(o_linhas)
        l6_12.PREPARO_DESTINO = o_prep + "; ALTER TABLE prescricao_item_dieta AUTO_INCREMENT=500"
        klass._adiavel = adiavel
        os.environ["CONECTOR_GRAVADORES"] = "1"
        try:
            for modo, lista, sem in (("lista", "PRITENSGERAL", ""), ("padrao", "", ""),
                                     ("antigo", "PRITENSGERAL", "1")):
                cls._modo = modo
                os.environ["CONECTOR_SEM_LOTE"], os.environ["CONECTOR_SENAO_BLOCO_TABELAS"] = sem, lista
                fotos[modo] = {}
                r = conferencia.conferir("l6_12", depois_da_primeira=lambda cc, f=fotos[modo]: _foto(cc, ctl, f))
                erros[modo] = sorted(map(str, r["erros"]))
        finally:
            klass._adiavel, l6_12.linhas, l6_12.PREPARO_DESTINO = o_adiavel, o_linhas, o_prep
            for n, x in ant.items():
                if x is None:
                    os.environ.pop(n, None)
                else:
                    os.environ[n] = x
        cls.fotos, cls.erros, cls.no_bloco = fotos, erros, no_bloco

    def test_bloco_igual_linha_a_linha(self):
        self.assertGreater(self.no_bloco.get("lista", 0), 0)       # a PRITENSGERAL da lista foi ao bloco
        self.assertEqual(self.no_bloco.get("padrao", 0), 0)        # fora da lista: linha a linha
        self.assertEqual(self.no_bloco.get("antigo", 0), 0)
        for modo in ("padrao", "antigo"):
            self.assertEqual(self.erros["lista"], self.erros[modo], modo)
            for tb in self.fotos["lista"]:
                a, b = self.fotos["lista"][tb], self.fotos[modo][tb]
                if modo == "antigo" and tb == "conector_origem":
                    # I-4: sem lote, o INSERT recusado por chave duplicada (restricao_destino_1062, PRALERGIAPAC_TBPRINC
                    # 7) consome um auto-incremento do InnoDB e desloca os ids seguintes de OUTRA tabela da fatia; o id
                    # fica de fora só fora da cadeia do item de protocolo (o resto da linha, inteiro)
                    a, b = ([x if x[0] in _CADEIA else x[:3] + x[4:] for x in f] for f in (a, b))
                self.assertEqual(a, b, (modo, tb))

    def _linhas(self, tb):
        f = self.fotos["lista"]
        return [dict(zip(f[tb + "#colunas"], x)) for x in f[tb]]

    def _ids(self, tabela, chave, entidade):
        return [x[3] for x in self.fotos["lista"]["conector_origem"]
                if x[0] == tabela and x[1] == chave and x[2] == entidade]

    def test_material_desviado_ids_ordem_e_unidade(self):
        [prot] = self._ids("PRLANGERAL", "9", PROT)
        mats = [x for x in self._linhas(COMP) if x["tipo_componente"] == "material"]
        self.assertEqual([(x["protocolo_prescricao_item_id"], x["sequencia"], x["observacao_enfermagem"])
                          for x in mats], [(prot, 1, "Material protocolo 6"), (prot, 2, "Material protocolo 7")])
        self.assertEqual([x["id"] for x in mats], sorted(x["id"] for x in mats))   # ordem da chave
        unid = {x["id"]: x["codigo"] for x in self._linhas("unidade_prescricao")}
        self.assertEqual([unid.get(x["unidade_prescricao_id"]) for x in mats], ["UN", "ML"])  # adotada pelo código
        self.assertEqual(sorted(set(unid.values())), sorted(unid.values()))     # nenhuma unidade repetida
        self.assertEqual(self._ids("PRITENSGERAL", "6", "prescricao_item_material"), [])  # nunca no item da prescr.
        self.assertEqual(len(self._ids("PRITENSGERAL", "8", "prescricao_item_material")), 1)  # o normal como antes
        pend = {(x[1], x[2]) for x in self.fotos["lista"]["pendencia"] if x[0] == "PRITENSGERAL"}
        self.assertIn(("6", "destino_alternativo"), pend)

    def test_caracteristica_pelo_desvio_real_da_dieta(self):
        [prot] = self._ids("PRLANGERAL", "9", PROT)
        self.assertEqual(self._ids("PRPRESCDIETA", "4", PROT), [prot])          # a dieta completou o item de protocolo
        self.assertEqual(self._ids("PRPRESCDIETA", "4", "prescricao_item_dieta"), [])
        dietas = {x["id"] for x in self._linhas("prescricao_item_dieta")}
        self.assertTrue(dietas and min(dietas) >= 500)                         # ids da dieta longe do protocolo
        cars = [x for x in self._linhas(COMP) if x["tipo_componente"] == "caracteristica_dieta"]
        self.assertEqual(sorted((x["resposta"], x["protocolo_prescricao_item_id"]) for x in cars),
                         [("Liquida", prot), ("Sem sal", prot)])                # o id do item de protocolo
        self.assertFalse({x["protocolo_prescricao_item_id"] for x in cars} & dietas)  # nunca o id da dieta
        self.assertFalse([x for x in self._linhas("prescricao_item_dieta_caracteristica")
                          if x["resposta"] in ("Liquida", "Sem sal")])


@unittest.skipUnless(NO_BANCO, "só no container do conector, com o MariaDB")
class MigracaoNoBanco(unittest.TestCase):
    BANCO = "j2b_componente_teste"
    MIG = "db/migracoes/06_PEP/99zw_j2b_componente_item_protocolo_tabelas.sql"

    def test_aplicada_duas_vezes_e_check(self):
        from sante_conector import banco
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                c.execute("SET FOREIGN_KEY_CHECKS=0")  # as tabelas referenciadas não estão no banco de teste
            with open(os.path.join("/app", self.MIG), encoding="utf-8") as f:
                sql = f.read()
            for _ in range(2):  # idempotente
                banco.aplicar_script(root, sql)
            with root.cursor() as c:
                c.execute("SET FOREIGN_KEY_CHECKS=0")

                def ins(**v):
                    v = dict({"protocolo_prescricao_item_id": 1, "criado_em": "2026-01-01"}, **v)
                    c.execute("INSERT INTO %s (%s) VALUES (%s)" % (
                        COMP, ", ".join(v), ", ".join(["%s"] * len(v))), list(v.values()))
                ins(tipo_componente="material", sequencia=1, insumo_id=5, origem="migracao")   # migrado sem unidade
                ins(tipo_componente="caracteristica_dieta", caracteristica_dieta_id=3, resposta="2 g")
                for ruim in (dict(tipo_componente="outro", caracteristica_dieta_id=4),
                             dict(tipo_componente="material", insumo_id=5),                    # sem sequência
                             dict(tipo_componente="material", sequencia=2, insumo_id=5),        # sistema sem unidade
                             dict(tipo_componente="material", sequencia=3, origem="migracao"),  # sem alvo
                             dict(tipo_componente="caracteristica_dieta", caracteristica_dieta_id=4, insumo_id=5),
                             dict(tipo_componente="material", sequencia=4, insumo_id=5, quantidade=0,
                                  origem="migracao")):
                    with self.assertRaises(Exception, msg=str(ruim)):
                        ins(**ruim)
                c.execute("SELECT COUNT(*) FROM %s" % COMP)
                self.assertEqual(int(c.fetchone()[0]), 2)
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
