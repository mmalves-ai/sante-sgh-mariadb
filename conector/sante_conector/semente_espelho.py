"""Semente do ESPELHO PADRÃO DA BASE a partir da cópia da origem (ADR 0006, item 3, opção b do dono; F4 rodada 5).

O catálogo licenciado padrão (Brasíndice, Simpro, CBHPM, CEP) nunca vem pelo conector para o cliente: vive no espelho
(banco da plataforma, versionado por edição) e chega a todo cliente pelo "criar cliente". Esta ferramenta faz a
SEMENTE inicial UMA vez, lendo as edições guardadas na cópia da origem; as edições seguintes vêm do arquivo do
fornecedor (`catalogos/licenciados/carregar.py`). Garantias:

- grava SÓ no espelho (recusa banco sem as tabelas de controle `edicao_espelho` e `tabela_espelho`);
- uma vez por edição: edição já registrada em `edicao_espelho` (catálogo e edição) não é regravada (idempotente);
- mesma normalização e mesmo SQL do carregador por arquivo (`licenciados/carregar.py`: NORMALIZAR e GERAR), nada de
  regra própria; a linha inválida não entra e é contada por motivo (nunca o conteúdo);
- conferência por CONTAGEM POR EDIÇÃO: linhas válidas da origem = linhas da edição no espelho.

Declaração (`conector/mapa/declarado/semente_espelho.tsv`: catalogo, tabela, coluna, campo, motivo): cada campo do
formato do fornecedor (FORMATO.md: codigo, descricao, preco_fabrica...) pela coluna da origem; `#edicao` (coluna da
edição ou literal `=<edição>`), `#vigencia` (coluna de data: a mais antiga da edição; ou literal `=AAAA-MM-DD`) e o
filtro opcional `#so_se` (condição `COL[>T>X]=v1,v2`, como na via). A coluna pode vir do pai pela chave: `COL>TABELA>COLUNA`
(ex.: a edição pela versão da publicação; a descrição pelo cadastro do item). Campo com `;se:<condição>` (M13, R16): a
coluna vale só quando a condição vale (ex.: `VALOR;se:PFB=T` em preco_fabrica). Destino: o espelho padrão da base ou,
pelo ADR 0011, o espelho do CLIENTE (ver `semear`). Só contagens saem daqui.

recusas-fase3 (ADR 0011): um catálogo pode ter VÁRIAS fontes (tabelas da origem), cada uma com a própria declaração
completa; as linhas das fontes entram na MESMA edição quando a edição coincide (gravada uma vez, com as linhas de
todas), e a conferência por edição compara a soma das válidas das fontes com o espelho.
"""
import datetime
import importlib.util
import json
import os
from pathlib import Path

from . import mapa
from .continuidade import data_valida

DECLARACAO = "declarado/semente_espelho.tsv"
TABELAS = {"matmed": ["fonte_referencia_matmed", "edicao_referencia_matmed", "item_referencia_matmed",
                      "preco_referencia_matmed"],
           "cbhpm": ["tabela_referencia_procedimento", "tabela_referencia_procedimento_item"],
           "cep": ["bairro", "logradouro_cep"]}
CAMPOS = ["catalogo", "tabela", "coluna", "campo", "motivo"]
DIR_LICENCIADOS = ("/app/licenciados", str(Path(__file__).resolve().parents[2] / "catalogos/licenciados"))


