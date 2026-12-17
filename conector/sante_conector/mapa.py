"""Mapa declarativo do conector (F4 L4): origem -> modelo, chave, estratégia de diferencial, dependências e ordem.

Arquivos em `conector/mapa/` (o mapa é a única parte que conhece nomes da origem, AGENTS.md regra 1):
- `tabelas.tsv`       GERADO: uma linha por tabela da origem no mapa da análise (destino, descarte ou mecanismo),
                      com chave, estratégia (plano F4, seção 6), lote, ordem topológica e dependências;
- `dependencias.tsv`  GERADO: arestas filha -> pai (FKs da origem entre tabelas carregadas);
- `colunas.tsv`       GERADO pelo dicionário da origem (só nomes e tipos): regra de sentinela, referência e de-para;
- `declarado/*.tsv`   À MÃO (revisado): ciclos quebrados em duas fases, descartes fora do mapa da análise,
                      tabelas que são catálogo oficial, tabelas do modelo que são catálogo oficial além das que têm
                      `versao_fonte` (oficiais.tsv) e colunas com destino declarado (valem por cima das geradas).
- `declarado/colunas.d/<fatia>.tsv`  À MÃO, uma por fatia (lotes L5 a L8 em paralelo): mesmo formato de
                      `declarado/colunas.tsv`. Lidos junto com ele, em ordem de nome (`ler_colunas_declaradas`).
                      Conflito entre arquivos é erro do verificador: a mesma tabela declarada em dois arquivos (cada
                      tabela da origem pertence a uma fatia) ou a mesma (tabela, coluna, destino) declarada duas vezes.

Colunas declaradas especiais (a carga dirigida pelo mapa, `carga_mapa.py`): `=<texto>` grava o literal no destino
(ex.: `=migracao`), `@id` grava o id da linha gravada no destino principal (o primeiro destino declarado), para a
tabela secundária apontar para ela.

Catálogo oficial (AGENTS.md regra 7): uma tabela do modelo é oficial quando tem a coluna `versao_fonte` no DDL (só o
carregador versionado a preenche) ou quando `declarado/oficiais.tsv` diz que é (e `N` lá tira uma). Nenhuma tabela da
origem grava nelas: o destino oficial sai de `tabelas_destino` e vai para `destinos_oficiais` (a parte oficial vira
de-para pelo código); se nada sobra, a estratégia é `depara_catalogo_oficial`. O verificador recusa tabela carregável
com destino oficial e tabela com destino oficial sem declaração em `declarado/catalogos.tsv`.

Estratégia de diferencial e "vazia" dos descartes: saem do volume da imagem de referência (um cliente) e são PROPOSTA.
Em toda execução o motor revê pela contagem do cliente: tabela da origem com linhas que não está no mapa (nem em
descarte incondicional) vira pendência `tabela_sem_mapa` (`tabelas_sem_mapa`), nunca carga nem descarte silencioso.

`montar()` é determinístico e não precisa do dicionário: o verificador refaz tabelas e dependências e compara.
Sem banco e sem Firebird: roda na esteira (`python3 -I conector/verificar_mapa.py`).
"""
import csv
import heapq
import re
import sys
from pathlib import Path

from . import depara, sentinela

RAIZ = Path(__file__).resolve().parents[2]
MAPA_ANALISE = "docs/analise/rodada2/final/mapa-spdata.tsv"
VOLUME = "docs/analise/origem-fb/volume-pc-20261019.tsv"
DIR = "conector/mapa"
DIR_PACOTE = Path(__file__).resolve().parents[1] / "mapa"  # conector/mapa no repositório, /app/mapa no container
LIMITE_PEQUENA = 100_000
ESTRATEGIAS = {
    "hash_linha": "< 100 mil registros: hash de cada linha (bytes crus) contra o conector_origem",
    "hash_linha_sem_chave": "< 100 mil, sem PK: multiconjunto de hashes de linha (inclusão/exclusão por contagem)",
    "data_alteracao_hash_bloco": "coluna de alteração como atalho + hash por bloco periódico (a data não é prova)",
    "faixa_id_hash_bloco": "PK inteira crescente: faixa nova + margem de reabertura + hash por bloco de 10 mil IDs",
    "hash_bloco_chave": "PK composta ou não inteira: hash por bloco ordenado pela chave",
    "sem_chave_recarga": "sem PK e >= 100 mil: recarga inteira ou append-only conferido por contagem e hash de bloco",
    "depara_catalogo_oficial": "a tabela é catálogo oficial: nunca gravada; as linhas viram de-para para o catálogo",
    "sem_carga": "mecanismo do produto sem dado a migrar (controle de versão, motor de integração, data mart)",
}
# mecanismos do mapa da análise -> tabelas físicas do modelo (historico_entidade:<t> soma a própria entidade)
MECANISMOS = {"parametro": ["parametro_definicao", "parametro_valor"], "historico_entidade": ["trilha_auditoria"],
              "arquivo": ["arquivo"], "integracao": [], "framework": [], "datamart": []}
# catálogos oficiais (carregador próprio, AGENTS.md regra 7): o conector nunca grava neles. Gerado do DDL
# (`versao_fonte`) mais `declarado/oficiais.tsv`: ver `oficiais()`.
COLUNA_OFICIAL = "versao_fonte"
# lotes de domínio (plano F4, seção 8: L5 a L8) por módulo da análise; L3 já carregado
LOTES = [("L5", "cadastros e administração", ["SIS", "ADM", "CAD", "RH"]),
         ("L6", "prontuário, assinatura e assistência", ["REC", "AGE", "PEP", "INT", "CC", "HOT"]),
         ("L7", "SADT e suprimentos", ["SADT", "SUP"]),
         ("L8", "faturamento e restantes", ["FAT", "SUS", "FIN", "SGO", "INTG", "REL", "QUA", ""])]
FEITAS_L3 = {"TBTPEMP", "TBHOSPIT", "TBUSERS", "RICADPAC", "REALTA", "RECADATE", "ATCABECATEND"}
# ordem de carga (plano, seção 6): usuários, estabelecimento, catálogos, cadastros, movimento, auditoria
PRIORIDADE = {"TBUSERS": 0, "TBHOSPIT": 1, "TBTPEMP": 1}
_AUDITORIA = re.compile(r"TRILHA|AUDIT|^HT|LOG$|^LOG|HIST")
CAMPOS_TABELAS = ["tabela", "tipo", "destinos", "tabelas_destino", "destinos_oficiais", "modulo", "lote", "ordem", "registros", "chave", "pk_inteira",
                  "col_alteracao", "estrategia", "depende_de", "dep_fora_do_mapa", "motivo"]
CAMPOS_COLUNAS = ["tabela", "coluna", "forma", "obrigatoria", "regra", "referencia", "depara"]
CAMPOS_DECL = ["tabela", "coluna", "destino", "regra", "depara", "via", "motivo"]
# de-para de VALORES próprio (código da origem -> valor do domínio do destino), para coluna declarada com depara
# `valores`; `valor_origem` vazio casa o nulo. Valor sem par: NULL com pendência valor_fora_do_dominio.
CAMPOS_VALORES = ["tabela", "coluna", "destino", "valor_origem", "valor_destino", "motivo"]
DEPARA_VALORES = "valores"


_LISTA = r"[A-Z0-9_$]+(?:,[A-Z0-9_$]+)+"
# colunas desta linha na chave alternativa composta: coluna ou literal `=<valor>` (rodada 4: '=1' casa a constante)
_LISTA_V = r"(?:[A-Z0-9_$]+|=[^,()>;=]*)(?:,(?:[A-Z0-9_$]+|=[^,()>;=]*))+"
# rodada 5 (sobra da rodada 4, pedido 4 da L8-03): componente da chave composta com valor ENCADEADO `COL>T>X` (a
# coluna COL desta linha leva a T pela chave e o componente é a coluna X do pai), ex. `TBTABTHM(CON>TBCONVEN>THM,THM)`
_COMP = r"[A-Z0-9_$]+(?:>[A-Z0-9_$]+(?:\.[A-Z0-9_$]+)?)*"
_LISTA_C = r"%s(?:,%s)+" % (_COMP, _COMP)
_REF_TAB = re.compile(r"([A-Z0-9_$]+)(?:\.([A-Z0-9_$]+)|\((%s)\)|\.\((%s)\)=\((%s)\))?(?:/([a-z][a-z0-9_]*))?"
                      r"(?:@([a-z][a-z0-9_]*))?" % (_LISTA_C, _LISTA, _LISTA_V))


def _dividir_topo(s, sep):
    """Partes de `s` separadas por `sep` fora dos parênteses."""
    out, nivel, atual = [], 0, ""
    for ch in s:
        if ch == "(":
            nivel += 1
        elif ch == ")":
            nivel -= 1
        if ch == sep and nivel == 0:
            out.append(atual)
            atual = ""
        else:
            atual += ch
    return out + [atual]


# recusas-fase2 (C1, M2 e M12): `T.(K1,K2,K3)=(C1,C2>U>X,C3>V.(A,B)=(A,B)>Y)`: componente da chave alternativa
# composta ENCADEADO (a coluna C2 desta linha leva a U pela chave e o componente é a coluna X de U), também por uma
# chave alternativa composta aninhada (as colunas A, B são desta linha)
_ALT_CAB = re.compile(r"([A-Z0-9_$]+)\.\((%s)\)=\(" % _LISTA)
_ALT_FIM = re.compile(r"(?:/([a-z][a-z0-9_]*))?(?:@([a-z][a-z0-9_]*))?")


def _alt_composta_encadeada(p, ultimo):
    """Passo `T.(K..)=(comp..)` com algum componente encadeado; None se não for essa forma ou se mal formado."""
    m = _ALT_CAB.match(p)
    if not m:
        return None
    nivel, fim = 1, None
    for j in range(m.end(), len(p)):
        nivel += {"(": 1, ")": -1}.get(p[j], 0)
        if nivel == 0:
            fim = j
            break
    if fim is None:
        return None
    comps, mf = _dividir_topo(p[m.end():fim], ","), _ALT_FIM.fullmatch(p[fim + 1:])
    ks = m.group(2).split(",")
    if not mf or not any(">" in c for c in comps) or len(comps) != len(ks) or ((mf.group(1) or mf.group(2))
                                                                               and not ultimo):
        return None
    x = {"tabela": m.group(1), "modo": "alt_composta", "arg": ks, "cols": [], "cadeias": {}}
    for j, comp in enumerate(comps):
        if ">" in comp:
            base, resto = comp.split(">", 1)
            sub = passos_ref(resto)
            if not _COL_ORIGEM.fullmatch(base) or not sub or "coluna" not in sub[-1] \
                    or any(y.get("cadeias") for y in sub):
                return None
            x["cols"].append(base)
            x["cadeias"][j] = sub
        elif comp.startswith("=") and not any(ch in ",()>;=" for ch in comp[1:]):
            x["cols"].append(comp)
        elif _COL_ORIGEM.fullmatch(comp):
            x["cols"].append(comp)
        else:
            return None
    if mf.group(1):
        x["destino"] = mf.group(1)
    if mf.group(2):
        x["coluna_destino"] = mf.group(2)
    return x


def _partes_ref(spec):
    """Passos separados por '>' fora dos parênteses (o componente encadeado da chave composta fica inteiro)."""
    out, nivel, atual = [], 0, ""
    for ch in spec:
        if ch == "(":
            nivel += 1
        elif ch == ")":
            nivel -= 1
        if ch == ">" and nivel == 0:
            out.append(atual)
            atual = ""
        else:
            atual += ch
    return out + [atual]
_COL_ORIGEM = re.compile(r"[A-Z0-9_$]+")
_COLS_PASSO = re.compile(r"\((%s)\)" % _LISTA)
_ESCOLHA = re.compile(r"(max|min):([A-Z0-9_$]+)(?:\+([A-Z0-9_$]+))?")


def passos_ref(spec):
    """Referência declarada (`ref:<spec>` na via) em passos; None se mal formada. Formas (todas genéricas):
    - `T`          o valor da coluna é a chave de T (id do destino de T pelo conector_origem);
    - `T.K`        chave alternativa: o valor casa com a coluna K de T na origem (ex.: sigla, código, login);
    - `T(C1,C2)`   chave composta: a chave de T é montada pelas colunas C1, C2 DESTA linha (na ordem da chave de T);
    - encadeada    `T>X` troca o valor pela coluna X da linha de T na origem; `T>X>U` segue para U pela chave
                   (ou `U.K`). Terminada em coluna, o valor segue para a regra/de-para declarados (ex.: código de
                   catálogo oficial guardado no pai); terminada em tabela, grava o id do destino dela;
    - `T.(K1,K2)=(C1,C2)` chave alternativa COMPOSTA (só no primeiro passo): as colunas C1, C2 desta linha casam com
                   as colunas K1, K2 de T na origem (repetido: `pai_ambiguo`);
    - `.../<destino>` no último passo de tabela: grava o id da linha do DESTINO SECUNDÁRIO `<destino>` que o pai gravou
                   (chave `<chave do pai>/<destino>` no conector_origem), não o do principal;
    - `...@<coluna>` no último passo de tabela (também depois de `/<destino>`): em vez do id, grava o valor da
                   `<coluna>` da linha do DESTINO que o pai gravou (cópia de coluna de outra tabela, ex.: o item
                   faturável do lançamento: `ref:FCLANEXT@item_faturavel_id`).
    Rodada 4 (pedido 20 da L8-12, 3a da L8-11):
    - literal entre as colunas da chave alternativa composta: `T.(K1,K2)=(C1,=1)` (a 2ª casa a constante '1');
    - `max:<COL>` (ou `min:<COL>`) logo depois de um passo por chave alternativa: vários pais casam e vale o de MAIOR
      (menor) COL, empate pela menor chave, com a pendência baixa `escolha_pelo_maior` (nenhum: pai_inexistente);
      `min:<COL>+<IGUAL>` (S10-R1C) só escolhe quando todos os candidatos têm o mesmo valor (não nulo) de IGUAL;
      senão fica o pai_ambiguo (a trava não se afrouxa: o desempate nunca troca o conteúdo ligado);
    - chave composta num passo SEGUINTE: `...>(C1,C2,C3)>U` monta a chave de U pelas colunas da linha do passo
      anterior (ex.: a natureza do rateio pelo grupo, subgrupo e item)."""
    out = []
    partes = _partes_ref(spec or "")
    tabela_agora = True
    for i, p in enumerate(partes):
        ultimo = i == len(partes) - 1
        me = _ESCOLHA.fullmatch(p)
        if me:
            if tabela_agora or not out or out[-1].get("modo") not in ("alt", "alt_composta") or "escolha" in out[-1]:
                return None
            out[-1]["escolha"] = (me.group(1), me.group(2))
            if me.group(3):  # S10-R1C: `min:ID+ITEM` só escolhe quando todos os candidatos têm o mesmo ITEM
                out[-1]["escolha_igual"] = me.group(3)
            continue
        if tabela_agora:
            tabela_agora = False
            ae = _alt_composta_encadeada(p, ultimo) if not out and ">" in p else None
            if ae is not None:
                out.append(ae)
                continue
            m = _REF_TAB.fullmatch(p)
            if not m or ((m.group(3) or m.group(4)) and out) or ((m.group(6) or m.group(7)) and not ultimo):
                return None
            if m.group(4) and len(m.group(4).split(",")) != len(m.group(5).split(",")):
                return None
            modo = "alt" if m.group(2) else "composta" if m.group(3) else "alt_composta" if m.group(4) else "chave"
            x = {"tabela": m.group(1), "modo": modo,
                 "arg": m.group(2) if m.group(2) else m.group(3).split(",") if m.group(3) else
                 m.group(4).split(",") if m.group(4) else None}
            if m.group(4):
                x["cols"] = m.group(5).split(",")
            if m.group(3) and ">" in m.group(3):  # componentes encadeados: {posição: passos a partir da coluna}
                x["cadeias"] = {}
                for j, comp in enumerate(x["arg"]):
                    if ">" in comp:
                        base, resto = comp.split(">", 1)
                        sub = passos_ref(resto)
                        if not sub or "coluna" not in sub[-1] or any(s.get("cadeias") for s in sub):
                            return None
                        x["arg"][j] = base
                        x["cadeias"][j] = sub
            if m.group(6):
                x["destino"] = m.group(6)
            if m.group(7):
                x["coluna_destino"] = m.group(7)
            out.append(x)
        else:
            tabela_agora = True
            mc = _COLS_PASSO.fullmatch(p)
            if mc and not ultimo:
                out.append({"colunas": mc.group(1).split(",")})
                continue
            if not _COL_ORIGEM.fullmatch(p):
                return None
            out.append({"coluna": p})
    return out or None


