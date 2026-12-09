"""Rodada G (G1, 30/11/2026): achados F3-1 a F3-3 da revisão da rodada F, pelo COMPORTAMENTO do motor de colunas
(`_valores` com as declarações reais de L6-16.tsv e L6-04.tsv). Sem banco, só dados falsos.
- `COL==OUTRA` e o `pendencia_se:` que governa a pendência no lugar do `se:` da coluna: a sala com início = fim da
  agenda web grava os dois nulos COM o aviso agenda_web_sem_janela;
- sala_nao_informada_na_origem só com SALA 0 ou vazia na origem (G3-1: as 39 da ProntoCardio são 0); a sala
  inexistente de outro número fica com o pai_inexistente do motor; a sala existente e recusada segue pai_pendente;
- convênio 0 (não informado): tipo_cobertura e fonte pagadora nulos, com fonte_pagadora_nao_informada (decisão 72);
- REPACAGD pela categoria de código único consulta, como a REAGECRI."""
import csv
import datetime
import os
import unittest

from sante_conector import carga_mapa, mapa
try:  # descoberta pelo pacote (conector.sh testes) ou direta
    from testes._motor_recusas_falso import motor, gravada, recusada
except ImportError:
    from _motor_recusas_falso import motor, gravada, recusada

DECL = os.path.join(os.path.dirname(__file__), "..", "mapa", "declarado", "colunas.d")
H = datetime.time


def _decl(arq, tab, destinos):
    with open(os.path.join(DECL, arq), encoding="utf-8") as f:
        rs = [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
              if r["tabela"] == tab and r["destino"] in destinos]
    cols = []
    for r in rs:  # a coluna como o plano a monta (carga_mapa, leitura da via), só com as opções usadas aqui
        via = r["via"].split(";") if r["via"] else []
        ref = next((x[4:] for x in via if x.startswith("ref:")), "")
        c = {"coluna": r["coluna"], "destino": r["destino"].split(".", 1)[1], "depara": "", "valores": None,
             "regra": r["regra"] or ("chave_origem" if ref else ""), "referencia": ref}  # a regra vazia: a do dicionário
        for pre, k in (("se:", "se"), ("pendencia_se:", "pendencia_se")):
            v = [mapa.condicao(x[len(pre):]) for x in via if x.startswith(pre)]
            if v:
                assert v[0], (r["coluna"], pre)
                c[k] = v[0]
        psn = [x[18:] for x in via if x.startswith("pendencia_se_nulo:")]
        if psn:
            c["pendencia_se_nulo"] = psn[0]
        cols.append(c)
    return cols


def _rodar(cm, tab, dt, cols, linha):
    cm.info = {dt: {c["destino"]: (True, "bigint" if c["destino"].endswith("_id") else "varchar", None, False, None)
                    for c in cols}}
    p = {"tabela": tab, "destinos": [dt], "opcoes": {dt: {}}, "colunas": {dt: cols}, "duas_fases": set()}
    vals, _, pend, recusa, _ = cm._valores(p, linha, "1")
    return (vals[dt][0][1] if vals and vals.get(dt) else None), [x[0] for x in pend], recusa


class CondicaoIgual(unittest.TestCase):
    def test_condicao_e_cond(self):
        cd = mapa.condicao("A==B")
        self.assertEqual((cd["coluna"], cd["igual"], cd["regra"]), ("A", "B", ""))
        self.assertNotIn("igual", mapa.condicao("A<>B"))
        c = motor()
        self.assertTrue(c._cond({"A": H(7, 0), "B": H(7, 0)}, cd))
        self.assertTrue(c._cond({"A": " 7 ", "B": "7"}, cd))
        self.assertFalse(c._cond({"A": H(7, 0), "B": H(19, 0)}, cd))
        self.assertFalse(c._cond({"A": None, "B": H(19, 0)}, cd))  # alguma nula: fora (não é janela vazia)
        self.assertFalse(c._cond({"A": None, "B": None}, cd))
        lidas = []
        carga_mapa._ler_cond(cd, lidas.append)
        self.assertEqual(lidas, ["A", "B"])

    def test_nenhuma_linha_do_mapa_com_se_e_pendencia_se_alem_da_janela(self):
        juntas = []
        for arq in sorted(os.listdir(DECL)):
            with open(os.path.join(DECL, arq), encoding="utf-8") as f:
                for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                    via = (r.get("via") or "").split(";")
                    if any(x.startswith("se:") for x in via) and any(x.startswith("pendencia_se:") for x in via):
                        juntas.append((r["tabela"], r["coluna"]))
        # além da janela da agenda web: a substituição sem troca (L''3) e os horários do ato cirúrgico (decisão 101),
        # em que o `se:` escolhe a concorrente e o `pendencia_se:` só limita o aviso à linha com o ato
        self.assertEqual(sorted(set(juntas)), sorted({
            ("CCSALAS", "HORARIO_INICIAL_AGENDA_WEB"), ("PREXTRATOITEM_SUBST", "ID_PRCHKGERAL"),
            ("CCCADCIR", "#data_hora:DATA,HORA_IA"), ("CCCADCIR", "#data_hora:DATA,HORA_TA,HORA_IA"),
            ("CCCADCIR", "#data_hora:DATA,HORA_I"), ("CCCADCIR", "#data_hora:DATA,HORA_T,HORA_I"),
            # S8-D2 (decisão 149): o `se:` anula o peso de 1000 kg ou mais e o `pendencia_se:` deixa o aviso
            # peso_fora_da_faixa só nessa linha (teste pelo motor em test_s8d2_sobras)
            ("CCCADCIR", "PESO")}))


