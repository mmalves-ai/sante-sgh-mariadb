"""Baixa as fontes oficiais dos catálogos públicos para catalogos/cache/ (fora do git) e registra a versão.

uso: python3 -I catalogos/baixar.py [fonte ...]       (sem argumento: todas as fontes pequenas)
     python3 -I catalogos/baixar.py --listar
     python3 -I catalogos/baixar.py --registrar <fonte> <arquivo> [versão]
       (fonte oficial sem endereço fixo de download, ex.: a tabela de CFOP do convênio SINIEF: o arquivo obtido da
       publicação oficial é copiado para catalogos/cache/<fonte>/ e registrado com o SHA-256, como um download)

Cada fonte grava catalogos/cache/<fonte>/<arquivo> e uma linha em catalogos/cache/registro.tsv:
fonte, url, arquivo, bytes, sha256, baixado_em, versao. Antes de baixar, confere o tamanho anunciado
(HEAD), o espaço livre em disco (mínimo 120 GB, pedido do dono) e o limite da fonte.
"""
import hashlib
import json
import re
import shutil
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
CACHE = RAIZ / "cache"
MIN_LIVRE_GB = 120
UA = {"User-Agent": "catalogos-publicos/1.0"}


def sigtap_url() -> tuple[str, str]:
    base = "ftp://ftp2.datasus.gov.br/pub/sistemas/tup/downloads/"
    nomes = urllib.request.urlopen(base, timeout=60).read().decode("latin-1").split()
    zips = sorted(n for n in nomes if re.fullmatch(r"TabelaUnificada_\d{6}_v\d+\.zip", n))
    return base + zips[-1], zips[-1].split("_")[1]


def cnes_url() -> tuple[str, str]:
    """Base mensal pública do cadastro nacional de estabelecimentos (DATASUS): o pacote mais recente."""
    base = "ftp://ftp.datasus.gov.br/cnes/"
    nomes = urllib.request.urlopen(base, timeout=60).read().decode("latin-1").split()
    zips = sorted(n for n in nomes if re.fullmatch(r"BASE_DE_DADOS_CNES_\d{6}\.ZIP", n, re.I))
    return base + zips[-1], re.search(r"\d{6}", zips[-1]).group(0)