def tabelas_dos_passos(passos):
    """Todas as tabelas da origem citadas nos passos (também nos componentes encadeados da chave composta)."""
    out = []
    for x in passos or []:
        if x.get("tabela"):
            out.append(x["tabela"])
        for sub in (x.get("cadeias") or {}).values():
            out += tabelas_dos_passos(sub)
    return out


def colunas_da_linha(passo):
    """Colunas DESTA linha lidas pelo primeiro passo composto (sem os literais `=x`), também as da chave composta
    aninhada num componente encadeado (recusas-fase2, M12)."""
    if passo.get("modo") not in ("composta", "alt_composta"):
        return []
    out = [x for x in (passo.get("cols") or passo.get("arg") or []) if not x.startswith("=")]
    for sub in (passo.get("cadeias") or {}).values():
        out += [x for x in colunas_da_linha(sub[0]) if x not in out]
    return out


def ordem_gravacao(dts, colunas_por_destino, opcoes):
    """(índices de `dts` na ordem de gravação, erro ou None) (recusas-fase2, M4): primeiro os secundários `antes`,
    ordenados pela dependência de `@id:<destino>` entre eles (estável pela ordem dos destinos; ciclo é erro); depois os
    outros na ordem dos destinos (o principal primeiro). `colunas_por_destino`: {destino: [colunas da origem]}."""
    antes = [i for i, dt in enumerate(dts) if (opcoes.get(dt) or {}).get("antes")]
    deps = {i: {dts.index(n[4:]) for n in colunas_por_destino.get(dts[i]) or () if n.startswith("@id:")
                and n[4:] in dts and dts.index(n[4:]) in antes and n[4:] != dts[i]} for i in antes}
    ordem, feitos = [], set()
    while len(ordem) < len(antes):
        prontos = [i for i in antes if i not in feitos and deps[i] <= feitos]
        if not prontos:
            return None, "ciclo de @id: entre os secundários gravados antes: %s" % ", ".join(
                dts[i] for i in antes if i not in feitos)
        ordem.append(prontos[0])
        feitos.add(prontos[0])
    return ordem + [i for i in range(len(dts)) if i not in feitos], None


_COND = re.compile(r"([A-Z0-9_$]+)((?:>(?:[^=!@>(]+|\([^)]*\)(?:=\([^)]*\))?)+)*)(?:=([^!@]*))?(?:@cod:([a-z][a-z0-9_]*)\.([a-z][a-z0-9_]*))?"
                   r"(?:!([a-z][a-z0-9_]*))?")


_COMPARA = re.compile(r"([A-Z0-9_$]+)(>=|<=|>|<)(-?[0-9]+(?:\.[0-9]+)?)(?:!([a-z][a-z0-9_]*))?")
# rodada F (C2): `COL<>OUTRA`, duas colunas da mesma linha com valores diferentes (alguma nula: dentro)
_DIFERE = re.compile(r"([A-Z0-9_$]+)<>([A-Z0-9_$]+)(?:!([a-z][a-z0-9_]*))?")
# rodada K (K2): `COL|OUTRA`, dentro quando ALGUMA das duas colunas da mesma linha tem valor (texto aparado não vazio);
# as duas vazias ficam fora (ex.: `so_se:NOME|RESPONS!descartada_lixo`, o registro sem nome em nenhum leiaute é vazio)
_ALGUMA = re.compile(r"([A-Z0-9_$]+)\|([A-Z0-9_$]+)(?:!([a-z][a-z0-9_]*))?")
# rodada G (G1): `COL==OUTRA`, duas colunas da mesma linha, as duas não nulas e iguais (o contrário do `<>`)
_IGUAL = re.compile(r"([A-Z0-9_$]+)==([A-Z0-9_$]+)(?:!([a-z][a-z0-9_]*))?")
# rodada J (J1): `COL<=[OUTRA>T>X]`, a coluna da linha comparada (numérica) ao valor da encadeada (ex.: a ordem da dose
# até o número de doses do pai); nulo, não numérico ou pai que não acha: FORA
# rodada K (K1): `COL==[OUTRA>T>X]` e `COL<>[OUTRA>T>X]` comparam o TEXTO aparado (nulo e vazio são iguais entre si):
# a duplicata exata pela gêmea (mesmo nome e sigla) e o seu contrário; pai que não acha: FORA nos dois
# CPE-D3: `COL<=OUTRA` (e `>=`, `<`), duas colunas da mesma linha em ordem (data, número): alguma nula ou data
# sentinela: DENTRO
# (a ordem só exclui o que contradiz). CPE-D4 (revisão do D3): cada lado aceita `DATA+HORA` (a data e hora montada
# como o `#data_hora:DATA,HORA`, ex.: `se:BAIXA+HOR_BAI<=ALTA+HOR_ALT`); data contra data e hora compara a data como
# 00h00 desse dia; tipos que não se comparam ficam DENTRO (nunca "fora" em silêncio: o CHECK do destino mostra).
# CPE-D6: o `>` sozinho NÃO é ordem: `COL>T>X` é a encadeada desde a rodada 4 (e `TAB>T`, sem coluna no fim, segue mal
# formada); para "A depois de B" escreva `B<A`
_ORDEM = re.compile(r"([A-Z0-9_$]+)(?:\+([A-Z0-9_$]+))?(<=|>=|<)([A-Z][A-Z0-9_$]*)(?:\+([A-Z0-9_$]+))?"
                    r"(?:!([a-z][a-z0-9_]*))?")
_COMPARA_PAI = re.compile(r"([A-Z0-9_$]+)(==|<>|>=|<=|>|<)\[([A-Z0-9_$]+)>([^\]]+)\](?:!([a-z][a-z0-9_]*))?")


def condicao(spec):
    """Condição de linha (rodada 4, `se:`, `destino_se:` e `so_se:` na via): `COL[>T>X..][=v1,v2][!regra]`. A coluna
    desta linha (ou, pela encadeada terminada em coluna, a do pai) tem um dos valores (texto aparado; inteiro sem
    '.0'; valor vazio na lista casa o nulo) ou, sem lista, tem valor. `!regra` só no `so_se:` (padrão
    `fora_do_filtro_da_carga`). `@cod:<tabela>.<coluna>` (C12, glosa do item): o valor, além disso, acha exatamente
    uma linha de `<tabela>.<coluna>` no DESTINO, como o `cod:` (zero e vazio não acham; ex.: o item só é glosado com
    o motivo da glosa reconhecido no catálogo). None se mal formada.
    recusas-fase3: o marcador `~sem_pai` na lista de valores (só com a encadeada) casa quando o pai NÃO existe na
    origem (pai_inexistente, sem pendência: a coluna da referência já a registra); ambíguo segue fora.
    recusas-fase3: `~COL>T...` nega a EXISTÊNCIA do pai pela encadeada (pai inexistente: verdadeira, sem pendência;
    achado: falsa; ambíguo: falsa com a pendência); `?pai_ausente=dentro` (antes do `!regra`): pai inexistente pela
    encadeada conta como DENTRO, com a pendência baixa pai_inexistente. A encadeada aceita chave alternativa composta
    `T.(K1,K2)=(C1,C2)` no passo.
    rodada F (C2): `COL<>OUTRA` compara duas colunas da própria linha: dentro quando os valores diferem ou algum é
    nulo; iguais ficam FORA (ex.: a janela da agenda web com início = fim não grava nenhum dos dois).
    rodada G (G1): `COL==OUTRA`: dentro só quando as duas têm valor e são iguais (alguma nula: fora); serve ao
    `pendencia_se:` do aviso da janela vazia (início = fim), que o `se:<>` da coluna não pode governar.
    rodada J (carga por jobs, J-4): composta de um nível, `C1||C2||C3[!regra]` (dentro quando ALGUMA vale; fora, a
    `pai_inexistente` das encadeadas é a própria prova e sai, o ambíguo fica visível) e `C1&&C2` (todas valem)."""
    spec = spec or ""
    for sep, chave in (("||", "ou"), ("&&", "todas")):  # rodada J (carga por jobs, J-4): composta, um nível
        if sep in spec:
            partes = spec.split(sep)
            mr = re.fullmatch(r"(.*)!([a-z][a-z0-9_]*)", partes[-1])
            regra = mr.group(2) if mr else ""
            if mr:
                partes[-1] = mr.group(1)
            subs = [condicao(x) if x and "||" not in x and "&&" not in x else None for x in partes]
            if len(subs) < 2 or any(c is None or c["regra"] for c in subs):
                return None
            return {"coluna": subs[0]["coluna"], "passos": None, "valores": None, "regra": regra, "cod": None,
                    chave: subs}
    ma = _ALGUMA.fullmatch(spec)  # rodada K (K2): `COL|OUTRA`
    if ma:
        return {"coluna": ma.group(1), "passos": None, "valores": None, "regra": ma.group(3) or "", "cod": None,
                "alguma": ma.group(2)}
    mi = _IGUAL.fullmatch(spec)  # rodada G (G1): `COL==OUTRA`
    if mi:
        return {"coluna": mi.group(1), "passos": None, "valores": None, "regra": mi.group(3) or "", "cod": None,
                "igual": mi.group(2)}
    md = _DIFERE.fullmatch(spec)  # rodada F (C2): `COL<>OUTRA` (janela vazia: início = fim)
    if md:
        return {"coluna": md.group(1), "passos": None, "valores": None, "regra": md.group(3) or "", "cod": None,
                "difere": md.group(2)}
    mo = _ORDEM.fullmatch(spec)  # CPE-D3: `COL<=OUTRA`
    if mo:
        return {"coluna": mo.group(1), "passos": None, "valores": None, "regra": mo.group(6) or "", "cod": None,
                "ordem": (mo.group(3), mo.group(4), mo.group(2), mo.group(5))}
    mp = _COMPARA_PAI.fullmatch(spec)  # rodada J (J1): `COL<=[OUTRA>T>X]`
    if mp:
        pp = passos_ref(mp.group(4))
        if not pp or "coluna" not in pp[-1]:
            return None
        return {"coluna": mp.group(1), "passos": None, "valores": None, "regra": mp.group(5) or "", "cod": None,
                "comparar_pai": (mp.group(2), mp.group(3), pp)}
    mc = _COMPARA.fullmatch(spec)  # recusas-fase3 (R2b): comparador numérico `COL>0` (o passo da encadeada nunca
    if mc:                          # é só número): nulo ou não numérico fica FORA
        return {"coluna": mc.group(1), "passos": None, "valores": None, "regra": mc.group(4) or "", "cod": None,
                "comparar": (mc.group(2), mc.group(3))}
    negar = spec.startswith("~")
    dentro = "?pai_ausente=dentro" in spec
    # S11-B: `~COL>...?vazio=ausente`: na negação pela encadeada, a chave VAZIA (nula ou só espaços) também é "o pai
    # não existe" (ex.: a agenda de nome vazio que a marcação cita: nenhuma agenda tem esse nome); só onde declarado
    vazio = negar and "?vazio=ausente" in spec
    spec = spec[1:] if negar else spec
    spec = spec.replace("?pai_ausente=dentro", "").replace("?vazio=ausente", "")
    m = _COND.fullmatch(spec)
    if not m:
        return None
    passos = None
    if m.group(2):
        passos = passos_ref(m.group(2)[1:])
        if not passos or "coluna" not in passos[-1]:
            return None
    if m.group(3) is not None and "~sem_pai" in m.group(3).split(",") and not passos:
        return None  # recusas-fase3: `~sem_pai` só pela encadeada (o pai é o da referência)
    return {"coluna": m.group(1), "passos": passos,
            "valores": None if m.group(3) is None else m.group(3).split(","), "regra": m.group(6) or "",
            "cod": (m.group(4), m.group(5)) if m.group(4) else None,
            **({"negar": True} if negar else {}), **({"pai_ausente_dentro": True} if dentro else {}),
            **({"vazio_ausente": True} if vazio and passos else {})}


_COD_COMPOSTO = re.compile(r"([a-z][a-z0-9_]*)\.\(([a-z0-9_]+(?:,[a-z0-9_]+)+)\)=\(((?:valor|=[^,()]*)"
                           r"(?:,(?:valor|=[^,()]*))+)\)")


def cod_spec(x):
    """`cod:` da via: `tabela.coluna` -> (tabela, coluna); composto (rodada 4, pedido 13 da L5-12)
    `tabela.(c1,c2)=(v1,v2)` (cada v: `valor`, o da coluna depois da regra/de-para, ou literal `=x`) ->
    (tabela, [c1, c2], [v1, v2]). None se mal formado."""
    m = _COD_COMPOSTO.fullmatch(x)
    if m:
        cs, vs = m.group(2).split(","), m.group(3).split(",")
        return (m.group(1), cs, vs) if len(cs) == len(vs) else None
    tc = x.split(".")
    return (tc[0], tc[1]) if len(tc) == 2 and all(re.fullmatch(r"\w+", y) for y in tc) else None


def ref_simples(spec):
    """Referência só pela chave do pai (a forma original `ref:T`)."""
    p = passos_ref(spec)
    return bool(p) and len(p) == 1 and p[0]["modo"] == "chave" and not p[0].get("destino") \
        and not p[0].get("coluna_destino")


# colunas especiais da carga dirigida pelo mapa (carga_mapa.py); `=<texto>` é literal (e `=~<texto>`, presumido)
_ESPECIAIS = re.compile(r"@id|@id:[a-z][a-z0-9_]*|@estabelecimento|@tuss|@tuss_codigo|@unico:[a-z][a-z0-9_]*|@vigencia_carga|#item[2-9]?|#item@[A-Z0-9_$]+|#rotulo[2-9]?|#retrato|#seq:[A-Z0-9_$]+|#sha256:[A-Z0-9_$]+"
                        r"|#cofre:[A-Z0-9_$]+|#arquivo:[A-Z0-9_$]+(?::[a-z][a-z0-9_]{0,59})?|#data:[A-Z0-9_$]+,[A-Z0-9_$]+(?:,[A-Z0-9_$]+)?|#data_hora:[A-Z0-9_$]+,[A-Z0-9_$]+(?:,[A-Z0-9_$]+){0,2}|#codigo_derivado:[A-Z0-9_$]+:[1-9][0-9]*(?::[^:\t]{1,80})?"
                        r"|#dias:[A-Z0-9_$]+,(?:[A-Z0-9_$]+|=[a-z]+)"
                        r"|(?:#sha256:)?#retrato:(?:\*(?:-[A-Z0-9_$]+(?:,[A-Z0-9_$]+)*)?|[A-Z0-9_$]+(?:,[A-Z0-9_$]+)*)"
                        r"|#sha256:#retrato|#grupo_contar|#grupo_seq|#grupo_(?:somar|min|max):[A-Z0-9_$]+"
                        # rodada 4
                        r"|#data_hora_mais:[A-Z0-9_$]+,[A-Z0-9_$]+,(?:[A-Z0-9_$]+|=[0-9]{1,5})"
                        r"|#codigo_derivado:[A-Z0-9_$]+(?:\+[A-Z0-9_$]+)+:[1-9][0-9]*(?::[^:\t]{1,80})?"
                        r"|#grupo_json:[A-Z0-9_$]+(?:,[A-Z0-9_$]+)*"
                        r"|#grupo_seq@(?:\*|[A-Z0-9_$]+(?:,[A-Z0-9_$]+)*)|#grupo_razao:[A-Z0-9_$]+@[A-Z0-9_$]+(?:,[A-Z0-9_$]+)*"
                        r"|#grupo_pausa:[A-Z0-9_$]+@[A-Z0-9_$]+(?:,[A-Z0-9_$]+)*"  # S9-A2
                        r"|#filhos_(?:min|max|somar|contar|moda):[A-Z0-9_$]+\.[A-Z0-9_$]+(?:\|[A-Z0-9_$]+\.[A-Z0-9_$]+)*"
                        r"@[A-Z0-9_$]+(?:>[A-Z0-9_$]+\([A-Z0-9_$]+\)\.[A-Z0-9_$]+)?"
                        # recusas-fase3 (R4): código derivado das colunas CRUAS do item do desdobrar
                        r"|#codigo_item:[1-9][0-9]*(?::[^:\t]{1,80})?"
                        # rodada 4, resíduo do motor: aritmética entre colunas da linha
                        r"|#dif:[A-Z0-9_$]+,[A-Z0-9_$]+|#soma:[A-Z0-9_$]+(?:,[A-Z0-9_$]+)+"
                        # recusas-e2 (R2): texto composto, a parte do pai pela chave desta linha (COL>TABELA>COLUNA)
                        r"|#texto_junto:[A-Z0-9_$]+(?:>[A-Z0-9_$]+>[A-Z0-9_$]+)?(?:,[A-Z0-9_$]+(?:>[A-Z0-9_$]+>[A-Z0-9_$]+)?)+"
                        # rodada 5 (ADR 0007): vigência pela evidência e senha de login
                        r"|#vigencia(?::[A-Z0-9_$]+(?:,[A-Z0-9_$]+)*)?|#senha:[A-Z0-9_$]+"
                        r"|#senha_hash:[A-Z0-9_$]+:(?:md5|sha1|sha256|sha512|bcrypt|scrypt|argon2id)"
                        # recusas-fase2 (C1, M3 e R10): número livre no grupo e número em faixa própria por chave
                        r"|#seq_livre:[A-Z0-9_$]+(?:\+[A-Z0-9_$]+)*:[A-Z0-9_$]+|#seq_faixa:[A-Z0-9_$]+(?:\+[A-Z0-9_$]+)*")
