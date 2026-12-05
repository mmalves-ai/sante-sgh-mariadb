"""Rodada J (carga por jobs, decisões 113, 114 e 115 do dono): os jobs com recusa, pelo comportamento do motor sobre
linhas SINTÉTICAS (valores inventados, nenhum dado real).
- J-1: a entrega ao setor acha o setor pelo local de consumo (CONS) do documento de saída num setor funcional criado
  ou ADOTADO pelo código (o da dispensação não muda); sem local na origem: nulo só no migrado, com setor_nao_informado
  (11_SUP/99zw_j1, aplicada duas vezes, no banco).
- J-3: o medicamento padronizado cujo insumo não tem par em PRITEM_GEITENS liga ao item prescritível do próprio insumo
  (criado ou adotado pelo insumo); com o par, nada muda.
- J-4: o procedimento da recepção sem atendimento na origem (nem RECADATE nem RICADINT) e sem item da conta fecha como
  filtrada com prova (atendimento_inexistente_origem), fora das recusas.
- Não regressão: as colunas lidas (a base do hash da linha) e o destino principal das tabelas tocadas não mudam.
"""
import os
import unittest

from sante_conector import carga, carga_mapa, mapa

MIG = "db/migracoes/11_SUP/99zw_j1_entrega_setor_migrado_tabelas.sql"
TABS = {"GECTRLENTREGADOCSAIDA", "GECADDISPENSACAO", "PRPRESCMED", "REPROEXT"}
PRINCIPAL = {"GECTRLENTREGADOCSAIDA": "entrega_setor", "GECADDISPENSACAO": "dispensacao",
             "PRPRESCMED": "prescricao_item_medicamento", "REPROEXT": "atendimento_procedimento"}


def _plano():
    return {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(TABS))}


class _Motor(carga_mapa.CargaMapa):
    """Sem banco: a encadeada da ORIGEM responde pelo dicionário `pais` {(tabela do 1º passo, valor): resultado}."""

    def __init__(self, pais):  # noqa: D401
        self.pais = pais
        self._cod = {}

    def _seguir(self, linha, nome, passos, pend=None, *a, **k):
        r = self.pais.get((passos[0]["tabela"], linha.get(nome)), "pai_inexistente")
        return (None, None, r) if r in ("pai_inexistente", "pai_ambiguo") else (r, None, None)


class CondicaoComposta(unittest.TestCase):
    def test_forma(self):
        c = mapa.condicao("REG>RECADATE>REG||REG>RICADINT>REG||ID_FCLANEXT!atendimento_inexistente_origem")
        self.assertEqual((c["regra"], len(c["ou"])), ("atendimento_inexistente_origem", 3))
        self.assertEqual([s["regra"] for s in c["ou"]], ["", "", ""])
        t = mapa.condicao("A=,0&&~B>T.K>X")
        self.assertEqual((len(t["todas"]), t["todas"][1].get("negar")), (2, True))
        self.assertIsNone(mapa.condicao("A||"))                     # parte vazia: mal formada
        self.assertIsNone(mapa.condicao("A!r||B"))                  # regra só no fim
        self.assertEqual(mapa.condicao("A|B!r")["alguma"], "B")     # forma antiga intacta


class J4AtendimentoInexistente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()
        (cls.f,) = [f for f in cls.plano["REPROEXT"]["filtros"] if f.get("ou")]

    def _fora(self, linha, pais):
        pend = []
        return (not _Motor(pais)._cond(linha, self.f, pend)), pend

    def test_sem_atendimento_nem_item_da_conta_fecha_filtrada(self):
        fora, pend = self._fora({"REG": 9001, "ID_FCLANEXT": None}, {})
        self.assertTrue(fora)
        self.assertEqual(pend, [])                                  # a ausência é a prova: sem pai_inexistente
        self.assertEqual(self.f["regra"], "atendimento_inexistente_origem")
        self.assertIn("atendimento_inexistente_origem", carga.FILTROS_COM_PROVA)
        self.assertTrue(carga.filtrada((None, 0, "", "atendimento_inexistente_origem", carga.GRAVIDADE_FILTRO)))

    def test_atendimento_da_recepcao_internacao_ou_item_da_conta_entram(self):
        self.assertFalse(self._fora({"REG": 1, "ID_FCLANEXT": None}, {("RECADATE", 1): 1})[0])
        self.assertFalse(self._fora({"REG": 2, "ID_FCLANEXT": None}, {("RICADINT", 2): 2})[0])
        self.assertFalse(self._fora({"REG": 3, "ID_FCLANEXT": 77}, {})[0])

    def test_ambiguo_segue_visivel(self):
        fora, pend = self._fora({"REG": 4, "ID_FCLANEXT": None}, {("RECADATE", 4): "pai_ambiguo"})
        self.assertTrue(fora)
        self.assertEqual(pend, [("pai_ambiguo", "media")])


