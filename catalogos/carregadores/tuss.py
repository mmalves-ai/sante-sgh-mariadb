"""Carregador das terminologias TUSS do padrão TISS (ANS, componente de Representação de Conceitos em Saúde): tabela 18
(diárias, taxas e gases medicinais), 19 (materiais e OPME), 20 (medicamentos) e 22 (procedimentos e eventos em saúde).
Fonte PÚBLICA e oficial: nunca a cópia do cliente.

Fonte: as planilhas oficiais de cada tabela, de dentro do pacote "Padrao_TISS_Representacao_de_Conceitos_em_Saude_AAAAMM.zip"
da página do padrão TISS na ANS (o pacote tem cerca de 400 MB e o endereço muda a cada versão: só as planilhas das
quatro tabelas são guardadas). Cada planilha é registrada com a versão da edição:
    python3 -I catalogos/baixar.py --registrar tuss "<TUSS 18 ... VERSÃO AAAAMM.xlsx>" AAAAMM
    (uma vez por arquivo: a 19 vem em duas partes, PARTE_1 e PARTE_2, ambas registradas com a mesma versão)
O carregador lê todas as planilhas registradas da versão mais nova; o número da tabela sai do nome do arquivo
("TUSS 19 - ..."). Chamado pelo "criar novo cliente" e pela atualização dos catálogos (catalogos/carregar.py, depois
do tiss e antes do rol_ans, que liga o Rol à tabela 22).

Destino (idempotente; rodar de novo não duplica):
- terminologia (uma por tabela: codigo tiss_18, tiss_19, tiss_20 e tiss_22; numero_tabela_tiss 18, 19, 20 e 22), com a
  edição em terminologia_edicao (uma por versão, com o hash das planilhas e o total de termos) e a edição vigente;
- termo_terminologia: código e termo oficiais, a descrição completa (descrição detalhada da 18 e da 22; modelo,
  fabricante, registro na Anvisa e classe de risco da 19; apresentação, laboratório e registro na Anvisa da 20) e a
  vigência da planilha (ativo = sem fim de vigência ou com o fim hoje ou adiante, na data da carga). Termo oficial ausente da edição nova fica inativo; item próprio do
  hospital (item_hospital) nunca é alterado.
Leitura em fluxo (a planilha da 19 passa de 300 MB de XML): uma passada no XML da aba, outra só nas strings usadas.
Linha sem código ou sem termo fica de fora; código repetido vale o primeiro; vigência com fim antes do início fica sem
fim (avisos agregados por tabela). Só a biblioteca padrão (zipfile + XML).
"""
import array
import datetime
import hashlib
import importlib.util
import itertools
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
REGISTRO = RAIZ / "catalogos/cache/registro.tsv"
FONTE = "tuss"
URL = "https://www.gov.br/ans/pt-br/assuntos/prestadores/padrao-para-troca-de-informacao-de-saude-suplementar-2013-tiss"
ORGAO = "Agência Nacional de Saúde Suplementar (ANS), padrão TISS"
LOTE = 500
AVISOS = []
_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
# nome oficial (o título da planilha varia por parte e por versão) e tipo da terminologia no modelo
TABELAS = {
    "18": ("Terminologia de diárias, taxas e gases medicinais", "outro"),
    "19": ("Terminologia de materiais e órteses, próteses e materiais especiais (OPME)", "material_medicamento"),
    "20": ("Terminologia de medicamentos", "material_medicamento"),
    "22": ("Terminologia de procedimentos e eventos em saúde", "procedimento"),
}
# colunas da descrição completa, pelo cabeçalho sem acento (rótulo impresso, prefixo do cabeçalho)
DETALHE = [("Descrição detalhada", "descricao detalhada"), ("Modelo", "modelo"), ("Fabricante", "fabricante"),
           ("Apresentação", "apresentacao"), ("Laboratório", "laboratorio"), ("Registro Anvisa", "registro anvisa"),
           ("Classe de risco", "classe de risco"), ("Nome técnico", "nome tecnico")]