# colunas que um retrato de TODAS as colunas (`#retrato:*`) nunca leva, mesmo sem `#cofre` declarado (segredo)
SEGREDO_NOME = re.compile(r"SENHA|PASSW|TOKEN|SECRET|SEGREDO|CHAVE_PRIVADA|PRIVATE_KEY")


def spec_retrato(nome):
    """`#retrato` -> {"todas": False, "exceto": [], "extras": []}; `#retrato:*-A,B` -> todas menos A e B (e sem
    segredo); `#retrato:A,B` -> as colunas lidas mais A e B. Também para `#sha256:#retrato...`. None se não for."""
    if nome.startswith("#sha256:"):
        nome = nome[8:]
    if nome == "#retrato":
        return {"todas": False, "exceto": [], "extras": []}
    if not nome.startswith("#retrato:"):
        return None
    arg = nome[9:]
    if arg.startswith("*"):
        return {"todas": True, "exceto": [x for x in arg[2:].split(",") if x], "extras": []}
    return {"todas": False, "exceto": [], "extras": [x for x in arg.split(",") if x]}
_ITEM = re.compile(r"#item([2-9]?)")
_ROTULO = re.compile(r"#rotulo([2-9]?)")


def posicao_item(nome):
    """Posição (0..8) de `#item`/`#item2`.. ou de `#rotulo`/`#rotulo2`..; None se não for marca de item."""
    m = _ITEM.fullmatch(nome or "") or _ROTULO.fullmatch(nome or "")
    return (int(m.group(1) or 1) - 1) if m else None


def eh_item(nome):
    return bool(_ITEM.fullmatch(nome or "") or _ROTULO.fullmatch(nome or ""))
OPCOES_DESTINO = ("opcional", "adotar:", "adotar_nulo:", "adotar_maior:", "adotar_ativo:", "adotar_implicito:", "ultima_vence:", "identidade", "desdobrar:", "complementa", "antes", "agrupar:", "com_falso", "destino_se:",
                  "por_pai", "sem_vazios_iguais", "destino_se_sem_ref:", "exige:", "complementa_ou_cria", "senao_destino:")
# recusas-fase3 (R3a): `senao_destino:<destino>` na declaração da coluna obrigatória de um destino: quando a linha não
# tem como gravar esse destino (a coluna ficou NULL só por `pai_inexistente` de todas as referências declaradas dela,
# ou, no principal com `aplicar_em`, a recusa `aplicar_em_sem_linha`), a linha grava SÓ no <destino> alternativo (um
# secundário da mesma tabela, ex.: o evento na trilha de auditoria), com a pendência baixa `destino_alternativo`; no
# principal, a linha fica registrada como gravada no alternativo (não é retentada, não conta como recusada e entra na
# conciliação). Sem o gatilho, o alternativo nunca grava. O alternativo sem valor obrigatório (`exige:` dele) não
# grava: a linha segue como antes (recusa visível)
# recusas-fase3 (R2a): `complementa_ou_cria` (complementa; sem o pai na origem, a linha é CRIADA com as colunas
# declaradas, inclusive as `so_criacao`, e a pendência baixa `pai_inexistente_criado`; pai ambíguo segue recusado). O
# `complementa` com `opcional` (secundário) sem o pai não grava e não recusa a linha; com concorrente do `id`, a
# declaração seguinte é tentada antes de recusar
# recusas-fase3: `destino_se_sem_ref:<TABELA>(<COLS>)` (o secundário só grava quando a referência, resolvida como o
# `ref:` da mesma forma, não acha o pai na origem: ex.: o quarto implícito do leito cujo quarto não existe) e
# `exige:<coluna>[,..]` (o secundário com alguma dessas colunas NULL, depois de resolver as referências, não grava:
# as pendências das colunas dele saem com ele e fica `secundario_sem_pai`)
# opções de COLUNA na via (resíduo do motor da rodada 4): `exige_dominio` (fora do de-para de valores recusa a linha),
# `senao` (concorrente que, ao preencher, apaga a pendência valor_fora_do_dominio das anteriores), `marca` (num `=~x`
# concorrente: a pendência valor_presumido em TODA linha, mesmo quando outra declaração deu o valor)
# `presumida` (concorrente não literal que, quando é a gravada, deixa a pendência valor_presumido: valor estimado)
# recusas-fase2 (C1): `zero_e_chave` (M5: o valor 0 liga ao pai de chave 0 quando ele existe na origem; sem a opção o
# 0 é vazio), `sufixo_colisao` (M11: o texto que colide numa chave única do destino ganha ' (<chave da origem>)', com a
# pendência baixa `sufixo_na_colisao`) e `pendencia_se_nulo:<regra>` (valor final NULL deixa a pendência <regra>)
# recusas-fase3 (R2g, correção): `pendencia_se:<condição>` limita SÓ a pendência do `pendencia_se_nulo` às linhas em
# que a condição vale, sem limitar o valor da coluna (o `se:` limitaria os dois)
# rodada G (G1): com `pendencia_se:`, ELE governa a pendência no lugar do `se:` da coluna (o `se:` segue limitando o
# valor): `se:A<>B;pendencia_se_nulo:r;pendencia_se:A==B` avisa justamente onde o `se:` deixou a coluna nula
# rodada J (J-16): `nulo_so_se:<condição>` na referência de coluna ANULÁVEL: a referência sem par (pai_inexistente,
# pai_ambiguo, pai_pendente) só grava NULL onde a condição vale (ex.: `~COL>LIGACAO.COL_FK>ID`, a origem não tem a
# ligação); fora dela a linha é RECUSADA com a regra da referência, como se a coluna fosse NOT NULL
OPCOES_COLUNA = ("exige_dominio", "senao", "marca", "autor", "presumida", "zero_e_chave", "sufixo_colisao",
                 "pai_inexistente_lixo", "so_criacao", "pai_inexistente_redundante", "normalizar", "concorrente",
                 "juntar_nao_vazios", "periodo_invertido", "cria_item_do_termo", "pai_lixo_nulo", "nulo_na_colisao")
# S11-C: `nulo_na_colisao` na coluna ANULÁVEL de identificador (ex.: o CNS da pessoa): o valor que já existe numa
# chave única do destino em OUTRO registro (nem o adotado pela chave de adoção da mesma linha, nem o próprio registro
# reaplicado) fica NULL com a pendência média `identificador_repetido_outro_registro`, e a linha grava; sem a opção, a
# chave única recusa a linha (1062). Nunca adota pelo identificador repetido: a pessoa de outra fonte pode ser outra
# rodada K (K2): `pai_lixo_nulo` na referência simples de coluna ANULÁVEL: o pai descartado como lixo (registro vazio
# provado) deixa a coluna NULL com a pendência baixa `pai_descartado_lixo`, e a linha do filho é gravada; sem a opção,
# o filho de pai lixo continua lixo (recusas-fase3)
# recusas-fase3 (R4, correção): `cod_tiss:<n>` junto do `cod:termo_terminologia.codigo_termo` restringe o termo à
# terminologia de número TISS <n> (ex.: 22, procedimentos), sem o falso ambíguo do mesmo código em outra terminologia;
# `cria_item_do_termo` junto do `cod_depois:item_faturavel.termo_terminologia_id`: o termo achado SEM item faturável
# (ausente, nunca o repetido) ganha o item faturável PRÓPRIO ativo do termo (código `tuss_<código>`, descrição do termo,
# tipo procedimento, grupo de migração `migracao_termo_sem_item`), com a pendência visível
# `item_faturavel_criado_do_termo`; só quando a declaração anterior concorrente não deu valor
# recusas-fase3 (R2a, correção): `periodo_invertido` só na coluna `<x>fim_em` anulável que a declara: o fim antes do
# `<x>inicio_em` vira NULL (período aberto) com a pendência `periodo_invertido`. Sem a opção, o destino fica como
# estava (o CHECK do período recusa, visível): nos destinos em que fim NULL quer dizer "vigente", nada é presumido
# recusas-fase3 (R2g): `juntar_nao_vazios` no `#codigo_derivado:A+B:n` une por '_' só as colunas com valor (sem '_'
# solto no fim quando uma está vazia); só nessa coluna especial com mais de uma fonte
# recusas-fase3 (R2c): `concorrente` marca a declaração repetida de propósito (mesma tabela, coluna e destino, com
# OUTRA via: outra referência tentada quando a anterior não deu valor). Sem a marca, ou com a via igual a uma anterior,
# a repetição continua sendo "coluna declarada duas vezes" (conflitos_declarados)
# recusas-fase3 (R2b, correção): a PROVA do redundante é conferida por linha: `redundante_se:<condição>` (uma ou mais,
# todas valem; ex.: pela encadeada, o pai principal existe e não tem o conteúdo) e `redundante_gemea:<C1>,<C2>` (outra
# linha DESTA tabela com os mesmos valores já está gravada). Sem a prova, o pai inexistente segue visível e retentável
# recusas-fase3 (R2b): `pai_inexistente_redundante` na referência: o pai que não existe fecha a linha como REDUNDANTE
# (descartada_redundante, baixa), com a prova no motivo da linha do mapa; `normalizar` na referência simples: sem par
# exato, procura a chave do pai com maiúsculas e sem espaços nas pontas dos dois lados (só par único; pendência baixa
# chave_normalizada)
# recusas-fase3 (R2a): `so_criacao` na coluna de destino `complementa_ou_cria`: usada só quando a linha é criada (o
# `id` vem declarado antes dela); no complemento fica fora do UPDATE
# recusas-fase3 (R3a): `lixo_se:<condição>` (uma ou mais, todas valem) limita o `pai_inexistente_lixo` às linhas com a
# PROVA de lixo conferida na própria linha (ex.: `~COL@cod:<tabela>.<coluna>`, o código também não acha o catálogo do
# destino); sem a prova, o pai inexistente segue visível e retentável
# recusas-fase3 (R3a, correção): na condição, `COL=~sentinela` casa a data sentinela da origem (1899-12-30, 1900-01-01,
# ano < 1800); `cod_depois:<tabela>.<coluna_fk>` depois de um `cod:` acha, pelo id que o código achou, a ÚNICA linha
# de `<tabela>` com `<coluna_fk>` igual (ex.: código -> termo da terminologia -> item faturável do termo); ausente ou
# repetido: NULL com a pendência, como o `cod:`
# recusas-fase3: `pai_inexistente_lixo` na referência: pai que nunca existiu na origem fecha a linha como lixo
# (descartada_lixo, baixa) em vez de recusá-la; o pai pendente ou ambíguo segue como antes
_PENDENCIA_SE_NULO = re.compile(r"pendencia_se_nulo:[a-z][a-z0-9_]{0,59}")
# CPE-D3: `pendencia_fora_se:<regra>`: onde o `se:` da coluna a deixou NULL (condição falsa), a pendência média <regra>
# (ex.: o início da conta depois da alta não grava e avisa `inicio_conta_depois_da_alta`, distinto do não informado)
_PENDENCIA_FORA_SE = re.compile(r"pendencia_fora_se:[a-z][a-z0-9_]{0,59}")
# G1 (revisor): `presumida_pendencia:<regra>` junto de `presumida`: quando a concorrente presumida grava, a linha deixa
# também a pendência média <regra> (ex.: a unidade de consumo presumida com a quantidade ainda na unidade de estoque,
# sem fator estoque -> consumo na origem: quantidade_na_unidade_de_estoque)
_PRESUMIDA_PENDENCIA = re.compile(r"presumida_pendencia:[a-z][a-z0-9_]{0,59}")
# rodada 5 (ADR 0006, item 3): ligação ao ESPELHO PADRÃO DA BASE pelo código (e pela edição): `espelho:<catalogo>`
# ou `espelho:<catalogo>@<COLUNA>` / `espelho:<catalogo>@=<edição>` na via. Catálogo -> tabela que a ligação acha.
ESPELHO_CATALOGOS = {"brasindice": "item_referencia_matmed", "simpro": "item_referencia_matmed",
                     "cbhpm": "tabela_referencia_procedimento_item", "cep": "logradouro_cep"}
# tabelas do conteúdo licenciado: vivem no espelho; o conector nunca as grava (a cobertura bloqueia quem declarar)
LICENCIADAS_ESPELHO = {"fonte_referencia_matmed", "edicao_referencia_matmed", "item_referencia_matmed",
                       "preco_referencia_matmed", "tabela_referencia_procedimento",
                       "tabela_referencia_procedimento_item", "logradouro_cep"}
_ESPELHO = re.compile(r"espelho:([a-z]+)(?:@([A-Z0-9_$]+|=[A-Za-z0-9._/-]{1,30}))?")


# conta-itens-2 (ADR 0006, 3): a LINHA do hospital que é item de tabela licenciada LIGA ao item do espelho, sem gravar:
# `ligar_espelho:<catalogo>:<COLUNA_CODIGO>:<condição>` na via (condição como a do `se:`). Condição verdadeira e o
# código acha o item no espelho: o conector_origem da linha aponta para ele (pendência baixa `ligado_espelho`), nada é
# gravado nem sobrescrito. Não acha: a linha segue como item PRÓPRIO do hospital (o que a declaração grava) com a
# pendência do `espelho:` (`espelho_codigo_inexistente`/`espelho_ambiguo`): nada fica fora (importação é continuidade).
#
# recusas-e2 (Y1): várias ligações na via são tentadas NA ORDEM DECLARADA. Vale a primeira cuja condição é verdadeira e
# cujo código acha o item; a que não acha o código (`espelho_codigo_inexistente`) passa à PRÓXIMA ligação de condição
# verdadeira (ex.: tabela de duas marcas, Brasíndice e depois Simpro). Sem nenhuma que ache: a pendência da primeira
# tentada (como antes). Quem achava na primeira não muda.
# Catálogo `tuss` (catálogo público, regra 7): o código é o termo da TUSS de materiais (tabela TISS 19) ou de
# medicamentos (20) no banco do cliente; não há item licenciado a ligar. Achado: a linha segue como item PRÓPRIO do
# hospital (sem a pendência das tentativas anteriores), com a pendência baixa `ligado_tuss`, e as colunas especiais
# `@tuss` (id do termo) e `@tuss_codigo` (código do termo) dão o valor às declarações que gravam o termo. Não achado:
# a pendência da primeira tentada; sem a TUSS no cliente: `tuss_nao_carregado`.
_LIGAR = re.compile(r"ligar_espelho:([a-z]+):([A-Z0-9_$]+):(.+)")
LIGAR_CATALOGOS = ("brasindice", "simpro", "tuss")


