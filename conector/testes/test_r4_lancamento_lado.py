"""Recusas da carga, fase 3, lote R4: o lado do lançamento bancário só com banco, agência e conta (sem a chave da
conta) vira um movimento ligado à conta encerrada criada ou adotada NAQUELE lado. Desdobrar condicionado (`?`/`!`),
`#codigo_item` e `@id:` pelo rótulo. Sem banco; só dados falsos."""
import pathlib
import unittest

from sante_conector import carga_mapa, mapa

DECL = pathlib.Path(__file__).resolve().parent.parent / "mapa" / "declarado" / "colunas.d" / "L8-11.tsv"


def _col(coluna, destino, regra="", via="", **k):
    d = {"coluna": coluna, "destino": destino, "regra": regra, "depara": "", "referencia": "", "valores": None}
    for x in via.split(";"):
        if x in mapa.OPCOES_COLUNA:
            d[x] = True
    d.update(k)
    return d


def _motor(info):
    c = carga_mapa.CargaMapa.__new__(carga_mapa.CargaMapa)
    c._info = lambda dt: info.get(dt, {})
    c.subtipo = {}
    # referência simples: chave 100 da conta existe (id 9100); o resto não existe
    c._referencia = lambda *a, **k: (None, "pai_inexistente", "media")
    c._seguir = lambda linha, nome, passos, pend=None, zero=False, _de=None: (None, None, "pai_inexistente")
    return c


INFO = {"movimento_bancario": {"conta_bancaria_id": (False, "bigint", None, False, None),
                               "centro_custo_id": (True, "bigint", None, False, None),
                               "natureza": (False, "varchar", 10, False, None)},
        "conta_bancaria": {"banco_id": (True, "bigint", None, False, None),
                           "numero_agencia": (True, "varchar", 20, False, None),
                           "numero_conta": (True, "varchar", 30, False, None),
                           "codigo": (False, "varchar", 30, False, None),
                           "descricao": (False, "varchar", 150, False, None),
                           "tipo": (False, "varchar", 20, False, None)}}


def _plano():
    mov = "ID_CRE+CDC_CRE?ID_CRE+CDC_CRE+BCO_CRE+AGE_CRE+CTA_CRE=credito,ID_DEV+CDC_DEB?ID_DEV+CDC_DEB+BCO_DEV+AGE_DEV+CTA_DEV=debito"
    sec = "BCO_CRE+AGE_CRE+CTA_CRE?BCO_CRE+AGE_CRE+CTA_CRE!ID_CRE=credito,BCO_DEV+AGE_DEV+CTA_DEV?BCO_DEV+AGE_DEV+CTA_DEV!ID_DEV=debito"
    cols = [dict(_col("#item", "movimento_bancario.conta_bancaria_id", "inteiro", "desdobrar:" + mov), tabela="T"),
            dict(_col("#item2", "movimento_bancario.centro_custo_id", "inteiro"), tabela="T"),
            dict(_col("#rotulo", "movimento_bancario.natureza"), tabela="T"),
            dict(_col("#item", "conta_bancaria.banco_id", "inteiro", "desdobrar:" + sec + ";antes;adotar:codigo"),
                 tabela="T"),
            dict(_col("#item2", "conta_bancaria.numero_agencia", "texto"), tabela="T"),
            dict(_col("#item3", "conta_bancaria.numero_conta", "texto"), tabela="T"),
            dict(_col("#codigo_item:30:migracao_", "conta_bancaria.codigo"), tabela="T"),
            dict(_col("#codigo_item:150:Conta encerrada ", "conta_bancaria.descricao"), tabela="T"),
            dict(_col("=~corrente", "conta_bancaria.tipo"), tabela="T")]
    ops = mapa.opcoes_destino([dict(c, via=v) for c, v in zip(cols, [
        "desdobrar:" + mov, "", "", "desdobrar:" + sec + ";antes;adotar:codigo", "", "", "", "", ""])])
    por = {}
    for c in cols:
        dt, dc = c["destino"].split(".")
        por.setdefault(dt, []).append(dict(c, destino=dc))
    return {"tabela": "T", "destinos": ["movimento_bancario", "conta_bancaria"], "opcoes": ops, "duas_fases": set(),
            "colunas": por}


def _linha(**k):
    base = {c: None for c in ("ID_CRE", "CDC_CRE", "BCO_CRE", "AGE_CRE", "CTA_CRE",
                              "ID_DEV", "CDC_DEB", "BCO_DEV", "AGE_DEV", "CTA_DEV")}
    base.update(k)
    return base