def licenciados():
    """Módulo do carregador por arquivo (montado em /app/licenciados no container)."""
    for d in [os.environ.get("CONECTOR_LICENCIADOS_DIR")] + list(DIR_LICENCIADOS):
        if d and (Path(d) / "carregar.py").exists():
            spec = importlib.util.spec_from_file_location("licenciados_carregar", Path(d) / "carregar.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise RuntimeError("carregador de licenciados ausente (catalogos/licenciados/carregar.py)")


def ler_declaracao(d=None):
    """{catalogo: {"tabela", "campos", "fontes": [{"tabela", "campos"}]}}: as fontes na ordem da declaração
    (recusas-fase3: agrupadas por catálogo e tabela); `tabela` e `campos` são os da primeira fonte."""
    d = Path(d or os.environ.get("CONECTOR_MAPA_DIR") or mapa.DIR_PACOTE)
    f = d / DECLARACAO
    por = {}
    for r in (mapa.ler_tsv(f) if f.exists() else []):
        x = por.setdefault(r["catalogo"], {"fontes": []})
        fonte = next((y for y in x["fontes"] if y["tabela"] == r["tabela"]), None)
        if fonte is None:
            fonte = {"tabela": r["tabela"], "campos": {}}
            x["fontes"].append(fonte)
        fonte["campos"][r["campo"]] = r["coluna"]
    for x in por.values():
        x["tabela"], x["campos"] = x["fontes"][0]["tabela"], x["fontes"][0]["campos"]
    return por


def fontes(x):
    """As fontes de um catálogo da declaração (a forma antiga, uma tabela só, vira uma fonte)."""
    return x.get("fontes") or [{"tabela": x["tabela"], "campos": x["campos"]}]


def erros_declaracao(decl, lic):
    erros = []
    for cat, x in decl.items():
        if cat not in lic.FONTES:
            erros.append("semente: catálogo desconhecido: %s" % cat)
            continue
        lay = lic.LAYOUTS[lic.FONTES[cat][0]]
        for fo in fontes(x):
            faltam = [c for c in lay["obrigatorias"] if c not in fo["campos"]]
            fora = [c for c in fo["campos"]
                    if not c.startswith("#") and c not in lay["obrigatorias"] + lay["opcionais"]]
            if faltam or fora or "#edicao" not in fo["campos"] or "#vigencia" not in fo["campos"]:
                erros.append("semente %s (%s): faltam %s, fora do formato %s (exige #edicao e #vigencia)"
                             % (cat, fo["tabela"], faltam, fora))
    return erros


def _txt(v):
    if v is None:
        return ""
    if isinstance(v, (bytes, bytearray)):
        v = bytes(v).decode("cp1252", "replace")
    if isinstance(v, datetime.datetime):
        v = v.date()
    return v.isoformat() if isinstance(v, datetime.date) else str(v).strip()


def _cadeia(spec):
    """`COL[>T>X[>U>Y...]]` -> (COL, [(T, X), (U, Y)]): a coluna desta linha e os saltos pela chave do pai."""
    ps = spec.split(">")
    if len(ps) % 2 == 0 or not all(ps):
        raise RuntimeError("semente: encadeada mal formada: %s" % spec)
    return ps[0], list(zip(ps[1::2], ps[2::2]))


def _base(spec):
    """Coluna desta linha que a declaração lê (`COL`, `COL>T>X`, `COL;se:C=v`)."""
    return _cadeia(spec.partition(";se:")[0].split("=", 1)[0])[0]


def _valor(lt, pais, linha, spec):
    """Valor da coluna desta linha ou, pela encadeada, o do pai (cada salto pela chave primária do pai; o mapa do pai
    é lido uma vez e guardado em `pais`)."""
    col, passos = _cadeia(spec)
    v = linha.get(col)
    for t, x in passos:
        if v is None:
            return None
        m = pais.get((t, x))
        if m is None:
            pk = lt.chave_primaria(t)
            _ns, ip = lt.ler_tudo(t, colunas=pk + [x])
            m = pais[(t, x)] = {_txt(r[0]) if len(pk) == 1 else "|".join(_txt(y) for y in r[:len(pk)]): r[-1]
                                for r in ip}
        v = m.get(_txt(v))
    return v


def _cond(spec, linha, lt=None, pais=None):
    """Condição `COL[>T>X..][=v1,v2]` (como a do `so_se:` da via; valor vazio na lista casa o nulo). M13 (R16): a
    encadeada lê a marca da tabela do preço pelo cadastro dela (`TAB>TBCTRMEM>REF_SIMP=S,T`)."""
    cd = mapa.condicao(spec)
    if not cd or cd["cod"] or cd["regra"]:
        raise RuntimeError("semente: condição mal formada: %s" % spec)
    v = _txt(_valor(lt, {} if pais is None else pais, linha, spec.split("=", 1)[0]))
    return bool(v) if cd["valores"] is None else v in cd["valores"]


def _campo(lt, pais, linha, spec):
    """Valor de um campo da declaração: literal `=x`, coluna (ou encadeada) e, com `;se:<condição>`, só quando a
    condição vale (senão vazio; ex.: VALOR é preço de fábrica só com PFB=T)."""
    if spec.startswith("="):
        return spec[1:]
    col, _, se = spec.partition(";se:")
    if se and not _cond(se, linha, lt, pais):
        return ""
    return _txt(_valor(lt, pais, linha, col))


def _chave_origem(v):
    """Chave da linha da origem no texto do conector_origem (o 1.0 inteiro vira 1, como carga_mapa._chave)."""
    import decimal
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, decimal.Decimal) and v == v.to_integral_value():
        v = int(v)
    return _txt(v)


def _com_preco(n):
    """recusas-fase3 (R2c): a linha normalizada tem algum preço maior que zero."""
    for k in ("preco_fabrica", "preco_maximo_consumidor"):
        try:
            if n.get(k) is not None and float(str(n.get(k))) > 0:
                return True
        except ValueError:
            pass
    return False


PRECOS = ("preco_fabrica", "preco_maximo_consumidor")
REPETIDO_DIVERGENTE = "codigo_repetido_preco_divergente"
DIVERGENTE_DO_ESPELHO = "preco_divergente_do_espelho"


def _precos(n):
    """recusas-fase3 (R2c, corretor): preços normalizados da linha, para comparar (4 casas, como o espelho)."""
    out = []
    for k in PRECOS:
        v = n.get(k)
        try:
            out.append(None if v is None or str(v).strip() == "" else round(float(str(v)), 4))
        except ValueError:
            out.append(None)
    return tuple(out)


def _contido(pr, base):
    """Os preços `pr` (tupla de _precos) já estão em `base`, tipo a tipo: cada preço informado é igual ao do MESMO tipo
    (CPE-D7: nunca a outro tipo; a interpretação do valor sem tipo é feita antes, em `_redundante`, com a data)."""
    return all(x is None or x == y for x, y in zip(pr, base))


def _compativeis(a, b):
    """CPE-D7: simétrico: onde as duas linhas informam o mesmo tipo de preço, o preço é igual."""
    return all(x is None or y is None or x == y for x, y in zip(a, b))