def ligar_espelho_spec(x):
    """`ligar_espelho:<catalogo>:<COLUNA>:<condição>` -> {"espelho", "coluna", "cond"} ou None."""
    m = _LIGAR.fullmatch(x or "")
    if not m or m.group(1) not in LIGAR_CATALOGOS:
        return None
    cd = condicao(m.group(3))
    if cd is None or cd["regra"]:
        return None
    return {"espelho": {"catalogo": m.group(1), "edicao_coluna": "", "edicao": ""}, "coluna": m.group(2), "cond": cd}


def espelho_spec(x):
    """`espelho:<catalogo>[@<COLUNA>|@=<edição>]` -> {"catalogo", "edicao_coluna", "edicao"} ou None."""
    m = _ESPELHO.fullmatch(x or "")
    if not m or m.group(1) not in ESPELHO_CATALOGOS:
        return None
    e = m.group(2) or ""
    return {"catalogo": m.group(1), "edicao_coluna": "" if e.startswith("=") else e,
            "edicao": e[1:] if e.startswith("=") else ""}


def desdobrar_cond(spec):
    """recusas-fase3 (R4): item do `desdobrar` com condição de presença e ausência, `COLS[?P1+P2][!A1+A2]`:
    - `?P1+P2`: o item existe se ALGUMA das colunas P tem valor na origem (nem nulo, nem vazio, nem zero), mesmo que
      as colunas do item fiquem nulas (ex.: o lado do lançamento só com banco, agência e conta, sem a chave da conta);
      substitui o teste "alguma coluna do item com valor";
    - `!A1+A2`: e TODAS as colunas A estão vazias (ex.: a conta encerrada criada só no lado sem a chave da conta).
    (spec das colunas do item, (presença, ausência)) ou (spec, None) sem condição."""
    m = re.fullmatch(r"([^?!]*)(?:\?([^?!]*))?(?:!([^?!]*))?", spec or "")
    if not m or (m.group(2) is None and m.group(3) is None):
        return spec, None
    pres = [x for x in (m.group(2) or "").split("+") if x]
    aus = [x for x in (m.group(3) or "").split("+") if x]
    return m.group(1), (pres, aus)


def presente(x):
    """Valor da origem presente para o `desdobrar` condicionado (`?`/`!`): nem nulo, nem texto vazio, nem zero."""
    if x is None:
        return False
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return x != 0
    t = str(x).strip()
    return t not in ("", "0")


def opcoes_destino(colunas):
    """{destino: {"opcional": bool, "adotar": [colunas do destino], "desdobrar": [(COLUNA, rótulo)]}} pela `via` das
    colunas declaradas de UMA tabela da origem (a opção vale para o destino inteiro da coluna que a declara)."""
    saida = {}
    for c in colunas:
        dt = (c.get("destino") or "").partition(".")[0]
        if not dt:
            continue
        o = saida.setdefault(dt, {"opcional": False, "adotar": [], "desdobrar": [], "complementa": False,
                                  "antes": False, "agrupar": [], "com_falso": False, "se": None,
                                  "por_pai": False, "adotar_maior": [], "adotar_ativo": [], "adotar_implicito": [], "adotar_nulo": [], "identidade": False, "ultima_vence": None,
                                  "sem_vazios_iguais": False, "se_sem_ref": None, "exige": [], "cria": False,
                                  "aplicar_em": None, "somar": [], "somar_chave": []})
        via_c = (c.get("via") or "").split(";")
        for x in (c.get("via") or "").split(";"):
            if x.startswith("destino_se_sem_ref:"):  # recusas-fase3: só quando a referência não acha o pai
                ps = passos_ref(x[19:])
                o["se_sem_ref"] = {"spec": x[19:], "passos": ps} if ps and len(ps) == 1 and "tabela" in ps[0] \
                    and ps[0].get("modo") == "composta" and not ps[0].get("destino") \
                    and not ps[0].get("coluna_destino") else {"invalida": x[19:]}
            elif x.startswith("exige:"):  # recusas-fase3: colunas do destino sem as quais o secundário não grava
                o["exige"] = [y for y in x[6:].split(",") if y]
            elif x.startswith("destino_se:"):  # rodada 4: o destino (secundário) só grava quando a condição vale
                o["se"] = condicao(x[11:]) or {"invalida": x[11:]}
            elif x == "opcional":
                o["opcional"] = True
            elif x.startswith("senao_destino:"):  # recusas-fase3 (R3a): destino alternativo da linha sem este destino
                o["senao_destino"] = {"destino": x[14:], "coluna": (c.get("destino") or "").partition(".")[2]}
            elif x.startswith("aplicar_em:"):  # recusas-fase3 (R2b): a linha atualiza TODAS as linhas do destino com
                # a mesma <coluna> (sem criar), quando o `aplicar_se:<condição>` da mesma declaração vale (sem ele,
                # sempre); a coluna da declaração segue gravada como sempre
                se = [condicao(y[11:]) or {"invalida": y[11:]} for y in via_c if y.startswith("aplicar_se:")]
                # correção R2b: `aplicar_fonte:<TABELA>.<COLUNA>`: sem linha no destino AGORA, mas com linha da origem
                # de <TABELA> (carregada depois) que leva as colunas pela referência a esta tabela: redundante
                fo = [y[14:].split(".", 1) for y in via_c if y.startswith("aplicar_fonte:")]
                o["aplicar_em"] = {"coluna": x[11:], "se": se[0] if se else None, "origem": c.get("coluna"),
                                   "fonte": tuple(fo[0]) if fo and len(fo[0]) == 2 and all(fo[0]) else None}
            elif x.startswith("somar_na_adocao:"):  # recusas-fase3 (R2b): com o principal ADOTADO e a chave única
                # do secundário já gravada, a coluna é SOMADA na linha existente (variantes de grafia do mesmo lote)
                o["somar_chave"] = [y for y in x[16:].split(",") if y]
                o["somar"].append((c.get("destino") or "").partition(".")[2])
                # correção R2b: coluna da origem e regra de cada coluna somada (o Sincronizar refaz a soma)
                o.setdefault("somar_fonte", {})[(c.get("destino") or "").partition(".")[2]] = (
                    c.get("coluna"), c.get("regra") or "decimal")
            elif x == "somar_no_complemento":  # S8-C2: no `complementa`, o registro do pai recebe a SOMA da coluna
                # de todas as chaves desta tabela ligadas a ele (as parcelas do pai adotado por `somar_na_adocao`),
                # nunca só a da última linha por cima da anterior; refeita no Sincronizar
                o["somar_compl"] = True
                o["somar"].append((c.get("destino") or "").partition(".")[2])
                o.setdefault("somar_fonte", {})[(c.get("destino") or "").partition(".")[2]] = (
                    c.get("coluna"), c.get("regra") or "decimal")
            elif x == "sem_vazios_iguais":  # recusas-fase3: desdobrar sem o item de valores todos iguais
                o["sem_vazios_iguais"] = True
            elif x == "por_pai":       # uma linha do destino por pai da chave alternativa repetida (resíduo r4)
                o["por_pai"] = True
            elif x == "com_falso":     # desdobrar: o item FALSO também gera linha (ex.: herda = falso)
                o["com_falso"] = True
            elif x.startswith("agrupar:"):  # cabeçalho de várias linhas (título das parcelas): colunas da ORIGEM
                o["agrupar"] = [y for y in x[8:].split(",") if y]
            elif x == "antes":
                o["antes"] = True
            elif x == "complementa":
                o["complementa"] = True
                if referencia_declarada(c):  # S8-CC: o pai da linha que complementa (pré-filtro das parcelas)
                    o["complementa_pai"] = referencia_declarada(c)
            elif x == "complementa_ou_cria":  # recusas-fase3 (R2a)
                o["complementa"] = o["cria"] = True
            elif x.startswith("adotar:"):
                o["adotar"] = [y for y in x[7:].split(",") if y]
            elif x == "identidade":  # a chave de adoção identifica uma PESSOA: valor presumido nunca adota
                o["identidade"] = True
            elif x.startswith("adotar_nulo:"):  # G1: coluna da adoção que casa também NULA com NULA (`<=>`)
                o["adotar_nulo"] = [y for y in x[12:].split(",") if y]
            elif x.startswith("adotar_ativo:"):  # adota antes o ATIVO de menor id com estas colunas (o do produto)
                o["adotar_ativo"] = [y for y in x[13:].split(",") if y]
            elif x.startswith("adotar_implicito:"):
                # CPE-C6: o cadastro adota a linha que o conector criou como implícita (a sala do ato ausente do
                # cadastro) pela chave única; a linha do cadastro a substitui e as presumidas saem
                o["adotar_implicito"] = [y for y in x[17:].split(",") if y]
            elif x.startswith("ultima_vence:"):  # J-14 (decisão 128): na adoção vale a versão mais recente da origem
                o["ultima_vence"] = x[13:]
            elif x.startswith("adotar_maior:"):  # rodada 6: na adoção, a coluna guarda o MAIOR (contador)
                o["adotar_maior"] = [y for y in x[13:].split(",") if y]
            elif x.startswith("desdobrar:"):
                # item: COLUNA ou COL1+COL2 (par: #item e #item2); rótulo com partes separadas por '|' (#rotulo,
                # #rotulo2; parte vazia = NULL)
                o["desdobrar"] = []
                for y in x[10:].split(","):
                    if not y:
                        continue
                    spec, rot = tuple(y.split("=", 1)) if "=" in y else (y, y)
                    spec, cond = desdobrar_cond(spec)
                    if "=" not in y:
                        rot = spec
                    o["desdobrar"].append((spec, rot))
                    if cond:  # recusas-fase4 (R4): presença/ausência que decidem o item
                        o.setdefault("desdobrar_cond", {})[rot] = cond
    return saida


def principal_e_destinos(tabelas_destino, colunas):
    """Destinos declarados de uma tabela na ordem da carga: o primeiro é o principal (ordem de `tabelas_destino`)."""
    ordem = [x for x in (tabelas_destino or "").split(";") if x]
    dts = []
    for c in colunas:
        dt = (c.get("destino") or "").partition(".")[0]
        if dt and (c.get("destino") or "").count(".") == 1 and dt not in dts:
            dts.append(dt)
    pos = {x: i for i, x in enumerate(dts)}
    # rodada 4 (pedido 20 da L6-11): opção `principal` na via de uma coluna escolhe o destino principal
    esc = [(c.get("destino") or "").partition(".")[0] for c in colunas if "principal" in (c.get("via") or "").split(";")]
    return sorted(dts, key=lambda x: (0 if esc and x == esc[0] else 1,
                                      ordem.index(x) if x in ordem else len(ordem), pos[x]))


def _especial_decl(nome):
    return (nome or "")[:1] in ("=", "@", "#")


def _fk_destino(ddl, destino):
    """A coluna `tabela.coluna` do destino é chave estrangeira no DDL (FOREIGN KEY no CREATE ou em ALTER) ou, com um
    conjunto {(tabela, coluna)} no lugar do DDL, no banco de destino."""
    dt, _, dc = (destino or "").partition(".")
    if isinstance(ddl, (set, frozenset)):  # S1.2: {(tabela, coluna)} das FKs do banco de destino (motor, sem DDL)
        return (dt, dc) in ddl
    t = (ddl or {}).get(dt)
    if not t or not dc or t.get("removida"):
        return False
    return dc in _fks_tabela(dt, t)  # recusas-e2 T1 (b1): com o DROP FOREIGN KEY aplicado


def regra_desliga_referencia(c, gerada=None, ddl=None):
    """recusas-e2 R1: a regra explícita que faz o motor ignorar a referência simples da coluna e gravar o código cru da
    origem como id (carga_mapa._converter só resolve a referência simples com a regra `chave_origem`, que
    `planejar` só põe quando a declaração não traz regra). Devolve a regra culpada ou "" (coluna sã).
    - `ref:T` simples declarado com qualquer regra que não `chave_origem` (inteiro, inteiro_zero_nulo, texto...);
    - referência gerada (sem `ref:` declarado) com regra declarada, sem de-para nem `cod:`, quando a coluna do destino
      é chave estrangeira no DDL (a regra explícita sobre referência gerada é o código da origem por decisão, ex.:
      `codigo_rais`, `sequencia`; numa FK é o id cru). Referência composta, alternativa ou encadeada (passos) não
      depende da regra, e a coluna especial (`=`, `@`, `#`) não passa pela referência.
    - nunca quando a coluna tem de-para (declarado ou gerado) ou a via traz `cod:`/`espelho:` (o motor resolve o id),
      salvo o de-para `valores` num `ref:T` declarado em coluna FK (recusas-e2 U1: `valores` grava o código, não o id)."""
    n = c.get("coluna") or ""
    regra = c.get("regra") or ""
    if _especial_decl(n) or not regra or regra == "chave_origem" or (c.get("destino") or "").count(".") != 1:
        return ""
    via = (c.get("via") or "").split(";")
    g = gerada or {}
    # S1.3: o id vem por outro caminho que o motor resolve (de-para conhecido, `cod:` ou `espelho:`): a regra não desliga
    dps = (c.get("depara") or "", g.get("depara") or "")
    rd = referencia_declarada(c)
    if any(d and d != "valores" and depara.conhecido(d) for d in dps) or any(
            x.startswith(("cod:", "espelho:")) for x in via):
        return ""
    # recusas-e2 U1: o de-para 'valores' grava o CÓDIGO traduzido, não o id: não isenta o `ref:T` declarado numa coluna
    # que é chave estrangeira no destino (lá o código cru viraria id); fora de FK (ou sem `ref:`) isenta como antes
    if "valores" in dps and not (rd and _fk_destino(ddl, c.get("destino"))):
        return ""
    if rd:
        return regra if ref_simples(rd) or not passos_ref(rd) else ""  # sem passos: o motor a trata como simples
    if not g.get("referencia"):
        return ""
    return regra if _fk_destino(ddl, c.get("destino")) else ""


def erros_regra_desliga_referencia(colunas_decl, colunas, ddl):
    """recusas-e2 R1: toda linha do mapa em que a regra explícita desliga a tradução pela referência (ver
    `regra_desliga_referencia`): recusada com tabela.coluna, destino e regra."""
    ger = {(c["tabela"], c["coluna"]): c for c in colunas or ()}
    erros = []
    for c in colunas_decl:
        r = regra_desliga_referencia(c, ger.get((c["tabela"], c.get("coluna"))), ddl)
        if r:
            erros.append("regra '%s' desliga a referência (o motor gravaria o código cru da origem como id; tire a regra "
                         "ou use chave_origem): %s.%s -> %s" % (r, c["tabela"], c["coluna"], c["destino"]))
    return erros