class J1EntregaSetor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()

    def cols(self, t, dt, dc):
        return [c for c in self.plano[t]["colunas"][dt] if c["destino"] == dc]

    def test_setor_criado_ou_adotado_pelo_codigo_do_local(self):
        p = self.plano["GECTRLENTREGADOCSAIDA"]
        self.assertEqual(p["destinos"][0], "entrega_setor")
        op = p["opcoes"]["setor_funcional"]
        self.assertTrue(op["antes"] and op["opcional"])
        self.assertEqual(op["adotar"], ["estabelecimento_id", "codigo"])
        cod, local = self.cols("GECTRLENTREGADOCSAIDA", "setor_funcional", "codigo")  # J-19b: 2ª fonte, o LOCAL
        self.assertEqual([s["tabela"] for s in local["passos"] if "tabela" in s], ["GELANPAC"])
        self.assertEqual([s["tabela"] for s in cod["passos"] if "tabela" in s], ["GECADSAI"])
        self.assertEqual(cod["passos"][-1]["coluna"], "CONS")
        (sid,) = self.cols("GECTRLENTREGADOCSAIDA", "entrega_setor", "setor_funcional_id")
        self.assertEqual(sid["coluna"], "@id:setor_funcional")
        self.assertEqual(sid["pendencia_se_nulo"], "setor_nao_informado")

    def test_codigo_pelo_cons_do_documento(self):
        cod = self.cols("GECTRLENTREGADOCSAIDA", "setor_funcional", "codigo")[0]
        m = _Motor({("GECADSAI", 500): 12})
        self.assertEqual(m._seguir({"ID_GECADSAI": 500}, "ID_GECADSAI", cod["passos"])[0], 12)
        self.assertEqual(m._seguir({"ID_GECADSAI": 501}, "ID_GECADSAI", cod["passos"])[2], "pai_inexistente")

    def test_dispensacao_adota_o_mesmo_setor(self):
        op = self.plano["GECADDISPENSACAO"]["opcoes"]["setor_funcional"]
        self.assertEqual((op["agrupar"], op["adotar"]), (["LOC_CONS"], ["estabelecimento_id", "codigo"]))
        (a,) = self.cols("GECADDISPENSACAO", "setor_funcional", "codigo")
        b = self.cols("GECTRLENTREGADOCSAIDA", "setor_funcional", "codigo")[0]
        self.assertEqual(a["regra"], b["regra"])                    # o mesmo texto do código nos dois lados


class I4NomeDoSetorDaEntrega(unittest.TestCase):
    """I-4 (J-1): o local de consumo do documento de saída sem cadastro na TBLOCCON grava o setor com o nome derivado
    do código (2ª fonte, concorrente, a mesma da dispensação), pelo `_valores` do motor; com cadastro, o nome dele."""
    INFO = {"setor_funcional": {"codigo": (False, "varchar", 30, False, None),
                                "nome": (False, "varchar", 150, False, None),
                                "estabelecimento_id": (False, "bigint", None, False, None),
                                "tipo": (False, "varchar", 20, False, None),
                                "centro_custo_id": (True, "bigint", None, False, None)}}

    @classmethod
    def setUpClass(cls):
        cls.p = _plano()["GECTRLENTREGADOCSAIDA"]

    def _setor(self, cons, nome):
        p = self.p
        p2 = dict(p, destinos=["setor_funcional"], colunas={"setor_funcional": p["colunas"]["setor_funcional"]},
                  opcoes={"setor_funcional": dict(p["opcoes"]["setor_funcional"], opcional=False)})
        m = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
        m._info, m.subtipo, m._estabelecimento = lambda dt: self.INFO.get(dt, {}), {}, lambda: 1
        m._referencia = lambda *a, **k: (None, "pai_inexistente", "media")

        def seguir(linha, col, passos, pend=None, zero=False, _de=None):  # documento 500 do local `cons`
            v = {"CONS": cons, "NOME": nome}.get(passos[-1].get("coluna")) if linha.get(col) == 500 else None
            return (None, None, "pai_inexistente") if v is None else (v, None, None)
        m._seguir = seguir
        linha = dict({x: None for x in p["lidas"]}, ID_GECADSAI=500)
        vals, _, _, recusa, _ = m._valores(p2, linha, "1")
        self.assertIsNone(recusa)
        (_, s), = vals["setor_funcional"]
        return s

    def test_local_sem_cadastro_nome_derivado_do_codigo(self):
        s = self._setor(7, None)
        self.assertEqual((s["codigo"], s["nome"]), ("7", "local_consumo_7"))
        self.assertEqual(s["nome"], carga_mapa.codigo_derivado("7", 150, "local_consumo_")[0])  # o da dispensação

    def test_local_com_cadastro_nome_do_cadastro(self):
        self.assertEqual(self._setor(5, "Posto exemplo")["nome"], "Posto exemplo")

    def test_mesma_fonte_da_dispensacao(self):
        (d,) = [c for c in _plano()["GECADDISPENSACAO"]["colunas"]["setor_funcional"]
                if c["coluna"].startswith("#codigo_derivado:")]
        e, f = [c for c in self.p["colunas"]["setor_funcional"] if c["coluna"].startswith("#codigo_derivado:")]
        self.assertEqual(f["passos"][-1], {"coluna": "LOCAL"})  # J-19b: sem CONS, o local do lançamento ao paciente
        self.assertEqual(d["coluna"].split(":")[2:], e["coluna"].split(":")[2:])   # 150 e o prefixo iguais
        self.assertEqual(e["passos"][-1], {"coluna": "CONS"})