_SEM_VALOR = {"", "nao se aplica", "-"}


def _tiss():
    """Funções comuns de leitura com o carregador tiss (data da planilha, texto sem acento)."""
    esp = importlib.util.spec_from_file_location("carregador_tiss_para_tuss", Path(__file__).with_name("tiss.py"))
    mod = importlib.util.module_from_spec(esp)
    esp.loader.exec_module(mod)
    return mod


_T = _tiss()
_data, _sem_acento, _col = _T._data, _T._sem_acento, _T._col


def numero_tabela(arquivo):
    """'TUSS 19 - materiais ... PARTE_1.xlsx' -> '19'; fora das quatro tabelas: None."""
    m = re.search(r"TUSS\s*0*(\d{2})\b", Path(arquivo).name, re.I)
    return m.group(1) if m and m.group(1) in TABELAS else None


def _aba_dados(z):
    """Caminho do XML da primeira aba que não é a capa."""
    rels = {r.get("Id"): r.get("Target") for r in
            ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(_REL + "Relationship")}
    for s in ET.fromstring(z.read("xl/workbook.xml")).iter(_M + "sheet"):
        if _sem_acento(s.get("name", "")).strip().startswith("capa"):
            continue
        alvo = rels[s.get(_R + "id")].lstrip("/")
        return alvo if alvo.startswith("xl/") else "xl/" + alvo
    raise RuntimeError("planilha sem aba de dados")


def _linhas(z, aba):
    """Gera as linhas da aba como {coluna: (compartilhada?, texto ou índice)}, em fluxo."""
    for _, el in ET.iterparse(z.open(aba)):
        if el.tag != _M + "row":
            continue
        cel = {}
        for c in el.findall(_M + "c"):
            v, inl = c.find(_M + "v"), c.find(_M + "is")
            if c.get("t") == "s" and v is not None:
                cel[_col(c.get("r"))] = (True, int(v.text))
            elif inl is not None:
                cel[_col(c.get("r"))] = (False, "".join(t.text or "" for t in inl.iter(_M + "t")))
            elif v is not None:
                cel[_col(c.get("r"))] = (False, v.text or "")
        el.clear()
        yield cel


class _Strings:
    """Strings compartilhadas da planilha num arquivo temporário, com os deslocamentos na memória (array de 8 bytes
    por string): a 19 tem milhões de strings, e a memória fica pequena e constante."""

    def __init__(self, z):
        self.pos = array.array("Q")
        self.arq = tempfile.TemporaryFile()
        if "xl/sharedStrings.xml" not in z.namelist():
            return
        n = 0
        for _, el in ET.iterparse(z.open("xl/sharedStrings.xml")):
            if el.tag != _M + "si":
                continue
            b = "".join(t.text or "" for t in el.iter(_M + "t")).encode("utf-8")
            self.pos.append(n)
            self.arq.write(b)
            n += len(b)
            el.clear()
        self.pos.append(n)

    def __getitem__(self, i):
        if i + 1 >= len(self.pos):
            return ""
        self.arq.seek(self.pos[i])
        return self.arq.read(self.pos[i + 1] - self.pos[i]).decode("utf-8")

    def close(self):
        self.arq.close()


def _valores(cel, ss):
    return {k: (ss[v] if s else v).strip() for k, (s, v) in cel.items()}