def erros_especiais_e_opcoes(colunas_decl, tabelas, ddl):
    """Coluna especial conhecida; opções de destino (opcional, adotar, desdobrar) nunca no destino principal, colunas
    de adoção existentes no DDL, `#item`/`#rotulo` só em destino desdobrado. Só nomes."""
    erros, por_t = [], {}
    por = {r["tabela"]: r for r in tabelas}
    for c in colunas_decl:
        n = c.get("coluna") or ""
        if n[:1] in ("@", "#") and not _ESPECIAIS.fullmatch(n):
            erros.append("coluna especial desconhecida: %s.%s" % (c["tabela"], n))
        if n.startswith("@unico:") and ddl and n[7:] not in ddl:
            erros.append("@unico a tabela inexistente no DDL: %s.%s" % (c["tabela"], n))
        for x in (c.get("via") or "").split(";"):
            if x.startswith("cod:"):
                cs = cod_spec(x[4:])
                cols = ([cs[1]] if isinstance(cs[1], str) else cs[1]) if cs else []
                if not cs or (ddl and (cs[0] not in ddl or any(y not in ddl[cs[0]]["colunas"] for y in cols))):
                    erros.append("cod: a tabela.coluna inexistente no DDL: %s.%s -> %s" % (c["tabela"], n, x[4:]))
            if x.startswith("ligar_espelho:") and ligar_espelho_spec(x) is None:
                erros.append("ligar_espelho: mal formado: %s.%s -> %s" % (c["tabela"], n, x))
            if x.startswith("espelho:") and espelho_spec(x) is None:
                erros.append("espelho: mal formado ou catálogo desconhecido: %s.%s -> %s" % (c["tabela"], n, x))
            for pre in ("se:", "so_se:", "destino_se:", "aplicar_se:", "pendencia_se:", "redundante_se:", "lixo_se:",
                        "nulo_so_se:"):
                if x.startswith(pre):
                    cd = condicao(x[len(pre):])
                    if cd is None or (cd["regra"] and pre != "so_se:"):
                        erros.append("condição mal formada (%s): %s.%s" % (pre, c["tabela"], n))
        via = (c.get("via") or "").split(";")
        for x in via:
            if x.startswith("pendencia_se_nulo") and not _PENDENCIA_SE_NULO.fullmatch(x):
                erros.append("pendencia_se_nulo mal formada: %s.%s" % (c["tabela"], n))
            if x.startswith("pendencia_fora_se") and (not _PENDENCIA_FORA_SE.fullmatch(x)
                                                      or not any(y.startswith("se:") for y in via)):
                erros.append("pendencia_fora_se mal formada ou sem se: na coluna: %s.%s" % (c["tabela"], n))
            if x.startswith("presumida_pendencia") and (not _PRESUMIDA_PENDENCIA.fullmatch(x)
                                                        or "presumida" not in via):
                erros.append("presumida_pendencia mal formada ou sem presumida: %s.%s" % (c["tabela"], n))
        if any(x.startswith(("redundante_se:", "redundante_gemea:")) for x in via) \
                and "pai_inexistente_redundante" not in via:
            erros.append("redundante_se/redundante_gemea sem pai_inexistente_redundante: %s.%s" % (c["tabela"], n))
        for x in via:  # recusas-fase3 (R3a, correção): `cod_depois:<tabela>.<coluna_fk>` só depois de um `cod:`
            if x.startswith("cod_depois:"):
                cs = cod_spec(x[11:])
                if not cs or len(cs) != 2 or not any(y.startswith("cod:") for y in via) or (
                        ddl and (cs[0] not in ddl or cs[1] not in ddl[cs[0]]["colunas"])):
                    erros.append("cod_depois mal formado, sem cod: ou fora do DDL: %s.%s -> %s" % (c["tabela"], n, x))
        for x in via:  # recusas-fase3 (R4, correção): `cod_tiss:<n>` só com o `cod:` do termo da terminologia
            if x.startswith("cod_tiss:") and (not re.fullmatch(r"[0-9]{1,5}", x[9:]) or
                                              "cod:termo_terminologia.codigo_termo" not in via):
                erros.append("cod_tiss mal formado ou sem cod:termo_terminologia.codigo_termo: %s.%s" % (c["tabela"], n))
        if "cria_item_do_termo" in via and "cod_depois:item_faturavel.termo_terminologia_id" not in via:
            erros.append("cria_item_do_termo sem cod_depois:item_faturavel.termo_terminologia_id: %s.%s"
                         % (c["tabela"], n))
        for x in via:  # rodada J (J-2b): `pai_em:<destino>` só com `ref:` e o destino na DDL
            if x.startswith("pai_em:") and (not any(y.startswith("ref:") for y in via) or (ddl and x[7:] not in ddl)):
                erros.append("pai_em sem ref: ou fora do DDL: %s.%s -> %s" % (c["tabela"], n, x))
        if any(x.startswith("lixo_se:") for x in via) and "pai_inexistente_lixo" not in via:
            erros.append("lixo_se sem pai_inexistente_lixo: %s.%s" % (c["tabela"], n))
        for x in via:
            if x.startswith("redundante_gemea:") and not re.fullmatch(r"[A-Z0-9_$]+(?:,[A-Z0-9_$]+)*", x[17:]):
                erros.append("redundante_gemea mal formada: %s.%s" % (c["tabela"], n))
            if x.startswith("aplicar_fonte:") and not re.fullmatch(r"[A-Z0-9_$]+\.[A-Z0-9_$]+", x[14:]):
                erros.append("aplicar_fonte mal formada: %s.%s" % (c["tabela"], n))
        for x in [y for y in via if y.startswith("fim_pela_proxima:")]:  # S10-R1
            if not re.fullmatch(r"fim_pela_proxima:[A-Z0-9_$]+(?::[A-Z0-9_$]+\.[A-Z0-9_$]+:[A-Z0-9_$]+,[A-Z0-9_$]+)?", x) \
                    or not n.startswith("#data_hora:") or "fim" not in (c.get("destino") or ""):
                erros.append("fim_pela_proxima mal formado ou fora de #data_hora: de coluna de fim: %s.%s" % (c["tabela"], n))
        if "periodo_invertido" in via and not (c.get("destino") or "").endswith("fim_em"):
            erros.append("periodo_invertido fora de coluna fim_em: %s.%s" % (c["tabela"], n))
        if "juntar_nao_vazios" in via and not (n.startswith("#codigo_derivado:") and "+" in n.split(":")[1]):
            erros.append("juntar_nao_vazios fora de #codigo_derivado com várias colunas: %s.%s" % (c["tabela"], n))
        if "zero_e_chave" in via and not referencia_declarada(c) and not (c.get("referencia") or ""):
            erros.append("zero_e_chave sem ref: %s.%s" % (c["tabela"], n))
        if "autor" in via and not (referencia_declarada(c) or any(x.startswith("cod:") for x in via)):
            erros.append("autor sem ref: nem cod: (o autor do rascunho é achado pelo login ou pela chave): %s.%s"
                         % (c["tabela"], n))
        if "exige_dominio" in via and (c.get("depara") or "") != DEPARA_VALORES:
            erros.append("exige_dominio sem depara=valores: %s.%s" % (c["tabela"], n))
        if "por_pai" in via:
            ps = passos_ref(referencia_declarada(c) or "")
            if not ps or len(ps) != 1 or ps[0].get("modo") not in ("alt", "alt_composta") or ps[0].get("escolha") \
                    or ps[0].get("coluna_destino") or _especial_decl(n):
                erros.append("por_pai sem referência por chave alternativa (ref:T.K ou ref:T.(K1,K2)=(C1,C2)): %s.%s"
                             % (c["tabela"], n))
        if (c.get("destino") or "").count(".") == 1:
            por_t.setdefault(c["tabela"], []).append(c)
    for t, cols in sorted(por_t.items()):
        if t not in por:
            continue
        dts = principal_e_destinos(por[t]["tabelas_destino"], cols)
        ops = opcoes_destino(cols)
        ordem, erro_ordem = ordem_gravacao(dts, {dt: [c["coluna"] for c in cols if c["destino"].split(".")[0] == dt]
                                                for dt in dts}, ops)
        if erro_ordem:
            erros.append("%s em %s" % (erro_ordem, t))
        for c in cols:
            if c["coluna"].startswith("@id:"):
                alvo, dono = c["coluna"][4:], c["destino"].split(".")[0]
                if alvo not in dts or alvo == dono or not ordem or ordem.index(dts.index(alvo)) > ordem.index(
                        dts.index(dono)):
                    erros.append("@id:%s sem destino secundário gravado antes (via antes, ou antes na ordem dos "
                                 "destinos) em %s" % (alvo, t))
        for dt, o in opcoes_destino(cols).items():
            if o.get("sem_vazios_iguais") and not o["desdobrar"]:
                erros.append("sem_vazios_iguais só com desdobrar: %s -> %s" % (t, dt))
            # recusas-fase3 (R2b): também no secundário (uma linha do secundário por pai que casa)
            if o.get("por_pai") and (not dts or o["desdobrar"] or o["agrupar"] or o["complementa"]):
                erros.append("por_pai só sem desdobrar, agrupar nem complementa: %s -> %s"
                             % (t, dt))
            if dts and dt == dts[0] and (o["opcional"] or o["antes"] or o["se"] or o.get("se_sem_ref")
                                         or o.get("exige")):
                erros.append("destino principal não pode ser opcional, antes, destino_se, destino_se_sem_ref nem "
                             "exige: %s -> %s" % (t, dt))
            if o.get("se_sem_ref") and ("invalida" in o["se_sem_ref"] or (
                    tabelas and o["se_sem_ref"]["passos"][0]["tabela"] not in {
                        (x.get("tabela") if isinstance(x, dict) else x) for x in tabelas}) or any(
                    not _COL_ORIGEM.fullmatch(x) for x in (o["se_sem_ref"]["passos"][0].get("cols")
                                                          or o["se_sem_ref"]["passos"][0].get("arg") or []))):
                erros.append("destino_se_sem_ref mal formado: %s -> %s" % (t, dt))
            if o.get("se_sem_ref") and o["se"]:
                erros.append("destino_se_sem_ref não combina com destino_se: %s -> %s" % (t, dt))
            for x in o.get("exige") or ():
                if dt in ddl and x not in ddl[dt]["colunas"]:
                    erros.append("exige com coluna inexistente no DDL: %s -> %s.%s" % (t, dt, x))
            if o["desdobrar"] and o["complementa"]:
                erros.append("destino desdobrado não pode ser complementa: %s -> %s" % (t, dt))
            if o["com_falso"] and not o["desdobrar"]:
                erros.append("com_falso só em destino desdobrado: %s -> %s" % (t, dt))
            if o["agrupar"]:
                # rodada 4: também no PRINCIPAL (uma linha do destino por grupo; pedidos L7-05 14 e L6-05 14)
                if not dts or (dt != dts[0] and not o["antes"]):
                    erros.append("agrupar só em destino secundário gravado antes (via antes;agrupar:) ou no "
                                 "principal: %s -> %s" % (t, dt))
                # rodada 6 (L7-06): no principal, agrupar combina com adotar quando a mescla guarda o maior
                # (adotar_maior: contador de numeração por tipo e competência).
                # conta-itens-3 (9779d501): no secundário gravado antes, o cabeçalho do grupo adota o já existente
                # pela chave de negócio (grupo de faturamento por tabela de mat/med: a primeira linha cria ou adota,
                # as outras usam; carga_mapa._gravar_ou_adotar com op["adotar"]).
                if (o["adotar"] and dt == dts[0] and not o["adotar_maior"]) or o["desdobrar"] \
                        or o["complementa"] or o["opcional"]:
                    erros.append("agrupar não combina com adotar (no principal, só com adotar_maior), desdobrar, "
                                 "complementa nem opcional: %s -> %s" % (t, dt))
                if not all(_COL_ORIGEM.fullmatch(x) for x in o["agrupar"]):
                    erros.append("agrupar com coluna da origem mal formada: %s -> %s" % (t, dt))
            if o["adotar_maior"] and not o["adotar"]:
                erros.append("adotar_maior sem adotar: %s -> %s" % (t, dt))
            if o["ultima_vence"] is not None and (not o["adotar"] or not _COL_ORIGEM.fullmatch(o["ultima_vence"])
                                                  or o["agrupar"] or o["adotar_maior"] or o["complementa"]):
                erros.append("ultima_vence sem adotar, mal formada ou com agrupar/adotar_maior/complementa: %s -> %s"
                             % (t, dt))
            if o["identidade"] and not o["adotar"]:
                erros.append("identidade sem adotar: %s -> %s" % (t, dt))
            if o["adotar_implicito"] and (o["adotar"] or o.get("agrupar") or o.get("complementa")):
                erros.append("adotar_implicito com adotar/agrupar/complementa: %s -> %s" % (t, dt))
            if o["adotar_ativo"] and not o["adotar"]:
                erros.append("adotar_ativo sem adotar: %s -> %s" % (t, dt))
            if any(a not in o["adotar"] for a in o["adotar_nulo"]):
                erros.append("adotar_nulo fora das colunas de adotar: %s -> %s" % (t, dt))
            if o["adotar_ativo"] and dt in ddl and "ativo" not in ddl[dt]["colunas"]:
                erros.append("adotar_ativo em destino sem coluna ativo: %s -> %s" % (t, dt))
            for a in o["adotar"] + o["adotar_maior"] + o["adotar_ativo"] + o["adotar_implicito"]:
                if dt in ddl and a not in ddl[dt]["colunas"]:
                    erros.append("coluna de adoção inexistente no DDL: %s -> %s.%s" % (t, dt, a))
            if o.get("cria") and o["opcional"]:
                erros.append("complementa_ou_cria não combina com opcional: %s -> %s" % (t, dt))
            so_cria = [c for c in cols if c["destino"].startswith(dt + ".")
                       and "so_criacao" in (c.get("via") or "").split(";")]
            if so_cria and not o.get("cria"):
                erros.append("so_criacao só em destino complementa_ou_cria: %s -> %s" % (t, dt))
            ids_ = [i for i, c in enumerate(cols) if c["destino"] == dt + ".id"]
            if so_cria and ids_ and any(cols.index(c) < ids_[0] for c in so_cria):
                erros.append("so_criacao declarada antes do id: %s -> %s" % (t, dt))
            if o["complementa"] and not any(c["destino"] == dt + ".id" and referencia_declarada(c) for c in cols):
                erros.append("destino complementado sem coluna de referência ao pai em %s.id: %s" % (dt, t))
            itens = [c for c in cols if c["destino"].startswith(dt + ".") and eh_item(c["coluna"])]
            if itens and not o["desdobrar"]:
                erros.append("#item/#rotulo em destino não desdobrado: %s -> %s" % (t, dt))
            if o["desdobrar"] and not any(c["coluna"] == "#item" for c in itens):
                erros.append("destino desdobrado sem #item: %s -> %s" % (t, dt))
            if o["desdobrar"]:
                n_item = {posicao_item(c["coluna"]) for c in itens if c["coluna"].startswith("#item")}
                rots = [r for _, r in o["desdobrar"]]
                if len(set(rots)) != len(rots):
                    erros.append("desdobrar com rótulo repetido: %s -> %s" % (t, dt))
                for spec, _ in o["desdobrar"]:
                    if not set(range(len(spec.split("+")))) <= n_item or not all(
                            _COL_ORIGEM.fullmatch(x) for x in spec.split("+")):
                        erros.append("desdobrar com colunas sem #item correspondente (#item, #item2..): %s -> %s (%s)"
                                     % (t, dt, spec))
                for rot, (pres, aus) in (o.get("desdobrar_cond") or {}).items():  # R4
                    if not (pres or aus) or not all(_COL_ORIGEM.fullmatch(x) for x in pres + aus):
                        erros.append("desdobrar com condição ?/! mal formada: %s -> %s (%s)" % (t, dt, rot))
            if any(c["destino"].startswith(dt + ".") and c["coluna"].startswith("#codigo_item:") for c in cols) \
                    and not o["desdobrar"]:
                erros.append("#codigo_item em destino não desdobrado: %s -> %s" % (t, dt))
        if sum(1 for o in ops.values() if o["agrupar"]) > 1:
            erros.append("mais de um destino agrupado na mesma tabela: %s" % t)
        if any(c["coluna"].startswith("#grupo_") and "@" not in c["coluna"] for c in cols) and \
                not any(o["agrupar"] for o in ops.values()):
            erros.append("#grupo_* sem destino agrupado (via antes;agrupar:) em %s" % t)
        por_dc = {}
        for c in cols:
            if c["coluna"].startswith("#item@"):  # declaração do item por coluna do desdobrar (conferidor r4)
                o = ops.get(c["destino"].split(".")[0]) or {}
                specs = {x for spec, _ in (o.get("desdobrar") or []) for x in spec.split("+")[:1]}
                if c["coluna"][6:] not in specs:
                    erros.append("#item@<COLUNA> sem a coluna no desdobrar do destino: %s -> %s (%s)"
                                 % (t, c["destino"], c["coluna"]))
                continue
            if c["coluna"].startswith("@id:") and c["destino"] in por_dc \
                    and {"presumida", "senao"} & set((c.get("via") or "").split(";")):
                continue  # recusas-fase3: `@id:<destino>` concorrente presumido ou `senao`, não o primeiro
            por_dc.setdefault(c["destino"], []).append(c["coluna"])
        for dc, ns in sorted(por_dc.items()):
            if len(ns) > 1 and any(eh_item(n) or n.startswith("@id") for n in ns):
                erros.append("coluna do destino declarada várias vezes com item ou @id: %s -> %s" % (t, dc))
        for c in cols:
            rd = referencia_declarada(c)
            ps = passos_ref(rd) if rd else None
            if ps and ps[-1].get("coluna_destino") and ps[-1].get("destino") and ddl and ps[-1]["destino"] in ddl \
                    and ps[-1]["coluna_destino"] not in ddl[ps[-1]["destino"]]["colunas"]:
                erros.append("ref:...@coluna inexistente no destino do pai: %s.%s" % (t, c["coluna"]))
            if ps and ps[-1].get("coluna_destino") and "cod:" in (c.get("via") or ""):
                erros.append("ref:...@coluna não combina com cod: %s.%s" % (t, c["coluna"]))
            if c["coluna"].startswith("#dias:"):
                u = c["coluna"].split(",", 1)[1]
                rd = referencia_declarada(c)
                ps = passos_ref(rd) if rd else None
                if u.startswith("="):
                    if sentinela.unidade_periodo(u[1:]) is None:
                        erros.append("#dias com unidade literal desconhecida: %s.%s" % (t, c["coluna"]))
                    if rd:
                        erros.append("#dias com unidade literal não leva ref: %s.%s" % (t, c["coluna"]))
                elif rd and (not ps or "coluna" not in ps[-1]):
                    erros.append("#dias: a ref: da unidade tem de terminar em coluna (ref:T>COL): %s.%s"
                                 % (t, c["coluna"]))
            if c["coluna"].startswith("#data_hora:") and referencia_declarada(c):
                erros.append("#data_hora não leva ref: %s.%s" % (t, c["coluna"]))
    return sorted(set(erros))


