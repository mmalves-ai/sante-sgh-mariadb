"""A imagem sintética acompanha o mapa (S14-T2b): a carga ponta a ponta do painel (plataforma-onboarding) parava em
"sem as colunas do mapa" e na leitura do pai pela encadeada porque o mapa passou a ler colunas que as fatias da imagem
não tinham (TBPROSUS.CODSUS, SIRESOBS.DATA, SILANEXA.DATA e ID_SITPEQV, SIHISTVLREFEXAME.REFINI, REFFIN e UNIDADE).
Sem banco e sem Firebird: monta as tabelas como `sintetica.gerar` (L3, forma do mapa e fatias, a primeira vence) e
confere contra o plano real do mapa."""
import random
import re
import unittest
from pathlib import Path

from sante_conector import carga_mapa, mapa, sintetica

DECLARADO = Path(__file__).resolve().parents[1] / "mapa" / "declarado" / "colunas.d"


def _imagem():
    criadas, alt, por_fatia = {}, [], {}
    sintetica._sem_tabelas(sintetica.DDL + sintetica.DDL_MAPA, criadas, alt)
    for f in sintetica.fatias_disponiveis():
        antes = set(criadas)
        sintetica._sem_tabelas(sintetica.modulo_fatia(f).DDL, criadas, alt)
        por_fatia[f] = {t: list(criadas[t]) for t in set(criadas) - antes}
    return criadas, por_fatia


class ImagemSinteticaAcompanhaOMapa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.criadas, cls.por_fatia = _imagem()

    def test_colunas_lidas_pelo_plano_existem_na_imagem(self):
        plano = carga_mapa.planejar(mapa.carregar_execucao(), set(self.criadas))
        self.assertGreater(len(plano), 1000)
        faltam = {p["tabela"]: [c for c in p["lidas"] if c not in self.criadas[p["tabela"]]] for p in plano}
        self.assertEqual({t: c for t, c in faltam.items() if c}, {})

    def test_coluna_do_pai_lida_pela_encadeada_existe_na_imagem(self):
        refs = set()
        for arq in DECLARADO.glob("*.tsv"):
            refs.update(re.findall(r"ref:([A-Z0-9_]+)>([A-Z0-9_]+)", arq.read_text(encoding="utf8")))
        com_tabela = [(t, c) for t, c in refs if t in self.criadas]
        self.assertIn(("TBPROSUS", "CODSUS"), com_tabela)
        self.assertEqual(sorted((t, c) for t, c in com_tabela if c not in self.criadas[t]), [])

    def test_linhas_de_cada_fatia_tem_a_largura_da_tabela(self):
        erradas = []
        for f, tabs in self.por_fatia.items():
            m = sintetica.modulo_fatia(f)

            def ins(tab, vals, f=f, tabs=tabs):
                if tab in tabs and len(vals) != len(tabs[tab]):
                    erradas.append((f, tab, len(vals), len(tabs[tab])))

            m.linhas(random.Random(1), ins)
        self.assertEqual(sorted(set(erradas)), [])


if __name__ == "__main__":
    unittest.main()