def _redundante(n, m):
    """CPE-D7: a linha `n` repete o código da mantida `m` sem informação divergente. Devolve (redundante, interpretação
    do valor sem tipo ou None). Simétrica (não depende da ordem de leitura):
    - as duas com tipo, ou as duas sem tipo: onde informam o mesmo tipo, o preço é igual (`_compativeis`; a mantida
      recebe o tipo que só a outra informa, `_juntar`);
    - uma sem tipo (`_sem_tipo`: a fonte declara um único campo de preço, sem condição, como VALOR da lista de
      referência do hospital) e outra com tipo: o valor único é igual ao preço do tipo declarado da outra, ou, SÓ na
      MESMA data do preço (`_data`), igual ao preço de fábrica da outra (no ensaio_pc14, 27 de 35 códigos repetidos
      'divergentes'); interpretação (valor, None): o preço de fábrica. Valor diferente dos dois continua divergente.
    Duas linhas com tipo nunca casam um preço com outro tipo (fábrica = x contra consumidor = x é divergência)."""
    a, b = _precos(n), _precos(m)
    if bool(n.get("_sem_tipo")) == bool(m.get("_sem_tipo")):
        return _compativeis(a, b), None
    st, ct = (a, b) if n.get("_sem_tipo") else (b, a)
    if _contido(st, ct):
        return True, None
    xs = [x for x in st if x is not None]
    dt = n.get("_data")
    if dt is not None and dt == m.get("_data") and len(xs) == 1 and ct[0] is not None and xs[0] == ct[0]:
        return True, (xs[0], None)
    return False, None


def _juntar(m, n):
    """CPE-D7: a mantida recebe os preços que só a repetida compatível informa (nada da origem se perde)."""
    m = dict(m)
    for k in PRECOS:
        if m.get(k) is None or str(m.get(k)).strip() == "":
            m[k] = n.get(k)
    return m


PRESUMIDO = "valor_presumido"


def _zero(v):
    """O texto do preço é zero (0, 0,00, 0.0000)."""
    try:
        return v is not None and str(v).strip() != "" and float(str(v).strip().replace(",", ".")) == 0
    except ValueError:
        return False


def _sem_descricao(linhas):
    """Códigos (texto) das linhas de mat/med com código e sem descrição."""
    return {_txt(r.get("codigo")) for _t, _k, r in linhas if _txt(r.get("codigo")) and not _txt(r.get("descricao"))}


def _descricoes_do_espelho(cur, cat, codigos):
    """{código: descrição} dos itens do espelho da fonte `cat` (o mesmo código, de edição já gravada)."""
    out, cs = {}, sorted(codigos)
    for i in range(0, len(cs), 1000):
        bloco = cs[i:i + 1000]
        cur.execute("SELECT codigo_referencia, descricao FROM item_referencia_matmed WHERE fonte_referencia=%s AND"
                    " codigo_referencia IN (" + ",".join(["%s"] * len(bloco)) + ")", (cat, *bloco))
        out.update({_txt(r[0]): r[1] for r in cur.fetchall() if len(r) > 1 and _txt(r[1])})
    return out


def _completar(r, descr):
    """recusas-fase3 (G3, FCREFUND): a linha de mat/med com código e sem nome recebe a descrição do item do espelho pelo
    código; sem item no espelho, a descrição presumida 'Item sem descrição na origem (código X)'. Preço 0 é preço não
    informado (nulo), nunca 0 como preço: sem preço restante, o item entra sem linha de preço. Devolve (linha,
    presumido): presumido quando a descrição foi presumida ou a linha ficou sem preço (pendência `valor_presumido`).
    Só a linha SEM NOME (antes recusada com `obrigatoria_vazia`) passa por aqui: a linha com nome e preço 0 segue como
    antes (0 gravado), para não mudar o resultado já conferido (361 mil linhas da lista de preços com os dois preços 0
    ou nulos na origem); a extensão da regra a elas é decisão à parte."""
    cod, pres = _txt(r.get("codigo")), False
    if not cod or _txt(r.get("descricao")):
        return r, False
    r = dict(r)
    if descr.get(cod):
        r["descricao"] = descr[cod]
    else:
        r["descricao"], pres = "Item sem descrição na origem (código %s)" % cod, True
    zerou = False
    for k in PRECOS:
        if _zero(r.get(k)):
            r[k], zerou, pres = None, True, True  # preço 0 vira "não informado": sempre com a pendência
    if zerou and not any(str(r.get(k) or "").strip() for k in PRECOS):
        r["_preco_nao_informado"], pres = True, True
    return r, pres


def _com_linha_de_preco(validas):
    """Válidas que deixam linha de preço no espelho (o item sem preço informado entra só no cadastro de itens)."""
    return sum(1 for n in validas if not n.get("_preco_nao_informado"))