def erros_referencia_e_valores(colunas_decl, valores, origem, cols_origem=None):
    """Referência declarada (`ref:<spec>` na via, `passos_ref`) bem formada e só com tabelas da origem; coluna com
    depara `valores` tem pares em declarado/valores.tsv e todo par tem coluna declarada; valor de origem sem
    repetição. Só nomes."""
    erros = []
    dv = {(c["tabela"], c["coluna"], c.get("destino")) for c in colunas_decl if c.get("depara") == DEPARA_VALORES}
    com_par = {(v["tabela"], v["coluna"], v["destino"]) for v in valores}
    for c in colunas_decl:
        rd = referencia_declarada(c)
        if not rd:
            continue
        passos = passos_ref(rd)
        if passos is None:
            erros.append("referência declarada mal formada: %s.%s" % (c["tabela"], c["coluna"]))
        elif any(x not in origem for x in tabelas_dos_passos(passos)):
            erros.append("referência declarada a tabela inexistente na origem: %s.%s" % (c["tabela"], c["coluna"]))
        elif cols_origem:
            for falta in colunas_inexistentes_dos_passos(c["tabela"], passos, cols_origem):
                erros.append("referência declarada a coluna inexistente na origem: %s.%s (%s)" % (
                    c["tabela"], c["coluna"], falta))
    for k in sorted(dv - com_par):
        erros.append("de-para de valores sem par em declarado/valores.tsv: %s.%s -> %s" % k)
    vistos = set()
    for v in valores:
        k = (v["tabela"], v["coluna"], v["destino"])
        if k not in dv:
            erros.append("declarado/valores.tsv sem coluna declarada com depara valores: %s.%s -> %s" % k)
        if (k, v["valor_origem"]) in vistos:
            erros.append("declarado/valores.tsv com valor de origem repetido: %s.%s -> %s" % k)
        vistos.add((k, v["valor_origem"]))
    return erros


def colunas_inexistentes_dos_passos(tabela, passos, cols_origem):
    """Colunas citadas na corrente que não existem na origem (`cols_origem`: tabela -> conjunto de colunas do
    dicionário). Ensaio da carga única (29/11/2026): `ref:FCCTAEXT.COD>CONV>TBCONVEN` citava a coluna CONV, que não
    existe (a do convênio é CON); a leitura do pai falhou no meio da carga e derrubou a execução inteira. Só confere
    tabela presente no dicionário; literal (`=x`) e o passo composto depois do primeiro (colunas da linha anterior)
    ficam de fora."""
    out, anterior = [], None
    for i, p in enumerate(passos):
        if "coluna" in p:
            cs = cols_origem.get(anterior)
            if cs is not None and p["coluna"] not in cs:
                out.append("%s.%s" % (anterior, p["coluna"]))
            continue
        t, modo = p.get("tabela"), p.get("modo")
        cs = cols_origem.get(t)
        if modo == "alt" and cs is not None and p.get("arg") and p["arg"] not in cs:
            out.append("%s.%s" % (t, p["arg"]))
        elif modo == "alt_composta":
            if cs is not None:
                out += ["%s.%s" % (t, k) for k in p.get("arg") or () if k not in cs]
            da_linha = cols_origem.get(tabela)
            if da_linha is not None:
                out += ["%s.%s" % (tabela, k) for k in p.get("cols") or () if not str(k).startswith("=") and k not in da_linha]
        elif modo == "composta" and i == 0:
            da_linha = cols_origem.get(tabela)
            if da_linha is not None:
                out += ["%s.%s" % (tabela, k) for k in p.get("arg") or () if not str(k).startswith("=") and k not in da_linha]
        anterior = t
    return out


def referencia_declarada(c):
    """Tabela da origem declarada no campo `via` como `ref:<TABELA>` (vale por cima da referência gerada)."""
    for x in (c.get("via") or "").split(";"):
        if x.startswith("ref:"):
            return x[4:]
    return ""
COLUNAS_D = "declarado/colunas.d"
VALORES_D = "declarado/valores.d"


def ler_valores(d):
    """declarado/valores.tsv + declarado/valores.d/<fatia>.tsv (ordem de nome): pares de valores por fatia, como
    colunas.d, para lotes em paralelo (L6-08, L6-11)."""
    d = Path(d)
    arqs = ([d / "declarado/valores.tsv"] if (d / "declarado/valores.tsv").exists() else []) + \
        sorted((d / VALORES_D).glob("*.tsv"))
    return [{k: (v or "") for k, v in r.items() if k is not None} for a in arqs for r in ler_tsv(a)]


def ler_colunas_declaradas(d):
    """declarado/colunas.tsv + declarado/colunas.d/*.tsv (ordem de nome). Cada linha leva `_arquivo` (relativo a
    `d`), para o verificador apontar conflito entre arquivos."""
    d = Path(d)
    arqs = ([d / "declarado/colunas.tsv"] if (d / "declarado/colunas.tsv").exists() else []) + \
        sorted((d / COLUNAS_D).glob("*.tsv"))
    saida = []
    for a in arqs:
        for r in ler_tsv(a):
            r = {k: (v or "") for k, v in r.items() if k is not None}
            r["_arquivo"] = str(a.relative_to(d))
            saida.append(r)
    return saida


def conflitos_declarados(colunas_decl):
    """Erros de conflito entre arquivos de colunas declaradas (só nomes)."""
    erros, dono, vistos = [], {}, {}
    for c in colunas_decl:
        arq = c.get("_arquivo", "declarado/colunas.tsv")
        t = c.get("tabela", "")
        if t in dono and dono[t] != arq:
            erros.append("tabela declarada em mais de um arquivo: %s (%s e %s)" % (t, dono[t], arq))
        dono.setdefault(t, arq)
        k = (t, c.get("coluna", ""), c.get("destino", ""))
        por_pai = "por_pai" in (c.get("via") or "").split(";")
        if k in vistos and por_pai != vistos.get(k + ("por_pai",), por_pai) and k + ("concorrente",) not in vistos:
            vistos[k + ("concorrente",)] = arq  # recusas-fase3: UMA concorrente do `por_pai` (vale só sem a ligação
            continue                            # por pai); a partir da segunda, é duplicata
        vistos.setdefault(k + ("por_pai",), por_pai)
        via = c.get("via") or ""
        vias = vistos.setdefault(k + ("vias",), set())
        if k in vistos and "concorrente" in via.split(";") and via not in vias:
            vias.add(via)  # recusas-fase3 (R2c): concorrente declarada (outra via), não duplicata
            continue
        vias.add(via)
        if k in vistos:
            erros.append("coluna declarada duas vezes: %s.%s -> %s (%s e %s)" % (k[0], k[1], k[2], vistos[k], arq))
        vistos.setdefault(k, arq)
    return sorted(set(erros))


def ler_tsv(p):
    with open(p, encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f, delimiter="\t") if not (next(iter(r.values()), "") or "").startswith("#")]


def escrever_tsv(p, campos, linhas):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(campos) + "\n")
        for r in linhas:
            f.write("\t".join(str(r.get(c, "")) for c in campos) + "\n")


# ---------------- DDL do destino ----------------
_RESERV = {"CONSTRAINT", "UNIQUE", "KEY", "PRIMARY", "INDEX", "FULLTEXT", "CHECK", "FOREIGN", "SPATIAL"}


def _arquivos_ddl(raiz):
    return sorted(Path(raiz, "db/migracoes").glob("*/*.sql"))


_RX_FK = r"FOREIGN KEY\s*(?:IF NOT EXISTS\s*)?\(([^)]*)\)"


def ler_ddl(raiz=RAIZ):
    """{tabela: {"colunas": [..], "arquivo": rel, "create": texto, "alter": [textos], "fks": [textos]}}.
    Todos os CREATE primeiro e depois os ALTER, na ordem dos arquivos: o NN_chaves.sql vem antes do NN_tabelas.sql na
    ordem do nome e só se aplica depois de todos os tabelas.sql (S1, revisão R4: as FKs dos chaves.sql se perdiam)."""
    ddl, textos = {}, []
    for arq in _arquivos_ddl(raiz):
        txt = arq.read_text(encoding="utf-8")
        rel = str(arq.relative_to(raiz))
        textos.append(txt)
        for m in re.finditer(r"^CREATE TABLE (?:IF NOT EXISTS )?`?(\w+)`? \((.*?)^\)(?:[^;']|'[^']*')*;", txt, re.M | re.S):
            cols = []
            for linha in m.group(2).splitlines():
                p = linha.strip().split()
                if p and p[0].strip("`").upper() not in _RESERV and re.fullmatch(r"`?\w+`?", p[0]):
                    cols.append(p[0].strip("`"))
            ddl[m.group(1)] = {"colunas": cols, "arquivo": rel, "create": m.group(0), "alter": [], "fks": []}
        # recusas-e2 T1 (b1): a tabela derrubada (DROP TABLE, não a temporária) depois do seu CREATE fica marcada e sai
        # das chaves estrangeiras (fks_ddl); um CREATE posterior a recria
        for m in re.finditer(r"^DROP TABLE (?:IF EXISTS )?`?(\w+)`?\s*;", txt, re.M):
            t = ddl.get(m.group(1))
            if t is not None and t["arquivo"] <= rel and not (t["arquivo"] == rel and txt.find(t["create"]) > m.start()):
                t["removida"] = True
    for txt in textos:
        for m in re.finditer(r"^ALTER TABLE `?(\w+)`?\s((?:[^;']|'[^']*')*?);", txt, re.M | re.S):
            t = ddl.get(m.group(1))
            if t is None:
                continue
            corpo = m.group(2)
            if "FOREIGN KEY" in corpo:
                t["fks"].append(m.group(0))
            # ALTER de coluna (inclusive MODIFY: NOT NULL afrouxado, largura), de índice único (chave trocada) ou de
            # restrição sem FK (CHECK redefinido em lote posterior): entra no DDL da conferência
            if re.search(r"\b((ADD|DROP|MODIFY) COLUMN|DROP INDEX|ADD UNIQUE KEY)\b", corpo) or (
                    re.search(r"\b(ADD|DROP) CONSTRAINT\b", corpo) and "FOREIGN KEY" not in corpo):
                t["alter"].append(m.group(0))
            for c in re.findall(r"\bADD COLUMN (?:IF NOT EXISTS )?`?(\w+)`?", corpo):
                if c not in t["colunas"]:
                    t["colunas"].append(c)
            for c in re.findall(r"\bDROP COLUMN (?:IF EXISTS )?`?(\w+)`?", corpo):
                if c in t["colunas"]:
                    t["colunas"].remove(c)
    return ddl


# recusas-e2 T1 (b1): a FK nomeada (CONSTRAINT x FOREIGN KEY (..)) e o DROP FOREIGN KEY x, na ordem do texto
_RX_FK_OU_DROP = re.compile(r"\bDROP FOREIGN KEY\s+(?:IF EXISTS\s+)?`?(\w+)`?|(?:\bCONSTRAINT\s+(?:IF NOT EXISTS\s+)?`?(\w+)`?\s+)?"
                            + _RX_FK)


def _fks_tabela(tab, t):
    """Colunas da tabela que são chave estrangeira no DDL: o CREATE e os ALTER na ordem, com o DROP FOREIGN KEY
    aplicado (a FK derrubada sai; a sem nome recebe o nome automático do MariaDB, `<tabela>_ibfk_<n>`)."""
    txt = re.sub(r"--[^\n]*", "", "\n".join([t.get("create") or ""] + list(t.get("fks") or ())))
    vivas, n = {}, 0
    for m in _RX_FK_OU_DROP.finditer(txt):
        if m.group(1):
            vivas.pop(m.group(1), None)
            continue
        nome = m.group(2)
        if not nome:
            n += 1
            nome = "%s_ibfk_%d" % (tab, n)
        vivas[nome] = [x.strip(" `") for x in m.group(3).split(",")]
    return {c for cs in vivas.values() for c in cs}


def fks_ddl(ddl):
    """{(tabela, coluna)} das colunas que são chave estrangeira no DDL (CREATE ou ALTER, com ou sem IF NOT EXISTS),
    menos as derrubadas por DROP FOREIGN KEY."""
    return {(tab, c) for tab, t in (ddl or {}).items() if not t.get("removida") for c in _fks_tabela(tab, t)}


def oficiais(ddl, declarados=()):
    """Tabelas do modelo que são catálogo oficial: as que têm `versao_fonte` no DDL, mais as declaradas com `S` e
    menos as declaradas com `N` em declarado/oficiais.tsv."""
    sim = {d["tabela"] for d in declarados if d.get("oficial") == "S"}
    nao = {d["tabela"] for d in declarados if d.get("oficial") == "N"}
    return frozenset(({t for t, x in ddl.items() if COLUNA_OFICIAL in x["colunas"]} | sim) - nao)


def tipo_coluna_ddl(ddl, tabela, coluna):
    """Tipo SQL (maiúsculo, sem tamanho) da coluna no CREATE ou num ADD COLUMN; '' se não achar."""
    x = ddl.get(tabela)
    if not x:
        return ""
    for txt in [x["create"]] + x["alter"]:
        m = re.search(r"(?:^|\bADD COLUMN (?:IF NOT EXISTS )?)\s*`?%s`?\s+(\w+)" % re.escape(coluna), txt, re.M)
        if m:
            return m.group(1).upper()
    return ""


# ---------------- montagem (determinística) ----------------
def lote_de(tabela, modulo, destinos, estrategia):
    if tabela in FEITAS_L3:
        return "L3"
    if estrategia == "depara_catalogo_oficial":
        return "L4"
    for lote, _, mods in LOTES:
        if modulo in mods:
            return lote
    return "L8"


def fisicos(tipo, destinos, oficiais_=frozenset()):
    """(a gravar, oficiais): tabelas do modelo que recebem a tabela da origem (mecanismo resolvido) e as que são
    catálogo oficial (nunca gravadas: viram de-para). O histórico de uma entidade oficial também não é gravado (a
    versão vem do carregador). ([], []) = nada a gravar."""
    saida, ofi = [], []
    for d in destinos:
        if tipo != "MECANISMO":
            (ofi if d in oficiais_ else saida).append(d)
            continue
        nome, _, alvo = d.partition(":")
        if alvo and alvo in oficiais_:
            ofi.append(alvo)
            continue
        saida += MECANISMOS.get(nome, ["?" + nome]) + ([alvo] if alvo else [])
    return [d for d in saida if d not in oficiais_], ofi + [d for d in saida if d in oficiais_]


