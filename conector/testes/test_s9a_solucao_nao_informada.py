"""S9-A (10/12/2026): quantidade a dispensar, velocidade e volume da solução prescrita que a origem grava 0 por "não
informado" entram nulos com o aviso verdadeiro de dado ausente (nunca 0 como fato clínico, nunca calculados); negativo
vira nulo com valor_fora_do_dominio e a linha é gravada (o CHECK nunca recusa o registro assistencial).

Medido na cópia da ProntoCardio: PRITENSESQ.QTDE 0 em 131.461 de 166.974; PRVELOCINFUSAO.VELOCIDADE 0 em 90.180 e
VOLUME 0 em 6.940 (negativo em 18) de 107.502. Teste pelo motor (carga_mapa._valores e _senao_destino, plano real)."""
import decimal
import unittest

from sante_conector import carga_mapa, mapa, sentinela
from testes.test_l1_prescricao import _T, _Falso

D = decimal.Decimal
R = "decimal_zero_nulo_sem_negativo"
PAUSA = "#grupo_pausa:VELOCIDADE@ID_PRPRESCSOL"


class _FalsoLeit(_Falso):
    """S9-A2: o motor monta os grupos de leitura (`_montar_leituras`) pelas linhas lidas da tabela inteira."""

    def __init__(self, p, linhas):
        super().__init__(p)
        self._lidas = linhas

    def _linhas_mapa(self, p):
        for x in self._lidas:
            yield x, None