def termos_arquivo(arquivo, avisos):
    """Gera (codigo, termo, descricao_completa, vigencia_inicio, vigencia_fim) da planilha, em fluxo."""
    nome_arq = Path(arquivo).name
    with zipfile.ZipFile(arquivo) as z:
        ss = _Strings(z)
        try:
            aba = _aba_dados(z)
            cab, sem, fim_antes = None, 0, 0
            for cel in _linhas(z, aba):
                if cab is None:
                    val = _valores(cel, ss)
                    if _sem_acento(val.get("A", "")).startswith("codigo do termo"):
                        cab = {_sem_acento(v): k for k, v in val.items() if v}
                        c_termo = cab.get("termo") or next((k for h, k in cab.items() if h.startswith("termo")), "B")
                        c_ini = next((k for h, k in cab.items() if "inicio de vigencia" in h), None)
                        c_fim = next((k for h, k in cab.items() if "fim de vigencia" in h), None)
                        c_det = [(rot, next((k for h, k in cab.items() if h.startswith(pre)), None))
                                 for rot, pre in DETALHE]
                        c_det = [(rot, k) for rot, k in c_det if k]
                    continue
                def val(k):
                    x = cel.get(k) if k else None
                    return "" if x is None else (ss[x[1]] if x[0] else x[1]).strip()
                cod, termo = val("A"), re.sub(r"\s+", " ", val(c_termo))
                if not cod and not termo:
                    continue
                if not cod or not termo:
                    sem += 1
                    continue
                ini, fim = _data(val(c_ini)), _data(val(c_fim))
                if ini and fim and fim < ini:
                    fim_antes += 1
                    fim = None
                det = []
                for rot, k in c_det:
                    v = re.sub(r"\s+", " ", val(k))
                    if _sem_acento(v) not in _SEM_VALOR:
                        det.append(f"{rot}: {v}")
                yield cod[:40], termo[:500], "; ".join(det) or None, ini, fim
            if cab is None:
                avisos.append(f"{nome_arq}: sem o cabeçalho 'Código do Termo', fora")
            if sem:
                avisos.append(f"{nome_arq}: {sem} linhas sem código ou sem termo, fora")
            if fim_antes:
                avisos.append(f"{nome_arq}: {fim_antes} termos com fim de vigência antes do início, ficam sem fim")
        finally:
            ss.close()


def fluxo(arquivos, avisos):
    """Gera (número da tabela, gerador dos termos) por tabela, juntando as partes; código repetido vale o primeiro."""
    por_tabela = {}
    for arq in sorted(arquivos, key=lambda a: Path(a).name):
        num = numero_tabela(arq)
        if not num:
            avisos.append(f"{Path(arq).name}: nome sem 'TUSS 18', 'TUSS 19', 'TUSS 20' ou 'TUSS 22', fora")
            continue
        por_tabela.setdefault(num, []).append(arq)

    def termos(num, arqs):
        vistos, rep = set(), 0
        for arq in arqs:
            for t in termos_arquivo(arq, avisos):
                k = int(t[0]) if t[0].isdigit() else t[0]
                if k in vistos:
                    rep += 1
                    continue
                vistos.add(k)
                yield t
        if rep:
            avisos.append(f"tabela {num}: {rep} códigos repetidos, vale o primeiro")

    for num in sorted(por_tabela, key=int):
        yield num, termos(num, por_tabela[num])


def ler(arquivos):
    """Versão em memória do fluxo (testes e conferência): ({número: [termos]}, avisos)."""
    avisos = []
    tabelas = {num: list(ts) for num, ts in fluxo(arquivos, avisos)}
    return {n: t for n, t in tabelas.items() if t}, avisos


_q = _T._q