def estrategia_de(v, destinos, tipo, destinos_oficiais=()):
    """Proposta pelo volume da imagem de referência; o motor revê pela contagem de cada cliente na execução."""
    if tipo != "NAO" and not destinos and destinos_oficiais:
        return "depara_catalogo_oficial"
    if tipo == "MECANISMO" and not destinos:
        return "sem_carga"
    n = int(v.get("registros") or 0)
    pk = v.get("pk") or ""
    if n < LIMITE_PEQUENA:
        return "hash_linha" if pk else "hash_linha_sem_chave"
    if not pk:
        return "sem_chave_recarga"
    if v.get("col_alteracao"):
        return "data_alteracao_hash_bloco"
    if v.get("pk_inteira_unica") == "S":
        return "faixa_id_hash_bloco"
    return "hash_bloco_chave"


def _prioridade(t, lote, modulo, estrategia):
    if t in PRIORIDADE:
        p = PRIORIDADE[t]
    elif estrategia == "depara_catalogo_oficial":
        p = 2
    elif _AUDITORIA.search(t):
        p = 5
    else:
        p = 3
    ordem_lote = ["L3", "L4", "L5", "L6", "L7", "L8"].index(lote)
    mods = [m for _, _, ms in LOTES for m in ms]
    return (p, ordem_lote, mods.index(modulo) if modulo in mods else len(mods), t)


def ordenar(nos, arestas, quebras, chave):
    """Kahn com fila de prioridade. `arestas`: {(filha, pai)}; `quebras`: arestas declaradas como duas fases.
    Devolve (ordem, ciclos): ciclos = listas de nós que sobraram (ciclo não declarado)."""
    pais = {n: set() for n in nos}
    filhos = {n: set() for n in nos}
    for f, p in arestas:
        if (f, p) in quebras or f not in pais or p not in pais:
            continue
        pais[f].add(p)
        filhos[p].add(f)
    grau = {n: len(pais[n]) for n in nos}
    fila = [(chave(n), n) for n in nos if grau[n] == 0]
    heapq.heapify(fila)
    ordem = []
    while fila:
        _, n = heapq.heappop(fila)
        ordem.append(n)
        for f in filhos[n]:
            grau[f] -= 1
            if grau[f] == 0:
                heapq.heappush(fila, (chave(f), f))
    resto = {n for n in nos if n not in set(ordem)}
    return ordem, componentes_ciclicas(resto, {(f, p) for f, p in arestas if (f, p) not in quebras})


def componentes_ciclicas(nos, arestas):
    """Componentes fortemente conexas com ciclo (tamanho > 1 ou autorreferência), em ordem determinística."""
    adj = {n: sorted({p for f, p in arestas if f == n and p in nos}) for n in sorted(nos)}
    idx, low, pilha, na_pilha, comps = {}, {}, [], set(), []

    def visitar(n):  # Tarjan (no máximo ~1.500 nós: a recursão cabe)
        idx[n] = low[n] = len(idx)
        pilha.append(n)
        na_pilha.add(n)
        for w in adj[n]:
            if w not in idx:
                visitar(w)
                low[n] = min(low[n], low[w])
            elif w in na_pilha:
                low[n] = min(low[n], idx[w])
        if low[n] == idx[n]:
            c = []
            while True:
                w = pilha.pop()
                na_pilha.discard(w)
                c.append(w)
                if w == n:
                    break
            if len(c) > 1 or n in adj[n]:
                comps.append(sorted(c))

    sys.setrecursionlimit(max(sys.getrecursionlimit(), 10000))
    for n in sorted(nos):
        if n not in idx:
            visitar(n)
    return sorted(comps)


def montar(analise, volume, ciclos_declarados, oficiais_=frozenset(), deps_declaradas=()):
    """Linhas de tabelas.tsv e dependencias.tsv a partir do mapa da análise, do volume, dos ciclos declarados, do
    conjunto de tabelas oficiais (`oficiais()`) e das dependências declaradas (`declarado/dependencias.tsv`: pai que a
    origem não declara como FK, mas que a carga exige antes, ex.: referência declarada na fatia)."""
    vol = {r["tabela"]: r for r in volume}
    linhas, carregaveis = {}, set()
    for r in analise:
        t = r["tabela"]
        v = vol.get(t, {})
        destinos = [d for d in (r["destino"] or "").split(";") if d]
        fis, ofi = fisicos(r["destino_tipo"], destinos, oficiais_) if r["destino_tipo"] != "NAO" else ([], [])
        est = estrategia_de(v, fis, r["destino_tipo"], ofi) if r["destino_tipo"] != "NAO" else "descartada"
        linhas[t] = {"tabela": t, "tipo": r["destino_tipo"], "destinos": ";".join(destinos),
                     "tabelas_destino": ";".join(fis), "destinos_oficiais": ";".join(ofi),
                     "modulo": r["modulo"], "registros": v.get("registros", "0"), "chave": v.get("pk", ""),
                     "pk_inteira": v.get("pk_inteira_unica", ""), "col_alteracao": v.get("col_alteracao", ""),
                     "estrategia": est, "motivo": (r.get("motivo") or "").replace("\t", " ").strip()}
        linhas[t]["lote"] = lote_de(t, r["modulo"], destinos, est) if est not in ("descartada", "sem_carga") else "-"
        if fis:
            carregaveis.add(t)
    arestas = set()
    for t in sorted(carregaveis):
        deps = [d for d in (vol.get(t, {}).get("depende_de") or "").split(",") if d]
        deps += [d["depende_de"] for d in deps_declaradas if d["tabela"] == t and d["depende_de"] not in deps]
        dentro = sorted(d for d in deps if d in carregaveis)
        fora = sorted(d for d in deps if d not in carregaveis)
        linhas[t]["depende_de"] = ",".join(dentro)
        linhas[t]["dep_fora_do_mapa"] = ",".join(fora)
        arestas.update((t, d) for d in dentro)
    quebras = {(c["tabela"], c["depende_de"]) for c in ciclos_declarados}
    base = {n: _prioridade(n, linhas[n]["lote"], linhas[n]["modulo"], linhas[n]["estrategia"]) for n in carregaveis}
    # o pai herda a prioridade do filho mais urgente (ex.: o perfil que o usuário exige vem logo antes dele)
    efetiva = {n: base[n][0] for n in carregaveis}
    mudou = True
    while mudou:
        mudou = False
        for f, p in sorted(arestas):
            if (f, p) not in quebras and efetiva[f] < efetiva[p]:
                efetiva[p] = efetiva[f]
                mudou = True
    chave = lambda n: (efetiva[n],) + base[n]  # noqa: E731
    ordem, ciclos = ordenar(sorted(carregaveis), arestas, quebras, chave)
    for i, t in enumerate(ordem, 1):
        linhas[t]["ordem"] = str(i)
    for t in linhas:
        linhas[t].setdefault("ordem", "-" if t not in carregaveis else "?")
    tab = sorted(linhas.values(), key=lambda r: (r["ordem"] in ("-", "?"), int(r["ordem"]) if r["ordem"].isdigit()
                                                else 0, r["tabela"]))
    deps = [{"tabela": f, "depende_de": p, "quebra": "duas_fases" if (f, p) in quebras else ""}
            for f, p in sorted(arestas)]
    return tab, deps, ciclos, arestas


def propor_quebras(ciclos, arestas, linhas):
    """Proposta inicial de quebra (o dono/agente revisa): em cada ciclo, a aresta para o pai que vem DEPOIS na
    ordem de prioridade é carregada em duas fases (insere sem a FK e atualiza no fim do domínio)."""
    por = {r["tabela"]: r for r in linhas}
    chave = lambda n: _prioridade(n, por[n]["lote"], por[n]["modulo"], por[n]["estrategia"])  # noqa: E731
    saida = []
    for comp in ciclos:
        pos = {n: i for i, n in enumerate(sorted(comp, key=chave))}
        for f, p in sorted(arestas):
            if f in pos and p in pos and pos[p] >= pos[f]:
                motivo = ("autorreferência (hierarquia na própria tabela)" if f == p else
                          "ciclo entre %d tabelas (%s): o pai vem depois na ordem de carga" % (
                              len(comp), ",".join(comp) if len(comp) <= 6 else ",".join(comp[:6]) + ",..."))
                saida.append({"tabela": f, "depende_de": p, "tratamento": "duas_fases", "motivo": motivo})
    return saida


# ---------------- verificador ----------------
def verificar_dados(analise, volume, ddl, tabelas, deps, ciclos_decl, descartes, colunas, colunas_decl,
                    catalogos_decl, oficiais_decl=(), valores=(), deps_decl=(), sem_carga=(), provas=()):
    """Lista de erros (vazia = mapa válido). Só nomes de tabela/coluna e regras; nunca valores."""
    erros = []
    ofi = oficiais(ddl, oficiais_decl)
    for d in oficiais_decl:
        if d.get("tabela") not in ddl:
            erros.append("oficiais.tsv cita tabela inexistente no DDL: %s" % d.get("tabela"))
        if d.get("oficial") not in ("S", "N") or not (d.get("motivo") or "").strip():
            erros.append("oficiais.tsv sem oficial S/N ou sem motivo: %s" % d.get("tabela"))
    esperado_tab, esperado_deps, ciclos, arestas = montar(analise, volume, ciclos_decl, ofi, deps_decl)
    nomes_mapa = {r["tabela"] for r in tabelas if r["tabelas_destino"]}
    for d in deps_decl:
        if d["tabela"] not in nomes_mapa or d["depende_de"] not in nomes_mapa or not (d.get("motivo") or "").strip():
            erros.append("dependência declarada fora das carregáveis ou sem motivo: %s -> %s" % (d["tabela"],
                                                                                              d["depende_de"]))
    for d in sem_carga:
        if d["tabela"] not in nomes_mapa or d.get("situacao") not in ("descarte", "bloqueada") or \
                not (d.get("causa") or "").strip() or not (d.get("motivo") or "").strip():
            erros.append("declarado/sem_carga.tsv: tabela fora das carregáveis, situação, causa ou motivo: %s"
                         % d.get("tabela"))
    if ciclos:
        for c in ciclos:
            erros.append("ciclo não declarado em declarado/ciclos.tsv: %s" % ",".join(c))
    if [dict((k, r.get(k, "")) for k in CAMPOS_TABELAS) for r in esperado_tab] != \
            [dict((k, r.get(k, "")) for k in CAMPOS_TABELAS) for r in tabelas]:
        erros.append("tabelas.tsv desatualizado: rode python3 -I tools/obra/gerar_mapa_conector.py")
    if [(d["tabela"], d["depende_de"], d["quebra"]) for d in esperado_deps] != \
            [(d["tabela"], d["depende_de"], d.get("quebra", "")) for d in deps]:
        erros.append("dependencias.tsv desatualizado: rode python3 -I tools/obra/gerar_mapa_conector.py")
    for c in ciclos_decl:
        if (c["tabela"], c["depende_de"]) not in arestas:
            erros.append("ciclo declarado sem a dependência correspondente: %s -> %s" % (c["tabela"], c["depende_de"]))
        if c.get("tratamento") != "duas_fases" or not (c.get("motivo") or "").strip():
            erros.append("ciclo declarado sem tratamento duas_fases ou sem motivo: %s" % c["tabela"])
    por = {r["tabela"]: r for r in tabelas}
    # tabela sem destino nem descarte justificado
    for r in tabelas:
        t = r["tabela"]
        if r["tipo"] not in ("TABELA", "MECANISMO", "NAO"):
            erros.append("tipo de destino desconhecido: %s" % t)
        elif r["tipo"] == "NAO":
            if not r["motivo"]:
                erros.append("descarte sem justificativa: %s" % t)
        elif not r["destinos"]:
            erros.append("tabela sem destino: %s" % t)
        elif r["estrategia"] == "sem_carga" and not r["motivo"]:
            erros.append("mecanismo sem carga e sem justificativa: %s" % t)
        else:
            for d in r["destinos"].split(";"):
                if r["tipo"] == "MECANISMO" and d.partition(":")[0] not in MECANISMOS:
                    erros.append("mecanismo desconhecido: %s -> %s" % (t, d))
            for d in [x for x in r["tabelas_destino"].split(";") if x]:
                if d not in ddl:
                    erros.append("destino inexistente no DDL: %s -> %s" % (t, d))
                elif d in ofi:  # regra 7: catálogo oficial só pelo carregador versionado
                    erros.append("tabela carregável grava em catálogo oficial: %s -> %s" % (t, d))
            if r["estrategia"] not in ESTRATEGIAS:
                erros.append("estratégia desconhecida: %s" % t)
    regs = [(re.compile(d["padrao"]), d) for d in descartes]
    for d in descartes:
        if not (d.get("motivo") or "").strip() or d.get("condicao") not in ("vazia", "qualquer"):
            erros.append("descarte declarado sem motivo ou condição: %s" % d.get("padrao"))
    for v in volume:
        t = v["tabela"]
        if t in por:
            continue
        ok = any(rx.fullmatch(t) and (d["condicao"] == "qualquer" or int(v["registros"] or 0) == 0)
                 for rx, d in regs)
        if not ok:
            erros.append("tabela da origem sem destino nem descarte justificado: %s" % t)
    # colunas: regra conhecida, de-para conhecido, referência a tabela da origem
    vol = {v["tabela"] for v in volume}
    for c in colunas:
        if c["tabela"] not in por or not por[c["tabela"]]["tabelas_destino"]:
            erros.append("coluna de tabela fora do mapa carregável: %s.%s" % (c["tabela"], c["coluna"]))
        if not sentinela.regra_conhecida(c["regra"]):
            erros.append("regra de coluna desconhecida: %s.%s" % (c["tabela"], c["coluna"]))
        if c.get("depara") and not depara.conhecido(c["depara"]):
            erros.append("de-para desconhecido: %s.%s" % (c["tabela"], c["coluna"]))
        if c.get("referencia") and c["referencia"] not in vol:
            erros.append("referência a tabela inexistente na origem: %s.%s" % (c["tabela"], c["coluna"]))
    # colunas declaradas: sem conflito entre arquivos; destino existe no DDL, pertence aos destinos da tabela e o tipo
    # casa com a regra
    erros += conflitos_declarados(colunas_decl)
    gerada = {(c["tabela"], c["coluna"]): c["regra"] for c in colunas}
    # destino secundário fora de tabelas_destino: nomeado na via de QUALQUER coluna da tabela, ou com opção de destino
    # (antes, opcional, adotar:...) numa coluna dele (rodada 4: a declaração explícita do secundário)
    via_t = {}
    for c in colunas_decl:
        via = (c.get("via") or "").split(";")
        via_t.setdefault(c["tabela"], set()).update(via)
        if any(x == o or (o.endswith(":") and x.startswith(o)) for x in via for o in OPCOES_DESTINO):
            via_t[c["tabela"]].add((c.get("destino") or "").partition(".")[0])
    for c in colunas_decl:
        t = c["tabela"]
        if t not in por or not por[t]["tabelas_destino"]:
            erros.append("coluna declarada de tabela fora do mapa carregável: %s.%s" % (t, c["coluna"]))
            continue
        if c.get("regra") and not sentinela.regra_conhecida(c["regra"]):
            erros.append("regra declarada desconhecida: %s.%s" % (t, c["coluna"]))
        if c.get("depara") and not depara.conhecido(c["depara"]) and c["depara"] != DEPARA_VALORES:
            erros.append("de-para declarado desconhecido: %s.%s" % (t, c["coluna"]))
        dest = c.get("destino") or ""
        if dest:
            dt, _, dc = dest.partition(".")
            if dt not in ddl:
                erros.append("coluna de destino em tabela inexistente no DDL: %s.%s -> %s" % (t, c["coluna"], dest))
            elif dc not in ddl[dt]["colunas"]:
                erros.append("coluna de destino inexistente no DDL: %s.%s -> %s" % (t, c["coluna"], dest))
            elif dt not in por[t]["tabelas_destino"].split(";") and dt not in via_t.get(t, ()):
                erros.append("coluna de destino fora dos destinos da tabela: %s.%s -> %s" % (t, c["coluna"], dest))
            elif dt in ofi:
                erros.append("coluna declarada grava em catálogo oficial: %s.%s -> %s" % (t, c["coluna"], dest))
            else:
                regra = c.get("regra") or gerada.get((t, c["coluna"]), "")
                tipo = tipo_coluna_ddl(ddl, dt, dc)
                if tipo == "TIME" and regra and regra not in sentinela.REGRAS_TIME:
                    erros.append("destino TIME com regra %s (use hora_em_timestamp, hora_hhmm ou hora): %s.%s -> %s"
                                 % (regra, t, c["coluna"], dest))
                elif regra in sentinela.REGRAS_TIME and tipo and tipo != "TIME":
                    erros.append("regra %s com destino %s (esperado TIME): %s.%s -> %s" % (regra, tipo, t, c["coluna"],
                                                                                         dest))
    cols_origem = {}
    for x in colunas:
        cols_origem.setdefault(x["tabela"], set()).add(x["coluna"])
    erros += erros_referencia_e_valores(colunas_decl, valores, vol, cols_origem)
    oc = {}
    for c in colunas:
        oc.setdefault(c["tabela"], set()).add(c["coluna"])
    erros += erros_provas(provas, oc)
    erros += erros_especiais_e_opcoes(colunas_decl, tabelas, ddl)
    erros += erros_regra_desliga_referencia(colunas_decl, colunas, ddl)
    sc = {d["tabela"] for d in sem_carga if d.get("situacao") == "descarte"}
    for t in sorted({c["tabela"] for c in colunas_decl if c.get("destino")} & sc):
        erros.append("tabela com colunas declaradas e também descartada em declarado/sem_carga.tsv: %s" % t)
    # catálogos oficiais: alvo existe no DDL; tabelas declaradas existem e são carregáveis
    usados = {c.get("depara") for c in colunas + colunas_decl} | {c["catalogo"] for c in catalogos_decl}
    for nome in sorted(x for x in usados if x and depara.conhecido(x)):
        cat = depara.catalogo(nome)
        if cat["tabela"] not in ddl or cat["coluna"] not in ddl[cat["tabela"]]["colunas"]:
            erros.append("catálogo %s aponta coluna inexistente no DDL: %s.%s" % (nome, cat["tabela"], cat["coluna"]))
    for c in catalogos_decl:
        t = c["tabela"]
        if t not in por or por[t]["tipo"] == "NAO":
            erros.append("catálogo declarado fora do mapa: %s" % t)
            continue
        if not depara.conhecido(c["catalogo"]) and not (c.get("motivo") or "").strip():
            erros.append("catálogo declarado desconhecido e sem motivo: %s" % t)
        # declarada como catálogo: a parte oficial é de-para (nunca gravada); só o resto pode ser carregado
        if not por[t].get("destinos_oficiais"):
            erros.append("tabela declarada como catálogo sem destino oficial (seria gravada inteira): %s (%s)"
                         % (t, por[t]["estrategia"]))
        elif por[t]["tabelas_destino"] and por[t]["estrategia"] == "depara_catalogo_oficial":
            erros.append("estratégia depara_catalogo_oficial com destino gravável: %s" % t)
        elif not por[t]["tabelas_destino"] and por[t]["estrategia"] != "depara_catalogo_oficial":
            erros.append("tabela declarada como catálogo com estratégia %s (esperado depara_catalogo_oficial): %s"
                         % (por[t]["estrategia"], t))
    declaradas = {c["tabela"] for c in catalogos_decl}
    for r in tabelas:
        if (r["estrategia"] == "depara_catalogo_oficial" or r.get("destinos_oficiais")) and r["tabela"] not in declaradas:
            erros.append("tabela com destino em catálogo oficial sem declaração em declarado/catalogos.tsv: %s"
                         % r["tabela"])
    erros += erros_itens_hospital(catalogos_decl, por, ddl)
    return erros