class J3ItemPrescritivelDoInsumo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plano = _plano()
        cls.se = cls.plano["PRPRESCMED"]["opcoes"]["item_prescritivel"]["se"]

    def test_so_o_padronizado_sem_par_cria_o_item(self):
        m = _Motor({("PRITEM_GEITENS", 10): 10})
        self.assertFalse(m._cond({"ID_GEITENS": 10, "ID_PRITEMNAOPAD": None}, self.se))   # com par: nada muda
        self.assertTrue(m._cond({"ID_GEITENS": 11, "ID_PRITEMNAOPAD": None}, self.se))    # sem par: cria/adota
        self.assertTrue(m._cond({"ID_GEITENS": 11, "ID_PRITEMNAOPAD": 0}, self.se))
        self.assertFalse(m._cond({"ID_GEITENS": 11, "ID_PRITEMNAOPAD": 5}, self.se))      # não padronizado

    def test_item_do_insumo_no_padrao_da_l6_11(self):
        p = self.plano["PRPRESCMED"]
        self.assertEqual(p["destinos"][0], "prescricao_item_medicamento")
        op = p["opcoes"]["item_prescritivel"]
        self.assertTrue(op["antes"])
        self.assertEqual(op["adotar"], ["insumo_id"])
        ids = [c for c in p["colunas"]["prescricao_item_medicamento"] if c["destino"] == "item_prescritivel_id"]
        self.assertEqual([c["coluna"] for c in ids], ["ID_GEITENS", "@id:item_prescritivel"])
        self.assertTrue(ids[1].get("senao"))                         # só sem o par (a 1ª fonte vence)
        dcs = {c["destino"] for c in p["colunas"]["item_prescritivel"]}
        self.assertTrue({"insumo_id", "codigo", "descricao", "tipo_item_prescricao_id"} <= dcs)


class NaoRegressao(unittest.TestCase):
    """As colunas lidas (o hash da linha) e o destino principal não mudam; a saída de `lidas` foi conferida contra a
    base 360bb67bf no host (mesmo conjunto nas quatro tabelas)."""

    def test_principal_e_lidas(self):
        plano = _plano()
        for t, dt in PRINCIPAL.items():
            self.assertEqual(plano[t]["destinos"][0], dt, t)
        lidas = set(plano["REPROEXT"]["lidas"])
        self.assertTrue({"REG", "ID_FCLANEXT"} <= lidas)
        self.assertTrue({"ID_GECADSAI", "ID_GELANPAC"} <= set(plano["GECTRLENTREGADOCSAIDA"]["lidas"]))


def _mariadb():
    try:
        from sante_conector import banco
        banco.conectar(None).close()
        return True
    except Exception:  # noqa: BLE001 (fora do container: sem MariaDB)
        return False


@unittest.skipUnless(os.path.isdir("/app/db/migracoes") and _mariadb(), "só no container do conector, com o MariaDB")
class MigracaoNoBanco(unittest.TestCase):
    BANCO = "j1_entrega_setor_teste"

    def test_setor_nulo_so_no_migrado_e_aplicada_duas_vezes(self):
        from sante_conector import banco, conferencia
        ddl = mapa.ler_ddl(conferencia.RAIZ_APP)
        root = banco.conectar(None, multi=True)
        try:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
                c.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_ai_ci" % self.BANCO)
                c.execute("USE `%s`" % self.BANCO)
                c.execute(conferencia._sem_fk(ddl["entrega_setor"]["create"]))
            with open(os.path.join("/app", MIG), encoding="utf-8") as f:
                sql = f.read()
            for _ in range(2):  # idempotente
                banco.aplicar_script(root, sql)
            with root.cursor() as c:
                def ins(setor, origem):
                    c.execute("INSERT INTO entrega_setor (estabelecimento_id, setor_funcional_id,"
                              " origem_local_estoque_id, entregador_usuario_id, saida_em, origem, criado_em)"
                              " VALUES (1, %s, 1, 1, '2026-01-01', %s, UTC_TIMESTAMP(3))", (setor, origem))
                ins(None, "migracao")
                ins(5, "sistema")
                with self.assertRaises(Exception):
                    ins(None, "sistema")  # a entrega nova segue exigindo o setor
                c.execute("SELECT COUNT(*), SUM(setor_funcional_id IS NULL) FROM entrega_setor")
                self.assertEqual(tuple(int(x) for x in c.fetchone()), (2, 1))
        finally:
            with root.cursor() as c:
                c.execute("DROP DATABASE IF EXISTS `%s`" % self.BANCO)
            root.close()


if __name__ == "__main__":
    unittest.main()