def gerar_sql(tabelas, versao, sha):
    """Gera o script SQL idempotente da carga, em partes (sem acesso ao banco: testável). tabelas: pares (número da
    tabela, termos), com os termos em lista ou em fluxo."""
    vig = f"{versao[:4]}-{versao[4:6]}-01" if re.fullmatch(r"\d{6}", versao) else datetime.date.today().isoformat()
    yield "SET NAMES utf8mb4;"
    for num, termos in tabelas:
        nome, tipo = TABELAS[num]
        yield "START TRANSACTION;"
        yield ("INSERT INTO terminologia (codigo, nome, sigla, tipo, numero_tabela_tiss, orgao_responsavel, url_fonte, "
               f"idioma, emitir_em_guia, origem, criado_em, versao) VALUES ({_q('tiss_' + num)}, {_q(nome)}, "
               f"{_q('TUSS ' + num)}, {_q(tipo)}, {_q(num)}, {_q(ORGAO)}, {_q(URL)}, 'pt-BR', TRUE, 'sistema', "
               "UTC_TIMESTAMP(3), 1) ON DUPLICATE KEY UPDATE nome = VALUES(nome), sigla = VALUES(sigla), "
               "tipo = VALUES(tipo), orgao_responsavel = VALUES(orgao_responsavel), url_fonte = VALUES(url_fonte), "
               "emitir_em_guia = TRUE, alterado_em = UTC_TIMESTAMP(3);")
        yield f"SET @t = (SELECT id FROM terminologia WHERE numero_tabela_tiss = {_q(num)});"
        yield ("INSERT INTO terminologia_edicao (terminologia_id, operacao, ocorrido_em, versao_edicao, vigencia_inicio, "
               "situacao_carga, hash_sha256, total_termos, criado_em, versao) VALUES (@t, 'inclusao', "
               f"UTC_TIMESTAMP(3), {_q(versao)}, {_q(vig)}, 'carregando', {_q(sha)}, 0, UTC_TIMESTAMP(3), 1) "
               "ON DUPLICATE KEY UPDATE situacao_carga = 'carregando', hash_sha256 = VALUES(hash_sha256), "
               "alterado_em = UTC_TIMESTAMP(3);")
        yield f"SET @e = (SELECT id FROM terminologia_edicao WHERE terminologia_id = @t AND versao_edicao = {_q(versao)});"
        total, lote, hoje = 0, [], datetime.date.today().isoformat()
        for termo in itertools.chain(termos, [None]):
            if termo is not None:
                lote.append(termo)
                total += 1
            if lote and (termo is None or len(lote) >= LOTE):
                vals = ",\n".join(f"(@t, {_q(c)}, {_q(d)}, {_q(x)}, @e, {_q(f is None or f >= hoje)}, {_q(a)}, {_q(f)}, {_q(versao)}, "
                                  "UTC_TIMESTAMP(3), 1)" for c, d, x, a, f in lote)
                lote = []
                yield ("INSERT INTO termo_terminologia (terminologia_id, codigo_termo, descricao, descricao_completa, "
                       "terminologia_edicao_id, ativo, vigencia_inicio, vigencia_fim, versao_fonte, criado_em, versao) "
                       f"VALUES\n{vals}\nON DUPLICATE KEY UPDATE "
                       "descricao = IF(item_hospital, descricao, VALUES(descricao)), "
                       "descricao_completa = IF(item_hospital, descricao_completa, VALUES(descricao_completa)), "
                       "ativo = IF(item_hospital, ativo, VALUES(ativo)), "
                       "vigencia_inicio = IF(item_hospital, vigencia_inicio, VALUES(vigencia_inicio)), "
                       "vigencia_fim = IF(item_hospital, vigencia_fim, VALUES(vigencia_fim)), "
                       "alterado_em = IF(item_hospital OR versao_fonte <=> VALUES(versao_fonte), alterado_em, "
                       "UTC_TIMESTAMP(3)), "
                       "terminologia_edicao_id = IF(item_hospital, terminologia_edicao_id, "
                       "VALUES(terminologia_edicao_id)), "
                       "versao_fonte = IF(item_hospital, versao_fonte, VALUES(versao_fonte));")
        # termo oficial que saiu da edição: inativo, com o fim na véspera da edição nova (nunca o item do hospital)
        yield ("UPDATE termo_terminologia SET ativo = FALSE, "
               f"vigencia_fim = COALESCE(vigencia_fim, GREATEST(COALESCE(vigencia_inicio, '{vig}'), "
               f"DATE_SUB('{vig}', INTERVAL 1 DAY))), alterado_em = UTC_TIMESTAMP(3) "
               f"WHERE terminologia_id = @t AND NOT item_hospital AND ativo AND NOT (versao_fonte <=> {_q(versao)});")
        yield ("UPDATE terminologia_edicao SET situacao_carga = 'carregada', carregada_em = UTC_TIMESTAMP(3), "
               f"total_termos = {total}, alterado_em = UTC_TIMESTAMP(3) WHERE id = @e;")
        yield ("UPDATE terminologia SET edicao_vigente_terminologia_edicao_id = @e WHERE id = @t "
               "AND NOT (edicao_vigente_terminologia_edicao_id <=> @e);")
        yield "COMMIT;"