def erros_itens_hospital(catalogos_decl, por, ddl, fontes=None):
    """S8-E2C: a exceção "depara_catalogo_oficial + itens do hospital" (regra 7: o código próprio do hospital que a
    edição oficial não tem entra ativo e marcado no catálogo, pelo passo `itens_hospital`). O catálogo continua sem
    tabela carregável gravando nele; a exceção vale só com as duas pontas declaradas e coerentes: a coluna
    `itens_hospital` = S em declarado/catalogos.tsv e a fonte em `itens_hospital.FONTES`, com a tabela da origem em
    de-para do mesmo catálogo e a marca (item_hospital, motivo_item_hospital) no DDL."""
    from . import itens_hospital
    fontes = itens_hospital.FONTES if fontes is None else fontes
    erros = []
    marcadas = {c["tabela"]: c for c in catalogos_decl if (c.get("itens_hospital") or "").strip().upper() == "S"}
    por_origem = {f["origem"]: f for f in fontes}
    for t in sorted(set(marcadas) - set(por_origem)):
        erros.append("catálogo declarado com itens do hospital sem fonte no passo itens_hospital: %s" % t)
    for t, f in sorted(por_origem.items()):
        if t not in por and t not in marcadas:  # mapa sem a tabela da origem (mapa sintético de teste): nada a conferir
            continue
        if t not in marcadas:
            erros.append("fonte de itens do hospital sem declaração (itens_hospital=S) em declarado/catalogos.tsv: %s" % t)
            continue
        r = por.get(t) or {}
        ofi = (r.get("destinos_oficiais") or "").split(";")
        if r.get("estrategia") != "depara_catalogo_oficial" or f["catalogo"] not in ofi:
            erros.append("itens do hospital só em tabela de de-para do próprio catálogo (depara_catalogo_oficial -> %s): "
                         "%s" % (f["catalogo"], t))
        if marcadas[t].get("catalogo") not in ("oficial:" + f["catalogo"], f.get("depara") or "oficial:" + f["catalogo"]):
            erros.append("itens do hospital: catálogo declarado difere da fonte (%s): %s" % (f["catalogo"], t))
        cols = (ddl.get(f["catalogo"]) or {}).get("colunas") or []
        falta = [c for c in (f["coluna_codigo"], "item_hospital", "motivo_item_hospital") if c not in cols]
        if falta:
            erros.append("itens do hospital: catálogo %s sem coluna no DDL (%s): %s" % (f["catalogo"], ",".join(falta), t))
        if not re.search(r"\bFROM\s+%s\b" % re.escape(t), f["consulta"]):
            erros.append("itens do hospital: a consulta da fonte não lê a própria tabela: %s" % t)
    return erros


def carregar(raiz=RAIZ):
    raiz = Path(raiz)
    d = raiz / DIR
    ler = lambda n: ler_tsv(d / n) if (d / n).exists() else []  # noqa: E731
    return dict(analise=ler_tsv(raiz / MAPA_ANALISE), volume=ler_tsv(raiz / VOLUME), ddl=ler_ddl(raiz),
                tabelas=ler("tabelas.tsv"), deps=ler("dependencias.tsv"), ciclos_decl=ler("declarado/ciclos.tsv"),
                descartes=ler("declarado/descartes.tsv"), colunas=ler("colunas.tsv"),
                colunas_decl=ler_colunas_declaradas(d), catalogos_decl=ler("declarado/catalogos.tsv"),
                oficiais_decl=ler("declarado/oficiais.tsv"), valores=ler_valores(d),
                deps_decl=ler("declarado/dependencias.tsv"), sem_carga=ler("declarado/sem_carga.tsv"),
                provas=ler_provas(d))


def verificar(raiz=RAIZ):
    return verificar_dados(**carregar(raiz))


# ---------------- revisão por execução (motor) ----------------
def carregar_execucao(d=None):
    """O que o motor precisa do mapa em toda execução: tabelas do mapa (com tipo), descartes declarados e, para a
    carga dirigida pelo mapa (`carga_mapa.py`), colunas geradas, declaradas (com colunas.d) e dependências. Lê de
    `CONECTOR_MAPA_DIR`, ou de conector/mapa (repositório) / /app/mapa (container)."""
    import os
    d = Path(d or os.environ.get("CONECTOR_MAPA_DIR") or DIR_PACOTE)
    if not (d / "tabelas.tsv").exists():
        raise FileNotFoundError("mapa do conector ausente: %s" % (d / "tabelas.tsv"))
    ler = lambda n: ler_tsv(d / n) if (d / n).exists() else []  # noqa: E731
    return {"tabelas": ler_tsv(d / "tabelas.tsv"), "descartes": ler_tsv(d / "declarado/descartes.tsv"),
            "colunas": ler("colunas.tsv"), "colunas_decl": ler_colunas_declaradas(d), "deps": ler("dependencias.tsv"),
            "valores": ler_valores(d), "provas": ler_provas(d), "evidencia_origem": ler(EVIDENCIA_ORIGEM),
            "sequencias": ler(SEQUENCIAS), "sem_carga": ler("declarado/sem_carga.tsv"),
            "remapear": ler(REMAPEAR)}


# recusas-fase3 (R2c): tabelas da origem cuja linha JÁ carregada é regravada no lugar (mesmo id do destino, colunas do
# mapa atual) numa passada com reprocessar_recusadas, mesmo com o hash da origem igual (tabela, motivo)
REMAPEAR = "declarado/remapear.tsv"


def assinatura_tabela(mapa_exec, tabela):
    """recusas-fase3 (R2c): assinatura do mapa de UMA tabela da origem (sha256 das linhas declaradas dela em colunas.d
    e valores.d, sem o motivo nem o arquivo): muda quando o mapa da tabela muda, e só então (o texto do motivo não
    conta). O motor guarda a última no controle e, numa passada com reprocessar, regrava as linhas já carregadas."""
    import hashlib
    import json
    linhas = []
    for nome in ("colunas_decl", "valores"):
        for r in (mapa_exec or {}).get(nome) or ():
            if r.get("tabela") == tabela:
                linhas.append([nome] + [r.get(k) or "" for k in sorted(r) if k not in ("motivo", "_arquivo")])
    return hashlib.sha256(json.dumps(sorted(linhas), ensure_ascii=False).encode()).hexdigest()



def _assinatura_com_remapear(a, linhas):
    """J-21 (CPE-E): assinatura guardada da tabela com as entradas de `declarado/remapear.tsv` (tabela e motivo): a
    entrada nova (ou de motivo novo) muda a assinatura e regrava a tabela no lugar uma vez; a mesma entrada, na passada
    seguinte, já está na assinatura guardada e não regrava de novo. Sem entrada, a assinatura é a do mapa (inalterada)."""
    if not linhas:
        return a
    import hashlib
    import json
    marcas = sorted(json.dumps({k: v for k, v in r.items() if k != "_arquivo"}, ensure_ascii=False, sort_keys=True,
                               default=str) for r in linhas)
    return hashlib.sha256(json.dumps([a, "remapear"] + marcas, ensure_ascii=False).encode()).hexdigest()


def assinatura_declarada(mapa_exec, tabela):
    """J-21 (revisão CPE-E): a assinatura guardada da tabela (conector_mapa_assinatura): a do mapa com as entradas de
    `remapear.tsv` dela. A carga grava e o Retomar (motor, `continuar.concluidas`) compara esta mesma: com a pura, a
    tabela com entrada nunca era pulada."""
    return _assinatura_com_remapear(assinatura_tabela(mapa_exec, tabela),
                                    [r for r in (mapa_exec or {}).get("remapear") or () if r.get("tabela") == tabela])


def assinatura_pulo(mapa_exec, tabela):
    """Decisão 121 (revisão R-V3b): assinatura de TUDO o que o mapa diz da tabela, para a continuação decidir se a marca
    de concluída ainda vale. Além das linhas declaradas (assinatura_tabela: colunas.d e valores.d), entra toda linha de
    qualquer lista do mapa com a mesma `tabela` (tabelas.tsv: chave, destinos, estratégia; dependencias.tsv; colunas.tsv
    gerado; descartes; provas; remapear; sem_carga...), sem o motivo nem o arquivo. Uma mudança em qualquer uma faz a
    tabela rodar de novo pelo hash (nunca é pulada com resultado antigo). Não substitui a assinatura_tabela da R2c,
    que decide regravar no reprocessar e continua só pelas linhas declaradas."""
    import hashlib
    import json
    linhas = [["declarado", assinatura_tabela(mapa_exec, tabela)]]
    for nome, lista in sorted((mapa_exec or {}).items()):
        if nome in ("colunas_decl", "valores") or not isinstance(lista, list):
            continue
        for r in lista:
            if isinstance(r, dict) and r.get("tabela") == tabela:
                linhas.append([nome] + [json.dumps(r.get(k), ensure_ascii=False, sort_keys=True, default=str)
                                        for k in sorted(r) if k not in ("motivo", "_arquivo")])
    return hashlib.sha256(json.dumps(sorted(linhas), ensure_ascii=False).encode()).hexdigest()

# L9 (F4.7): generator da origem -> `sequencia_negocio.tipo` (o Sincronizar avança a sequência própria, nunca recua)
SEQUENCIAS = "declarado/sequencias.tsv"


# rodada 5 (ADR 0006, item 1; ADR 0007, item 16)
PROVAS = "declarado/provas.tsv"
PROVAS_D = "declarado/provas.d"
CAMPOS_PROVAS = ["tabela", "tipo", "chave", "valores", "motivo"]
EVIDENCIA_ORIGEM = "declarado/evidencia_origem.tsv"


def ler_provas(d):
    """Provas de "não copiar": [{tabela, tipo (derivado|mecanismo), chave [COL], valores [(COL, regra)], sql}]. O SQL
    (`provas.d/<TABELA>.sql`) devolve, no destino, as colunas da chave e dos valores na mesma ordem."""
    d = Path(d)
    out = []
    for r in (ler_tsv(d / PROVAS) if (d / PROVAS).exists() else []):
        f = d / PROVAS_D / ("%s.sql" % r["tabela"])
        vs = [tuple((x.split("!", 1) + [""])[:2]) for x in (r.get("valores") or "").split(",") if x]
        out.append({"tabela": r["tabela"], "tipo": r.get("tipo") or "", "motivo": r.get("motivo") or "",
                    "chave": [x for x in (r.get("chave") or "").split(",") if x], "valores": vs,
                    "sql": f.read_text(encoding="utf-8").strip().rstrip(";") if f.exists() else ""})
    return out


def erros_provas(provas, origem_cols):
    """Prova bem formada: tipo conhecido, chave e valores com colunas da origem, SQL presente e só de leitura."""
    erros = []
    for pv in provas:
        t = pv["tabela"]
        cols = origem_cols.get(t)
        if pv["tipo"] not in ("derivado", "mecanismo", "cobertura"):
            erros.append("prova com tipo desconhecido (derivado|mecanismo|cobertura): %s" % t)
        if not pv["chave"] or not pv["valores"]:
            erros.append("prova sem chave ou sem valores: %s" % t)
        if cols is not None and any(c not in cols for c in pv["chave"] + [v[0] for v in pv["valores"]]):
            erros.append("prova com coluna inexistente na origem: %s" % t)
        if not re.match(r"(?is)^\s*(select|with)\b", pv["sql"] or "") or ";" in pv["sql"]:
            erros.append("prova sem SQL de leitura (um SELECT em %s/%s.sql): %s" % (PROVAS_D, t, t))
    return erros


def tabelas_sem_mapa(contagens, tabelas, descartes):
    """Tabelas da origem COM linhas nesta imagem que não estão no mapa nem em descarte incondicional (`qualquer`).
    O descarte `vazia` vale só para tabela vazia: com linhas, vira pendência `tabela_sem_mapa` (nunca carga nem
    descarte silencioso). Devolve [(tabela, registros)] em ordem; só nomes e contagens."""
    no_mapa = {r["tabela"] for r in tabelas}
    incond = [re.compile(d["padrao"]) for d in descartes if d.get("condicao") == "qualquer"]
    return sorted((t, int(n)) for t, n in contagens.items()
                  if int(n or 0) > 0 and t not in no_mapa and not any(rx.fullmatch(t) for rx in incond))
