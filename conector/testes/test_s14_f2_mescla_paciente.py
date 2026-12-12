"""S14-F2: conciliação do paciente com o registro da pessoa completado pela mescla de outra tabela.

Execuções 48 e 109 do ensaio_pc14: paciente `conferido=false` só pela soma (3 de 47.063 linhas). O paciente gravou a
pessoa com o nome da mãe vazio; a TBPROFIS adotou a mesma pessoa (pelo CPF) e a mescla não destrutiva (ADR 0007, 20)
preencheu a coluna vazia, sem rastro de edição. O resumo guardado na gravação ficou velho para sempre.

Pelo `Carga.conciliar` real, com o banco falso: a linha só é aceita com as duas provas (adoção registrada por outra
tabela no mesmo registro e o resumo guardado igual ao do destino com colunas preenchíveis vazias). Valor trocado, coluna
que não é da pessoa, sem a adoção registrada ou com rastro de edição continua divergente.
"""
import datetime
import unittest

from sante_conector import carga

NASC = datetime.date(1980, 1, 2)


def _linha(chave, mae, situacao="ativo", pront=10, ed=0):
    # posições do DESTINO["paciente"]: chave, prontuário, nascimento, cpf, situação, nome, mãe, cns, óbito, editado
    return (chave, pront, NASC, "52998224725", situacao, "NOME TESTE", mae, None, None, ed)


def _gravado(mae, situacao="ativo", pront=10):
    """O resumo que a gravação do paciente guardou (o mesmo `resumo` do lado da origem)."""
    return carga.resumo((pront, NASC, "52998224725", situacao, b"NOME TESTE", mae, None, None))


class _Cursor:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *a):
        pass


class _Carga(carga.Carga):
    def __init__(self, linhas, adotadas, gravados):
        super().__init__(None, None, "ctl", 1, 1)
        self.tabelas = ["RICADPAC"]
        self.linhas, self.adotadas, self.consultas_prova = linhas, adotadas, 0
        self.vistas["RICADPAC"] = {x[0] for x in linhas}
        self.existente["RICADPAC"] = {x[0]: (100 + i, b"", gravados[x[0]], None, None) for i, x in enumerate(linhas)}
        for k, hd in gravados.items():
            carga.tabela(self.origem, "paciente", carga.ResumoOrigem)[k] = hd.hex()

    def _c(self):
        return _Cursor()

    def _todas(self, sql, args=()):
        if "o2.entidade_destino='pessoa_fisica'" in sql:
            self.consultas_prova += 1
            return [(k,) for k in args if k in self.adotadas]
        if "co.entidade_destino='paciente'" in sql and "JOIN pessoa_fisica" in sql:
            return list(self.linhas)
        return []


def _conciliar(linhas, adotadas, gravados):
    c = _Carga(linhas, adotadas, gravados)
    return c, c.conciliar({"RICADPAC": len(linhas)})["entidades"]["paciente"]


class MesclaDoPaciente(unittest.TestCase):
    def test_coluna_vazia_preenchida_pela_adocao_de_outra_tabela_confere(self):
        # antes da S14-F2: conferido False (a soma do guardado com a mãe vazia contra o destino com a mãe preenchida)
        c, r = _conciliar([_linha("1", "MAE DESTINO"), _linha("2", "OUTRA")],
                          {"1"}, {"1": _gravado(None), "2": _gravado(b"OUTRA")})
        self.assertTrue(r["conferido"])
        self.assertEqual(r["mesclados_por_adocao"], 1)
        self.assertEqual(r["editados_no_destino"], 0)
        self.assertEqual(c.consultas_prova, 1)  # só a linha divergente vai à prova

    def test_valor_trocado_nao_e_mescla(self):
        _, r = _conciliar([_linha("1", "MAE DESTINO")], {"1"}, {"1": _gravado(b"MAE ORIGEM")})
        self.assertFalse(r["conferido"])
        self.assertEqual(r["mesclados_por_adocao"], 0)

    def test_sem_adocao_registrada_por_outra_tabela_diverge(self):
        _, r = _conciliar([_linha("1", "MAE DESTINO")], set(), {"1": _gravado(None)})
        self.assertFalse(r["conferido"])
        self.assertEqual(r["mesclados_por_adocao"], 0)

    def test_coluna_do_paciente_nao_e_preenchivel(self):
        # a situação é do paciente, não da pessoa: a adoção da pessoa nunca a explica
        _, r = _conciliar([_linha("1", None, situacao="inativo")], {"1"}, {"1": _gravado(None, situacao="ativo")})
        self.assertFalse(r["conferido"])

    def test_rastro_de_edicao_segue_como_edicao(self):
        c, r = _conciliar([_linha("1", "MAE DESTINO", ed=1)], {"1"}, {"1": _gravado(None)})
        self.assertEqual(r["editados_no_destino"], 1)
        self.assertEqual(r["mesclados_por_adocao"], 0)
        self.assertEqual(c.consultas_prova, 0)

    def test_todas_iguais_nao_consultam_a_prova(self):
        c, r = _conciliar([_linha("1", "M")], {"1"}, {"1": _gravado(b"M")})
        self.assertTrue(r["conferido"])
        self.assertEqual(c.consultas_prova, 0)


if __name__ == "__main__":
    unittest.main()