class SolucaoNaoInformada(unittest.TestCase):
    """O falso não resolve chave da origem (unidade, profissional): os avisos delas são iguais em todas as linhas e a
    comparação é contra a linha de base (o mesmo registro com o valor informado)."""

    @classmethod
    def setUpClass(cls):
        cls.plano = {p["tabela"]: p for p in carga_mapa.planejar(mapa.carregar_execucao(), set(_T))}

    def _base(self, tab, **extra):
        p = self.plano[tab]
        linha = {c["coluna"]: None for cs in p["colunas"].values() for c in cs if c.get("coluna")}
        linha.update({"ETAPA": 1, "SEQ": 1} if tab == "PRVELOCINFUSAO" else {"ID": 1})
        linha.update(extra)
        return linha

    def _varias(self, tab, linhas, grav=False, pai=None):
        """As linhas da tabela pelo motor: grupos de leitura montados de todas, depois `_valores` de cada uma. `pai`:
        (tabela da origem, chave) do pai já gravado (a linha vai à prescrição; sem ele, ao protocolo, `senao_destino`)."""
        p = self.plano[tab]
        f = _FalsoLeit(p, linhas)
        if pai:
            f.existente[pai[0]] = {pai[1]: (70, None, None, None, None)}
        f._montar_leituras(p)
        res = []
        for linha in linhas:
            chave = "|".join(f._chave(linha[c]) for c in p["chave"])
            vals, campos, pend, recusa, _adiadas = f._valores(p, linha, chave)
            if vals is not None and recusa is None:
                carga_mapa.CargaMapa._senao_destino(p, p["destinos"], vals, campos, pend, recusa)
            res.append((vals, list(pend) if grav else [r for r, _ in pend], recusa))
        return res

    def _linha(self, tab, **extra):
        return self._varias(tab, [self._base(tab, **extra)])[0]

    def test_regra(self):
        a = sentinela.aplicar
        self.assertEqual([a(R, v) for v in (None, D(0), D("0.000"), 0)], [(None, None)] * 4)
        self.assertEqual(a(R, D("2.500")), (D("2.500"), None))
        self.assertEqual(a(R, 3), (D(3), None))
        self.assertEqual(a(R, D("-1")), (None, "valor_fora_do_dominio"))

    def test_quantidade_a_dispensar_zero_e_nao_informada(self):
        dt = "prescricao_item_solucao_etapa"
        for zero in (D(0), None):
            vals, pend, recusa = self._linha("PRITENSESQ", QTDE=zero, QTDE_DOSE=D(500))
            self.assertIsNone(recusa)
            (_, v), = vals[dt]
            self.assertIsNone(v["quantidade"])
            self.assertEqual(v["dose"], D(500))  # a dose segue: nada se calcula da dose
            self.assertEqual(pend.count("quantidade_nao_informada_na_origem"), 1, pend)
            self.assertNotIn("valor_fora_do_dominio", pend)
        vals, pend, _ = self._linha("PRITENSESQ", QTDE=D(2), QTDE_DOSE=D(2))
        self.assertEqual(vals[dt][0][1]["quantidade"], D(2))
        self.assertNotIn("quantidade_nao_informada_na_origem", pend)
        vals, pend, recusa = self._linha("PRITENSESQ", QTDE=D(-1), QTDE_DOSE=D(2))
        self.assertIsNone(recusa)
        self.assertIsNone(vals[dt][0][1]["quantidade"])
        self.assertIn("valor_fora_do_dominio", pend)

    def test_velocidade_zero_e_nao_informada_e_a_unidade_fica(self):
        dt = "prescricao_item_velocidade"
        vals, pend, recusa = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(0), ID_PRUNIDINFUSAO=1, VOLUME=D(500), ETAPA=1)
        self.assertIsNone(recusa)
        (_, v), = vals[dt]
        self.assertIsNone(v["velocidade"])  # nunca 0 (infusão parada) nem volume/tempo
        self.assertEqual(v["volume_ml"], D(500))
        self.assertEqual(v["origem"], "migracao")
        self.assertEqual(pend.count("velocidade_nao_informada_na_origem"), 1, pend)
        self.assertNotIn("volume_nao_informado_na_origem", pend)
        vals, pend, _ = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(21), ID_PRUNIDINFUSAO=1, VOLUME=D(500), ETAPA=1)
        self.assertEqual(vals[dt][0][1]["velocidade"], D(21))
        self.assertNotIn("velocidade_nao_informada_na_origem", pend)

    def test_volume_zero_e_nao_informado_e_negativo_nao_recusa(self):
        dt = "prescricao_item_velocidade"
        _, base, _ = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(21), ID_PRUNIDINFUSAO=1, VOLUME=D(500), ETAPA=1)
        fora = base.count("valor_fora_do_dominio")
        self.assertNotIn("volume_nao_informado_na_origem", base)
        vals, pend, recusa = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(21), ID_PRUNIDINFUSAO=1, VOLUME=D(0), ETAPA=1)
        self.assertIsNone(recusa)
        self.assertIsNone(vals[dt][0][1]["volume_ml"])
        self.assertEqual(pend.count("volume_nao_informado_na_origem"), 1, pend)
        self.assertEqual(pend.count("valor_fora_do_dominio"), fora, pend)  # antes: +1 (zero não é fora do domínio)
        vals, pend, recusa = self._linha("PRVELOCINFUSAO", VELOCIDADE=D(21), ID_PRUNIDINFUSAO=1, VOLUME=D(-3), ETAPA=1)
        self.assertIsNone(recusa)
        self.assertIsNone(vals[dt][0][1]["volume_ml"])
        self.assertEqual(pend.count("valor_fora_do_dominio"), fora + 1, pend)

    def test_negativo_nao_e_nao_informado(self):
        """S9-A2 (2): a origem informou (negativo): só valor_fora_do_dominio, nunca o aviso de não informado."""
        for tab, col, aviso, extra in (
                ("PRVELOCINFUSAO", "VOLUME", "volume_nao_informado_na_origem", {"VELOCIDADE": D(21)}),
                ("PRVELOCINFUSAO", "VELOCIDADE", "velocidade_nao_informada_na_origem", {"VOLUME": D(500)}),
                ("PRITENSESQ", "QTDE", "quantidade_nao_informada_na_origem", {"QTDE_DOSE": D(2)})):
            _, pend, recusa = self._linha(tab, **{col: D(-3)}, **extra)
            self.assertIsNone(recusa)
            self.assertIn("valor_fora_do_dominio", pend, col)
            self.assertNotIn(aviso, pend, col)

    def test_pausa_da_infusao_titulada_e_fato(self):
        """S9-A2 (1): 0 depois de velocidade > 0 do mesmo item em etapa anterior = pausa (0, sem aviso); 0 na 1ª etapa
        ou sem velocidade anterior = não informada (NULL com aviso). A ordem é a numérica da etapa (10 depois de 9)."""
        b = self._base
        linhas = [b("PRVELOCINFUSAO", ID_PRPRESCSOL=7, ETAPA=1, VELOCIDADE=D(0)),   # 1ª: não informada
                  b("PRVELOCINFUSAO", ID_PRPRESCSOL=7, ETAPA=2, VELOCIDADE=D(30)),  # titulação
                  b("PRVELOCINFUSAO", ID_PRPRESCSOL=7, ETAPA=3, VELOCIDADE=D(0)),   # pausa
                  b("PRVELOCINFUSAO", ID_PRPRESCSOL=8, ETAPA=10, VELOCIDADE=D("0.000")),  # depois da 9 (> 0): pausa
                  b("PRVELOCINFUSAO", ID_PRPRESCSOL=8, ETAPA=9, VELOCIDADE=D(12)),
                  b("PRVELOCINFUSAO", ID_PRPRESCSOL=9, ETAPA=2, VELOCIDADE=D(0)),   # outro item: sem anterior
                  b("PRVELOCINFUSAO", ID_PRPRESCSOL=9, ETAPA=3, VELOCIDADE=None)]   # vazio: não informada
        res = self._varias("PRVELOCINFUSAO", linhas)
        # o falso não acha o pai (PRPRESCSOL): a linha vai ao destino do protocolo (`senao_destino`), que tem a mesma
        # declaração da velocidade (#grupo_pausa); o que se prova é o valor e o aviso
        vel = [next(v[0][1]["velocidade"] for d, v in r[0].items() if v and d.endswith("_velocidade")) for r in res]
        avisos = [r[1].count("velocidade_nao_informada_na_origem") for r in res]
        self.assertEqual(vel, [None, D(30), D(0), D(0), D(12), None, None])
        self.assertEqual(avisos, [1, 0, 0, 0, 0, 1, 1])
        fora = res[1][1].count("valor_fora_do_dominio")  # a do falso (pai não achado), igual em todas
        for r in res:
            self.assertIsNone(r[2])
            self.assertEqual(r[1].count("valor_fora_do_dominio"), fora, r[1])

    def test_aviso_de_dado_ausente_e_baixo_e_agregado(self):
        """S9-A2 (3): na prescrição do paciente (passado, sem ação por linha): baixa e agregada (decisão 65), com a
        contagem e a amostra. S9-A2C: no protocolo (modelo vivo, o hospital corrige o item): média por linha, uma só
        (sem a cópia baixa do destino que saiu). Vale também para PRITENSGERAL.QTDE_DOSE (material da prescrição)."""
        from sante_conector import carga
        casos = (("PRVELOCINFUSAO", ("PRPRESCSOL", "7"), dict(ID_PRPRESCSOL=7, VELOCIDADE=D(0), VOLUME=D(0)),
                  ("velocidade_nao_informada_na_origem", "volume_nao_informado_na_origem")),
                 ("PRITENSESQ", ("PRPRESCSOL", "7"), dict(ID_PRPRESCSOL=7, QTDE=D(0), QTDE_DOSE=D(2)),
                  ("quantidade_nao_informada_na_origem",)),
                 ("PRITENSGERAL", ("PRLANGERAL", "7"), dict(ID_PRLANGERAL=7, QTDE_DOSE=D(0)),
                  ("quantidade_nao_informada_na_origem",)))
        for tab, pai, kw, regras in casos:
            for com_pai, grav in ((True, "baixa"), (False, "media")):
                _, pend, _ = self._varias(tab, [self._base(tab, **kw)], grav=True, pai=pai if com_pai else None)[0]
                for r in regras:
                    self.assertEqual([g for x, g in pend if x == r], [grav], (tab, com_pai, pend))
                    self.assertEqual(carga.agregavel(r, grav), com_pai)

    def test_componente_principal_e_o_veiculo(self):
        """S9-A2 (5): ITEM_PRINCIPAL é a ordem do componente, 0 = o veículo (soro): componente_principal só no 0;
        1 a 11 (os aditivos) entram falsos, sem valor_fora_do_dominio."""
        for dt, extra in (("prescricao_item_solucao_etapa", {}),):
            for v, esperado in ((0, True), (1, None), (2, None), (11, None)):
                vals, pend, recusa = self._linha("PRITENSESQ", ITEM_PRINCIPAL=v, QTDE=D(1), QTDE_DOSE=D(1), **extra)
                self.assertIsNone(recusa)
                x = vals[dt][0][1].get("componente_principal")
                self.assertEqual(bool(x) if esperado else x, esperado, v)  # None: o padrão do destino (falso)
                self.assertNotIn("valor_fora_do_dominio", pend, v)
        cs = [c for dt in ("prescricao_item_solucao_etapa", "protocolo_prescricao_item_componente")
              for c in self.plano["PRITENSESQ"]["colunas"][dt] if c["destino"] == "componente_principal"]
        self.assertEqual(len(cs), 2)
        self.assertTrue(all(c["coluna"] == "=1" for c in cs), cs)

    def test_mapa_declara_a_regra_nos_dois_destinos(self):
        for tab, dests in (("PRITENSESQ", {"prescricao_item_solucao_etapa": ["quantidade"],
                                           "protocolo_prescricao_item_componente": ["quantidade"]}),
                           ("PRVELOCINFUSAO", {"prescricao_item_velocidade": ["velocidade", "volume_ml"],
                                               "protocolo_prescricao_item_velocidade": ["velocidade", "volume_ml"]})):
            for dt, cols in dests.items():
                for dc in cols:
                    cs = [c for c in self.plano[tab]["colunas"][dt] if c["destino"] == dc]
                    if dc == "velocidade":  # S9-A2: a pausa (0 depois de > 0) pelo grupo de leitura
                        self.assertEqual({c["coluna"] for c in cs}, {PAUSA}, (tab, dt, dc))
                    else:
                        self.assertEqual({c.get("regra") for c in cs}, {R}, (tab, dt, dc))
                    self.assertTrue(all(c.get("pendencia_se_nulo") for c in cs), (tab, dt, dc))


if __name__ == "__main__":
    unittest.main()