def _validar(lic, layout, linhas, descr=None):
    """recusas-fase3 (R2c): (válidas, {regra: n}, {código: [(tabela, chave)]}, [(tabela, chave, regra)],
    {(tabela, chave): (código, preços)}) da edição. Código repetido na edição: fica a linha com preço maior que zero
    (a primeira lida só vence entre iguais). A repetida é coberta (código no espelho, contada em `codigo_repetido`) só
    quando é redundante: preço igual ao da mantida, ou sem preço maior que zero. Com preço maior que zero e diferente,
    vai por linha com `codigo_repetido_preco_divergente` (aberta, média): só um preço cabe no espelho e o outro não é
    redundante (corretor do R2c). A linha inválida vai por linha. O último elemento serve à conferência da edição já
    semeada (`_divergentes_do_espelho`)."""
    validas, recusadas, pos, donos, por_linha, precos = [], {}, {}, {}, [], {}
    mantida = {}  # CPE-D7: {chave: (tabela, chave da origem)} da linha mantida em `validas`
    for tab, ko, r in linhas:
        pres = False
        if descr is not None:  # G3: só mat/med
            r, pres = _completar(r, descr)
        try:
            n = lic.NORMALIZAR[layout](r)
            if r.get("_preco_nao_informado"):
                n["_preco_nao_informado"] = True
            if pres:
                n["_presumido"] = True
        except lic.LinhaInvalida as err:
            recusadas[str(err)] = recusadas.get(str(err), 0) + 1
            por_linha.append((tab, ko, str(err)))
            continue
        for k in ("_data", "_sem_tipo"):  # CPE-D7: data do preço e leiaute de valor sem tipo, para `_redundante`
            if r.get(k) is not None:
                n[k] = r[k]
        precos[(tab, ko)] = (n.get("codigo", n["_chave"]), _precos(n))
        j = pos.get(n["_chave"])
        if j is not None:
            m = validas[j]
            ok, interp = (_redundante(n, m) if _com_preco(n) and _com_preco(m) else (True, None))
            if not ok:
                recusadas[REPETIDO_DIVERGENTE] = recusadas.get(REPETIDO_DIVERGENTE, 0) + 1
                por_linha.append((tab, ko, REPETIDO_DIVERGENTE))
                continue
            recusadas["codigo_repetido"] = recusadas.get("codigo_repetido", 0) + 1
            if interp is not None:  # valor sem tipo = preço de fábrica da com tipo (mesma data): fica a com tipo
                st = (tab, ko) if n.get("_sem_tipo") else mantida[n["_chave"]]
                precos[st] = (precos[st][0], interp)
                if m.get("_sem_tipo"):
                    validas[j], mantida[n["_chave"]] = n, (tab, ko)
            elif not _com_preco(m) and _com_preco(n):
                validas[j], mantida[n["_chave"]] = n, (tab, ko)
            elif _com_preco(n) and m.get("_sem_tipo") and not n.get("_sem_tipo"):
                validas[j], mantida[n["_chave"]] = _juntar(n, m), (tab, ko)  # a com tipo passa a ser a mantida
            elif _com_preco(n):
                validas[j] = _juntar(m, n)
            donos[n["_chave"]].append((tab, ko))
            continue
        pos[n["_chave"]] = len(validas)
        mantida[n["_chave"]] = (tab, ko)
        validas.append(n)
        donos[n["_chave"]] = [(tab, ko)]
    return validas, recusadas, donos, por_linha, precos


def _divergentes_do_espelho(cur, cat, ed, donos, precos):
    """recusas-fase3 (R2c, corretor): edição JÁ semeada (nada é regravado): as linhas de preço maior que zero cujo preço
    difere do gravado no espelho do cliente para o código na edição (ex.: o preço 0 que uma repetida gravou antes da
    regra do preço maior que zero). Elas não são cobertas: ficam abertas com `semente_preco_divergente_do_espelho`, até
    a ressemeadura da edição. Devolve {(tabela, chave)}."""
    cur.execute("SELECT i.codigo_referencia, p.preco_fabrica, p.preco_maximo_consumidor FROM preco_referencia_matmed p"
                " JOIN item_referencia_matmed i ON i.id=p.item_referencia_matmed_id JOIN edicao_referencia_matmed e ON"
                " e.id=p.edicao_referencia_matmed_id JOIN fonte_referencia_matmed f ON f.id=e.fonte_referencia_matmed_id"
                " WHERE f.codigo=%s AND e.numero_edicao=%s", (cat, ed))
    gravado = {_txt(r[0]): _precos(dict(zip(PRECOS, r[1:]))) for r in cur.fetchall()}
    out = set()
    for ls in donos.values():
        for tk in ls:
            cod, pr = precos.get(tk, (None, (None, None)))
            g = gravado.get(_txt(cod))
            if any(x for x in pr) and (g is None or not _contido(pr, g)):
                out.add(tk)
    return out


def _contar(cur, layout, fonte, edicao):
    if layout == "matmed":
        cur.execute("SELECT COUNT(*) FROM preco_referencia_matmed p JOIN edicao_referencia_matmed e ON"
                    " e.id=p.edicao_referencia_matmed_id JOIN fonte_referencia_matmed f ON"
                    " f.id=e.fonte_referencia_matmed_id WHERE f.codigo=%s AND e.numero_edicao=%s", (fonte, edicao))
    elif layout == "cbhpm":
        cur.execute("SELECT COUNT(*) FROM tabela_referencia_procedimento_item it JOIN tabela_referencia_procedimento t"
                    " ON t.id=it.tabela_referencia_procedimento_id WHERE t.codigo_tabela=%s AND t.edicao=%s",
                    (fonte, edicao))
    else:
        cur.execute("SELECT COUNT(*) FROM logradouro_cep WHERE versao_fonte=%s", (edicao,))
    return int(cur.fetchone()[0])