class DesdobrarCondicionado(unittest.TestCase):
    def test_leitura_da_condicao(self):
        self.assertEqual(mapa.desdobrar_cond("A+B?A+B+C!D"), ("A+B", (["A", "B", "C"], ["D"])))
        self.assertEqual(mapa.desdobrar_cond("A+B"), ("A+B", None))
        self.assertEqual(mapa.desdobrar_cond("A!D"), ("A", ([], ["D"])))
        o = mapa.opcoes_destino([{"destino": "x.y", "via": "desdobrar:A+B?C=um,D=dois"}])["x"]
        self.assertEqual(o["desdobrar"], [("A+B", "um"), ("D", "dois")])
        self.assertEqual(o["desdobrar_cond"], {"um": (["C"], [])})
        self.assertNotIn("desdobrar_cond", mapa.opcoes_destino([{"destino": "x.y", "via": "desdobrar:A=um"}])["x"])
        for x, esperado in ((None, False), ("", False), (" ", False), (0, False), ("0", False), (341, True),
                            ("0012", True)):
            self.assertEqual(mapa.presente(x), esperado, x)

    def test_lado_sem_chave_da_conta_vira_movimento_e_conta_encerrada_so_dele(self):
        p = _plano()
        cm = _motor(INFO)
        vals, _, pend, recusa, _ = cm._valores(
            p, _linha(ID_CRE=100, CDC_CRE=5, BCO_DEV=341, AGE_DEV=1234, CTA_DEV=5678), "1")
        self.assertIsNone(recusa)
        self.assertEqual([r for r, _ in vals["movimento_bancario"]], ["credito", "debito"])
        deb = dict(vals["movimento_bancario"])["debito"]
        self.assertIsNone(deb["conta_bancaria_id"])  # preenchida na gravação pelo @id:conta_bancaria do rótulo
        self.assertEqual([r for r, _ in vals["conta_bancaria"]], ["debito"])  # o crédito tem a chave da conta
        (_, conta), = vals["conta_bancaria"]
        self.assertEqual(conta["codigo"], "migracao_341_1234_5678")
        # o mesmo código que o saldo deriva de BANCO+AGENCIA+CONTA (adoção por código)
        self.assertEqual(conta["codigo"], carga_mapa.codigo_derivado("341_1234_5678", 30, "migracao_")[0])
        self.assertEqual(conta["descricao"], "Conta encerrada 341_1234_5678")
        self.assertEqual((conta["numero_agencia"], conta["numero_conta"], conta["tipo"]), ("1234", "5678", "corrente"))
        self.assertIn(("valor_presumido", "baixa"), pend)

    def test_os_dois_lados_com_chave_nao_criam_conta_nem_pendencia_de_presuncao(self):
        p = _plano()
        vals, _, pend, recusa, _ = _motor(INFO)._valores(
            p, _linha(ID_CRE=100, ID_DEV=200, BCO_CRE=1, AGE_CRE=2, CTA_CRE=3, BCO_DEV=4, AGE_DEV=5, CTA_DEV=6), "1")
        self.assertIsNone(recusa)
        self.assertEqual([r for r, _ in vals["movimento_bancario"]], ["credito", "debito"])
        self.assertEqual(vals["conta_bancaria"], [])
        self.assertNotIn(("valor_presumido", "baixa"), pend)

    def test_lado_so_com_zeros_nao_gera_item(self):
        p = _plano()
        vals, _, _, recusa, _ = _motor(INFO)._valores(
            p, _linha(ID_CRE=100, BCO_DEV=0, AGE_DEV=0, CTA_DEV=0), "1")
        self.assertIsNone(recusa)
        self.assertEqual([r for r, _ in vals["movimento_bancario"]], ["credito"])
        self.assertEqual(vals["conta_bancaria"], [])

    def test_id_do_secundario_pelo_rotulo_nunca_o_do_outro_lado(self):
        p = _plano()
        ids, rot = {"conta_bancaria": 77}, {("conta_bancaria", "debito"): 77}
        f = carga_mapa.CargaMapa._id_por_rotulo
        self.assertEqual(f(p, ids, rot, "conta_bancaria", "debito"), 77)
        self.assertIsNone(f(p, ids, rot, "conta_bancaria", "credito"))
        # secundário não desdobrado ou linha sem rótulo: o id do secundário, como antes
        self.assertEqual(f(p, {"tipo": 5}, {}, "tipo", "credito"), 5)
        self.assertEqual(f(p, ids, rot, "conta_bancaria", ""), 77)

    def test_mapa_do_lancamento(self):
        linhas = [l.split("\t") for l in DECL.read_text(encoding="utf-8").splitlines() if l.startswith("MFLANCTO\t")]
        o = mapa.opcoes_destino([{"destino": c[2], "via": c[5]} for c in linhas if c[2]])
        self.assertEqual([r for _, r in o["movimento_bancario"]["desdobrar"]], ["credito", "debito"])
        self.assertEqual(o["movimento_bancario"]["desdobrar_cond"]["debito"][0],
                         ["ID_TBCTABAN_DEV", "CDC_DEB", "BCO_DEV", "AGE_DEV", "CTA_DEV"])
        cb = o["conta_bancaria"]
        self.assertTrue(cb["antes"])
        self.assertEqual(cb["adotar"], ["codigo"])
        self.assertEqual(cb["desdobrar_cond"]["credito"], (["BCO_CRE", "AGE_CRE", "CTA_CRE"], ["ID_TBCTABAN_CRE"]))
        idc = [(c[1], c[5]) for c in linhas if c[2] == "movimento_bancario.conta_bancaria_id"]
        self.assertEqual(idc[-1], ("@id:conta_bancaria", "senao"))
        self.assertIn(("#codigo_item:30:migracao_", "conta_bancaria.codigo"), [(c[1], c[2]) for c in linhas])


if __name__ == "__main__":
    unittest.main()