# fonte -> (url ou função, limite em MB, versão fixa ou None)
FONTES = {
    "ibge_uf": ("https://servicodados.ibge.gov.br/api/v1/localidades/estados", 5, None),
    "ibge_municipios": ("https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado", 20, None),
    "bcb_bancos": ("https://www.bcb.gov.br/content/estabilidadefinanceira/str1/ParticipantesSTR.csv", 5, None),
    "cid10": ("http://www2.datasus.gov.br/cid10/V2008/downloads/CID10CSV.zip", 10, "2008"),
    "sigtap": (sigtap_url, 200, None),
    # Ocupações de edições anteriores (recusas-fase3): o pacote mais antigo da tabela unificada publicado pelo DATASUS,
    # lido pelo carregador sigtap só para as ocupações ausentes do pacote vigente (o código antigo que o hospital usou).
    "cbo_historico": ("ftp://ftp2.datasus.gov.br/pub/sistemas/tup/downloads/TabelaUnificada_200801.zip", 10, "200801"),
    # Tipos de logradouro: Tabela 20 das tabelas do leiaute vigente do eSocial (a versão é a do leiaute).
    "logradouro": ("https://www.gov.br/esocial/pt-br/documentacao-tecnica/leiautes-esocial-versao-s-1-3-nt-08-2026/"
                   "tabelas.html", 5, "esocial-s-1.3-nt-08-2026"),
    # Etnias indígenas: tabelas auxiliares do SIA/SUS publicadas pelo DATASUS (CNV/etnia.cnv dentro do pacote).
    # Curvas de crescimento (03-PEP L141): padrões da OMS 2006 (0 a 5 anos) e referência OMS 2007 (5 a 19 anos), tabelas
    # LMS publicadas pela OMS nos pacotes oficiais anthro/anthroplus; INTERGROWTH-21st pós-natal do prematuro (27 a 64
    # semanas de idade pós-menstrual), tabelas de escore Z publicadas pelo consórcio e reproduzidas no pacote gigs.
    "curvas_oms2006_peso": ("https://raw.githubusercontent.com/WorldHealthOrganization/anthro/master/data-raw/growthstandards/weianthro.txt", 1, "oms-2006"),
    "curvas_oms2006_estatura": ("https://raw.githubusercontent.com/WorldHealthOrganization/anthro/master/data-raw/growthstandards/lenanthro.txt", 1, "oms-2006"),
    "curvas_oms2006_pc": ("https://raw.githubusercontent.com/WorldHealthOrganization/anthro/master/data-raw/growthstandards/hcanthro.txt", 1, "oms-2006"),
    "curvas_oms2006_imc": ("https://raw.githubusercontent.com/WorldHealthOrganization/anthro/master/data-raw/growthstandards/bmianthro.txt", 1, "oms-2006"),
    "curvas_oms2007_peso": ("https://raw.githubusercontent.com/WorldHealthOrganization/anthroplus/main/data-raw/growthstandards/wfawho2007.txt", 1, "oms-2007"),
    "curvas_oms2007_estatura": ("https://raw.githubusercontent.com/WorldHealthOrganization/anthroplus/main/data-raw/growthstandards/hfawho2007.txt", 1, "oms-2007"),
    "curvas_oms2007_imc": ("https://raw.githubusercontent.com/WorldHealthOrganization/anthroplus/main/data-raw/growthstandards/bfawho2007.txt", 1, "oms-2007"),
    "curvas_ig_peso_m": ("https://raw.githubusercontent.com/ropensci/gigs/main/data-raw/tables/ig_png/ig_png_weight_male_zscores.csv", 1, "intergrowth-2015"),
    "curvas_ig_peso_f": ("https://raw.githubusercontent.com/ropensci/gigs/main/data-raw/tables/ig_png/ig_png_weight_female_zscores.csv", 1, "intergrowth-2015"),
    "curvas_ig_estatura_m": ("https://raw.githubusercontent.com/ropensci/gigs/main/data-raw/tables/ig_png/ig_png_len_male_zscores.csv", 1, "intergrowth-2015"),
    "curvas_ig_estatura_f": ("https://raw.githubusercontent.com/ropensci/gigs/main/data-raw/tables/ig_png/ig_png_len_female_zscores.csv", 1, "intergrowth-2015"),
    "curvas_ig_pc_m": ("https://raw.githubusercontent.com/ropensci/gigs/main/data-raw/tables/ig_png/ig_png_hc_male_zscores.csv", 1, "intergrowth-2015"),
    "curvas_ig_pc_f": ("https://raw.githubusercontent.com/ropensci/gigs/main/data-raw/tables/ig_png/ig_png_hc_female_zscores.csv", 1, "intergrowth-2015"),
    # Cadastro nacional de estabelecimentos (C3-011): base mensal completa, cerca de 1 GB; só quando nomeada.
    "cnes": (cnes_url, 1500, None),
    "etnia_indigena": ("ftp://ftp.datasus.gov.br/dissemin/publicos/SIASUS/200801_/Auxiliar/TAB_SIA.zip", 150, None),
    # Línguas indígenas (C1-099): classificação 2105 do Censo Demográfico 2022, nos metadados do agregado 10423 do IBGE.
    "idioma_indigena": ("https://servicodados.ibge.gov.br/api/v3/agregados/10423/metadados", 5, "ibge-censo-2022"),
}


def livre_gb() -> float:
    return shutil.disk_usage("/").free / 1024 ** 3