class JanelaVaziaComAviso(unittest.TestCase):
    """F3-1: o `se:A<>B` anula a coluna e o `pendencia_se:A==B` (no lugar do `se:`) deixa o aviso."""
    def _sala(self, ini, fim):
        cols = _decl("L6-16.tsv", "CCSALAS", ("sala_cirurgica.agenda_web_inicio", "sala_cirurgica.agenda_web_fim"))
        self.assertEqual(len(cols), 2)
        v, pend, recusa = _rodar(motor(), "CCSALAS", "sala_cirurgica", cols,
                                 {"HORARIO_INICIAL_AGENDA_WEB": ini, "HORARIO_FINAL_AGENDA_WEB": fim})
        self.assertIsNone(recusa)
        return v["agenda_web_inicio"], v["agenda_web_fim"], pend

    def test_inicio_igual_ao_fim_grava_nulos_com_aviso(self):
        self.assertEqual(self._sala(H(7, 0), H(7, 0)), (None, None, ["agenda_web_sem_janela"]))

    def test_janela_real_grava_sem_aviso(self):
        ini, fim, pend = self._sala(H(7, 0), H(19, 0))
        self.assertTrue(ini is not None and fim is not None)
        self.assertEqual(pend, [])

    def test_sem_horario_na_origem_sem_aviso_de_janela(self):
        self.assertEqual(self._sala(None, None), (None, None, []))


class SalaDaAgenda(unittest.TestCase):
    """F3-2 e G3-1: sala_nao_informada_na_origem com SALA 0 ou vazia (o caso real); a inexistente de outro número sai
    com o pai_inexistente do motor; a existente recusada segue pai_pendente."""
    def _agenda(self, sala):
        cm = motor(dados={"CCSALAS": (["COD"], [(1,), (2,)])}, existente={"CCSALAS": {"1": recusada(
            "restricao_destino_4025"), "2": gravada(72)}})
        cols = _decl("L6-16.tsv", "CCAGENDA", ("agendamento_cirurgico.sala_cirurgica_id",))
        return _rodar(cm, "CCAGENDA", "agendamento_cirurgico", cols, {"SALA": sala})

    def test_sala_zero_entra_nula_com_o_aviso(self):
        for sala in (0, None):
            v, pend, recusa = self._agenda(sala)
            self.assertIsNone(v["sala_cirurgica_id"])
            self.assertIn("sala_nao_informada_na_origem", pend)
            self.assertIsNone(recusa)

    def test_sala_de_outro_numero_inexistente_fica_com_pai_inexistente(self):
        v, pend, recusa = self._agenda(9)
        self.assertIsNone(v["sala_cirurgica_id"])
        self.assertNotIn("sala_nao_informada_na_origem", pend)
        self.assertIn("pai_inexistente", pend)

    def test_sala_existente_recusada_fica_pai_pendente_sem_o_aviso(self):
        v, pend, recusa = self._agenda(1)
        self.assertNotIn("sala_nao_informada_na_origem", pend)
        self.assertIn("pai_pendente", pend + [recusa[0] if recusa else None])

    def test_sala_gravada(self):
        v, pend, recusa = self._agenda(2)
        self.assertEqual((v["sala_cirurgica_id"], pend, recusa), (72, [], None))


class ConvenioNaoInformado(unittest.TestCase):
    """F3-3 (decisão 72): CONV 0 não presume a cobertura convênio: tipo_cobertura e fonte nulos, com o aviso."""
    def _agenda(self, conv):
        cm = motor(existente={"TBCONVEN": {"5": gravada(905)}})
        cols = _decl("L6-16.tsv", "CCAGENDA", ("agendamento_cirurgico.fonte_pagadora_id",
                                               "agendamento_cirurgico.tipo_cobertura"))
        self.assertEqual(len(cols), 2)
        v, pend, recusa = _rodar(cm, "CCAGENDA", "agendamento_cirurgico", cols, {"CONV": conv})
        self.assertIsNone(recusa)
        return v["tipo_cobertura"], v["fonte_pagadora_id"], pend

    def test_convenio_zero(self):
        self.assertEqual(self._agenda(0), (None, None, ["fonte_pagadora_nao_informada"]))

    def test_convenio_informado(self):
        self.assertEqual(self._agenda(5), ("convenio", 905, []))

    def test_convenio_inexistente_nao_e_nao_informado(self):
        cob, fonte, pend = self._agenda(7)
        self.assertEqual((cob, fonte), ("convenio", None))  # o CHECK da fonte recusa: pai inexistente visível
        self.assertNotIn("fonte_pagadora_nao_informada", pend)


class CategoriaPeloCodigo(unittest.TestCase):
    def test_repacagd_como_a_reagecri(self):
        with open(os.path.join(DECL, "L6-04.tsv"), encoding="utf-8") as f:
            r = [x for x in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
                 if x["tabela"] == "REPACAGD" and x["destino"] == "agenda_servico.categoria_agenda_id"]
        self.assertEqual([x["coluna"] for x in r], ["=consulta"])
        self.assertIn("cod:categoria_agenda.codigo", r[0]["via"].split(";"))


if __name__ == "__main__":
    unittest.main()