CLIENTE_MATMED = ("fonte_referencia_matmed", "edicao_referencia_matmed", "item_referencia_matmed",
                  "preco_referencia_matmed")
ORIGEM_CLIENTE = "base_do_cliente"  # marca da edição gravada no espelho do cliente pela semente (ADR 0011)


def _modo(cur):
    """'espelho' (espelho padrão da base, com o controle de edições) ou 'cliente' (ADR 0011: banco do cliente com as
    tabelas do espelho de mat/med); outro banco é recusado."""
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name IN"
                " (%s)" % ",".join(["%s"] * (2 + len(CLIENTE_MATMED))), ("edicao_espelho", "tabela_espelho")
                + CLIENTE_MATMED)
    ts = {r[0] for r in cur.fetchall()}
    if {"edicao_espelho", "tabela_espelho"} <= ts:
        return "espelho"
    if set(CLIENTE_MATMED) <= ts:
        return "cliente"
    raise RuntimeError("o banco não é o espelho padrão da base nem um cliente com as tabelas do espelho de mat/med:"
                       " a semente grava só no espelho (ADR 0006 e 0011)")


def _ressemear(ress):
    """{'brasindice', ('brasindice', '0')}: catálogo inteiro ou `catalogo:edicao` a apagar e semear de novo."""
    out = set()
    for x in ress or ():
        cat, _, ed = str(x).partition(":")
        out.add((cat, ed) if ed else cat)
    return out


def _gravar(cur, lic, layout, cat, nome, ed, vig, validas):
    corpo, _ = lic.GERAR[layout](cat, nome, ed, vig.isoformat(), None, validas, False)
    cur.execute("DROP TEMPORARY TABLE IF EXISTS tmp_item_licenciado, tmp_cep_licenciado")
    # em blocos de comandos inteiros: a edição inteira num pacote passa do max_allowed_packet (16 MB)
    for bloco in lic.blocos(getattr(corpo, "comandos", [corpo])):
        cur.execute(bloco)
        while cur.nextset():
            pass


def _uma_ativa(cur, cat, ed, vig):
    """Espelho do cliente: a gravação da edição a deixa 'ativa' sem condição. Edição ANTIGA (há outra mais nova da mesma
    fonte, fora de 'falha') volta a 'substituida', com o fim da vigência na véspera da seguinte: uma só ativa por
    fonte, também na ressemeadura de uma edição antiga (corretor do C1). recusas-fase3 (R2c, corretor): vigência igual
    desempata pela edição (a de número maior é a seguinte), para nunca ficarem duas ativas; o fim nunca antes do início."""
    cur.execute("SELECT MIN(n.vigencia_inicio) FROM edicao_referencia_matmed n JOIN fonte_referencia_matmed f ON"
                " f.id=n.fonte_referencia_matmed_id WHERE f.codigo=%s AND n.numero_edicao<>%s AND n.situacao<>'falha'"
                " AND (n.vigencia_inicio>%s OR (n.vigencia_inicio=%s AND n.numero_edicao>%s))", (cat, ed, vig, vig, ed))
    prox = cur.fetchone()[0]
    if prox is not None:
        cur.execute("UPDATE edicao_referencia_matmed e JOIN fonte_referencia_matmed f ON f.id=e.fonte_referencia_matmed_id"
                    " SET e.situacao='substituida', e.vigencia_fim=GREATEST(DATE_SUB(%s, INTERVAL 1 DAY), %s),"
                    " e.alterado_em=UTC_TIMESTAMP(3), e.versao=e.versao+1 WHERE f.codigo=%s AND e.numero_edicao=%s",
                    (prox, vig, cat, ed))


def _sem_tipo(campos):
    """CPE-D7: a fonte traz o preço num leiaute de valor sem tipo: declara UM campo de preço só, sem condição de tipo
    (ex.: VALOR da lista de referência do hospital). Com dois campos ou com `;se:` (VALOR;se:PFB=T), o tipo é sabido."""
    ps = [campos[k] for k in PRECOS if k in campos]
    return len(ps) == 1 and ";se:" not in ps[0]


def _ler_fonte(lt, tab, uso, cols):
    """Uma leitura da fonte `tab` (colunas `cols`, a união do que os catálogos pedem) e cada linha distribuída aos
    catálogos de `uso` [(catálogo, campos, pais, pk)] cujo `#so_se` a aceita. Devolve {catálogo: {edição: [vigência
    mínima, [(tabela, chave, campos)]]}}, na ordem de leitura: o mesmo que a leitura por catálogo dava."""
    saida = {cat: {} for cat, _c, _p, _k in uso}
    nomes, it = lt.ler_tudo(tab, colunas=cols)
    for bruta in it:
        linha = dict(zip(nomes, bruta))
        for cat, campos, pais, pk in uso:
            if "#so_se" in campos and not _cond(campos["#so_se"], linha, lt, pais):
                continue
            ce, cv = campos["#edicao"], campos["#vigencia"]
            ed = ce[1:] if ce.startswith("=") else _txt(_valor(lt, pais, linha, ce))
            if not ed:
                continue
            e = saida[cat].setdefault(ed, [None, []])
            v = datetime.date.fromisoformat(cv[1:]) if cv.startswith("=") else data_valida(_valor(lt, pais, linha, cv))
            if v and (e[0] is None or v < e[0]):
                e[0] = v
            r = {k: _campo(lt, pais, linha, c) for k, c in campos.items() if not k.startswith("#")}
            r["_data"] = v  # CPE-D7: a data do preço da linha (a comparação entre tipos exige a mesma data)
            if _sem_tipo(campos):
                r["_sem_tipo"] = True
            e[1].append((tab, "|".join(_chave_origem(linha.get(c)) for c in pk), r))
    return saida


