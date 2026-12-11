"""S10-R1 (10/12/2026): cauda de recusas, regras do motor, pelo COMPORTAMENTO do motor de colunas (`_valores` sobre o
plano real do mapa) e com os TIPOS REAIS da origem (lidos do catálogo da cópia: RICTRLOC.REG e RICADINT.REG INTEGER,
ENTRADA/SAIDA/ALTA DATE, HORAENT/HORASAI VARCHAR(4) HHMM; AGDIASINDISP.DATA_* DATE e HR_* TIMESTAMP). Só dados falsos.
- ocupação de leito com o fim antes do início (4 no ensaio): fim = início da próxima ocupação da mesma internação, ou a
  alta posterior ao início, ou NULL (vigente), com a pendência periodo_invertido aberta; nunca a recusa pelo CHECK;
- bloqueio da agenda 00:00 a 00:00 no mesmo dia: o dia inteiro (fim 00:00 do dia seguinte), pendência fim_do_dia."""
import datetime
import unittest

from sante_conector import carga_mapa

try:
    from testes import test_cpe_c4_resultado as C4
except ImportError:
    import test_cpe_c4_resultado as C4

D = datetime.date
TS = datetime.datetime


class OcupacaoComFimInvertido(unittest.TestCase):
    COLS = ["COD", "REG", "BLOCO", "ACOMOD", "LEITO", "ENTRADA", "HORAENT", "SAIDA", "HORASAI"]

    def _mk(self, linhas, altas):
        dados = {"RICTRLOC": (self.COLS, linhas),
                 "RICADINT": (["REG", "ALTA", "HORASAI"], altas),
                 "RILEITOS": (["ID", "BLOCO", "ACOMOD", "LEITO"], []), "RIACOMOD": (["BLOCO", "ACOMOD"], []),
                 "RIBLOCOS": (["BLOCO"], [])}
        cm = C4._mk(dados, {"RICADINT": {str(r[0]): C4.gravada(100 + r[0]) for r in altas}},
                    chaves={"RICTRLOC": ["COD"], "RICADINT": ["REG"], "RILEITOS": ["ID"],
                            "RIACOMOD": ["BLOCO", "ACOMOD"], "RIBLOCOS": ["BLOCO"]})
        p = C4._plano("RICTRLOC")
        cm._fim_proxima = cm._preparar_fim_pela_proxima(p)
        return cm, p

    def _rodar(self, cm, p, linha):
        lin = C4._linha(p, **dict(zip(self.COLS, linha)))
        cm.info = {dt: {c["destino"]: (False, C4._tipo(c["destino"]), None, False, None) for c in p["colunas"][dt]}
                   for dt in p["destinos"]}
        chave = "h:%s#1" % carga_mapa.hash_linha([lin[c] for c in p["lidas"]])  # a chave do `_linhas` sem chave
        vals, _, pend, _, _ = cm._valores(dict(p, duas_fases=set()), lin, chave)
        v, pend = {dt: (dict(x[0][1]) if x else None) for dt, x in (vals or {}).items()}, [x[0] for x in pend]
        return v["ocupacao_leito"], pend

    def test_invertido_com_proxima_ocupacao_fecha_na_proxima(self):
        a = (1, 7, 1, 1, 1, D(2024, 5, 3), "1000", D(2024, 5, 2), "0900")  # saída 1 dia antes da entrada
        b = (2, 7, 1, 1, 2, D(2024, 5, 4), "0830", None, None)
        c = (3, 7, 1, 1, 3, D(2024, 5, 9), "0700", D(2024, 5, 10), "1200")
        cm, p = self._mk([a, b, c], [(7, D(2024, 5, 20), "1500")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual(v["data_hora_inicio"], TS(2024, 5, 3, 10, 0))
        self.assertEqual(v["data_hora_fim"], TS(2024, 5, 4, 8, 30))  # o início da próxima, não a alta
        self.assertIn("periodo_invertido", pend)

    def test_mesmo_dia_hora_invertida_sem_proxima_fecha_na_alta(self):
        a = (1, 8, 1, 1, 1, D(2024, 5, 3), "1400", D(2024, 5, 3), "0900")  # HORASAI VARCHAR menor
        cm, p = self._mk([a], [(8, D(2024, 5, 6), "1100")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual(v["data_hora_fim"], TS(2024, 5, 6, 11, 0))
        self.assertIn("periodo_invertido", pend)

    def test_sem_proxima_e_sem_alta_fica_vigente(self):
        """S10-R1C: vigente é fim nulo E situação 'ativa' (a DDL: internacao_vigente_id), nunca "encerrada sem fim"."""
        a = (1, 9, 1, 1, 1, D(2024, 5, 3), "1400", D(2024, 5, 1), "0900")
        for altas in ([(9, None, None)], []):  # internação sem alta, ou sem a linha da internação
            cm, p = self._mk([a], altas)
            v, pend = self._rodar(cm, p, a)
            self.assertIsNone(v["data_hora_fim"], altas)
            self.assertEqual(v["situacao"], "ativa", altas)
            self.assertIn("periodo_invertido", pend)

    def test_alta_antes_do_inicio_mantem_a_recusa_pelo_check(self):
        """S10-R1C: sem próxima e com a alta no início ou antes não há fim coerente nem vigente: o fim invertido da
        origem fica (a recusa pelo CHECK ck_ocupacao_leito_periodo), sem o aviso de correção."""
        a = (1, 9, 1, 1, 1, D(2024, 5, 3), "1400", D(2024, 5, 1), "0900")
        cm, p = self._mk([a], [(9, D(2024, 5, 2), "1000")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual(v["data_hora_fim"], TS(2024, 5, 1, 9, 0))
        self.assertLess(v["data_hora_fim"], v["data_hora_inicio"])
        self.assertEqual(v["situacao"], "encerrada")
        self.assertNotIn("periodo_invertido", pend)

    def test_s11b_inversao_curta_com_alta_no_dia_da_saida_colapsa_na_saida(self):
        """S11-B (medido na cópia: 3 linhas, 1 a 2 dias de inversão, sem próxima, alta no dia da saída ou no do início
        sem passar dele): o início registrado é posterior à alta; o período colapsa no menor entre a saída e a alta
        (início = fim, encerrada), com a pendência periodo_invertido aberta; nunca a recusa nem o descarte."""
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0900", D(2024, 5, 1), "1500")  # saída 18 h antes do início
        cm, p = self._mk([a], [(9, D(2024, 5, 1), "1600")])  # alta depois da saída e antes do início
        v, pend = self._rodar(cm, p, a)
        self.assertEqual(v["data_hora_inicio"], TS(2024, 5, 1, 15, 0))
        self.assertEqual(v["data_hora_fim"], TS(2024, 5, 1, 15, 0))
        self.assertEqual(v["situacao"], "encerrada")
        self.assertIn("periodo_invertido", pend)

    def test_s11b_inversao_curta_com_alta_antes_da_saida_colapsa_na_alta(self):
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0800", D(2024, 5, 1), "0700")  # 1 dia e 1 h de inversão
        cm, p = self._mk([a], [(9, D(2024, 5, 1), "0600")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual((v["data_hora_inicio"], v["data_hora_fim"]), (TS(2024, 5, 1, 6, 0), TS(2024, 5, 1, 6, 0)))
        self.assertIn("periodo_invertido", pend)

    def test_s11bc_ponto_coberto_pela_ocupacao_anterior_vai_ao_fim_dela(self):
        """S11-BC (revisão: as 3 linhas medidas têm ocupação anterior na mesma internação): o ponto do colapso nunca
        cai dentro de outro período do grupo (o paciente em dois leitos ao mesmo tempo); vai ao fim do anterior."""
        ant = (0, 9, 1, 1, 2, D(2024, 4, 28), "1000", D(2024, 5, 1), "1700")  # cobre a saída de 15 h
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0900", D(2024, 5, 1), "1500")
        cm, p = self._mk([ant, a], [(9, D(2024, 5, 1), "1800")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual((v["data_hora_inicio"], v["data_hora_fim"]), (TS(2024, 5, 1, 17, 0), TS(2024, 5, 1, 17, 0)))
        self.assertEqual(v["situacao"], "encerrada")
        self.assertIn("periodo_invertido", pend)
        va, _ = self._rodar(cm, p, ant)  # o anterior fica como está, sem sobreposição com o ponto
        self.assertEqual(va["data_hora_fim"], TS(2024, 5, 1, 17, 0))

    def test_s11bc_anterior_terminando_na_saida_nao_desloca(self):
        ant = (0, 9, 1, 1, 2, D(2024, 4, 28), "1000", D(2024, 5, 1), "1500")  # troca de leito no mesmo instante
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0900", D(2024, 5, 1), "1500")
        cm, p = self._mk([ant, a], [(9, D(2024, 5, 1), "1800")])
        v, _ = self._rodar(cm, p, a)
        self.assertEqual(v["data_hora_fim"], TS(2024, 5, 1, 15, 0))

    def test_s12b2_anterior_passando_da_alta_colapsa_no_fim_dele(self):
        """S12-B2 (as 2 recusas medidas: outra ocupação do grupo termina 1 e 5 dias depois da alta): o ponto vai ao
        fim do período que o cobre, mesmo além da alta (data que a origem registrou, nenhuma inventada), com o aviso;
        o anterior fica como está e a linha não é descartada nem recusada."""
        ant = (0, 9, 1, 1, 2, D(2024, 4, 28), "1000", D(2024, 5, 1), "1900")
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0900", D(2024, 5, 1), "1500")
        cm, p = self._mk([ant, a], [(9, D(2024, 5, 1), "1800")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual((v["data_hora_inicio"], v["data_hora_fim"]), (TS(2024, 5, 1, 19, 0), TS(2024, 5, 1, 19, 0)))
        self.assertEqual(v["situacao"], "encerrada")
        self.assertIn("periodo_invertido", pend)
        self.assertIn("ponto_apos_alta", pend)  # S12-B2C: o aviso próprio do ponto além da alta
        va, _ = self._rodar(cm, p, ant)
        self.assertEqual(va["data_hora_fim"], TS(2024, 5, 1, 19, 0))

    def test_s12b2c_cobertura_longa_alem_da_alta_mantem_a_recusa(self):
        """S12-B2C (revisão): o fim vizinho meses depois da alta (digitação provável) não arrasta a ocupação: além de
        `_ALEM_DA_ALTA`, fica o fim da origem e a recusa pelo CHECK, sem aviso de colapso."""
        ant = (0, 9, 1, 1, 2, D(2024, 4, 28), "1000", D(2024, 9, 1), "1900")
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0900", D(2024, 5, 1), "1500")
        cm, p = self._mk([ant, a], [(9, D(2024, 5, 1), "1800")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual(v["data_hora_fim"], TS(2024, 5, 1, 15, 0))
        self.assertLess(v["data_hora_fim"], v["data_hora_inicio"])
        self.assertNotIn("periodo_invertido", pend)
        self.assertNotIn("ponto_apos_alta", pend)

    def test_s12b2c_cadeia_de_periodos_dentro_do_teto(self):
        """S12-B2C: dois períodos encadeados cobrem o ponto; ele vai ao fim do último (5 dias além da alta, dentro do
        teto), com os dois avisos."""
        p1 = (0, 9, 1, 1, 2, D(2024, 4, 28), "1000", D(2024, 5, 1), "1700")  # cobre a saída de 15 h
        p2 = (2, 9, 1, 1, 3, D(2024, 5, 1), "1700", D(2024, 5, 6), "1200")  # cobre o fim do p1
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0900", D(2024, 5, 1), "1500")
        cm, p = self._mk([p1, p2, a], [(9, D(2024, 5, 1), "1800")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual((v["data_hora_inicio"], v["data_hora_fim"]), (TS(2024, 5, 6, 12, 0), TS(2024, 5, 6, 12, 0)))
        self.assertIn("periodo_invertido", pend)
        self.assertIn("ponto_apos_alta", pend)

    def test_s12b2c_cadeia_alem_do_teto_mantem_a_recusa(self):
        p1 = (0, 9, 1, 1, 2, D(2024, 4, 28), "1000", D(2024, 5, 1), "1700")
        p2 = (2, 9, 1, 1, 3, D(2024, 5, 1), "1700", D(2024, 5, 9), "1200")  # a cadeia passa 7 dias além da alta
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0900", D(2024, 5, 1), "1500")
        cm, p = self._mk([p1, p2, a], [(9, D(2024, 5, 1), "1800")])
        v, pend = self._rodar(cm, p, a)
        self.assertLess(v["data_hora_fim"], v["data_hora_inicio"])
        self.assertNotIn("periodo_invertido", pend)

    def test_s12b2c_ponto_exatamente_na_alta_sem_aviso_de_alem(self):
        """O período que cobre o ponto termina na própria alta: colapsa na alta, sem `ponto_apos_alta`."""
        ant = (0, 9, 1, 1, 2, D(2024, 4, 28), "1000", D(2024, 5, 1), "1800")
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0900", D(2024, 5, 1), "1500")
        cm, p = self._mk([ant, a], [(9, D(2024, 5, 1), "1800")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual((v["data_hora_inicio"], v["data_hora_fim"]), (TS(2024, 5, 1, 18, 0), TS(2024, 5, 1, 18, 0)))
        self.assertIn("periodo_invertido", pend)
        self.assertNotIn("ponto_apos_alta", pend)

    def test_s11b_inversao_curta_sem_alta_segue_vigente(self):
        a = (1, 9, 1, 1, 1, D(2024, 5, 2), "0800", D(2024, 5, 1), "0700")
        cm, p = self._mk([a], [(9, None, None)])
        v, _ = self._rodar(cm, p, a)
        self.assertIsNone(v["data_hora_fim"])
        self.assertEqual(v["data_hora_inicio"], TS(2024, 5, 2, 8, 0))

    def test_periodo_certo_nao_muda_e_sem_aviso(self):
        a = (1, 7, 1, 1, 1, D(2024, 5, 3), "1000", D(2024, 5, 4), "0900")
        cm, p = self._mk([a], [(7, D(2024, 5, 20), "1500")])
        v, pend = self._rodar(cm, p, a)
        self.assertEqual(v["data_hora_fim"], TS(2024, 5, 4, 9, 0))
        self.assertNotIn("periodo_invertido", pend)
        self.assertEqual(cm._fim_proxima[("ocupacao_leito", "data_hora_fim")], {})  # nada guardado na memória

    def test_sincronizar_da_linha_mudada_tem_o_mesmo_resultado_da_carga(self):
        """O preparo lê a origem inteira (não o lote): a linha relida sozinha pelo Sincronizar dá o mesmo fim."""
        a = (1, 7, 1, 1, 1, D(2024, 5, 3), "1000", D(2024, 5, 2), "0900")
        b = (2, 7, 1, 1, 2, D(2024, 5, 4), "0830", None, None)
        cm, p = self._mk([a, b], [(7, None, None)])
        cm.sinc = True
        v, _ = self._rodar(cm, p, a)
        self.assertEqual(v["data_hora_fim"], TS(2024, 5, 4, 8, 30))

    def test_mapa_declara_a_regra(self):
        c = [x for x in C4._plano("RICTRLOC")["colunas"]["ocupacao_leito"] if x["destino"] == "data_hora_fim"]
        self.assertEqual(c[0].get("fim_pela_proxima"), "REG:RICADINT.REG:ALTA,HORASAI")


class BloqueioDiaInteiro(unittest.TestCase):
    def test_conversor(self):
        f = carga_mapa.data_hora_fim_do_dia
        meia = TS(1899, 12, 30, 0, 0)
        self.assertEqual(f(D(2024, 5, 3), meia, D(2024, 5, 3), meia), (TS(2024, 5, 4), "fim_do_dia"))
        self.assertEqual(f(D(2024, 5, 3), meia, D(2024, 5, 3), TS(1899, 12, 30, 8)), (TS(2024, 5, 4), "fim_do_dia"))
        self.assertEqual(f(D(2024, 5, 5), meia, D(2024, 5, 3), meia), (TS(2024, 5, 5), None))  # vários dias: 00:00
        self.assertEqual(f(D(2024, 5, 3), TS(1899, 12, 30, 17), D(2024, 5, 3), meia)[0], TS(2024, 5, 3, 17))
        self.assertEqual(f(None, meia, D(2024, 5, 3), meia)[0], None)

    def test_pelo_motor(self):
        p = C4._plano("AGDIASINDISP")
        cm = C4._mk({"AGCADAGENDA": (["ID_CADAGENDA"], [(3,)]), "AGCADEIRA": (["ID_CADEIRA"], [(4,)])},
                    {"AGCADAGENDA": {"3": C4.gravada(30)}, "AGCADEIRA": {"4": C4.gravada(40)}})
        meia = TS(1899, 12, 30, 0, 0)
        lin = C4._linha(p, ID_DIASINDISP=1, ID_CADAGENDA=3, ID_CADEIRA=4, DATA_INICIAL=D(2024, 5, 3),
                        HR_INICIO_INICIAL=meia, DATA_FINAL=D(2024, 5, 3), HR_FIM_FINAL=meia, MOTIVO="x")
        v, pend, _ = C4._rodar(cm, p, lin)
        self.assertEqual((v["bloqueio_agenda"]["inicio_em"], v["bloqueio_agenda"]["fim_em"]),
                         (TS(2024, 5, 3), TS(2024, 5, 4)))
        self.assertIn("fim_do_dia", pend)


class ItemDoPedidoRepetido(unittest.TestCase):
    """GEDESPDS completa o item do pedido pela (OQUE, ANO, DOC, SEQ), que a GELANPED repete: a menor chave (ID), com o
    aviso escolha_pelo_menor, e nunca pai_ambiguo. Tipos reais: OQUE CHAR, ANO/DOC/SEQ e ID inteiros."""
    def test_dois_itens_iguais_escolhe_o_menor_id(self):
        p = C4._plano("GEDESPDS")
        cols = ["ID", "OQUE", "ANO", "DOC", "SEQ", "ITEM"]
        cm = C4._mk({"GELANPED": (cols, [(90, "P", 2024, 5, 1, 7), (40, "P", 2024, 5, 1, 7), (41, "P", 2024, 6, 1, 7)])},
                    {"GELANPED": {"90": C4.gravada(900), "40": C4.gravada(400), "41": C4.gravada(410)}},
                    chaves={"GELANPED": ["ID"], "GEDESPDS": ["ANO", "OQUE", "DOC", "SEQ"]})
        lin = C4._linha(p, OQUE="P", ANO=2024, DOC=5, SEQ=1, DESCRICAO="servico")
        v, pend, rec = C4._rodar(cm, p, lin)
        self.assertEqual(str(v["pedido_compra_item"]["id"]), "400")
        self.assertIn("escolha_pelo_menor", pend)
        self.assertNotIn("pai_ambiguo", pend)

    def _pedido(self, linhas):
        p = C4._plano("GEDESPDS")
        cols = ["ID", "OQUE", "ANO", "DOC", "SEQ", "ITEM"]
        cm = C4._mk({"GELANPED": (cols, linhas)}, {"GELANPED": {str(r[0]): C4.gravada(10 * r[0]) for r in linhas}},
                    chaves={"GELANPED": ["ID"], "GEDESPDS": ["ANO", "OQUE", "DOC", "SEQ"]})
        return C4._rodar(cm, p, C4._linha(p, OQUE="P", ANO=2024, DOC=5, SEQ=1, DESCRICAO="servico"))

    def test_itens_diferentes_fica_pai_ambiguo(self):
        """S10-R1C: candidatos com ITEM diferente (ou nulo): nunca o insumo errado, a trava pai_ambiguo fica."""
        for linhas in ([(90, "P", 2024, 5, 1, 7), (40, "P", 2024, 5, 1, 8)],
                       [(90, "P", 2024, 5, 1, 7), (40, "P", 2024, 5, 1, None)]):
            v, pend, rec = self._pedido(linhas)
            self.assertIn("pai_ambiguo", pend, linhas)
            self.assertNotIn("escolha_pelo_menor", pend, linhas)
            self.assertNotEqual(str((v.get("pedido_compra_item") or {}).get("id")), "400", linhas)

    def test_mapa_declara_o_desempate_so_com_item_igual(self):
        from sante_conector import mapa
        ps = mapa.passos_ref("GELANPED.(OQUE,ANO,DOC,SEQ)=(OQUE,ANO,DOC,SEQ)>min:ID+ITEM")
        self.assertEqual((ps[-1]["escolha"], ps[-1]["escolha_igual"]), (("min", "ID"), "ITEM"))

if __name__ == "__main__":
    unittest.main()