def _registro():
    """(versão mais nova, [arquivos registrados dessa versão]) do registro do baixar.py; sem registro: None."""
    por_versao = {}
    for linha in REGISTRO.read_text(encoding="utf-8").splitlines() if REGISTRO.exists() else []:
        c = linha.split("\t")
        if c and c[0] == FONTE and len(c) > 6:
            arq = RAIZ / "catalogos" / c[2]
            lst = por_versao.setdefault(c[6].strip(), [])
            if arq not in lst:
                lst.append(arq)
    if not por_versao:
        return None
    versao = max(por_versao)
    return versao, por_versao[versao]


def _executar(banco, partes):
    """Envia o script ao banco em fluxo (a tabela 19 tem centenas de milhares de termos)."""
    p = subprocess.Popen([str(RAIZ / "tools/db/sql.sh"), banco], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
    try:
        for parte in partes:
            p.stdin.write(parte + "\n")
        p.stdin.close()
    except BrokenPipeError:
        pass
    saida, erro = p.stdout.read(), p.stderr.read()
    if p.wait():
        raise RuntimeError(f"erro no SQL do carregador tuss: {erro.strip()[:500]}")
    return saida


def _sql(banco, *args):
    r = subprocess.run([str(RAIZ / "tools/db/sql.sh"), banco, *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"erro no SQL do carregador tuss: {r.stderr.strip()[:500]}")
    return r.stdout


def carregar(banco: str) -> dict:
    AVISOS.clear()
    reg = _registro()
    if not reg:
        # sem as planilhas oficiais registradas, nada é carregado (nunca de outra fonte); o conector deixa a pendência
        # do catálogo ausente visível no painel
        AVISOS.append(f"fonte {FONTE} não registrada: registre cada planilha oficial (18, 19 partes 1 e 2, 20 e 22) com "
                      f"`python3 -I catalogos/baixar.py --registrar tuss <xlsx> <AAAAMM>` e rode de novo")
        return {"termo_terminologia": 0, "terminologia": 0}
    versao, arquivos = reg
    faltam = [str(a) for a in arquivos if not Path(a).is_file()]
    if faltam:
        raise RuntimeError(f"tuss: planilhas registradas ausentes do cache: {len(faltam)}")
    h = hashlib.sha256()
    for a in sorted(arquivos, key=lambda a: Path(a).name):
        with open(a, "rb") as f:
            for bloco in iter(lambda: f.read(1 << 20), b""):
                h.update(bloco)
    presentes = {numero_tabela(a) for a in arquivos}
    for num in sorted(set(TABELAS) - presentes):
        AVISOS.append(f"tabela {num}: sem planilha registrada na versão {versao}")
    _executar(banco, gerar_sql(fluxo(arquivos, AVISOS), versao[:30], h.hexdigest()))
    cont = _sql(banco, "-N", "-e",
                "SELECT t.numero_tabela_tiss, COUNT(tt.id) FROM terminologia t LEFT JOIN termo_terminologia tt "
                "ON tt.terminologia_id = t.id WHERE t.numero_tabela_tiss IN ('18','19','20','22') "
                "GROUP BY t.numero_tabela_tiss").split("\n")
    res = {"terminologia": 0, "termo_terminologia": 0}
    for ln in cont:
        c = ln.split()
        if len(c) == 2:
            res["terminologia"] += 1
            res["termo_terminologia"] += int(c[1])
            res[f"termos_tiss_{c[0]}"] = int(c[1])
    return res