def _cols_fonte(campos, pk):
    return {_base(c) for c in campos.values() if not c.startswith("=")} \
        | {_base(c.partition(";se:")[2]) for c in campos.values() if ";se:" in c} | set(pk)


def leitura_unica():
    """CONECTOR_SEMENTE_LEITURA_UNICA=0: cada catálogo lê as suas fontes inteiras (antes da V7), para comparar."""
    return os.environ.get("CONECTOR_SEMENTE_LEITURA_UNICA") != "0"


def _ler_fontes(lt, consumidores, pais_de, pk_de):
    """V7 (d): {(catálogo, tabela): {edição: (vigência mínima, linhas)}}. Cada fonte é lida UMA vez para todos os
    catálogos que a declaram (brasindice e simpro leem FCREFUND e TBVLRMEM: antes, 14,5 M linhas lidas para 7,26 M
    distintas); com CONECTOR_SEMENTE_LEITURA_UNICA=0, uma leitura por catálogo, como antes."""
    por_tab = {}
    for cat, fs in sorted(consumidores.items()):
        for fo in fs:
            por_tab.setdefault(fo["tabela"], []).append((cat, fo["campos"], pais_de[cat], pk_de[fo["tabela"]]))
    lidas = {}
    for tab, uso in por_tab.items():
        grupos = [uso] if leitura_unica() else [[u] for u in uso]
        for g in grupos:
            cols = sorted(set().union(*(_cols_fonte(campos, pk) for _c, campos, _p, pk in g)))
            for cat, eds in _ler_fonte(lt, tab, g, cols).items():
                lidas[(cat, tab)] = {ed: tuple(x) for ed, x in eds.items()}
    return lidas