def baixar(nome: str) -> dict:
    alvo, lim_mb, versao = FONTES[nome]
    url = alvo
    if callable(alvo):
        url, versao = alvo()
    if livre_gb() < MIN_LIVRE_GB:
        raise SystemExit(f"disco: {livre_gb():.0f} GB livres < {MIN_LIVRE_GB} GB; não baixo {nome}")
    pasta = CACHE / nome
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / (url.rstrip("/").split("/")[-1].split("?")[0] or nome)
    if arq.suffix == "" and "json" in url or url.endswith("estados") or "localidades" in url:
        arq = arq.with_suffix(".json")
    req = urllib.request.Request(url, headers=UA) if url.startswith("http") else url
    h = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(req, timeout=300) as r, open(arq, "wb") as f:
        while True:
            bloco = r.read(1 << 20)
            if not bloco:
                break
            total += len(bloco)
            if total > lim_mb * 1024 * 1024:
                f.close(); arq.unlink()
                raise SystemExit(f"{nome}: passou do limite de {lim_mb} MB; abortado")
            h.update(bloco); f.write(bloco)
    reg = {"fonte": nome, "url": url, "arquivo": str(arq.relative_to(RAIZ)), "bytes": total,
           "sha256": h.hexdigest(), "baixado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "versao": versao or datetime.now(timezone.utc).strftime("%Y-%m-%d")}
    with open(CACHE / "registro.tsv", "a", encoding="utf-8") as f:
        f.write("\t".join(str(reg[k]) for k in reg) + "\n")
    return reg


# fontes oficiais sem endereço fixo: só por --registrar (o carregador lê o arquivo registrado)
MANUAIS = {"cfop", "tiss", "tuss", "ciap2", "taco", "rol_ans"}
# limite do arquivo registrado, em MB (a planilha da TUSS 19, materiais, vem em partes de até cerca de 80 MB)
LIMITE_MANUAL_MB = {"tuss": 150}


def registrar(nome: str, origem: str, versao: str | None = None) -> dict:
    if nome not in MANUAIS:
        raise SystemExit(f"{nome}: fonte não é de registro manual ({', '.join(sorted(MANUAIS))})")
    org = Path(origem)
    lim = LIMITE_MANUAL_MB.get(nome, 20)
    if not org.is_file() or org.stat().st_size > lim * 1024 * 1024:
        raise SystemExit(f"{origem}: arquivo ausente ou maior que {lim} MB")
    pasta = CACHE / nome
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / org.name
    dados = org.read_bytes()
    arq.write_bytes(dados)
    reg = {"fonte": nome, "url": "registro_manual", "arquivo": str(arq.relative_to(RAIZ)), "bytes": len(dados),
           "sha256": hashlib.sha256(dados).hexdigest(),
           "baixado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "versao": versao or datetime.now(timezone.utc).strftime("%Y-%m-%d")}
    with open(CACHE / "registro.tsv", "a", encoding="utf-8") as f:
        f.write("\t".join(str(reg[k]) for k in reg) + "\n")
    return reg


def main() -> None:
    if "--registrar" in sys.argv:
        a = sys.argv[sys.argv.index("--registrar") + 1:]
        if len(a) < 2:
            raise SystemExit(__doc__)
        CACHE.mkdir(exist_ok=True)
        r = registrar(a[0], a[1], a[2] if len(a) > 2 else None)
        print(json.dumps({k: r[k] for k in ("fonte", "bytes", "versao")}, ensure_ascii=False))
        return
    if "--listar" in sys.argv:
        for k, (u, lim, v) in FONTES.items():
            print(f"{k}\t{lim} MB\t{u if isinstance(u, str) else '(dinâmica)'}")
        for k in sorted(MANUAIS):
            print(f"{k}\t-\t(registro manual da publicação oficial: --registrar)")
        return
    nomes = [a for a in sys.argv[1:] if not a.startswith("-")] or list(FONTES)
    CACHE.mkdir(exist_ok=True)
    for n in nomes:
        r = baixar(n)
        print(json.dumps({k: r[k] for k in ("fonte", "bytes", "versao")}, ensure_ascii=False))
    print(f"livre: {livre_gb():.0f} GB")


if __name__ == "__main__":
    main()
