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
        a = (1, 9, 1, 1, 1, D(2024, 5, 3), "1400", D(2024, 5, 1), "0900")
        for altas in ([(9, None, None)], [(9, D(2024, 5, 2), "1000")]):  # sem alta, ou alta antes do início
            cm, p = self._mk([a], altas)
            v, pend = self._rodar(cm, p, a)
            self.assertIsNone(v["data_hora_fim"], altas)
            self.assertIn("periodo_invertido", pend)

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

if __name__ == "__main__":
    unittest.main()