def semear(lt, conexao, decl=None, lic=None, ressemear=(), chaves=False):
    """Lê as edições do catálogo licenciado na cópia da origem (`lt`, só leitura) e grava no espelho (`conexao`,
    com várias instruções por chamada). Devolve {catalogo: {edicao: {origem, validas, recusadas, espelho, conferido,
    situacao}}}; só contagens.

    Destinos (M13, ADR 0011):
    - espelho padrão da base (com `edicao_espelho`): como sempre, uma vez por edição, registrada no controle;
    - banco do CLIENTE (tabelas do espelho de mat/med, sem o controle): só os catálogos de mat/med. Uma vez por
      edição pelo par (catálogo, edição) em `edicao_referencia_matmed`: com a mesma contagem fica `ja_semeada`; com
      contagem diferente, a edição gravada por esta semente (marca `base_do_cliente` em `dados`) é apagada e semeada
      de novo (`ressemeada`: a semente mudou, ex.: o filtro da marca da tabela); a que veio do espelho padrão da base
      é adotada sem mudança (`adotada_do_espelho_padrao`, conferido falso: visível), salvo se pedida em `ressemear`
      (`catalogo` ou `catalogo:edicao`). Só os PREÇOS da edição são apagados; o item do espelho, que o hospital
      referencia, fica (contagem dos itens que ficaram sem preço em `_itens_sem_preco`).
    recusas-fase3 (R2c): edição sem data válida (sentinela) recebe a vigência da evidência mais antiga do catálogo (a
    menor vigência válida das outras edições menos 1 dia, para não empatar com ela; `vigencia_presumida` e
    `tabelas_origem` no resultado, e a carga emite a pendência `vigencia_edicao_presumida`), em vez de ficar inteira fora. Com
    `chaves` (só a carga, em memória; nunca no resumo): `_cobertos` {tabela: [chave da origem]} das linhas cujo código
    está na edição gravada e conferida, e `_recusas_linhas` {tabela: {chave: regra}} das que ficaram fora (linha
    inválida, ou edição não gravada pela semente: `semente_<situação>`; edição já semeada com o preço da linha diferente
    do gravado: `semente_preco_divergente_do_espelho`). K3: a linha gravada com valor presumido (G3: descrição presumida
    ou sem preço informado) está no espelho: entra em `_cobertos` e também em `_presumidos` {tabela: [chave]}, para a
    carga fechá-la como coberta com a pendência de aviso `semente_valor_presumido` (nunca recusa)."""
    lic = lic or licenciados()
    decl = decl if decl is not None else ler_declaracao()
    erros = erros_declaracao(decl, lic)
    if erros:
        raise RuntimeError("; ".join(erros))
    ress = _ressemear(ressemear)
    res = {}
    cobertos, fora, presumidos = {}, {}, {}
    with conexao.cursor() as cur:
        modo = _modo(cur)
        presentes = set(lt.tabelas())
        consumidores, saltos = {}, {}  # V7 (d): os catálogos que leem cada fonte
        for cat, x in sorted(decl.items()):
            layout = lic.FONTES[cat][0]
            fs = [fo for fo in fontes(x) if fo["tabela"] in presentes]
            if not fs:
                saltos[cat] = "tabela_ausente_na_origem"
            elif modo == "cliente" and layout != "matmed":
                saltos[cat] = "fora_do_espelho_do_cliente"
            else:
                consumidores[cat] = fs
        pk_de = {}
        for fs in consumidores.values():
            for fo in fs:
                if fo["tabela"] not in pk_de:
                    pk_de[fo["tabela"]] = lt.chave_primaria(fo["tabela"]) if chaves else []
        pais_de = {cat: {} for cat in consumidores}  # o mapa dos pais é de cada catálogo, como antes
        lidas = _ler_fontes(lt, consumidores, pais_de, pk_de)
        for cat in sorted(decl):  # a ordem do resultado é a de antes (os saltados no seu lugar)
            if cat in saltos:
                res[cat] = {"situacao": saltos[cat]}
                continue
            fs, (layout, nome) = consumidores[cat], lic.FONTES[cat]
            edicoes = {}  # recusas-fase3: edição comum às fontes (mesma edição: as linhas de todas, gravadas uma vez)
            for fo in fs:  # as linhas de cada fonte na ordem da declaração do catálogo (a ordem de antes)
                for ed, (vig, ls) in lidas.pop((cat, fo["tabela"]), {}).items():
                    e = edicoes.setdefault(ed, {"linhas": [], "vig": None})
                    if vig and (e["vig"] is None or vig < e["vig"]):
                        e["vig"] = vig
                    e["linhas"].extend(ls)
            res[cat] = {}
            vmin = min((e["vig"] for e in edicoes.values() if e["vig"]), default=None)
            for e in edicoes.values():  # recusas-fase3 (R2c): data sentinela: a evidência mais antiga do catálogo
                if not e["vig"] and vmin:  # corretor: menos 1 dia, para não empatar com a edição mais antiga
                    e["vig"], e["presumida"] = vmin - datetime.timedelta(days=1), True
            apagou = False
            # na ordem da VIGÊNCIA (o texto põe '10' antes de '9'): a edição mais nova é gravada por último
            for ed, e in sorted(edicoes.items(), key=lambda y: (y[1]["vig"] or datetime.date.min, y[0])):
                descr = None
                if layout == "matmed":  # G3: a descrição do item do espelho pelo código (a edição anterior já gravada)
                    faltam = _sem_descricao(e["linhas"])
                    descr = _descricoes_do_espelho(cur, cat, faltam) if faltam else {}
                validas, recusadas, donos, por_linha, precos = _validar(lic, layout, e["linhas"], descr)
                n_preco = _com_linha_de_preco(validas)
                r = {"origem": len(e["linhas"]), "validas": len(validas), "recusadas": recusadas}
                presumidas = sum(1 for n in validas if n.get("_presumido"))
                if presumidas:
                    r["presumidas"] = presumidas
                if n_preco != len(validas):
                    r["sem_preco_informado"] = len(validas) - n_preco
                if e.get("presumida"):
                    r["vigencia_presumida"] = "evidencia_mais_antiga_do_catalogo"
                    r["tabelas_origem"] = sorted({tb for tb, _k, _l in e["linhas"]})
                if modo == "espelho":
                    cur.execute("SELECT situacao FROM edicao_espelho WHERE catalogo=%s AND edicao=%s", (cat, ed))
                    ja = cur.fetchone()
                    if ja and ja[0] == "carregada":  # uma vez: a edição já está no espelho
                        r["situacao"] = "ja_semeada"
                    elif not e["vig"]:
                        r["situacao"] = "sem_vigencia"
                    else:
                        _gravar(cur, lic, layout, cat, nome, ed, e["vig"], validas)
                        r["situacao"] = "semeada"
                else:
                    cur.execute("SELECT e.id, e.dados FROM edicao_referencia_matmed e JOIN fonte_referencia_matmed f"
                                " ON f.id=e.fonte_referencia_matmed_id WHERE f.codigo=%s AND e.numero_edicao=%s",
                                (cat, ed))
                    ja = cur.fetchone()
                    propria = bool(ja) and ORIGEM_CLIENTE in str(ja[1] or "")
                    if ja and _contar(cur, layout, cat, ed) == n_preco:
                        r["situacao"] = "ja_semeada"
                    elif ja and not (propria or cat in ress or (cat, ed) in ress):
                        r["situacao"] = "adotada_do_espelho_padrao"
                    elif not e["vig"]:
                        r["situacao"] = "sem_vigencia"
                    else:
                        if ja:
                            cur.execute("DELETE FROM preco_referencia_matmed WHERE edicao_referencia_matmed_id=%s",
                                        (ja[0],))
                            r["precos_apagados"], apagou = int(cur.rowcount or 0), True
                        _gravar(cur, lic, layout, cat, nome, ed, e["vig"], validas)
                        _uma_ativa(cur, cat, ed, e["vig"])
                        r["situacao"] = "ressemeada" if ja else "semeada"
                r["espelho"] = _contar(cur, layout, cat, ed)
                r["conferido"] = r["espelho"] == n_preco
                if r["situacao"] in ("semeada", "ressemeada") and modo == "espelho":
                    for tb in TABELAS[layout]:  # manifesto do espelho: as tabelas que ele leva ao cliente
                        cur.execute("INSERT IGNORE INTO tabela_espelho (tabela, catalogo, tipo, criado_em) VALUES"
                                    " (%s,%s,'licenciado',UTC_TIMESTAMP(3))", (tb, cat))
                    cur.execute(
                        "INSERT INTO edicao_espelho (catalogo, tipo, edicao, vigencia_inicio, arquivo_nome, linhas,"
                        " avisos, situacao, carregada_em, criado_em) VALUES (%s,'licenciado',%s,%s,%s,%s,%s,%s,"
                        "UTC_TIMESTAMP(3),UTC_TIMESTAMP(3)) ON DUPLICATE KEY UPDATE linhas=VALUES(linhas),"
                        " avisos=VALUES(avisos), situacao=VALUES(situacao), carregada_em=VALUES(carregada_em),"
                        " alterado_em=UTC_TIMESTAMP(3), versao=versao+1",
                        (cat, ed, e["vig"], "semente_da_origem", '{"linhas": %d}' % r["espelho"],
                         '["recusadas: %d"]' % sum(recusadas.values()),
                         "carregada" if r["conferido"] else "falha"))
                elif r["situacao"] in ("semeada", "ressemeada"):
                    # registro da edição no espelho do cliente: origem do conteúdo, data da carga e contagem (ADR 0011)
                    cur.execute("UPDATE edicao_referencia_matmed e JOIN fonte_referencia_matmed f ON"
                                " f.id=e.fonte_referencia_matmed_id SET e.dados=%s, e.situacao=IF(%s, e.situacao,"
                                " 'falha') WHERE f.codigo=%s AND e.numero_edicao=%s",
                                (json.dumps({"origem_conteudo": ORIGEM_CLIENTE,
                                             "carregada_em": datetime.datetime.now(datetime.timezone.utc)
                                             .strftime("%Y-%m-%dT%H:%M:%SZ"), "linhas": r["espelho"],
                                             "recusadas": sum(recusadas.values())}), r["conferido"], cat, ed))
                res[cat][ed] = r
                if chaves:  # recusas-fase3 (R2c): por linha, para a carga fechar a coberta e mostrar a de fora
                    gravada = r["situacao"] in ("semeada", "ressemeada", "ja_semeada") and r["conferido"]
                    diverge = set()
                    if gravada and r["situacao"] == "ja_semeada" and modo == "cliente" and layout == "matmed":
                        diverge = _divergentes_do_espelho(cur, cat, ed, donos, precos)
                        if diverge:
                            r["divergentes_do_espelho"] = len(diverge)
                    pres_chave = {n["_chave"] for n in validas if n.get("_presumido")}
                    for ch, ls in donos.items():
                        for tb, ko in ls:
                            if (tb, ko) in diverge:
                                fora.setdefault(tb, {})[ko] = "semente_" + DIVERGENTE_DO_ESPELHO
                            elif gravada:  # K3: a presumida (G3) também está no espelho: coberta, com o aviso
                                if ch in pres_chave:
                                    presumidos.setdefault(tb, []).append(ko)
                                cobertos.setdefault(tb, []).append(ko)
                            else:
                                fora.setdefault(tb, {})[ko] = "semente_" + r["situacao"]
                    for tb, ko, regra in por_linha:
                        fora.setdefault(tb, {})[ko] = "semente_" + regra
            if apagou:
                cur.execute("SELECT COUNT(*) FROM item_referencia_matmed i WHERE i.fonte_referencia=%s AND NOT EXISTS"
                            " (SELECT 1 FROM preco_referencia_matmed p WHERE p.item_referencia_matmed_id=i.id)", (cat,))
                res.setdefault("_itens_sem_preco", {})[cat] = int(cur.fetchone()[0])
            conexao.commit()
    if chaves:
        res["_cobertos"], res["_recusas_linhas"], res["_presumidos"] = cobertos, fora, presumidos
    return res


def semear_no_cliente(lt, banco_cliente, usuario=None, senha=None, ressemear=()):
    """M13 (ADR 0011): o passo da execução que semeia o espelho do cliente pela origem, ANTES do L8-03 (TBMATMED,
    `ligar_espelho:`) e do L8-05 (`espelho:`). Conexão própria com várias instruções por chamada."""
    from . import banco
    from . import memoria
    memoria.marco("semente inicio")
    cx = banco.conectar(banco.nome_seguro(banco_cliente), usuario=usuario, senha=senha, autocommit=False, multi=True)
    try:
        res = [semear(lt, cx, ressemear=ressemear, chaves=True)]
    finally:
        cx.close()
    # M1 (carga-unica): as chaves devolvidas são as cadeias da leitura das fontes e prendiam todas as arenas dela
    # (~5 GB no ensaio 4, herdados pela matriz e pelos gravadores): refeitas em objetos novos, com a leitura solta
    memoria.marco("semente fim (antes de soltar)")
    res = memoria.recompactar(res)
    memoria.marco("semente fim (solta)")
    return res
