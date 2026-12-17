"""Carga pelo mapa com UM leitor da origem e N gravadores (orçamento `paralelismo-carga`, 2026-11-22).

O Firebird embarcado não divide o arquivo entre processos: o processo principal (coordenador) é o único leitor. Ele
serve as leituras dos gravadores por um canal (lotes de linhas, com um lote adiantado por fluxo). Cada gravador é um
processo filho (fork) com a própria conexão ao MariaDB, que roda `CargaMapa._tabela` sem nenhuma mudança na regra.

Ordem do plano:
- as tabelas do plano são agrupadas em ONDAS: a tabela B fica numa onda depois da tabela A (anterior no plano) quando
  uma menciona a outra (dependencias.tsv, `ref:`, `cod:`, `@id:`, encadeadas, filtros, opções: qualquer nome de tabela
  da origem ou de destino do plano no texto da especificação) ou quando as duas gravam o MESMO destino. Assim um
  destino nunca recebe dois gravadores ao mesmo tempo (o id reservado MAX+1 do bloco continua seguro) e a ordem entre
  tabelas relacionadas é a do plano, como na carga de um gravador só;
- uma onda só começa quando a anterior terminou, foi commitada e o estado em memória dos gravadores foi juntado;
- dentro da onda, as tarefas vão para os gravadores livres, das maiores para as menores;
- tabela GRANDE (CONECTOR_FAIXA_MIN linhas, padrão 500 mil; CONECTOR_FAIXA=0 desliga) e SEGURA (`divisivel`: chave
  primária inteira de uma coluna, gravação em bloco permitida (sem agrupar, adotar, complementar nem autorreferência),
  sem `#seq:`/`#seq_faixa:`/`#grupo_*` (posição ou soma que dependem das outras linhas), sem `id` declarado e fora
  dos provisórios; o índice único do destino além da chave primária só se ele não colide entre linhas da tabela por
  construção ou se a contagem prévia na origem não acha grupo repetido entre faixas: `motivo_divisao`, carga-velocidade
  V2-a; a decisão de cada tabela grande vai ao log da carga e a `carga.divisao`) é dividida por FAIXA DE CHAVE: as faixas de 10 mil
  chaves do leitor vão em N partes contíguas, uma tarefa cada, ao lado das tabelas pequenas da mesma onda. O id do
  destino vem de um bloco reservado pelo coordenador a cada gravador (`reservar`), nunca do MAX+1; o hash por bloco
  do Sincronizar só apaga os blocos sumidos dentro da faixa do gravador. Só a 1ª carga da tabela se divide
  (`primeira_carga`): no Sincronizar e na reexecução a tabela vai inteira a um gravador, como antes. A tabela SEM chave
  com `#seq:<PAI>` de uma coluna e nenhuma outra posição/unicidade por linha (`coluna_pai`, carga-velocidade L2) se
  divide do mesmo jeito pela faixa da coluna do pai: cada parte lê só os seus pais (a 1ª também o pai nulo) e numera
  `h:<hash>#n` e a sequência por pai como a tabela inteira;
- onda de uma tabela só, sem divisão, roda no próprio coordenador, como antes (só no modo CONECTOR_ONDAS=1).

FILA SEM BARREIRA (carga-velocidade W2, 2026-11-29): no ensaio 1 as ondas rodavam em série e cada uma esperava a tabela
mais lenta; com uma só tabela grande não dividida na onda os outros 5 gravadores ficavam parados (200 a 470 linhas/s).
Agora (`_Fila`, `_Agenda`) uma tabela (ou cada parte da dividida) entra na fila de prontas quando TODAS as tabelas
ligadas a ela antes no plano (o mesmo grafo de `ondas`: dependências, menções, chaves estrangeiras do DDL, complemento
x filho, duas fases) terminaram e foram JUNTADAS no coordenador; os gravadores pegam sempre a maior pronta. O que o fim
da onda fazia (`_fim_onda`: marca de continuação, compactação, liberação do de-para, medição) é feito por tabela
concluída, com a liberação quando a tabela e todas as ligadas a ela estão concluídas. O gravador só pega tarefa que já
estava pronta quando ele nasceu (o estado herdado contém os pais dela) e devolve o estado (termina) logo depois de uma
tabela que tem filho esperando; o coordenador cria gravadores novos (até N) com o estado atual. Duas tarefas
simultâneas nunca são ligadas, como as tabelas de uma onda. `CONECTOR_ONDAS=1` volta à barreira de onda (comparação).

Memória (rodada retomar-importacao, 2026-11-23; a carga real chegou a 34 GB no coordenador e o par a 70 GB):
- o de-para (`existente[t]`) é carregado sob demanda e, se grande (CONECTOR_ESTADO_MIN linhas, padrão 20 mil), é
  liberado ao fim da última onda que o usa (`ondas(..., refs)`: qualquer menção entre as tabelas); quem precisar
  depois (fase 2, conciliação) relê do conector_origem, que é igual à memória depois do commit;
- as chaves vistas e a soma da origem da tabela (`vistas[t]`, `origem[ent]`, `aguardam[ent]`), que só a conciliação
  usa, são COMPACTADAS ao fim da onda (`Compacto`: pickle + zlib num único `bytes`). O gravador que nasce do fork
  herda um objeto só por tabela: tocar nele copia uma página, e não as páginas de milhões de objetos pequenos (a
  contagem de referências de cada objeto lido escreve na página, e o fork copia a página inteira);
- o gravador não devolve o de-para que só LEU do banco (`_SO_CACHE`): o coordenador relê se precisar;
- `medir` (RSS e linhas do estado) vai ao stderr do worker a cada onda e ao resumo da carga (`carga.memoria`).

Estado em memória: o gravador devolve só a diferença (chaves tocadas dos dicionários, cauda das listas, soma dos
contadores); o coordenador junta e segue com a fase 2, o Sincronizar, a conciliação e o relatório exatamente como antes.
`CONECTOR_GRAVADORES=1` é a carga de um processo só, sem mudança.

MATRIZ (carga-unica T1, 2026-11-28): na carga da ProntoCardio (27-28/11) o gravador nascia do `os.fork()` do coordenador
em cada onda e herdava o estado inteiro; a contagem de referências copiava as páginas e cada um de 6 gravadores ficou
com 21 GB de RSS. Agora, LOGO no começo da carga paralela (antes de qualquer de-para grande), o coordenador cria por fork
um processo `_Matriz`, que congela o próprio estado pequeno (`gc.freeze`) e fica esperando pedidos; cada gravador nasce
do fork DA MATRIZ e recebe pela primeira mensagem (`_estado_gravador`, um `bytes` por onda) o estado de que precisa. O
canal do gravador é criado pelo coordenador e a ponta do filho vai à matriz por passagem de descritor
(`multiprocessing.reduction`). O gravador termina e é recolhido pela matriz (SIGCHLD ignorado); o coordenador espera o
fim por `_esperar_fim` e mata com SIGKILL como antes.

Estado do coordenador que o gravador usava (herdado do fork) e de onde vem agora (nada sumiu):
- `existente` (de-para de toda tabela já lida): do BANCO. A mensagem leva só os NOMES das tabelas que o coordenador tem
  em memória (as da onda e as ligadas a ela continuam carregadas no coordenador antes da onda); no gravador
  `_DeParaSobDemanda` relê do conector_origem (`_carregar_existente`, igual à memória depois do commit que precede a
  onda) a tabela de um desses nomes no primeiro acesso (`in`, `[]`, `get`, `setdefault`, `pop`), e o que só foi lido
  não volta (`_SO_CACHE`, agora também para os nomes do coordenador);
- `vistas`, `origem`, `aguardam` compactados (`Compacto`, só a conciliação lê): MENSAGEM com um marcador `_Longe`
  (mesmo tamanho; `abrir` pede o conteúdo ao coordenador pelo canal, op `compacto`); os não compactados: MENSAGEM;
- todo o resto de `vars(cm)` (contadores, `pend`, `pend_dobradas`, `pend_repetidas`, `_pl_base` do placar, caches de
  referência `_origem_pai`/`_alt`/`_alt_lista`/`_idx_*`/`_cod`/`_esp`, `divididas`, `por_tabela`, `plano`,
  `mapa_exec`, `_reemitidas_fim`, `chave_cofre` etc.) e `prop._pend`/`prop._filhos` (propagador de pendências):
  MENSAGEM, por atributo; atributo que o coordenador apagou também é apagado no gravador;
- conexões e objetos do processo (`lt`, `cr`, `progresso`, `placar`, `_carregar_existente`, `_registrar`,
  `_placar_envio`, `_etapa_envio`, `_reservar`): refeitos no gravador como antes (`_gravador`); o atributo que não
  serializa (função guardada no estado) fica o da matriz, igual ao do começo da carga, e o nome vai ao stderr;
- código e constantes dos módulos: da MATRIZ (o mesmo do coordenador no começo da carga).
"""
import gc
import inspect
import itertools
import json
import os
import re
import pickle
import signal
import sys
import tempfile
import time
import traceback
import types
import zlib
from multiprocessing import reduction
from multiprocessing.connection import Connection, Pipe, wait

import pymysql

from . import memoria

PADRAO = 6
LOTE_LINHAS = 1000
FAIXA_MIN = 500000
RESERVA = 20000  # ids reservados por pedido do gravador, por destino
_FILTRO = {}  # no gravador: (atributo, chave) da tabela dividida -> faixas [lo, hi) cujas chaves voltam ao coordenador
_FALTA = object()
# contadores somados entre gravadores (a chave criada no gravador também soma); nos outros dicionários (caches de id)
# o inteiro novo substitui
_CONTADORES = frozenset({"cont", "sinc_res", "pend_dobradas", "_filho_pai_contas"})  # pend_dobradas: o gravador soma as agregadas; X-2: filho -> pai já conferido
_ATIVO = [False]  # só o gravador anota as chaves alteradas (no coordenador o dicionário é comum)
# atributos que são do processo (conexões, fila do bloco, linha atual) ou caches por tabela: nunca voltam
_FORA = frozenset({"_estado", "_seq_antes", "_rl", "_rl_rid", "_rl_cache", "_rl_bloco", "_rl_lote", "_rl_pos", "lt", "cr", "progresso", "_tab_atual", "_x1_grande", "_x1_ult", "_x1_fp_ini", "mapa_exec", "plano", "tabelas", "chaves", "_fila", "_diario", "_buf",
                   "_prox_id", "_bloco", "_atualizar", "_linha", "_grp", "_grupos", "_grupos_fluxo", "_json_ultimo", "tipos", "seq", "_adiando",
                   "_esvaziando", "_adiar_linha", "_ad_lote", "_ad_nulo", "_ad_chaves", "_plano_col", "_cab_varrido", "chave_cofre", "prop", "_leit", "_filhos", "_col_dest",
                   "_faixas_so", "_faixa_lim", "_faixa_dts", "_reservar", "pular", "continuar_de", "memoria",
                   "_carregar_existente", "_registrar", "placar", "_placar_envio", "_etapa_envio", "_etapa_ultimo", "_pl_base", "_parando",
                   "_salto", "_salto_armado", "_h_salto", "_memo_check", "_meta_check",  # D5: memória da CHECK, do processo
                   # avisos anteriores (relidos da base de controle por tabela) e a janela das reemitidas (vazia a
                   # cada commit; o que a fase 2 ainda usa volta por `_reemitidas_fim`): na tabela "igual" de 6,2
                   # milhões de linhas eram dezenas de milhões de objetos devolvidos ao coordenador (execução 25)
                   "_avisos_ant", "_reemitidas",
                   # linhas agregadas do processo (decisão 65): o gravador grava as dele (consolidar_agregadas junta)
                   "_agreg", "_nova_atual", "_vista_atual",
                   # M6b: a escolha dos detalhes com nome é do processo; o coordenador a refaz sobre as contagens
                   # juntadas (carga.normalizar_contagens), sem receber o conjunto de cada gravador
                   "_det_vistos", "_det_fora"})
_SO_CACHE = set()  # no gravador: tabelas do plano cujo de-para só foi LIDO do banco (não volta ao coordenador)
# U-b (ensaio 9, 01/12/2026): tabelas grandes cujo de-para o coordenador nunca guarda (`_Agenda.grandes`, D1). O gravador
# mandava a diferença inteira do de-para delas (TBVLRMEM: 3 destinos x 6,19 M chaves) e `_partir` a materializava em
# lista de pares antes de picar; o coordenador desembrulhava parte a parte só para descartar (`sem_depara_grande`). Na
# junção da TBVLRMEM, gravador e coordenador somaram o pico de 17 GiB. Agora o gravador manda só a marca `_NoBanco`
# (o número de chaves): o de-para já está no conector_origem (commit antes da junção) e o coordenador fica com o nome.
_GRANDES = [frozenset()]


class _NoBanco(int):
    """Marca no lugar do de-para de tabela grande na diferença do gravador: o número de chaves tocadas."""
    __slots__ = ()


# V-1: no gravador, contagem da marca da tabela grande cujo de-para próprio saiu da memória no fim da tabela
# (`_soltar_tabela_grande`); zerado a cada estado recebido do coordenador
_N_GRANDE = {}


def _n_marca(v, k):
    """Número de chaves da marca `_NoBanco`: do de-para em memória ou, solto no fim da tabela, o contado antes de
    soltar. Tabela dividida (R1-3 da U): só as chaves das faixas deste gravador, como a diferença antiga contava (o
    de-para da parte inclui as chaves das partes já gravadas, relidas do banco)."""
    x = dict.get(v, k, _FALTA)
    if not isinstance(x, dict):
        return _N_GRANDE.get(k, 0)
    lims = _FILTRO.get(("existente", k))
    return len(x) if lims is None else sum(1 for c in x if _na_faixa(c, lims))


def _soltar_tabela_grande(cm, p):
    """V-1 (ensaio 10, exec 43: o gravador da TBVLRMEM ficou com 8,4 GB privados de 13:43 a 13:46, depois do fim da
    tabela, somado ao gravador seguinte e à junção do coordenador: pico de 17,5 GiB). No fim da tabela INTEIRA grande
    (`_GRANDES`), já com commit: o de-para próprio sai da memória e volta a ser relido sob demanda do conector_origem
    (filha no mesmo gravador, K2), guardada a contagem para a marca `_NoBanco`; o compactado de vistas/origem/aguardam
    vai ao arquivo de despejo (`_NoDisco`, CONECTOR_TRABALHO_DIR); os grupos da tabela agrupada saem; e o heap livre
    volta ao sistema (gc + malloc_trim) antes da próxima tarefa crescer. Devolve as entradas soltas."""
    t = p["tabela"]
    if t not in _GRANDES[0]:
        return 0
    ex, n = getattr(cm, "existente", None), 0
    if isinstance(ex, dict) and isinstance(dict.get(ex, t), dict):
        _N_GRANDE[t] = _n_marca(ex, t)
        n = dict.__len__(dict.get(ex, t))
        if isinstance(ex, _Rastreado):
            ex.tocar(t)
        dict.__delitem__(ex, t)
        if isinstance(ex, _DeParaSobDemanda):
            ex.nomes.add(t)
    ents = [cm._nome_ent(t, dt) for dt in p["destinos"]] if hasattr(cm, "_nome_ent") else []
    for nome, kk in [("vistas", t)] + [(x, e) for e in ents for x in ("origem", "aguardam")]:
        v = (getattr(cm, nome, None) or {}).get(kk)
        if isinstance(v, Compacto):
            v.para_disco()
    if getattr(cm, "_grupos", None) is not None:
        cm._grupos = None
    getattr(cm, "__dict__", {}).pop("_json_ultimo", None)  # X-5: a lista do último grupo (e o despejo dela)
    memoria.liberar()
    return n
ESTADO_MIN = 20000


def estado_min():
    try:
        return max(1, int(os.environ.get("CONECTOR_ESTADO_MIN") or ESTADO_MIN))
    except ValueError:
        return ESTADO_MIN


class Compacto:
    """Estado de tabela que só a conciliação lê, compactado num único `bytes` (pickle + zlib)."""
    __slots__ = ("dados", "n")

    def __init__(self, obj):
        self.dados = zlib.compress(pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL), 1)
        self.n = len(obj)

    def abrir(self):
        d = self.dados
        return pickle.loads(zlib.decompress(d.ler() if isinstance(d, _NoDisco) else d))

    def __len__(self):
        return self.n

    def __reduce__(self):
        # o `dados` em disco vai ao gravador (op `compacto`) como `bytes`
        d = self.dados
        return _compacto_de, (d.ler() if isinstance(d, _NoDisco) else d, self.n)

    def no_disco(self):
        return isinstance(self.dados, _NoDisco)

    def para_disco(self):
        """U-c: o `bytes` sai do heap para o arquivo anônimo de despejo (`_NoDisco`); `abrir` o relê. Devolve os bytes
        soltos do heap."""
        if self.no_disco() or not self.dados:
            return 0
        n = len(self.dados)
        self.dados = _NoDisco.gravar(self.dados)
        return n


class _NoDisco:
    """U-c: trecho (posição, tamanho) do arquivo de despejo do processo: um único arquivo anônimo
    (CONECTOR_TRABALHO_DIR, apagado ao fechar o processo), escrito e lido por posição (`pwrite`/`pread`, sem o cursor
    que o gravador herdaria no fork) e com um só descritor, qualquer que seja o número de tabelas."""
    __slots__ = ("pos", "n", "arq")
    _arq = [None, 0, None]  # arquivo, fim, pid dono

    def __init__(self, pos, n, arq=None):
        # V-1 (R1-2 da U): o trecho guarda o PRÓPRIO arquivo. Antes `ler` achava o arquivo pelo `_arq` da classe, trocado
        # por pid: num filho de fork que gravasse, todo `_NoDisco` herdado passaria a ler o arquivo novo do filho
        self.pos, self.n, self.arq = pos, n, arq

    def __len__(self):
        return self.n

    @classmethod
    def gravar(cls, dados):
        a = cls._arq
        if a[0] is None or a[2] != os.getpid():
            a[0], a[1], a[2] = tempfile.TemporaryFile(dir=os.environ.get("CONECTOR_TRABALHO_DIR") or None), 0, os.getpid()
        pos, mv, feito = a[1], memoryview(dados), 0
        while feito < len(mv):
            feito += os.pwrite(a[0].fileno(), mv[feito:feito + (1 << 30)], pos + feito)
        a[1] = pos + feito
        return cls(pos, feito, a[0])

    def ler(self):
        fd, partes, feito = (self.arq if self.arq is not None else self._arq[0]).fileno(), [], 0
        while feito < self.n:
            b = os.pread(fd, min(self.n - feito, 1 << 30), self.pos + feito)
            if not b:
                raise OSError("despejo do compactado truncado")
            partes.append(b)
            feito += len(b)
        return partes[0] if len(partes) == 1 else b"".join(partes)


def _compacto_de(dados, n):
    c = Compacto.__new__(Compacto)
    c.dados, c.n = dados, n
    return c


def x1_ligado():
    """X-1: CONECTOR_X1=0 desliga a poda da tabela grande em curso (volta ao estado inteiro em memória até o fim)."""
    return os.environ.get("CONECTOR_X1") != "0"


def x2_min():
    """X-2: linhas de origem a partir das quais a tabela que a X-1 poda deixa de ser dividida por faixa (a parte de
    tabela dividida não poda). Padrão 10 M: só a maior (TBCABTRILHA, 32,9 M); as menores seguem divididas (velocidade)."""
    return int(os.environ.get("CONECTOR_X2_MIN") or 10000000)


def x1_parte():
    """X-1: entradas em memória (por estrutura) a partir das quais, depois do commit, a tabela grande em curso poda."""
    try:
        return max(1, int(os.environ.get("CONECTOR_X1_PARTE") or 100000))
    except ValueError:
        return 100000


class CompactoPartes(Compacto):
    """X-1 (ensaio 11: o gravador da TBCABTRILHA, 32,9 M linhas, crescia ~290 B por linha DURANTE a tabela, e a soltura
    da V-1 só age no fim): `vistas[t]` e `origem[ent]` da tabela grande em curso, que só a conciliação lê, vão ao arquivo
    de despejo por partes, depois do commit (`CargaMapa._x1_podar`). `atual` (set ou ResumoOrigem) guarda o que entrou
    desde a última parte: o lote ainda não gravado, que o desfazer do bloco adiado (`_esvaziar`) pode tirar; cada parte
    é um `Compacto` no disco (`_NoDisco`). `abrir` junta tudo na ordem (o mesmo conjunto ou dicionário que a memória
    teria: a última escrita vale). `len` soma as partes e `atual` (batimento e placar); a chave igual à última
    acrescentada (`ult`: a repetida da leitura em ordem pela chave) não entra de novo."""
    __slots__ = ("partes", "atual", "ult", "apag", "apags")

    def __init__(self, atual):
        self.dados, self.n, self.partes, self.atual, self.ult = b"", 0, [], atual, None
        # X-1b: chave tirada (desfazer do lote) que pode estar numa parte anterior: `apag` vale sobre as partes já
        # gravadas; ao despejar vai a `apags[i]` (aplicado depois das partes [:i]) e o `abrir` a respeita
        self.apag, self.apags = set(), {}

    def __len__(self):
        return self.n + len(self.atual)

    # ----- o que a tabela em curso faz -----
    def add(self, k):
        if k != self.ult:
            self.atual.add(k)
            self.ult = k

    def __setitem__(self, k, v):
        self.atual[k] = v

    def get(self, k, d=None):
        return self.atual.get(k, d)

    def pop(self, k, *d):
        if self.partes:
            self.apag.add(k)
        return self.atual.pop(k, *d)

    def despejar(self):
        """A parte em memória vai ao disco (só depois do commit: nada do lote fica por desfazer)."""
        if self.apag:
            self.apags[len(self.partes)] = self.apags.get(len(self.partes), set()) | self.apag
            self.apag = set()
        if self.atual:
            c = Compacto(self.atual)
            c.para_disco()
            self.partes.append(c)
            self.n += len(self.atual)
            self.atual = type(self.atual)()

    # ----- conciliação, canal e medição -----
    def abrir(self):
        tudo = type(self.atual)()
        for i, c in enumerate(self.partes):
            self._tirar(tudo, self.apags.get(i))
            tudo.update(c.abrir())
        self._tirar(tudo, self.apags.get(len(self.partes)))
        self._tirar(tudo, self.apag)
        tudo.update(self.atual)
        return tudo

    @staticmethod
    def _tirar(tudo, ks):
        for k in ks or ():
            if isinstance(tudo, set):
                tudo.discard(k)
            else:
                tudo.pop(k, None)

    def tem(self, k):
        """Placar: a chave do lote (em `atual`, ou a repetida que `ult` não acrescentou de novo)."""
        return k in self.atual or (k == self.ult and k is not None)

    def no_disco(self):
        return bool(self.partes) and all(c.no_disco() for c in self.partes)

    def para_disco(self):
        self.despejar()
        return sum(c.para_disco() for c in self.partes)

    def bytes_heap(self):
        return sum(len(c.dados) for c in self.partes if not c.no_disco())

    def bytes_disco(self):
        return sum(len(c.dados) for c in self.partes if c.no_disco())

    def __reduce__(self):
        # as partes em disco vão como `bytes` (o arquivo de despejo é do processo)
        return _partes_de, ([(c.dados.ler() if isinstance(c.dados, _NoDisco) else c.dados, c.n) for c in self.partes],
                            self.n, self.atual, self.apag, self.apags, self.ult)


def _partes_de(partes, n, atual, apag=None, apags=None, ult=None):
    c = CompactoPartes(atual)
    c.partes, c.n = [_compacto_de(d, k) for d, k in partes], n
    c.apag, c.apags, c.ult = apag or set(), apags or {}, ult
    return c


def compactos_para_disco(cm, p):
    """U-c (ensaio 9: o compactado do coordenador ia de 0,4 a 1,6 GB entre as ondas 175 e 178, ~200 MB por tabela
    grande, até o fim da carga): o `Compacto` da tabela cuja última leitora terminou (`livre`) vai para o disco, porque
    só a conciliação ainda o abre. Devolve os bytes soltos do heap."""
    if not all(hasattr(cm, n) for n in ("vistas", "origem", "aguardam", "_nome_ent")):
        return 0
    ents = [cm._nome_ent(p["tabela"], dt) for dt in p["destinos"]]
    soltos = 0
    for d, kk in [(cm.vistas, p["tabela"])] + [(cm.origem, e) for e in ents] + [(cm.aguardam, e) for e in ents]:
        v = dict.get(d, kk)
        if type(v) in (Compacto, CompactoPartes):  # X-1: as partes da tabela grande também
            soltos += v.para_disco()
    return soltos


def medir(cm):
    """Tamanho do estado do coordenador (linhas por estrutura e RSS), só contagens."""
    def soma(d):  # X-1b: a parte em memória da tabela em curso (CompactoPartes.atual) também
        return sum(len(x) for x in d.values() if isinstance(x, (set, dict))) + sum(
            len(x.atual) for x in d.values() if isinstance(x, CompactoPartes))
    vistas, origem, aguardam, ext = (getattr(cm, n, None) or {} for n in ("vistas", "origem", "aguardam", "existente"))
    cs = [x for d in (vistas, origem, aguardam) for x in d.values() if isinstance(x, Compacto)]
    comp = sum(x.bytes_heap() if isinstance(x, CompactoPartes) else len(x.dados) for x in cs if not x.no_disco())
    disco = sum(x.bytes_disco() if isinstance(x, CompactoPartes) else len(x.dados) for x in cs if x.no_disco())
    try:
        with open("/proc/self/statm") as f:
            rss = int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 2 ** 20
    except (OSError, ValueError):
        rss = None
    return {"rss_mb": rss, "existente_tabelas": len(ext), "existente_linhas": soma(ext),
            "vistas_linhas": soma(vistas), "origem_linhas": soma(origem), "pendencias_lista": len(getattr(cm, "pend", ())),
            "pendencias": len(getattr(cm, "pend", ()))
            + sum((cm.__dict__.get("pend_dobradas") or {}).values()),
            "compactado_mb": round(comp / 2 ** 20, 1), "compactado_disco_mb": round(disco / 2 ** 20, 1),
            "prop_raizes": len(getattr(getattr(cm, "prop", None), "_pend", None) or ())}  # W-1: o propagador cresce


def ultimo_uso(n, refs, pos):
    """Para cada tabela do plano: a última posição (onda ou índice) de uma tabela ligada a ela, ou a dela."""
    u = list(pos)
    for i, js in refs.items():
        for j in js:
            u[j], u[i] = max(u[j], pos[i]), max(u[i], pos[j])
    return u


def depara_antigo():
    """CONECTOR_DEPARA_ANTIGO=1: o de-para no coordenador como antes da D1 (liberado só com a tabela e TODAS as ligadas
    a ela no grafo concluídas; o `_partes` recarrega no coordenador o de-para dos pais). Para comparar."""
    return os.environ.get("CONECTOR_DEPARA_ANTIGO") == "1"


def leitores(plano, mapa_exec):
    """D1: {j: tabelas (índices) que LEEM o de-para de j}, um subconjunto do grafo de `ondas`, sem as arestas só de
    ordem (o mesmo destino), de exclusão (trava) ou de menção ao próprio destino. i lê o de-para de j quando o plano de
    i, fora dos próprios destinos, cita o nome de j (`ref:`/referência, adotar/complementa por `ref:`, duas fases) ou
    um destino de j (`@cod:`, `cod:`, `@id:`), quando i depende de j (`deps`) ou quando i atualiza (complementa/adotar)
    um destino que j grava. Conservador: na dúvida, lê."""
    idx = {p["tabela"]: i for i, p in enumerate(plano)}
    por_dest = {}
    for i, p in enumerate(plano):
        for dt in p["destinos"]:
            por_dest.setdefault(dt, set()).add(i)
    deps = {}
    for d in mapa_exec.get("deps", []):
        deps.setdefault(d.get("tabela"), set()).add(d.get("depende_de"))
    out = {j: set() for j in range(len(plano))}
    for i, p in enumerate(plano):
        q = {k: (list(v.values()) if k in ("colunas", "opcoes") and isinstance(v, dict) else v)
             for k, v in p.items() if k not in ("tabela", "destinos", "ordem_gravacao")}
        nomes = set(re.findall(r"[A-Za-z_][A-Za-z0-9_$]*", json.dumps(q, default=str, sort_keys=True)))
        nomes = (nomes - set(p["destinos"])) | deps.get(p["tabela"], set())
        js = {idx[x] for x in nomes if x in idx} | {j for x in nomes for j in por_dest.get(x, ())}
        js |= {j for dt in _atualiza(p) for j in por_dest.get(dt, ())}
        for j in js - {i}:
            out[j].add(i)
    return out


def _fim_onda(cm, k, onda, uso, log=True, livre=None, propria=None, banco=None):
    """Onda commitada: marca de tabela concluída (continuação), estado grande compactado ou liberado e medição.
    Na fila sem barreira (`_Agenda`) é chamada por tabela concluída (`onda` = [i], `k` = a onda dela) e `livre(j)` (a
    tabela j e todas as ligadas a ela concluídas) troca `uso[j] <= k`.
    D1 (`banco`, conjunto de nomes da `_Agenda`): `livre(j)` espera só os leitores do de-para de j; o de-para grande de
    j sai do coordenador já no fim da própria tabela (`propria(j)`) e o NOME fica em `banco` (o gravador relê do
    conector_origem no 1º acesso, como fazia com o nome do de-para em memória) até `livre(j)`."""
    tabs = [cm.plano[i]["tabela"] for i in onda]
    if isinstance(getattr(cm, "cr", None), pymysql.connections.Connection) and not getattr(cm, "_sem_marca", False):
        from . import continuar
        try:
            continuar.marcar(cm, tabs, k)
        except pymysql.err.ProgrammingError as e:  # controle sem a tabela da marca (preparado à mão em teste)
            if not (e.args and e.args[0] == 1146):
                raise
            cm._sem_marca = True
    lim = estado_min()
    if not all(hasattr(cm, n) for n in ("vistas", "origem", "aguardam", "existente", "_nome_ent")):
        return  # carga de teste sem o estado completo
    for i in onda:
        _compactar_tabela(cm, cm.plano[i], lim)
    livres, sem_leitor, soltos = set(), set(), 0
    for j, p in enumerate(cm.plano):
        t = p["tabela"]
        lv = livre(j) if livre is not None else uso[j] <= k
        if lv:
            soltos += compactos_para_disco(cm, p)
        if banco is not None and lv:
            banco.discard(t)
        if (lv or (banco is not None and propria(j))) and len(cm.existente.get(t) or ()) >= lim:
            del cm.existente[t]
            livres.add(t)
            if lv:
                sem_leitor.add(t)
            else:
                banco.add(t)
    if livres:
        # D5: os caches de pai só das soltas sem leitor (`lv`); a solta só por `propria(j)` ainda é lida (vai ao banco)
        for nome in ("_idx_por_pai", "_origem_pai", "_alt", "_alt_lista"):
            d = getattr(cm, nome, None)
            for kk in [x for x in (d or {}) if isinstance(x, tuple) and x and x[0] in sem_leitor]:
                del d[kk]
    if livres or soltos:
        memoria.liberar()  # M1/U-c: o de-para grande e o compactado soltos voltam ao sistema (malloc_trim)
    m = medir(cm)
    mem = cm.__dict__.setdefault("memoria", {})
    mem["ondas"] = mem.get("ondas", 0) + 1
    mem["ultima"] = m
    if m["rss_mb"] is not None and m["rss_mb"] >= (mem.get("pico") or {}).get("rss_mb", -1):
        mem["pico"] = dict(m, onda=k + 1)
        if livre is not None:
            mem["pico"]["tabela"] = tabs[0]
    if log:
        print("conector memoria onda %d%s: %s" % (k + 1, "" if livre is None else " tabela " + tabs[0],
                                                  json.dumps(m, sort_keys=True)), file=sys.stderr, flush=True)


def _compactar_tabela(cm, p, lim=None):
    """Chaves vistas, resumo da origem e aguardando da tabela (só a conciliação os lê) num `Compacto`, quando grandes.
    No fim da onda (coordenador) e, no gravador, no fim de cada tabela INTEIRA: execuções 29 e 30 da ProntoCardio
    (28/11/2026), as 14 M respostas do registro clínico voltavam do gravador como conjuntos inteiros pelo canal e o
    coordenador os juntava antes de compactar, e a VM foi à troca. A tabela dividida não compacta no gravador (as
    partes se unem no coordenador)."""
    lim = estado_min() if lim is None else lim
    if not all(hasattr(cm, n) for n in ("vistas", "origem", "aguardam", "_nome_ent")):
        return
    ents = [cm._nome_ent(p["tabela"], dt) for dt in p["destinos"]]
    for d, kk in [(cm.vistas, p["tabela"])] + [(cm.origem, e) for e in ents] + [(cm.aguardam, e) for e in ents]:
        v = d.get(kk)
        if isinstance(v, (set, dict)) and len(v) >= lim:
            d[kk] = Compacto(v)
        elif isinstance(v, CompactoPartes):  # X-1: a tabela grande já foi por partes; a última também vai
            v.despejar()


def gravadores():
    try:
        return max(1, int(os.environ.get("CONECTOR_GRAVADORES") or PADRAO))
    except ValueError:
        return PADRAO


def _faixa_min():
    if os.environ.get("CONECTOR_FAIXA") == "0":
        return None
    try:
        return max(1, int(os.environ.get("CONECTOR_FAIXA_MIN") or FAIXA_MIN))
    except ValueError:
        return FAIXA_MIN


def coluna_pai(p):
    """Coluna do pai pela qual a tabela SEM chave se divide (carga-velocidade L2), ou None. A tabela sem chave (chave
    `h:<hash>#n`, ocorrência na ordem do hash) se divide pela faixa do pai quando tem `#seq:<C>` de uma coluna só e
    nenhuma outra coluna `#`/`@unico:` (posição, soma, retrato ou unicidade que dependem das outras linhas): todas as
    linhas do mesmo C (e todas as idênticas, que têm o mesmo C) caem na mesma parte, e a parte ordena pelo hash como a
    tabela inteira; logo a chave `h:<hash>#n` e a sequência por pai são as mesmas da carga inteira."""
    if p.get("chave"):
        return None
    seqs, outras = set(), False
    for dt in p["destinos"]:
        for c in p["colunas"][dt]:
            n = c["coluna"]
            if n.startswith("#seq:"):
                seqs.add(n[5:])
            elif (n.startswith("#") and not n.startswith("#sha256:")) or n.startswith("@unico:"):
                outras = True
    return next(iter(seqs)) if len(seqs) == 1 and not outras and _IDENT.match(next(iter(seqs))) else None


def coluna_divisao(p):
    """Coluna das faixas da divisão: a chave inteira de uma coluna ou, na tabela sem chave, a do pai (`coluna_pai`)."""
    return p["chave"][0] if len(p.get("chave") or ()) == 1 else coluna_pai(p)


def divisivel_spec(p, linhas):
    """Parte da especificação (também usada na previsão): grande, chave de uma coluna (ou sem chave com `#seq:` por
    pai, `coluna_pai`), sem posição/soma de grupo, sem `id` declarado, sem agrupar/adotar/complementar, sem
    autorreferência e fora dos provisórios."""
    from .carga_mapa import PROVISORIO
    m, t, ch = _faixa_min(), p["tabela"], p["chave"]
    pai = coluna_pai(p)
    if m is None or int(linhas or 0) < m or (len(ch) != 1 and pai is None) or t in PROVISORIO:
        return False
    for dt in p["destinos"]:
        op = (p.get("opcoes") or {}).get(dt) or {}
        if op.get("agrupar") or op.get("adotar") or op.get("complementa"):
            return False
        for c in p["colunas"][dt]:
            if c.get("destino") == "id" or (c["coluna"].startswith(("#seq:", "#seq_faixa:", "#grupo_"))
                                            and not (pai and c["coluna"] == "#seq:" + pai)):
                return False
    return not re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(t), json.dumps(p["colunas"], default=str))


def primeira_carga(cm, t):
    """Só a 1ª carga da tabela se divide (revisão de 2026-11-22). No Sincronizar ou com a tabela já gravada
    (`existente[t]` herdado, reexecução):
    - cada gravador carregaria o estado da tabela INTEIRA (`estado_destino`, `existente[t]`), multiplicando a memória
      pelo número de partes;
    - o INSERT ... ON DUPLICATE KEY UPDATE de linhas que já existem toma trava next-key no índice único de
      `conector_origem` (chave em texto: as faixas numéricas se intercalam) e dois gravadores podem dar 1213;
    - o produto pode estar em uso no cliente e inserir no destino um id dentro do bloco reservado da onda (1062).
    Na 1ª carga o destino não tem linha da tabela, não há duplicata nem uso concorrente: os três riscos não existem."""
    return not getattr(cm, "sinc", False) and not cm.existente.get(t)


BLOCO_FAIXA = 10000  # chaves por faixa do leitor (`Leitor.faixas`): a faixa nunca se parte entre gravadores
_TIPOS_CONTAVEIS = (7, 8, 16, 12)  # inteiro de escala 0 e data: o valor do destino é o da origem (sem caixa nem acento)
_CHAVES_SIMPLES = frozenset({"coluna", "destino", "regra", "referencia"})
_IDENT = re.compile(r"^[A-Z0-9_$]+$")


def _registrar_divisao(cm, t, dividida, motivo):
    """Decisão da divisão por tabela grande no log da carga (stderr do worker) e no resumo (`carga.divisao`)."""
    d = cm.__dict__.setdefault("divisao", {})
    d[t] = {"dividida": bool(dividida), "motivo": motivo}
    print("conector divisao %s: dividida %s (%s)" % (t, "s" if dividida else "n", motivo), file=sys.stderr, flush=True)


def _unicos_destino(cm, dt):
    """{índice único além da PK: [colunas na ordem]} do destino (information_schema, só metadados)."""
    with cm.cr.cursor() as c:
        c.execute("SELECT INDEX_NAME, COLUMN_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND"
                  " TABLE_NAME=%s AND NON_UNIQUE=0 AND INDEX_NAME<>'PRIMARY' ORDER BY INDEX_NAME, SEQ_IN_INDEX", (dt,))
        out = {}
        for ix, col in c.fetchall():
            out.setdefault(ix, []).append(col)
        return out


def _colunas_destino(cm, dt):
    """{coluna: (anulável, padrão, gerada, precisão de data e hora)} do destino."""
    with cm.cr.cursor() as c:
        c.execute("SELECT COLUMN_NAME, IS_NULLABLE, COLUMN_DEFAULT, EXTRA, DATETIME_PRECISION FROM"
                  " information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (dt,))
        return {n: (nl == "YES", None if df in (None, "NULL") else df,
                    bool(re.search(r"VIRTUAL|PERSISTENT|STORED|GENERATED", ex or "", re.I)), pr)
                for n, nl, df, ex, pr in c.fetchall()}


def _indice_por_linha(cm, p, dt, cols, ddest, corig):
    """Índice único `cols` do destino `dt` diante da divisão (carga-velocidade V2-a). Devolve:
    - ("livre", motivo): nenhuma linha da tabela colide com outra pelo índice, por construção: uma coluna fica sempre
      nula (fora do mapa, anulável, sem padrão e não gerada; o índice único ignora o nulo) ou vem da própria chave
      inteira da origem;
    - ("contar", [colunas da origem]): o valor do destino é o da origem (constante, coluna inteira ou data sem regra que
      a mude, referência simples ao pai pela chave inteira, com id próprio por chave): a colisão entre linhas da
      tabela é a repetição das colunas da origem, que a contagem prévia mede;
    - ("nao", motivo): o valor do destino não se mede na origem (texto, que o banco compara sem caixa nem acento;
      coluna gerada; `#`, `@`, referência encadeada ou alternativa, de-para, condição; mais de uma declaração).
    Colisão com linha que já estava no destino (outra tabela, onda anterior) não depende da ordem: é igual em série."""
    ch, pai = coluna_divisao(p), coluna_pai(p)
    por = {col: [c for c in p["colunas"][dt] if c.get("destino") == col] for col in cols}

    def simples(s):
        return not [k for k, v in s.items() if v not in (None, "", False, [], {}) and k not in _CHAVES_SIMPLES]
    for col in cols:  # 1ª passada: uma coluna que, sozinha, já impede a colisão
        info, specs = ddest.get(col), por[col]
        if not specs and info is not None and not info[2] and info[0] and info[1] is None:
            return "livre", "%s.%s sempre nula na carga" % (dt, col)
        if len(specs) == 1 and simples(specs[0]) and not specs[0].get("referencia") and specs[0].get("coluna") == ch \
                and (specs[0].get("regra") or "") in ("", "inteiro"):
            return "livre", "%s.%s vem da chave da origem" % (dt, col)
        if pai and len(specs) == 1 and simples(specs[0]) and specs[0].get("coluna") == pai \
                and _IDENT.match(specs[0].get("referencia") or "") and specs[0].get("regra") == "chave_origem" \
                and not _pai_sem_id_proprio(cm, specs[0]["referencia"]):
            # L2: o pai (id próprio por chave) é a coluna da divisão: linhas de partes diferentes têm pais diferentes
            return "livre", "%s.%s vem do pai %s (coluna da divisão)" % (dt, col, pai)
    origem = []
    for col in cols:
        specs, info = por[col], ddest.get(col)
        if not specs:
            if info is None:
                return "nao", "%s.%s fora do catálogo" % (dt, col)
            if info[2]:
                return "nao", "%s.%s é coluna gerada" % (dt, col)
            continue  # padrão fixo: igual em toda linha
        if len(specs) > 1:
            return "nao", "%s.%s com mais de uma declaração" % (dt, col)
        s = specs[0]
        nome, regra, ref = s.get("coluna") or "", s.get("regra") or "", s.get("referencia") or ""
        if not simples(s):
            return "nao", "%s.%s com %s" % (dt, col, ",".join(sorted(
                k for k, v in s.items() if v not in (None, "", False, [], {}) and k not in _CHAVES_SIMPLES)))
        if nome.startswith("=") and not ref:
            continue  # constante
        if not _IDENT.match(nome) or nome not in corig:
            return "nao", "%s.%s calculada na carga" % (dt, col)
        tipo, escala = corig[nome]["codigo_tipo"], corig[nome].get("escala") or 0
        if tipo not in _TIPOS_CONTAVEIS or escala:
            return "nao", "%s.%s de origem não inteira nem data" % (dt, col)
        if ref:
            if not (_IDENT.match(ref) and regra == "chave_origem" and tipo != 12):
                return "nao", "%s.%s por referência não simples" % (dt, col)
            mot = _pai_sem_id_proprio(cm, ref)
            if mot:  # revisão W1: duas chaves do pai com o mesmo id: a contagem na origem não mede a colisão
                return "nao", "%s.%s pelo pai %s (%s)" % (dt, col, ref, mot)
        elif regra not in ("", "inteiro", "data"):
            return "nao", "%s.%s com a regra %s" % (dt, col, regra)
        origem.append(nome)
    if not origem:
        return "nao", "%s: índice sem coluna da origem" % dt
    return "contar", sorted(set(origem))


_PAI_JUNTA = ("adotar", "adotar_maior", "adotar_ativo", "agrupar", "complementa")


def _pai_sem_id_proprio(cm, ref):
    """Motivo (texto) de o destino principal do pai `ref` NÃO dar um id próprio a cada chave da origem (revisão W1 da
    V2-a), ou "" quando dá. Adotar, agrupar e complementar juntam chaves numa linha que já existe; o de-para (catálogo
    oficial) liga a chave a um id do catálogo; `id` declarado e provisório idem. Sem o mapa do pai: não dá (seguro)."""
    from . import mapa as mapa_mod
    from .carga_mapa import PROVISORIO
    me = getattr(cm, "mapa_exec", None) or {}
    r = next((r for r in me.get("tabelas", []) if r.get("tabela") == ref), None)
    if r is None:
        return "pai fora do mapa"
    if (r.get("estrategia") or "") == "depara_catalogo_oficial":
        return "pai por de-para"
    if ref in PROVISORIO:
        return "pai com provisório"
    decl = [c for c in me.get("colunas_decl", []) if c.get("tabela") == ref and (c.get("destino") or "").count(".") == 1]
    dts = mapa_mod.principal_e_destinos(r.get("tabelas_destino") or "", decl) if decl else []
    if not dts:
        return "pai sem destino declarado"
    dt = dts[0]
    op = mapa_mod.opcoes_destino(decl).get(dt) or {}
    juntas = [o for o in _PAI_JUNTA if op.get(o)]
    if juntas:
        return "pai com %s" % ",".join(juntas)
    if any(c["destino"] == dt + ".id" for c in decl):
        return "pai com id declarado"
    return ""


def _repetidas_entre_faixas(cm, t, ch, cols):
    """Contagem prévia na origem (uma consulta, só contagem): grupos das colunas `cols` repetidos em faixas diferentes
    (ou em chave negativa). Repetição dentro da mesma faixa vai ao mesmo gravador, na ordem da chave, como em série."""
    from .leitor import _q
    q, k = ", ".join(_q(c) for c in cols), _q(ch)
    nn = " AND ".join("%s IS NOT NULL" % _q(c) for c in cols)
    # COUNT(k) < COUNT(*): coluna da divisão nula no grupo (L2: pai nulo vai à 1ª parte), conta como repetida
    sql = ("SELECT COUNT(*) FROM (SELECT %s FROM %s WHERE %s GROUP BY %s HAVING COUNT(*) > 1 AND (MIN(%s) < 0 OR"
           " MIN(%s) - MOD(MIN(%s), %d) <> MAX(%s) - MOD(MAX(%s), %d) OR COUNT(%s) < COUNT(*))) x"
           % (q, _q(t), nn, q, k, k, k, BLOCO_FAIXA, k, k, BLOCO_FAIXA, k))
    return int(cm.lt.consultar(sql)[0][0] or 0)


def motivo_divisao(cm, p, contagens):
    """(divide, motivo): a tabela pode ser dividida por faixa de chave entre gravadores sem mudar o resultado: nenhuma
    decisão da linha depende de outra linha da mesma tabela nem da ordem de gravação no destino (ver o cabeçalho)."""
    from .carga_mapa import TIPOS_INT
    t, ch = p["tabela"], p["chave"]
    if t in (cm.__dict__.get("_regravar") or ()):
        # I-3: a tabela regravada no lugar (refazer de job) passa inteira num gravador: a numeração temporária da
        # `#seq:` (duas etapas) é da tabela toda, e a regravação já passa linha a linha
        return False, "I-3: regravada no lugar (refazer do job)"
    if x1_ligado() and int(contagens.get(t, 0) or 0) >= x2_min() and not cm._x1_fora(p):
        # X-2 (ensaio 12): a poda da X-1 só arma na tabela INTEIRA num gravador; a parte de tabela dividida guardava
        # vistas, origem e de-para da faixa até o fim (~400 B por linha na TBCABTRILHA, 32,9 M linhas)
        return False, "X-2: inteira num gravador para podar o estado durante a tabela (X-1)"
    if not divisivel_spec(p, contagens.get(t, 0)):
        return False, "especificação (tamanho, chave, agrupar/adotar/complementa, #seq, id, autorreferência)"
    if not primeira_carga(cm, t):
        return False, "não é a 1ª carga da tabela"
    if not cm._adiavel(p):
        return False, "não adiável (destino sem id autoincremento ou sem lote)"
    pai = coluna_pai(p)
    if pai is None and list(cm.lt.chave_primaria(t)) != list(ch):
        return False, "chave do mapa diferente da PK da origem"
    cd = coluna_divisao(p)
    cols = {c["nome"]: c for c in cm.lt.colunas(t)}
    if cd not in cols or cols[cd]["codigo_tipo"] not in TIPOS_INT or (cols[cd].get("escala") or 0):
        return False, ("coluna do pai %s não inteira" % cd) if pai else "chave da origem não inteira"
    contar, livres = [], []
    for dt in p["destinos"]:
        unicos = _unicos_destino(cm, dt)
        if not unicos:
            continue
        ddest = _colunas_destino(cm, dt)
        for ix, ixc in sorted(unicos.items()):
            r, x = _indice_por_linha(cm, p, dt, ixc, ddest, cols)
            if r == "nao":
                return False, "índice único %s: %s" % (ix, x)
            if r == "contar":
                contar.append((ix, x))
            elif r == "livre":
                livres.append("%s: %s" % (ix, x))
    for ix, oc in contar:
        n = _repetidas_entre_faixas(cm, t, cd, oc)
        if n:
            return False, "índice único %s: %d grupos de %s repetidos entre faixas" % (ix, n, "+".join(oc))
    partes = (["índices únicos sem repetição entre faixas (%s)" % ", ".join(ix for ix, _ in contar)] if contar else []) \
        + (["índices únicos que não colidem (%s)" % "; ".join(livres)] if livres else [])
    if pai:
        partes.insert(0, "sem chave, por faixa do pai %s" % pai)
    return True, "; ".join(partes) or "segura"


def divisivel(cm, p, contagens):
    """Decisão da divisão; a da tabela grande vai ao log da carga e ao resumo (`_registrar_divisao`)."""
    ok, motivo = motivo_divisao(cm, p, contagens)
    m = _faixa_min()
    if m is not None and int(contagens.get(p["tabela"], 0) or 0) >= m:
        _registrar_divisao(cm, p["tabela"], ok, motivo)
    return ok


def _na_faixa(k, lims):
    try:
        v = int(str(k).split("/", 1)[0])
    except ValueError:
        return True
    return any((lo is None or v >= lo) and (hi is None or v < hi) for lo, hi in lims)


class _Rastreado(dict):
    """Dicionário que anota cada chave alterada (valor anterior, tamanho anterior da lista, inteiro anterior)."""
    __slots__ = ("ant",)

    def __init__(self, *a):
        super().__init__(*a)
        self.ant = {}

    def tocar(self, k):
        if _ATIVO[0] and k not in self.ant:
            v = dict.get(self, k, _FALTA)
            self.ant[k] = (v, len(v) if isinstance(v, list) else None,
                           v if isinstance(v, int) and not isinstance(v, bool) else None)

    def __setitem__(self, k, v):
        self.tocar(k)
        dict.__setitem__(self, k, v)

    def __delitem__(self, k):
        self.tocar(k)
        dict.__delitem__(self, k)

    def setdefault(self, k, v=None):
        self.tocar(k)  # sempre: o valor devolvido costuma ser alterado no lugar
        return dict.setdefault(self, k, v)

    def pop(self, k, *d):
        self.tocar(k)
        return dict.pop(self, k, *d)

    def update(self, *a, **kw):
        for k in dict(*a, **kw):
            self.tocar(k)
        dict.update(self, *a, **kw)

    def __reduce__(self):  # volta ao coordenador como dicionário comum
        return dict, (dict(self),)


def _alvos(cm):
    """(dono, nome, valor) de todo atributo de estado: o da carga e os dois mapas do propagador de pendências."""
    for n, v in list(vars(cm).items()):
        if n not in _FORA:
            yield cm, n, v
    for n in ("_pend", "_filhos"):
        yield cm.prop, n, getattr(cm.prop, n)


def _rastrear(cm):
    """No coordenador, antes de cada onda: todo dicionário de estado passa a anotar as chaves alteradas."""
    for dono, n, v in _alvos(cm):
        if type(v) is dict:
            setattr(dono, n, _Rastreado(v))
        elif isinstance(v, _Rastreado):
            v.ant = {}


def _base(cm):
    # cópia rasa dos dicionários pequenos: o contador refeito por atribuição (self.cont = marca, na recusa por
    # restrição) volta como soma por chave, e não como o dicionário inteiro (que apagaria a soma dos outros gravadores)
    # no nível de dict: o `_DeParaSobDemanda` leria do banco toda tabela ainda não lida em len/iteração
    return {(id(dono), n): (id(v), len(v) if isinstance(v, (list, set)) else None,
                            v if not isinstance(v, (dict, list, set)) else None,
                            dict(dict.items(v)) if isinstance(v, dict) and dict.__len__(v) <= 256 else None)
            for dono, n, v in _alvos(cm)}


def _por_chave(quem, n, velho, novo):
    ops = []
    for k, x in novo.items():
        a = velho.get(k, _FALTA)
        if a is _FALTA and n in _CONTADORES and isinstance(x, int) and not isinstance(x, bool):
            a = 0  # contador criado no gravador (cont.get(k, 0) + 1): soma, não substitui
        if isinstance(x, int) and not isinstance(x, bool) and isinstance(a, int) and not isinstance(a, bool):
            if x != a:
                ops.append((quem, n, "add", k, x - a))
        elif isinstance(x, list) and isinstance(a, list) and x[:len(a)] == a:
            if len(x) > len(a):
                ops.append((quem, n, "ext", k, x[len(a):]))
        elif isinstance(x, set):
            ops.append((quem, n, "uni", k, x))
        elif isinstance(x, dict):
            ops.append((quem, n, "upd", k, x))
        elif a is _FALTA or a is not x:
            ops.append((quem, n, "put", k, x))
    ops += [(quem, n, "del", k, None) for k in velho if k not in novo]
    return ops


def _pre_tocar(cm, chaves_proprias, tudo_pequeno=False):
    """Chave alterada no lugar sem passar pelo dicionário de cima (existente[t][chave] = ...): as chaves da tabela em
    gravação (origem, entidade, destino) e, no início, toda entrada pequena ficam anotadas antes da gravação."""
    for _, _, v in _alvos(cm):
        if not isinstance(v, _Rastreado) or dict.__len__(v) > 50000:
            continue
        for k, x in list(dict.items(v)):
            if k in chaves_proprias or (isinstance(k, tuple) and any(isinstance(e, str) and e in chaves_proprias
                                                                      for e in k)):
                v.tocar(k)
            elif tudo_pequeno and not (isinstance(x, (dict, set)) and len(x) > 256):
                v.tocar(k)


def _delta(cm, base):
    ops = []
    for dono, n, v in _alvos(cm):
        quem = "prop" if dono is cm.prop else ""
        b = base.get((id(dono), n))
        if b is not None and b[0] != id(v) and b[3] is not None and isinstance(v, dict):
            ops += _por_chave(quem, n, b[3], v)
        elif b is None or b[0] != id(v):
            ops.append((quem, n, "set", None, v))
        elif isinstance(v, _Rastreado):
            for k, (velho, tam, num) in v.ant.items():
                if quem == "" and n == "existente" and k in _SO_CACHE and k not in _N_GRANDE:
                    continue  # de-para só lido do banco: o coordenador relê se precisar
                if quem == "" and n == "existente" and k in _GRANDES[0]:  # U-b: só a marca (o de-para está no banco)
                    ops.append((quem, n, "put", k, _NoBanco(_n_marca(v, k))))
                    continue
                novo = dict.get(v, k, _FALTA)
                lims = _FILTRO.get((n, k)) if quem == "" else None
                if lims is not None and isinstance(novo, (dict, set)):  # tabela dividida: só as chaves das faixas
                    novo = type(novo)(x for x in (novo.items() if isinstance(novo, dict) else novo)
                                      if _na_faixa(x[0] if isinstance(novo, dict) else x, lims))
                    velho = novo if velho is not _FALTA else velho
                if novo is _FALTA:
                    ops.append((quem, n, "del", k, None))
                elif velho is _FALTA and n in _CONTADORES and isinstance(novo, int) and not isinstance(novo, bool):
                    ops.append((quem, n, "add", k, novo))  # contador criado no gravador
                elif num is not None and isinstance(novo, int) and not isinstance(novo, bool):
                    if novo != num:
                        ops.append((quem, n, "add", k, novo - num))
                elif isinstance(novo, list) and novo is velho:
                    if len(novo) > tam:
                        ops.append((quem, n, "ext", k, novo[tam:]))
                elif isinstance(novo, set):
                    ops.append((quem, n, "uni", k, novo))
                elif isinstance(novo, dict) and (velho is novo or velho is _FALTA):
                    ops.append((quem, n, "upd", k, novo))
                elif novo is not velho:
                    ops.append((quem, n, "put", k, novo))
        elif isinstance(v, list):
            if len(v) > b[1]:
                ops.append((quem, n, "ext", None, v[b[1]:]))
        elif isinstance(v, set):
            ops.append((quem, n, "uni", None, v))
        elif not isinstance(v, dict) and b[2] is not v and b[2] != v:
            ops.append((quem, n, "set", None, v))
    return ops


# junção da onda em partes (T4, execuções 29 a 31): o estado grande de um gravador fazia o coordenador ficar minutos
# sem batimento e sem ler a pausa. O gravador manda a diferença em partes de até PARTE_JUNCAO elementos; o coordenador
# junta em partes do mesmo tamanho e pulsa (o batimento lê o pedido de pausa) entre elas. O resultado não muda.
PARTE_JUNCAO = int(os.environ.get("CONECTOR_PARTE_JUNCAO", "50000"))


def _tam(op, x):
    # isinstance: o de-para compacto (`DePara`, `ResumoOrigem`, subclasses de dict) também é partido
    return len(x) if op in ("upd", "ext", "uni") and isinstance(x, (dict, list, set)) else 1


def _partir(ops, n=None):
    """As operações em listas de até `n` elementos: `upd`, `ext` e `uni` grandes (dicionário, lista ou conjunto, de
    qualquer subclasse) viram fatias em ordem, de efeito igual ao da operação inteira; a fatia é recriada com a classe
    do original (`type(x)(fatia)`), e o de-para compacto continua compacto; as demais seguem inteiras."""
    n = n or PARTE_JUNCAO
    parte, cont = [], 0
    for quem, nome, op, k, x in ops:
        if _tam(op, x) > n:
            itens = list(x.items()) if isinstance(x, dict) else list(x)
            for i in range(0, len(itens), n):
                fatia = type(x)(itens[i:i + n])
                if parte:
                    yield parte
                    parte, cont = [], 0
                yield [(quem, nome, op, k, fatia)]
            continue
        parte.append((quem, nome, op, k, x))
        cont += _tam(op, x)
        if cont >= n:
            yield parte
            parte, cont = [], 0
    if parte:
        yield parte


def _juntar(cm, ops, somar=frozenset(), entre=None):
    """Aplica a diferença de um gravador; `entre()` (batimento) a cada PARTE_JUNCAO elementos juntados."""
    if entre is not None:
        cont = 0
        for parte in _partir(ops):
            _juntar(cm, parte, somar)
            cont += sum(_tam(o[2], o[4]) for o in parte)
            if cont >= PARTE_JUNCAO:
                entre()
                cont = 0
        return
    for quem, n, op, k, x in ops:
        dono = cm.prop if quem == "prop" else cm
        if op == "set":
            setattr(dono, n, x)
            continue
        d = getattr(dono, n)
        if somar and quem == "":  # tabela dividida: medida e blocos de cada gravador somados
            if n == "por_tabela" and op in ("put", "upd") and k in somar and d.get(k):
                li, sg = d[k]["linhas"] + x["linhas"], max(d[k]["segundos"], x["segundos"])
                d[k] = {"linhas": li, "segundos": sg, "linhas_por_segundo": round(li / sg, 1) if sg > 0 else None}
                continue
            if n == "sinc_res" and k == "blocos" and op == "upd" and isinstance(d.get(k), dict):
                for tt, b in x.items():
                    a = d[k].get(tt)
                    d[k][tt] = {c: b[c] + a[c] for c in b} if tt in somar and a else b
                continue
        if k is None:  # lista ou conjunto no próprio atributo
            d.extend(x) if op == "ext" else d.update(x)
        elif op == "del":
            d.pop(k, None)
        elif op == "add":
            d[k] = d.get(k, 0) + x
        elif op == "ext":
            d.setdefault(k, []).extend(x)
        elif op == "uni":
            d.setdefault(k, set()).update(x)
        elif op == "upd" and isinstance(d.get(k), dict):
            d[k].update(x)
        else:
            d[k] = x


# ----- ondas -----
def fks_banco(cr):
    """{tabela: tabelas que as chaves estrangeiras dela referenciam} no banco de destino (information_schema)."""
    with cr.cursor() as c:
        c.execute("SELECT DISTINCT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME FROM information_schema.KEY_COLUMN_USAGE"
                  " WHERE TABLE_SCHEMA=DATABASE() AND REFERENCED_TABLE_SCHEMA=DATABASE()"
                  " AND REFERENCED_TABLE_NAME IS NOT NULL")
        fks = _Fks()
        for t, col, r in c.fetchall():
            fks.setdefault(t, set()).add(r)
            fks.colunas.setdefault((t, r), set()).add(col)
    return fks


class _Fks(dict):
    """{tabela: tabelas referenciadas}, com `colunas[(tabela, referenciada)]` = colunas da chave estrangeira (V8, achado 5:
    o L1+ precisa saber se uma coluna de valor cru que não termina em `_id` — encerrado_por, lido_por — é chave)."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.colunas = {}


def fk_colunas_banco(cr):
    """{(tabela, coluna)} das colunas que são chave estrangeira no banco de destino (information_schema): a fonte da
    trava da referência gerada com regra explícita no motor, que não tem o DDL (S1.2)."""
    with cr.cursor() as c:
        c.execute("SELECT DISTINCT TABLE_NAME, COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE"
                  " WHERE TABLE_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL")
        return frozenset((t, col) for t, col in c.fetchall())


def fks_ddl(raiz):
    """O mesmo de `fks_banco`, pelos scripts do modelo (db/migracoes), para a previsão e os testes sem banco. Lê os
    arquivos direto: o ALTER de chaves de um arquivo que vem antes do CREATE na ordem dos nomes também conta."""
    from .mapa import _arquivos_ddl
    fks = {}
    for arq in _arquivos_ddl(raiz):
        for st in re.split(r";\s*$", arq.read_text(encoding="utf-8"), flags=re.M):
            m = re.search(r"^\s*(?:CREATE|ALTER) TABLE (?:IF NOT EXISTS )?`?(\w+)`?", st, re.M)
            if m:
                for r in re.findall(r"\bREFERENCES\s+`?(\w+)`?", st):
                    fks.setdefault(m.group(1), set()).add(r)
    return fks


def _atualiza(p):
    """Destinos em que a tabela ATUALIZA linhas que não criou (UPDATE de linha de outra tabela do plano):
    `complementa` (a linha do pai recebe as colunas) e `adotar` (a linha existente é mesclada)."""
    ops = p.get("opcoes") or {}
    from .carga_mapa import PROVISORIO  # o cadastro provisório do L3 é completado por UPDATE (complementa implícito)
    prov = {PROVISORIO[p["tabela"]]} & set(p["destinos"]) if p["tabela"] in PROVISORIO else set()
    return prov | {dt for dt in p["destinos"]
                   if (ops.get(dt) or {}).get("complementa") or (ops.get(dt) or {}).get("adotar")}


def precedencia():
    """CONECTOR_FILA_PRECEDENCIA=1: o conflito de trava (complemento/adotar x chave estrangeira) volta a ser precedência
    no grafo da fila e a fila não encadeia as pequenas do mesmo destino (comportamento anterior à K1, para comparar)."""
    return os.environ.get("CONECTOR_FILA_PRECEDENCIA") == "1"


def _ordem_indiferente(plano, idx, por_dest, fks, filho, d):
    """L1: o filho (índice do plano) acha a linha do destino `d` (que outra tabela complementa/adota) SÓ pelo de-para
    do conector, e a ordem entre o complemento e o filho não muda o resultado:
    - alguma coluna dele, num destino com chave estrangeira para `d`, é `ref:T` simples com regra chave_origem e T
      (do plano) grava `d`: o id vem do conector_origem de T, que o complemento não toca;
    - nenhuma coluna desses destinos busca `d` no banco por colunas que o complemento/adotar pode preencher:
      `cod:`/`cod_depois:` em `d`, `@id:d`, referência encadeada/composta (passos) ou espelho de catálogo.
    Sem as colunas no plano (não se sabe como o filho acha o pai), False: fica a precedência.

    V7 (L1+): também True quando todos os destinos do filho com chave estrangeira para `d` têm as colunas no plano e
    nenhuma delas pode apontar para `d` (`_cita_destino`): a chave estrangeira fica NULL e a ordem não muda nada (caso
    TBPROCTO/TBTABDTH x FCREFUND). CONECTOR_L1_SEM_COLUNA=0 volta à regra anterior (equivalência)."""
    from .mapa import passos_ref, ref_simples
    # revisão L3: condição com `@cod:` (se:, so_se:, opções do destino) busca linha de destino no banco; se ela cair num
    # destino que o complemento/adotar preenche, a ordem muda o resultado. Conservador: qualquer `@cod:` no filho
    # devolve a precedência
    if "@cod:" in json.dumps({k: plano[filho].get(k) for k in ("colunas", "opcoes", "filtro", "so_se", "se")},
                             default=str, ensure_ascii=False):
        return False
    achou, cita, sem_colunas = False, False, False
    for dt in plano[filho]["destinos"]:
        if d not in (fks or {}).get(dt, ()):
            continue
        cols = (plano[filho].get("colunas") or {}).get(dt) or ()
        sem_colunas = sem_colunas or not cols
        fkcol = getattr(fks, "colunas", {}).get((dt, d))
        for c in cols:
            cita = cita or _cita_destino(c, d, idx, por_dest, fkcol)
            if any(isinstance(c.get(k), (tuple, list)) and c[k] and c[k][0] == d for k in ("cod", "cod_depois")):
                return False
            if c.get("passos") or c.get("espelho") or (c.get("coluna") or "") == "@id:" + d:
                return False
            rd = c.get("referencia") or ""
            if rd and c.get("regra") == "chave_origem" and ref_simples(rd):
                t = passos_ref(rd)[0]["tabela"]
                achou = achou or (t in idx and idx[t] in por_dest.get(d, ()))
    if achou:
        return True
    return not cita and not sem_colunas and os.environ.get("CONECTOR_L1_SEM_COLUNA") != "0"


def _cita_destino(c, d, idx, por_dest, fkcol=None):
    """V7: a coluna `c` (de um destino com chave estrangeira para `d`) pode apontar para uma linha de `d`. Conservador:
    cita quando o nome `d` aparece em qualquer parte da coluna (destino `d_id`, `@id:d`, `cod:`), quando a referência
    passa por tabela do plano que grava `d`, e quando o destino termina em `_id` sem referência resolvida por outra
    tabela nem `@id:` de outro destino (valor cru que pode ser id de `d`). `passos`/`espelho` já devolvem False antes."""
    from .mapa import passos_ref
    if d in json.dumps(c, default=str, ensure_ascii=False):
        return True
    rd = c.get("referencia") or ""
    if rd:
        try:
            tabs = {x.get("tabela") for x in passos_ref(rd) if isinstance(x, dict) and x.get("tabela")}
        except Exception:  # spec que não se lê: conservador
            return True
        return not tabs or any(t in idx and idx[t] in por_dest.get(d, ()) for t in tabs)
    col = c.get("coluna") or ""
    if col.startswith("@id:"):
        return False  # id de outro destino (o nome `d` não apareceu)
    dest = c.get("destino") or ""
    # V8 (achado 5): com as colunas da chave conhecidas (banco), a coluna da chave com valor cru também cita, mesmo sem
    # terminar em `_id` (encerrado_por, lido_por, solicitado_por)
    return (dest.endswith("_id") or dest in (fkcol or ())) and col not in ("", "=", "=null", "=NULL")


def ondas(plano, mapa_exec, fks=None, refs=None, conflitos=None):
    """Lista de ondas (índices do plano). B depois de A (A antes no plano) quando uma menciona a outra, as duas
    gravam o mesmo destino ou uma ATUALIZA (`complementa`/`adotar`) linhas de um destino que a outra referencia por
    chave estrangeira (`fks`: {tabela: referenciadas}); a onda de B é a maior onda dessas A mais um.

    A terceira regra evita o 1213 (deadlock) do InnoDB: o INSERT do filho toma trava compartilhada na linha do pai
    (verificação da chave estrangeira, mesmo em READ COMMITTED) e o UPDATE do complemento toma trava exclusiva nas
    mesmas linhas, em ordens diferentes nos dois gravadores (caso real: RPLANEVE_TBCBOPRO complementa
    lancamento_repasse enquanto RPLANEVE_COMPOSICAOBASE grava lancamento_repasse_base, filho dele, na mesma onda).
    Essa regra só pede EXCLUSÃO (as duas nunca ao mesmo tempo), não ordem: com `conflitos` (um dicionário), as arestas
    que vêm só dela vão para `conflitos` ({i: {j}}, simétrico) e ficam fora de `refs`; a fila (`_Fila`) não roda as duas
    juntas, mas qualquer uma vai primeiro. As ondas continuam separando as duas (a barreira já é exclusão).

    L1 (revisão da rodada 3): a exclusão só vale quando a ordem não muda o resultado (`_ordem_indiferente`): o filho
    acha o pai só pelo de-para do conector (`ref:T` simples, T do plano grava o destino do pai) e nenhuma coluna dele
    busca o pai no banco (`cod:`/`cod_depois:` no pai, `@id:` do pai, referência encadeada, espelho), que o
    complemento/adotar poderia preencher. Nos outros casos a aresta de trava volta a ser precedência (em `refs`)."""
    idx = {p["tabela"]: i for i, p in enumerate(plano)}
    por_dest, por_ref = {}, {}
    for i, p in enumerate(plano):
        for dt in p["destinos"]:
            por_dest.setdefault(dt, set()).add(i)
            for r in (fks or {}).get(dt, ()):
                por_ref.setdefault(r, set()).add(i)
    deps = {}
    for d in mapa_exec.get("deps", []):
        deps.setdefault(d.get("tabela"), set()).add(d.get("depende_de"))
    ligados = [set() for _ in plano]
    trava = [set() for _ in plano]  # só pela regra de trava (complemento/adotar x chave estrangeira)
    ordem = [set() for _ in plano]  # L1: pares de trava em que a ordem muda o resultado (ficam precedência)
    for i, p in enumerate(plano):
        txt = json.dumps(p, default=str, sort_keys=True)
        nomes = set(re.findall(r"[A-Za-z_][A-Za-z0-9_$]*", txt)) | deps.get(p["tabela"], set())
        outros = {idx[x] for x in nomes if x in idx} | {j for x in nomes for j in por_dest.get(x, ())}
        tv = {(j, j, dt) for dt in _atualiza(p) for j in por_ref.get(dt, ())}  # filho de linha que esta atualiza
        tv |= {(j, i, r) for dt in p["destinos"] for r in (fks or {}).get(dt, ())
               for j in por_dest.get(r, ()) if r in _atualiza(plano[j])}  # pai que outra atualiza
        for j in outros - {i}:
            ligados[max(i, j)].add(min(i, j))
        for j, filho, d in tv:
            if j != i and j not in outros:
                trava[max(i, j)].add(min(i, j))
                if not _ordem_indiferente(plano, idx, por_dest, fks, filho, d):
                    ordem[max(i, j)].add(min(i, j))
    for i, tv in enumerate(trava):
        tv -= ligados[i]  # a ligação real (pela outra ponta) já ordena as duas
        ordem[i] &= tv
    if conflitos is not None:
        for i, tv in enumerate(trava):
            for j in tv - ordem[i]:
                conflitos.setdefault(i, set()).add(j)
                conflitos.setdefault(j, set()).add(i)
    if refs is not None:  # quem usa o estado de quem (liberação do de-para depois da última onda que o usa)
        refs.update({i: set(x) | (ordem[i] if conflitos is not None else trava[i]) for i, x in enumerate(ligados)})
    onda = []
    for i in range(len(plano)):
        onda.append(max((onda[j] + 1 for j in ligados[i] | trava[i]), default=0))
    saida = [[] for _ in range(max(onda, default=-1) + 1)]
    for i, w in enumerate(onda):
        saida[w].append(i)
    return saida


# ----- matriz: o gravador nasce dela, com estado pequeno -----
_CLI = [None]  # no gravador: o canal com o coordenador (pedido do conteúdo de um `_Longe`)
_HERDADO = []  # no gravador: valores herdados da matriz trocados pelo estado da mensagem (nunca liberados: liberar
#                percorreria e copiaria as páginas herdadas)
# não vão na mensagem: conexões e objetos do processo (refeitos no gravador) e o de-para (relido do banco)
_NAO_ENVIA = frozenset({"_estado", "_seq_antes", "_rl", "_rl_rid", "_rl_cache", "_rl_bloco", "_rl_lote", "_rl_pos", "lt", "cr", "progresso", "placar", "prop", "existente", "_carregar_existente", "_registrar",
                        "_placar_envio", "_etapa_envio", "_reservar", "_memo_check", "_meta_check"})
_COMPACTAVEIS = ("vistas", "origem", "aguardam")
# K2 (gravador reutilizado): resposta de "tabela" que pede ao gravador a diferença do que fez e a sincronização
_JUNTAR = "__juntar__"
_SOLTAR = "__soltar__"  # D8: o gravador solta o que guardou da última tarefa e pede de novo (vai esperar ou ficar ocioso)
_OCIOSO = object()  # no coordenador: o pedido fica sem resposta até haver tarefa (ou o fim)


def gravador_por_tabela():
    """CONECTOR_GRAVADOR_POR_TABELA=1: o gravador termina sempre que devolve o estado (antes da K2)."""
    return os.environ.get("CONECTOR_GRAVADOR_POR_TABELA") == "1"
_AVISADOS = set()


class _Longe(Compacto):
    """No gravador, no lugar de um `Compacto` do coordenador: mesmo tamanho; `abrir` pede o conteúdo pelo canal."""
    __slots__ = ("nome", "chave")

    def __init__(self, nome, chave, n):
        self.nome, self.chave, self.n, self.dados = nome, chave, n, b""

    def __reduce__(self):
        return _Longe, (self.nome, self.chave, self.n)

    def abrir(self):
        v = _CLI[0].chamar("compacto", self.nome, self.chave)
        return v.abrir() if isinstance(v, Compacto) else v


class _DeParaSobDemanda(_Rastreado):
    """`existente` do gravador: a tabela que o coordenador tem em memória (`nomes`) é relida do banco no 1º acesso.

    Coerente em todas as operações: `in` diz True para a tabela ainda não lida, e por isso `len`, a iteração, `keys`,
    `items`, `values`, `copy` e `==` leem antes as que faltam (o mesmo conteúdo que a leitura por chave daria). A
    maquinaria da onda (`_base`, `_anotar`, `_delta`) usa só o nível de dict e não força essa leitura."""
    __slots__ = ("nomes", "carregar")
    depara_bloco = True  # D7: no gravador, o pai gigante vai por bloco (`carga._carregar_existente`, `depara_bloco`)

    def __init__(self, nomes, carregar):
        super().__init__()
        self.nomes, self.carregar = set(nomes), carregar

    def _garantir(self, k):
        if k in self.nomes and not dict.__contains__(self, k):
            self.nomes.discard(k)
            self.carregar(k)

    def _tudo(self):
        for k in sorted(self.nomes, key=str):
            self._garantir(k)
        self.nomes.clear()  # nomes já presentes (gravados no gravador antes da 1ª leitura) não se releem

    def __contains__(self, k):
        return dict.__contains__(self, k) or k in self.nomes

    def __len__(self):
        self._tudo()
        return dict.__len__(self)

    def __iter__(self):
        self._tudo()
        return dict.__iter__(self)

    def keys(self):
        self._tudo()
        return dict.keys(self)

    def items(self):
        self._tudo()
        return dict.items(self)

    def values(self):
        self._tudo()
        return dict.values(self)

    def copy(self):
        self._tudo()
        return dict(dict.items(self))

    def __eq__(self, o):
        self._tudo()
        return dict.__eq__(self, o)

    def __ne__(self, o):
        self._tudo()
        return dict.__ne__(self, o)

    __hash__ = None

    def __bool__(self):
        return dict.__len__(self) > 0 or bool(self.nomes)

    def __getitem__(self, k):
        self._garantir(k)
        return dict.__getitem__(self, k)

    def get(self, k, d=None):
        self._garantir(k)
        return dict.get(self, k, d)

    def setdefault(self, k, v=None):
        self._garantir(k)
        return super().setdefault(k, v)

    def pop(self, k, *d):
        self._garantir(k)
        return super().pop(k, *d)


def _nomes_depara(ex, banco=()):
    """Nomes do de-para que o gravador relê do banco sob demanda: os em memória no coordenador e (D1) os só no banco."""
    if not isinstance(ex, dict):
        return None
    nomes = list(dict.keys(ex))
    return nomes + sorted(set(banco) - set(nomes))


def _estado_gravador(cm, banco=()):
    """Estado do coordenador que o gravador precisa (ver MATRIZ no docstring do módulo), num `bytes` por onda."""
    attrs, fora = {}, []
    for n, v in list(vars(cm).items()):
        if n in _NAO_ENVIA:
            continue
        if n in _COMPACTAVEIS and isinstance(v, dict):
            v = {k: (_Longe(n, k, len(x)) if isinstance(x, Compacto) else x) for k, x in dict.items(v)}
        try:
            attrs[n] = pickle.dumps(v, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception:  # noqa: BLE001 - função ou objeto do processo: fica o da matriz
            fora.append(n)
    prop = getattr(cm, "prop", None)
    pr = {n: pickle.dumps(getattr(prop, n), protocol=pickle.HIGHEST_PROTOCOL) for n in ("_pend", "_filhos")
          if hasattr(prop, n)}
    ex = getattr(cm, "existente", None)
    novos = [n for n in fora if n not in _AVISADOS]
    if novos:
        _AVISADOS.update(novos)
        print("conector matriz: atributos que ficam os da matriz: %s" % ", ".join(sorted(novos)), file=sys.stderr,
              flush=True)
    return pickle.dumps({"cm": attrs, "prop": pr, "todos": list(vars(cm)), "fora": fora,
                         "existente": _nomes_depara(ex, banco), "grandes": _GRANDES[0]},
                        protocol=pickle.HIGHEST_PROTOCOL)


def _receber_estado(cm, con):
    """No gravador: lê a 1ª mensagem e põe no `cm` herdado da matriz o estado do coordenador; devolve os nomes do
    de-para do coordenador."""
    est = pickle.loads(con.recv_bytes())
    prop = getattr(cm, "prop", None)
    _HERDADO.append((dict(vars(cm)), dict(vars(prop)) if hasattr(prop, "__dict__") else None))
    manter = set(est["cm"]) | set(est["fora"]) | _NAO_ENVIA
    for n in [n for n in vars(cm) if n not in manter and n not in est["todos"]]:
        delattr(cm, n)  # apagado no coordenador depois do começo da carga
    for n, b in est["cm"].items():
        setattr(cm, n, pickle.loads(b))
    for n, b in est["prop"].items():
        setattr(prop, n, pickle.loads(b))
    nomes = est["existente"] or ()
    _GRANDES[0] = frozenset(est.get("grandes") or ())
    _N_GRANDE.clear()
    if est["existente"] is not None:
        cm.existente = _DeParaSobDemanda(nomes, lambda t: cm._carregar_existente(t))
    _rastrear(cm)
    return set(nomes)


def _sincronizar(cm, est, nomes_coord):
    """No gravador reutilizado (K2), depois de devolver a diferença: aplica o que os OUTROS gravadores juntaram desde a
    última sincronização (as operações da junção, sem o de-para) e fica como o gravador que nascesse agora: o de-para
    vira o do nascimento (nomes do coordenador, relidos do banco sob demanda), os caches das tabelas que o coordenador
    liberou saem, e a reserva de ids recomeça (o coordenador recomeça o destino do MAX+1)."""
    _ATIVO[0] = False  # nada aplicado aqui volta ao coordenador
    try:
        somar = frozenset(est["somar"])
        novos = est.get("novos") or {}
        for b in est["ops"]:
            ops = pickle.loads(b)
            if novos:  # o atributo que chega inteiro: as operações dele já estão no valor do coordenador
                ops = [o for o in ops if not (o[0] == "" and o[1] in novos)]
            _juntar(cm, ops, somar)
        for n, b in novos.items():
            setattr(cm, n, pickle.loads(b))
        cm.divididas = est["divididas"]
        livres = set(est["livres"])
        if livres:
            for nome in ("_idx_por_pai", "_origem_pai", "_alt", "_alt_lista"):
                d = getattr(cm, nome, None)
                for kk in [x for x in (d or {}) if isinstance(x, tuple) and x and x[0] in livres]:
                    del d[kk]
        nomes_coord.clear()
        nomes_coord.update(est["existente"])
        _SO_CACHE.clear()
        cm.existente = _DeParaSobDemanda(est["existente"], lambda t: cm._carregar_existente(t))
        cm._prox_id = {}
    finally:
        _ATIVO[0] = True


def _esperar_fim(pid):
    """Fim do gravador: filho da matriz (recolhido por ela), ou deste processo (teste)."""
    try:
        os.waitpid(pid, 0)
        return
    except ChildProcessError:
        pass
    while True:
        try:
            os.kill(pid, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.01)


def _matriz(cm, con, alvo):
    try:
        signal.signal(signal.SIGCHLD, signal.SIG_IGN)  # o gravador terminado é recolhido sozinho
        gc.collect()
        gc.freeze()  # o coletor não percorre (nem copia) o estado herdado, aqui e nos gravadores
        while True:
            try:
                op = con.recv()
            except EOFError:
                break
            if op != "gravador":
                break
            fd = reduction.recv_handle(con)
            pid = os.fork()
            if pid == 0:
                try:
                    con.close()
                    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
                    alvo(cm, Connection(fd))
                finally:
                    os._exit(0)
            os.close(fd)
            con.send(pid)
    finally:
        os._exit(0)


class _Matriz:
    """Processo criado no começo da carga paralela; cria os gravadores por fork do próprio estado pequeno."""

    def __init__(self, cm, alvo=None):
        self.ctl, filho = Pipe()
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid == 0:
            self.ctl.close()
            _matriz(cm, filho, alvo or _gravador)
        filho.close()
        self.pid = pid

    def gravador(self):
        """(canal do coordenador, pid) de um gravador novo."""
        pai, filho = Pipe()
        try:
            self.ctl.send("gravador")
            reduction.send_handle(self.ctl, filho.fileno(), self.pid)
            pid = self.ctl.recv()
        finally:
            filho.close()
        return pai, pid

    def fechar(self):
        try:
            self.ctl.send(None)
        except (OSError, ValueError):
            pass
        self.ctl.close()
        try:
            os.waitpid(self.pid, 0)
        except ChildProcessError:
            pass


# ----- gravador (processo filho) -----
class _Cliente:
    def __init__(self, con):
        self.con, self.n, self.guarda, self.descartar = con, 0, {}, set()

    def pedir(self, op, *a):
        self.n += 1
        self.con.send((self.n, op, a))
        return self.n

    def esperar(self, rid):
        while rid not in self.guarda:
            r, ok, v = self.con.recv()
            if r in self.descartar:
                self.descartar.discard(r)
                continue
            self.guarda[r] = (ok, v)
        ok, v = self.guarda.pop(rid)
        if not ok:
            raise RuntimeError("leitura da origem pelo coordenador: %s" % v)
        return v

    def chamar(self, op, *a):
        return self.esperar(self.pedir(op, *a))


class LeitorRemoto:
    """Mesma interface do Leitor: cada chamada vai ao coordenador; gerador vira fluxo de lotes com um adiantado."""

    def __init__(self, cli):
        self._cli = cli

    def __getattr__(self, nome):
        if nome.startswith("__"):
            raise AttributeError(nome)

        def chamar(*a, **kw):
            v = self._cli.chamar("chamar", nome, a, kw)
            if isinstance(v, tuple) and v[:1] == ("__fluxo__",):
                g = self._fluxo(v[1])
                return (v[3], g) if v[2] else g
            return v
        return chamar

    def _fluxo(self, sid):
        cli = self._cli
        rid, fim = cli.pedir("prox", sid), False
        try:
            while True:
                lote = cli.esperar(rid)
                rid = None
                if lote is None:
                    fim = True
                    return
                rid = cli.pedir("prox", sid)
                yield from lote
        finally:
            if rid is not None:
                if cli.guarda.pop(rid, None) is None:
                    cli.descartar.add(rid)
            if not fim:
                cli.con.send((0, "fechar", (sid,)))


def _resumo_erro(e, tabela):
    """Motivo curto e sem valores de linha: tabela, tipo, código do banco (a mensagem do servidor pode citar valores,
    "Duplicate entry ...") e onde falhou (arquivo e linha)."""
    if isinstance(e, pymysql.err.MySQLError):
        txt = "%s: erro %s do banco de destino" % (type(e).__name__, e.args[0] if e.args else "?")
    else:
        txt = "%s (mensagem omitida: pode citar valor de linha)" % type(e).__name__
    tb = traceback.extract_tb(e.__traceback__)
    if tb:
        txt += " (em %s:%d)" % (os.path.basename(tb[-1].filename), tb[-1].lineno)
    return "tabela %s: %s" % (tabela or "?", txt)


_CACHES_PAI = ("_idx_por_pai", "_origem_pai", "_alt", "_alt_lista")


def _grande(v, lim):
    """D10: o de-para (ou cache) tem `lim` entradas ou mais. O pai por bloco (`depara_bloco.DeParaBloco`) é grande por
    definição e sai sem o `len`, que nele é um COUNT(*) no banco a cada fim de tarefa."""
    from .depara_bloco import DeParaBloco
    return isinstance(v, DeParaBloco) or len(v) >= lim


def _soltar_pos_tarefa(cm, tabela, manter=(), dts=None):
    """D2 (carga-memoria): no gravador, depois de cada tarefa, solta o que só servia a ela. Ensaio 5 (29/11/2026): o
    gravador nascia com o de-para dos pais relido do banco (a TBVLRMEM com ~7 M entradas da TBMATMED e da FCREFUND, ~2,4
    GB) e o guardava até o fim, ocioso ou com outra tabela; os caches da origem inteira dos pais (`_origem_pai`, `_alt`,
    `_idx_por_pai`) idem, e voltavam ao coordenador pela diferença.
    - de-para só LIDO do banco (`_SO_CACHE`) com CONECTOR_ESTADO_MIN entradas ou mais: sai e volta a ser relido sob
      demanda (`_DeParaSobDemanda`: o mesmo conteúdo do banco, que é o que a leitura daria);
    - cache de pai grande (CONECTOR_ESTADO_MIN ou mais): sai (relido da origem se outra tabela precisar); vai ao
      coordenador como `del`;
    - os grupos da tabela agrupada (`_grupos`, refeitos no começo de cada tabela).
    O resultado não muda (só caches e o de-para que o banco já tem); a memória volta ao sistema.
    D8: chamado quando a próxima tarefa do gravador é sabida: `manter` (a tabela dela e os pais que ela lê) fica (a parte
    seguinte da mesma tabela não relê o de-para do pai grande nem os caches da origem); `dts` (os destinos dela): a
    memória da CHECK (`_memo_check`) dos outros destinos sai (None: sai toda)."""
    lim = estado_min()
    manter = frozenset(manter)
    ex = getattr(cm, "existente", None)
    soltos = set()
    if isinstance(ex, _DeParaSobDemanda):
        for t in sorted(_SO_CACHE, key=str):
            v = dict.get(ex, t)
            if t != tabela and t not in manter and v is not None and _grande(v, lim):
                dict.__delitem__(ex, t)
                ex.nomes.add(t)
                soltos.add(t)
    for nome in _CACHES_PAI:
        d = getattr(cm, nome, None)
        if not isinstance(d, dict):
            continue
        for kk in [x for x, v in dict.items(d) if isinstance(x, tuple) and x and x[0] not in manter and (
                x[0] in soltos or (hasattr(v, "__len__") and _grande(v, lim)))]:
            del d[kk]
            soltos.add(kk[0])
    if getattr(cm, "_grupos", None) is not None:
        cm._grupos = None
    getattr(cm, "__dict__", {}).pop("_json_ultimo", None)  # X-5: a lista do último grupo (e o despejo dela)
    memo, n_memo = getattr(cm, "__dict__", {}).get("_memo_check"), 0
    if isinstance(memo, dict):
        for k in [k for k in memo if not (dts is not None and isinstance(k, tuple) and k and k[0] in dts)]:
            v = memo.pop(k)
            n_memo += len(v[1]) if isinstance(v, tuple) and len(v) > 1 and hasattr(v[1], "__len__") else 1
    if soltos or n_memo >= lim:
        memoria.liberar()
    return soltos


def _pais_de(cm):
    """D8: {i: tabelas (índices) cujo de-para a tabela i lê} (os leitores do D1, invertidos); vazio se não dá."""
    try:
        out = {}
        for j, ls in leitores(cm.plano, cm.mapa_exec).items():
            for i in ls:
                out.setdefault(i, set()).add(j)
        return out
    except (AttributeError, KeyError, TypeError):
        return {}


def _gravador(cm, con):
    cli = _Cliente(con)
    _CLI[0] = cli
    tabela = None
    try:
        _ATIVO[0] = True
        nomes_coord = _receber_estado(cm, con)  # estado do coordenador (MATRIZ no docstring do módulo)
        if memoria._DETALHE:
            memoria.marco("gravador nasce")
        from . import carga as _carga
        _carga.EM_GRAVADOR[0] = True  # o gravador dobra só a cauda dele (acima do tamanho herdado)
        _carga.GRAVADOR_BASE_PEND[0] = len(cm.pend)
        cr0 = cm.cr  # a conexão herdada do coordenador nunca é usada nem fechada aqui
        db = cr0.db.decode() if isinstance(cr0.db, bytes) else cr0.db
        cm.cr = pymysql.connect(host=cr0.host, port=cr0.port, user=cr0.user, password=cr0.password,
                                database=db, charset="utf8mb4", autocommit=False, connect_timeout=10)
        with cm.cr.cursor() as c:  # menos trava de intervalo no conector_origem entre gravadores
            c.execute("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED")
        cm.lt = LeitorRemoto(cli)
        cm.progresso = lambda *a: None
        # placar ao vivo (carga.Placar): a diferença de cada commit vai ao coordenador pelo canal, sem resposta
        cm._placar_envio = lambda d: con.send((0, "placar", (d,)))
        # etapa da leitura das pendências anteriores (carga._etapa_leitura): ao coordenador, sem resposta; None volta
        cm._etapa_envio = lambda texto: con.send((0, "etapa", (texto,)))
        cm._prox_id, cm._fila, cm._buf, cm._diario = {}, [], [], []
        cm._agreg = {}  # decisão 65: as linhas agregadas do coordenador nunca são atualizadas por um gravador
        reserva = {}

        def reservar(dt):
            a = reserva.get(dt)
            if not a or a[0] >= a[1]:
                a = reserva[dt] = list(cli.chamar("reservar", dt, RESERVA))
            a[0] += 1
            return a[0] - 1
        cm._reservar = reservar
        _SO_CACHE.clear()
        do_plano = {p["tabela"] for p in cm.plano}
        carregar0, registrar0 = cm._carregar_existente, cm._registrar

        def carregar_existente(tab):
            carregar0(tab)
            if tab in do_plano or tab in nomes_coord:
                _SO_CACHE.add(tab)

        def registrar(tab, *a, **kw):
            _SO_CACHE.discard(tab)
            return registrar0(tab, *a, **kw)
        cm._carregar_existente, cm._registrar = carregar_existente, registrar
        _pre_tocar(cm, frozenset(), tudo_pequeno=True)
        base = _base(cm)
        feito, sujo, pais_de = None, False, None
        while True:
            tarefa = cli.chamar("tabela", feito)
            if tarefa is None:
                if sujo:  # o que só servia à última tarefa não vai ao coordenador na diferença
                    _soltar_pos_tarefa(cm, tabela)
                break
            if tarefa == _SOLTAR:  # D8: vai esperar (memória) ou ficar ocioso: solta tudo da última tarefa e pede de novo
                _soltar_pos_tarefa(cm, tabela)
                feito, sujo = None, False
                continue
            if tarefa == _JUNTAR and sujo:
                _soltar_pos_tarefa(cm, tabela)
                sujo = False
            if tarefa == _JUNTAR:  # K2: a diferença vai ao coordenador e o gravador continua, sincronizado
                for parte in _partir(_delta(cm, base)):
                    con.send((0, "parte", (parte,)))
                _sincronizar(cm, pickle.loads(cli.chamar("juntar")), nomes_coord)
                reserva.clear()
                _carga.GRAVADOR_BASE_PEND[0] = len(cm.pend)
                if hasattr(cm, "_placar_rebase"):  # o que veio dos outros já foi contado pelo canal deles
                    cm._placar_rebase()
                _rastrear(cm)
                _pre_tocar(cm, frozenset(), tudo_pequeno=True)
                base = _base(cm)
                feito = None
                continue
            i = tarefa if isinstance(tarefa, int) else tarefa[0]
            p = cm.plano[i]
            if sujo:  # D8: a próxima é sabida: fica o que ela usa (a mesma tabela e os pais que ela lê)
                if pais_de is None:
                    pais_de = _pais_de(cm)
                _soltar_pos_tarefa(cm, tabela, {p["tabela"]} | {cm.plano[j]["tabela"] for j in pais_de.get(i, ())},
                                   frozenset(p["destinos"]))
                sujo = False
            tabela = p["tabela"]
            ents = [cm._nome_ent(p["tabela"], dt) for dt in p["destinos"]]
            _pre_tocar(cm, frozenset([p["tabela"]] + list(p["destinos"]) + ents))
            if not isinstance(tarefa, int):  # uma parte (faixas contíguas) de tabela dividida
                _, _, _, lo, hi, fx = tarefa
                cm._faixas_so, cm._faixa_lim, cm._faixa_dts = fx, (lo, hi), frozenset(p["destinos"])
                for chave in [("existente", p["tabela"]), ("vistas", p["tabela"])] + [("origem", e) for e in ents]:
                    _FILTRO.setdefault(chave, []).append((lo, hi))
            # X-1: a tabela INTEIRA grande poda o estado durante a tabela, depois de cada commit (`_x1_podar`)
            cm._x1_grande = p if isinstance(tarefa, int) and p["tabela"] in _GRANDES[0] and x1_ligado() else None
            # X-2: onde começam, em `_filho_pai`, os pares desta tabela (o que veio antes fica para o fim)
            cm._x1_fp_ini = dict({k: len(x) for k, x in getattr(cm, "_filho_pai", {}).items()}, _t=p["tabela"])
            try:
                cm._tabela(p)
                cm._commit()
            finally:
                cm._faixas_so, cm._faixa_lim, cm._faixa_dts = None, None, frozenset()
                cm._x1_grande = None
                cm.__dict__.pop("_x1_ult", None)
            if isinstance(tarefa, int):  # tabela inteira: volta compactada pelo canal
                grande = p["tabela"] in _GRANDES[0]
                if grande:  # X-1: a RAM do gravador no fim da tabela grande inteira (stderr do worker)
                    memoria.marco("gravador fim %s: commit" % p["tabela"])
                _compactar_tabela(cm, p)
                _soltar_tabela_grande(cm, p)  # V-1: a grande devolve a memória antes de a tarefa seguinte crescer
                if grande:
                    memoria.marco("gravador fim %s: compactada e solta" % p["tabela"])
            feito, sujo = (tarefa if isinstance(tarefa, int) else (i, tarefa[2])), True
        for parte in _partir(_delta(cm, base)):  # em partes: o coordenador pulsa entre elas (T4)
            con.send((0, "parte", (parte,)))
        con.send((0, "fim", ([],)))
    except _pausa() as e:  # pausa pedida: parou depois de um commit; o estado em memória não volta (a carga para)
        try:
            con.send((0, "pausa", (tabela,)))
        except BaseException:
            pass
    except BaseException as e:
        try:  # o resumo (vai ao motivo_falha) e o FIM da pilha (arquivos e linhas, sem a mensagem, que pode ter valores)
            pilha = "".join(traceback.format_list(traceback.extract_tb(e.__traceback__)[-8:]))
            con.send((0, "erro", (_resumo_erro(e, tabela), pilha)))
        except BaseException:
            pass
    finally:
        os._exit(0)


def _pausa():
    from .carga import PausaPedida
    return PausaPedida


def _placar(cm):
    return getattr(cm, "placar", None)


# ----- coordenador -----
def _enviar(con, msg):
    """H1 (ensaio 7, execução 39: BrokenPipeError na pausa): resposta a um gravador. O que já saiu (parou na pausa
    depois de pedir o próximo lote adiantado, ou terminou) tem o canal fechado: a resposta se perde e a carga segue; o
    que ele deixou no canal ("pausa", "fim" ou "erro") ainda é lido, e o que morreu sem "fim" é falha no `recv`."""
    try:
        con.send(msg)
        return True
    except (OSError, EOFError):  # BrokenPipeError, ConnectionResetError, canal já fechado
        return False


class GravadorFalhou(RuntimeError):
    """Falha de um gravador: a mensagem é o resumo (tabela, tipo, código, arquivo:linha) e `detalhe` o fim da pilha
    do gravador (arquivos, linhas e código, sem a mensagem da exceção)."""

    def __init__(self, pid, resumo, detalhe=""):
        super().__init__("gravador %d falhou: %s" % (pid, resumo))
        self.detalhe = detalhe

def _servir(cm, filhos, fila, ao_feito, somar=frozenset(), agenda=None):
    """Atende os gravadores até todos devolverem o estado: leituras da origem, próxima tarefa, reserva de ids do
    destino da tabela dividida e o resultado. Com `agenda` (fila sem barreira), `filhos` é o dicionário vivo da agenda
    (ela cria gravadores durante o atendimento), a próxima tarefa e o fim de cada gravador vão a ela e `somar` cresce."""
    fluxos, sid = {}, itertools.count(1)
    vivos, prox = (dict(filhos), {}) if agenda is None else (filhos, agenda.prox)
    cont = agenda if agenda is not None else types.SimpleNamespace(seq=0, nasc={})
    pulsar, lidas = getattr(getattr(cm, "progresso", None), "pulsar", None), [0]  # batimento da onda (carga.Batimento), só aqui
    pl, pausados, juntando = _placar(cm), [], set()
    medida_juncao = {}  # X-1: canal do gravador -> medida da junção dele (somada parte a parte)
    # (atributo, chave) compactável juntado: nº da junção (`cont.seq`); chave None: o atributo inteiro trocado. O gravador
    # nascido na junção `cont.nasc[con]` herdou tudo o que foi juntado até ela (na onda: 0, nada juntado antes)
    juntadas = {}
    # tabela dividida: vários gravadores da onda têm a mesma chave (cada um devolve só as suas faixas); fica fora da trava
    div = [-1, set()]

    def da_dividida(k):
        if div[0] != len(somar):  # a agenda acrescenta a tabela dividida quando ela fica pronta
            div[0], div[1] = len(somar), set(somar)
            for p in getattr(cm, "plano", None) or ():
                if isinstance(p, dict) and p.get("tabela") in somar and hasattr(cm, "_nome_ent"):
                    div[1].update(cm._nome_ent(p["tabela"], dt) for dt in p.get("destinos") or ())
        divididas = div[1]
        return k in divididas or (isinstance(k, tuple) and any(e in divididas for e in k if isinstance(e, str)))

    def fechar(con):  # gravador terminado ("fim", "pausa" ou "erro"): o canal fecha já, não só no fim da carga
        try:
            con.close()
        except OSError:
            pass
        if agenda is not None:
            agenda.fechou(con)

    def batida():  # batimento durante a junção: o progresso lê o pedido de pausa da plataforma
        if pulsar is not None:
            pulsar(lidas[0])
    def aplicar(con, ops):  # diferença de um gravador juntada no coordenador (no "fim" e na junção do reutilizado)
        cont.seq += 1
        _somar_diferenca(medida_juncao, con, ops)
        if agenda is not None:
            ops = agenda.sem_depara_grande(ops)
        juntadas.update(((o[1], o[3]), cont.seq) for o in ops if o[0] == "" and o[1] in _COMPACTAVEIS
                        and (o[3] is not None or o[2] == "set") and not da_dividida(o[3]))
        _juntar(cm, ops, somar, entre=batida)
        if agenda is not None:
            agenda.registrar(con, ops)

    def derrubar():
        for p in vivos.values():
            try:  # SIGKILL: o gravador parado na espera de uma leitura não trata SIGTERM e a espera travaria
                os.kill(p, signal.SIGKILL)
                _esperar_fim(p)
            except OSError:
                pass

    def juntou_partes(con):  # H1: a diferença do gravador já entrou parte a parte; a reserva da junção sai
        juntando.discard(con)
        m = medida_juncao.pop(con, None)  # X-1: a junção inteira do gravador (todas as partes)
        if m is not None and m[2] >= JUNCAO_LOG_MIN:
            _log_juncao_grande(cm, m[0], m[1], agenda)
        if agenda is not None:
            agenda.trava.soltar(("juncao", con))
    while vivos:
        if pulsar is not None:
            pulsar(lidas[0])
        if agenda is not None:
            agenda.vigiar()
        for con in wait(list(vivos), 5):  # com tempo: o batimento (e a leitura do pedido de pausa) não para
            pid = vivos[con]
            try:
                rid, op, a = con.recv()
            except (EOFError, OSError):  # morreu sem "fim", "pausa" nem "erro": falha (o resultado dele se perdeu)
                del vivos[con]
                fechar(con)
                derrubar()
                raise GravadorFalhou(pid, "terminou sem devolver o resultado")
            if op == "chamar":
                try:
                    v = getattr(cm.lt, a[0])(*a[1], **a[2])
                    if inspect.isgenerator(v) or (isinstance(v, tuple) and len(v) == 2 and inspect.isgenerator(v[1])):
                        s = next(sid)
                        tem = isinstance(v, tuple)
                        fluxos[s] = v[1] if tem else v
                        v = ("__fluxo__", s, tem, v[0] if tem else None)
                    _enviar(con, (rid, True, v))
                except Exception as e:  # noqa: BLE001 - devolvido ao gravador, que levanta
                    _enviar(con, (rid, False, "%s: %s" % (type(e).__name__, e)))
            elif op == "prox":
                g = fluxos.get(a[0])
                lote = list(itertools.islice(g, LOTE_LINHAS)) if g is not None else []
                lidas[0] += len(lote)
                if not lote:
                    fluxos.pop(a[0], None)
                _enviar(con, (rid, True, lote or None))
            elif op == "fechar":
                g = fluxos.pop(a[0], None)
                if g is not None:
                    g.close()
            elif op == "tabela" and agenda is not None:
                r = agenda.proxima(con, a[0], rid)
                if r is not _OCIOSO:  # ocioso: a resposta vai quando houver tarefa (ou o fim)
                    _enviar(con, (rid, True, r))
            elif op == "juntar" and agenda is not None:  # K2: o gravador reutilizado devolveu a diferença e continua
                juntou_partes(con)  # H1: as partes já foram juntadas ao chegar
                _enviar(con, (rid, True, agenda.sincronizar(con)))
            elif op == "tabela":
                if a[0] is not None:
                    ao_feito(a[0])
                # pausa pedida: nenhuma tarefa nova; o gravador devolve o estado e termina
                prox_t = fila.pop(0) if fila and not (pl is not None and pl.pausa_pedida) else None
                if prox_t is not None and pl is not None:
                    pl.inicio(cm.plano[prox_t if isinstance(prox_t, int) else prox_t[0]]["tabela"])
                _enviar(con, (rid, True, prox_t))
            elif op == "etapa":  # etapa de leitura de um gravador (sem resposta); None: volta à etapa da onda
                from .carga import Batimento
                b = getattr(cm, "progresso", None)
                if isinstance(b, Batimento):
                    b.ultimo = time.monotonic()  # o batimento da onda não a cobre antes do próximo intervalo
                    b.fn(b.frac, b.etapa if a[0] is None else a[0])
            elif op == "placar":  # diferença de um commit do gravador (sem resposta)
                if pl is not None:
                    pl.somar(a[0])
            elif op == "pausa":  # o gravador parou depois de um commit (pedido de pausa)
                del vivos[con]
                try:
                    _esperar_fim(pid)
                except OSError:
                    pass
                pausados.append(a[0] if a else None)
                juntou_partes(con)
                if agenda is not None:
                    agenda.parou(con)
                fechar(con)
            elif op == "reservar":  # bloco de ids do destino: começa no MAX+1 do início da onda, nunca repete
                dt, q = a
                if dt not in prox:
                    with cm.cr.cursor() as c:
                        c.execute("SELECT COALESCE(MAX(id), 0) FROM `%s`" % dt)
                        prox[dt] = int(c.fetchone()[0]) + 1
                _enviar(con, (rid, True, (prox[dt], prox[dt] + q)))
                prox[dt] += q
            elif op == "compacto":
                # conteúdo de um `_Longe` do gravador. O valor servido aqui é o do começo da onda, o mesmo que o
                # gravador teria herdado: as tabelas de uma onda são disjuntas (`ondas`: tabelas ligadas por chave
                # estrangeira ou por estado comum vão a ondas diferentes), e nenhum outro gravador desta onda altera
                # a entrada pedida; a junção só a mudaria se a chave fosse de outra tabela da mesma onda. A trava
                # barata abaixo recusa (o gravador levanta) se a chave, ou o atributo inteiro, já foi juntada nesta
                # onda, em vez de servir um valor diferente do que o gravador herdaria. Exceção: a chave da tabela
                # dividida, que cada gravador da onda filtra pelas suas faixas (`_FILTRO`).
                if max(juntadas.get((a[0], a[1]), 0), juntadas.get((a[0], None), 0)) > cont.nasc.get(con, 0):
                    _enviar(con, (rid, False, "compacto %s[%r] já juntado nesta onda: tabelas da onda não são disjuntas"
                              % (a[0], a[1])))
                else:
                    _enviar(con, (rid, True, getattr(cm, a[0]).get(a[1])))
            elif op == "parte":
                # H1 (ensaio 7: a TBVLRMEM, 6,2 M linhas, levou o coordenador de 4,7 a ~14 GB na junção): cada parte da
                # diferença é juntada ao chegar, não guardada até o "fim" (o estado da tabela ficava duas vezes no
                # coordenador). Equivalente: `_juntar` aplica as operações em ordem, e a soma das partes é a diferença
                # inteira; a tabela só fica concluída (`agenda.juntou`, fila, marca) no "fim"/"juntar"; o gravador que
                # nasce entre duas partes herda as já juntadas (`nasc` = `seq` dele) e recebe as seguintes pelo
                # `diario` (cada parte com o seu `seq`), como o reutilizado (K2)
                if agenda is not None and con not in juntando and agenda.trava.ativa():  # reserva o que o coordenador vai crescer na junção
                    juntando.add(con)
                    # H2-2: o que o gravador cresceu desde que pegou a tarefa (sem o estado herdado no nascimento ou
                    # na sincronização, que o coordenador já tem); sem reserva da tarefa, desde a base
                    rv = agenda.trava.reservas.get(con)
                    agenda.trava.reservar_mb(("juncao", con), os.getpid(), agenda.trava.medir([pid]) - (
                        rv[2] if rv is not None and rv[1] == pid else agenda.trava.base_grav))
                aplicar(con, a[0])
                batida()
            elif op == "fim":
                del vivos[con]
                _esperar_fim(pid)
                aplicar(con, list(a[0] or ()))  # H1: as partes já entraram; o "fim" fecha a junção do gravador
                juntou_partes(con)
                fechar(con)  # antes da junção da agenda (ela cria gravadores novos)
                if agenda is not None:
                    agenda.juntou(con)
            elif op == "erro":
                del vivos[con]
                fechar(con)
                try:
                    _esperar_fim(pid)
                except OSError:
                    pass
                derrubar()
                raise GravadorFalhou(pid, a[0], a[1] if len(a) > 1 else "")
    for g in fluxos.values():
        g.close()
    return pausados


def _parar_na_pausa(cm, k, completas):
    """Pausa no fim (ou no meio) de uma onda paralela: tudo já commitado; as tabelas que os gravadores terminaram
    ficam marcadas (base da continuação), a do meio fica sem marca (o hash pula o que já entrou). Levanta a pausa."""
    from . import continuar
    from .carga import PausaPedida
    cm._parando = True
    if completas and isinstance(getattr(cm, "cr", None), pymysql.connections.Connection) and \
            not getattr(cm, "_sem_marca", False):
        try:
            continuar.marcar(cm, [cm.plano[i]["tabela"] for i in sorted(completas)], k)
        except pymysql.err.ProgrammingError as e:
            if not (e.args and e.args[0] == 1146):
                raise
    raise PausaPedida()


# X-1 (ensaio pc17: o coordenador foi de 1,5 a 11,8 GB ao juntar a PREVOLPACTMP, 7,5 M linhas, chave de 4 colunas,
# sem que o de-para, as vistas, a origem ou as pendências medidas crescessem): a diferença com JUNCAO_LOG_MIN entradas
# ou mais vai ao log da execução por atributo (só nomes do código e contagens), com a RAM antes e depois e o diário
JUNCAO_LOG_MIN = 1000000


def _somar_diferenca(medida, con, ops):
    """Soma a parte da diferença na medida da junção do gravador `con`: [por atributo, RAM antes da 1a parte, total].
    A diferença chega em partes de até PARTE_JUNCAO elementos: o limiar vale para a junção inteira (`juntou_partes`)."""
    m = medida.get(con)
    if m is None:
        m = medida[con] = [{}, memoria.medir(), 0]
    for k, v in _tamanho_diferenca(ops, 0).items():
        a = m[0].setdefault(k, [0, 0])
        a[0] += v[0]
        a[1] += v[1]
        m[2] += v[1]


def _tamanho_diferenca(ops, minimo=None):
    """{atributo: [operações, entradas]} da diferença, ou {} abaixo de `minimo` (JUNCAO_LOG_MIN) entradas."""
    minimo = JUNCAO_LOG_MIN if minimo is None else minimo
    por, total = {}, 0
    for o in ops:
        try:
            x = o[4]
            n = int(x.n) if isinstance(x, Compacto) else int(x) if isinstance(x, _NoBanco) else (
                len(x) if isinstance(x, (dict, set, list, tuple, frozenset)) else 1)
        except Exception:  # noqa: BLE001 - só medida
            n = 1
        a = por.setdefault(("%s.%s" % (o[0], o[1])) if o[0] else str(o[1]), [0, 0])
        a[0] += 1
        a[1] += n
        total += n
    return por if total >= minimo else {}


def _log_juncao_grande(cm, por_attr, antes, agenda):
    try:
        depois = memoria.medir()
        top = sorted(por_attr.items(), key=lambda kv: -kv[1][1])[:8]
        diario = sum(len(b) for _, _, b in getattr(agenda, "diario", ())) if agenda is not None else 0
        _linha_log(cm, "memoria juncao: rss %s -> %s MB, diario %.0f MB, por atributo %s" % (
            (antes or {}).get("rss_mb"), depois.get("rss_mb"), diario / 2 ** 20,
            json.dumps({k: v for k, v in top}, sort_keys=True)))
    except Exception:  # noqa: BLE001 - o log nunca derruba a carga
        pass


def _linha_log(cm, texto):
    """L1: uma linha no log da execução (o do painel do motor, o mesmo do `_tempo_preparo` do carga_mapa); sem
    painel, nada. O log nunca derruba a carga. Só nomes e segundos."""
    lg = getattr(getattr(getattr(cm, "placar", None), "ao_evento", None), "__self__", None)
    lg = getattr(lg, "log", None)
    if lg is not None and hasattr(lg, "linha"):
        try:
            lg.linha(texto)
        except Exception:  # noqa: BLE001
            pass


def carregar(cm, contagens):
    """Executa as tabelas do plano (cm.plano). Com um gravador (ou leitor/conexão que não sejam os reais), a ordem do
    plano num processo só, como antes."""
    from .leitor import Leitor
    n = gravadores()
    total = len(cm.plano)
    pular = getattr(cm, "pular", frozenset())
    refs = {}
    pl = _placar(cm)
    if pl is not None and hasattr(cm, "_placar_rebase"):
        cm._placar_rebase()  # o refeito das puladas (continuação) não é linha processada nesta execução
    if n <= 1 or not isinstance(cm.lt, Leitor) or not isinstance(cm.cr, pymysql.connections.Connection):
        ondas(cm.plano, cm.mapa_exec, None, refs)
        uso = ultimo_uso(total, refs, list(range(total)))
        for i, p in enumerate(cm.plano):
            if p["tabela"] in pular:  # continuação: concluída pela execução interrompida
                continue
            if pl is not None:
                pl.onda, pl.ondas = i + 1, total
                pl.inicio(p["tabela"])
            cm.progresso(i / total, "carregando %s" % p["destinos"][0])
            cm._tabela(p)
            _fim_onda(cm, i, [i], uso, log=isinstance(cm.lt, Leitor))
            if pl is not None:
                pl.fim(p["tabela"])
                if pl.pausa_pedida:  # fim da tabela, commitada e marcada: ponto seguro
                    _parar_na_pausa(cm, i, ())
        return
    # MATRIZ: antes de qualquer de-para grande da carga paralela; os gravadores nascem dela, não deste processo. M1
    # (carga-unica): antes do fork, o que o preparo soltou volta ao sistema (a matriz e os gravadores herdam o RSS)
    t0 = time.monotonic()
    memoria.liberar()
    memoria.marco("fila comeca (coordenador, antes da matriz)")
    _GRANDES[0] = frozenset()  # U-b: a da carga anterior no mesmo processo nunca vale (a `_Agenda` refaz)
    mz = _Matriz(cm)
    try:
        t1 = time.monotonic()
        conflitos = None if modo_ondas() or precedencia() else {}
        fb = fks_banco(cm.cr)
        t2 = time.monotonic()
        ws = ondas(cm.plano, cm.mapa_exec, fb, refs, conflitos)
        _linha_log(cm, "preparo da fila: matriz %.1f s, fks_banco %.1f s, ondas %.1f s"
                   % (t1 - t0, t2 - t1, time.monotonic() - t2))
        if not modo_ondas():
            _carregar_fila(cm, contagens, mz, n, refs, ws, pular, conflitos)
            return
        feitos = [sum(1 for p in cm.plano if p["tabela"] in pular)]
        pos = [0] * total
        for k, onda in enumerate(ws):
            for i in onda:
                pos[i] = k
        uso = ultimo_uso(total, refs, pos)

        partes_feitas, completas = {}, set()

        def ao_feito(f):
            i = f if isinstance(f, int) else f[0]
            feitos[0] += 1 if isinstance(f, int) else 1 / f[1]
            if not isinstance(f, int):
                partes_feitas[i] = partes_feitas.get(i, 0) + 1
            if isinstance(f, int) or partes_feitas[i] >= f[1]:
                completas.add(i)
                if pl is not None:
                    pl.fim(cm.plano[i]["tabela"])
            cm.progresso(feitos[0] / total, "carregando %s (onda %d de %d)" % (cm.plano[i]["destinos"][0], k + 1,
                                                                                 len(ws)))
        cm.divididas = getattr(cm, "divididas", {})
        for k, onda in enumerate(ws):
            onda = [i for i in onda if cm.plano[i]["tabela"] not in pular]
            if not onda:
                continue
            # de-para da onda e das tabelas ligadas a ela no coordenador: os gravadores (da matriz) recebem só os nomes e
            # releem do banco no 1º acesso; o que só leram não volta (`_SO_CACHE`), porque o coordenador já tem
            for t in sorted({cm.plano[j]["tabela"] for i in onda for j in [i] + sorted(refs.get(i, ()))}):
                if t not in cm.existente:
                    cm._carregar_existente(t)
            tarefas = []  # (linhas estimadas, posição no plano, tarefa: índice ou (índice, parte, partes, lo, hi, faixas))
            for i in onda:
                p, est = cm.plano[i], int(contagens.get(cm.plano[i]["tabela"], 0) or 0)
                fx = cm._faixas_divisao(p) if divisivel(cm, p, contagens) else []
                q = min(n, len(fx))
                if q > 1:
                    partes = [fx[j * len(fx) // q:(j + 1) * len(fx) // q] for j in range(q)]
                    for j, pt in enumerate(partes):
                        lo, hi = (None if j == 0 else pt[0][0]), (None if j == q - 1 else partes[j + 1][0][0])
                        tarefas.append((est / q, i, j, (i, j, q, lo, hi, pt)))
                    cm.divididas[p["tabela"]] = q
                else:
                    tarefas.append((est, i, 0, i))
            if pl is not None:
                pl.onda, pl.ondas = k + 1, len(ws)
            if len(tarefas) == 1:
                p = cm.plano[onda[0]]
                if pl is not None:
                    pl.inicio(p["tabela"])
                cm.progresso(feitos[0] / total, "carregando %s (onda %d de %d)" % (p["destinos"][0], k + 1, len(ws)))
                cm._tabela(p)
                feitos[0] += 1
                _fim_onda(cm, k, onda, uso)
                if pl is not None:
                    pl.fim(p["tabela"])
                    if pl.pausa_pedida:  # fim da onda, commitada e marcada
                        _parar_na_pausa(cm, k, ())
                continue
            cm._commit()  # o que a onda anterior gravou fica visível aos gravadores
            _rastrear(cm)
            fila = [x[3] for x in sorted(tarefas, key=lambda x: (-x[0], x[1], x[2]))]
            somar = frozenset(cm.plano[x[0]]["tabela"] for x in fila if not isinstance(x, int))
            cm.progresso(feitos[0] / total, "carregando %d tabelas em paralelo (onda %d de %d)" % (len(onda), k + 1,
                                                                                                   len(ws)))
            filhos = {}
            try:
                estado = _estado_gravador(cm)
                for _ in range(min(n, len(fila))):
                    pai, pid = mz.gravador()
                    filhos[pai] = pid
                    pai.send_bytes(estado)
                del estado
                completas.clear()
                pausados = _servir(cm, filhos, fila, ao_feito, somar)
            except BaseException:
                # qualquer saída com erro (gravador morto sem "erro", falha no coordenador): nenhum gravador fica vivo
                # gravando no cliente depois da execução marcada como falha, nem como zumbi
                for pid in filhos.values():
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except OSError:
                        pass
                    try:
                        _esperar_fim(pid)
                    except OSError:
                        pass
                raise
            finally:
                for con in filhos:
                    con.close()
            if pl is not None:
                if pausados or pl.pausa_pedida and len(completas) < len(onda):
                    _parar_na_pausa(cm, k, completas)  # no meio da onda: marca só as tabelas terminadas
                cm._placar_rebase()  # o estado juntado dos gravadores já foi contado pelo canal
                if pl.pausa_pedida:  # onda inteira terminada: o commit e a marca seguem; a pausa vem depois deles
                    cm._parando = True
            cm._commit()
            _fim_onda(cm, k, onda, uso)
            if pl is not None and pl.pausa_pedida:  # fim da onda: commitada e marcada
                _parar_na_pausa(cm, k, ())
    finally:
        mz.fechar()


# ----- trava de memória (D2, carga-memoria) -----
def memoria_limite_mb():
    """CONECTOR_MEMORIA_LIMITE_MB (padrão 16384; 0 desliga a trava)."""
    try:
        return max(0, int(os.environ.get("CONECTOR_MEMORIA_LIMITE_MB") or 16384))
    except ValueError:
        return 16384


def ocioso_s():
    """E1: segundos parado até o gravador ocioso terminar (CONECTOR_GRAVADOR_OCIOSO_S, padrão 30; negativo: nunca)."""
    return _num_env("CONECTOR_GRAVADOR_OCIOSO_S", 30)


def _num_env(nome, padrao):
    try:
        return float(os.environ.get(nome) or padrao)
    except ValueError:
        return padrao


def _privado_mb(pid):
    """Memória privada do processo (Private_Clean + Private_Dirty de smaps_rollup), em MB; 0 se não dá para ler."""
    try:
        with open("/proc/%d/smaps_rollup" % pid) as f:
            kb = 0
            for ln in f:
                if ln.startswith(("Private_Clean:", "Private_Dirty:")):
                    kb += int(ln.split()[1])
        return kb / 1024
    except (OSError, ValueError, IndexError):
        return 0


class Trava:
    """Projeção da memória da carga para o `pegar` (D2). Ensaio 5 (29/11/2026): os gravadores pegavam a maior pronta
    sem olhar a memória, e a projeção juntava PREVOLPAC, PRASSINAT_DOC_PRCHKGERAL e outras com a TBCABTRILHA em curso
    (58 a 77 GB, acima dos 48 GiB do contêiner com a troca). Projeção = memória privada atual do coordenador e dos
    gravadores vivos + linhas estimadas da tarefa x CONECTOR_MEMORIA_KB_LINHA (padrão 0,5 KB: 0,32 a 0,5 medidos no
    ensaio 5); cabe se não passa de CONECTOR_MEMORIA_LIMITE_MB menos CONECTOR_MEMORIA_FOLGA_MB (padrão 1024). Gravador
    novo: + CONECTOR_MEMORIA_GRAVADOR_MB (padrão 2048, a base medida de 1,6 a 2,3 GB)."""

    def __init__(self, pids, limite=None, medir=None):
        self.limite = memoria_limite_mb() if limite is None else limite
        self.folga = _num_env("CONECTOR_MEMORIA_FOLGA_MB", 1024)
        self.kb = _num_env("CONECTOR_MEMORIA_KB_LINHA", 0.5)
        # D5: bytes por entrada do de-para de um pai relido do banco pelo gravador; D8: 343 a 368 B medidos (padrão 360)
        self.b_depara = _num_env("CONECTOR_MEMORIA_B_DEPARA", 360)
        self.base_grav = _num_env("CONECTOR_MEMORIA_GRAVADOR_MB", 2048)
        # H1 (ensaio 7): o gravador nasce com o estado do coordenador (um nasceu com 3,4 GB com o coordenador em 4,7 GB:
        # 0,72); a base do nascimento acompanha o coordenador (CONECTOR_MEMORIA_GRAVADOR_FRAC, padrão 0,75), com o
        # piso de CONECTOR_MEMORIA_GRAVADOR_MB
        self.frac_grav = _num_env("CONECTOR_MEMORIA_GRAVADOR_FRAC", 0.75)
        self.pids, self.medir = pids, medir or (lambda ps: sum(_privado_mb(p) for p in ps))
        self.espera = 0  # vezes em que um gravador esperou por memória
        # D8: tarefa em curso -> (projeção em MB, pid do gravador, privado dele ao pegar): o que ela ainda vai crescer
        # entra na projeção (G2 não mede antes de G1 crescer e pega outra por cima)
        self.reservas = {}

    def ativa(self):
        return self.limite > 0

    def atual(self):
        return self.medir([os.getpid()] + list(self.pids()))

    def base(self):
        """H1: MB com que um gravador nasce: a fração do privado do coordenador, com o piso fixo."""
        return max(self.base_grav, self.frac_grav * self.medir([os.getpid()]))

    def livre(self):
        """D8: limite - folga - privado de agora - o que as tarefas em curso ainda vão crescer (max(0, projeção - já
        crescido desde o pegar))."""
        vivos = set(self.pids()) | {os.getpid()}
        # H1 (revisão H2-1): somada POR PROCESSO. Várias reservas no mesmo pid (as junções simultâneas no coordenador;
        # a base e a tarefa do gravador) descontavam cada uma o crescimento inteiro dele, e a junção A consumia a
        # reserva da B. Por pid: o total reservado menos o que ele cresceu desde a reserva mais antiga (para a base e a
        # tarefa do gravador, o mesmo valor de antes, que as encadeava pela base).
        por = {}
        for pj, pid, b in self.reservas.values():
            if pid in vivos:
                t, b0 = por.get(pid, (0.0, b))
                por[pid] = (t + pj, min(b0, b))
        falta = sum(max(0.0, t - max(0.0, self.medir([pid]) - b0)) for pid, (t, b0) in por.items())
        return self.limite - self.folga - self.atual() - falta

    def reservar(self, chave, pid, est, pais_mb=0):
        """D8: guarda a projeção da tarefa pegada pelo gravador `pid` até ela terminar (`soltar`)."""
        if self.ativa() and pid is not None:
            b, nb = self.medir([pid]), self.reservas.get(("base", chave))
            if nb is not None and nb[1] == pid:  # H1: o que ele cresce primeiro é a base (já reservada), depois a tarefa
                b = max(b, nb[2] + nb[0])
            self.reservas[chave] = (self.mb(est, pais_mb), pid, b)

    def reservar_mb(self, chave, pid, mb):
        """H1: projeção em MB do processo `pid` até `soltar` (o que ele já cresceu desde agora sai dela)."""
        if self.ativa() and pid is not None and mb > 0:
            self.reservas[chave] = (float(mb), pid, self.medir([pid]))

    def nascer(self, chave, pid):
        """H1: o gravador que nasce é medido pequeno (o estado chega depois): a base dele (CONECTOR_MEMORIA_GRAVADOR_MB)
        fica reservada até ele crescer (ensaio 7: um gravador nasceu e chegou a 3,4 GB enquanto a trava não o via)."""
        self.reservar_mb(("base", chave), pid, self.base())

    def soltar(self, chave, tudo=False):
        self._soltar_uma(chave)
        if tudo:  # o gravador terminou: a base e a junção dele saem (o que cresceu já está medido)
            self._soltar_uma(("base", chave))
            self._soltar_uma(("juncao", chave))

    def _soltar_uma(self, chave):
        """H1 (revisão H2-1): a reserva que sai leva o que o processo cresceu por ela; as outras do mesmo pid passam a
        medir o crescimento só dali em diante (a junção A que terminou não cobre a falta da B)."""
        r = self.reservas.pop(chave, None)
        if r is None:
            return
        pj, pid, b = r
        outras = [k for k, v in self.reservas.items() if v[1] == pid]
        if not outras:
            return
        gasto = min(pj, max(0.0, self.medir([pid]) - b))
        for k in outras:
            pj2, _, b2 = self.reservas[k]
            self.reservas[k] = (pj2, pid, b2 + gasto)

    def mb(self, est, pais_mb=0):
        return (est or 0) * self.kb / 1024 + (pais_mb or 0)

    def depara_mb(self, linhas):
        """D5: MB do de-para de pais com `linhas` entradas, relido do banco pelo gravador na 1ª consulta."""
        return (linhas or 0) * self.b_depara / 1048576

    def cabe(self):
        """Função (linhas estimadas da tarefa, MB do de-para dos pais que ela relê -> cabe) com a medida de agora; None
        com a trava desligada."""
        if not self.ativa():
            return None
        livre = self.livre()
        return lambda est, pais_mb=0: self.mb(est, pais_mb) <= livre

    def novos(self, q, menor_est=0, menor_pais_mb=0):
        """Quantos dos `q` gravadores novos cabem (cada um com a base e a menor tarefa pronta, com o de-para dos pais)."""
        if not self.ativa():
            return q
        livre = self.livre()
        um = self.base() + self.mb(menor_est, menor_pais_mb)
        return max(0, min(q, int(livre // um))) if um > 0 else q


# ----- fila sem barreira de onda (carga-velocidade W2) -----
# ----- freio de memória (B1, plano antifrágil da carga) -----
def ler_cgroup_mib(raiz="/sys/fs/cgroup"):
    """B1: memória do contêiner em MiB, lida por dentro (cgroup v2): memory.current + memory.swap.current (a troca
    conta, como na trava-memoria.sh de fora; sem o arquivo da troca, só a memória). None se ilegível."""
    # B1 (revisão): o `memory.current` inclui o cache de disco do kernel (os despejos em /tmp da X-1 o enchem, e ele só
    # é solto perto do limite do contêiner): o freio ficaria preso acionado. Conta só a memória anônima dos processos
    # (`anon` do memory.stat, como o docker stats desconta o cache); sem memory.stat, o current de antes.
    b = None
    try:
        with open(os.path.join(raiz, "memory.stat")) as f:
            for linha in f:
                k, _, v = linha.partition(" ")
                if k == "anon":
                    b = int(v)
                    break
    except (OSError, ValueError):
        b = None
    if b is None:
        try:
            with open(os.path.join(raiz, "memory.current")) as f:
                b = int(f.read().split()[0])
        except (OSError, ValueError, IndexError):
            return None
    try:
        with open(os.path.join(raiz, "memory.swap.current")) as f:
            b += int(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        pass
    return b / 1048576.0


class Freio:
    """B1: antes de abrir tabela nova (ou parte) e antes de nascer gravador, o coordenador lê a memória do contêiner
    (`ler`, padrão `ler_cgroup_mib`). Acima de CONECTOR_FREIO_MIB (padrão 17408 = 17 GiB; 0 desliga) fica FREADO e
    não abre nada novo até descer abaixo de CONECTOR_FREIO_BAIXO_MIB (padrão o alto menos 1 GiB: histerese); os
    gravadores em curso continuam. Quem decide o "nada em curso" é a agenda: sem nada em curso, abre mesmo acima (a
    carga nunca trava). Sem cgroup legível, fica desligado (e diz no log). `total_s`: tempo freado, para o resumo."""

    def __init__(self, ler=None, alto=None, baixo=None, log=None, relogio=time.monotonic):
        self.ler, self.log, self.relogio = ler or ler_cgroup_mib, log or (lambda texto: None), relogio
        self.alto = _num_env("CONECTOR_FREIO_MIB", 17408.0) if alto is None else float(alto)
        b = _num_env("CONECTOR_FREIO_BAIXO_MIB", self.alto - 1024.0) if baixo is None else float(baixo)
        self.baixo = min(b, self.alto)
        self.freado, self.desde, self.acumulado, self.vezes, self.acima = False, None, 0.0, 0, 0
        self.solto = False  # liberou desde a última vez que a agenda acordou quem esperava
        mb = self.ler() if self.alto > 0 else None
        self.ligado = mb is not None
        if self.alto <= 0:
            self.log("freio de memória: desligado (CONECTOR_FREIO_MIB=0)")
        elif not self.ligado:
            self.log("freio de memória: desligado (cgroup do contêiner ilegível)")
        else:
            self.log("freio de memória: ligado (freia acima de %.0f MiB, solta abaixo de %.0f MiB; agora %.0f MiB)"
                     % (self.alto, self.baixo, mb))

    def frear(self):
        """True enquanto não se deve abrir nada novo (lê a memória e aplica a histerese)."""
        if not self.ligado:
            return False
        mb = self.ler()
        if mb is None:  # leitura falhou no meio: mantém o estado (a próxima leitura decide)
            return self.freado
        agora = self.relogio()
        if self.freado and mb < self.baixo:
            self.acumulado += agora - self.desde
            self.freado, self.desde, self.solto = False, None, True
            self.log("freio de memória: liberado (%.0f MiB)" % mb)
        elif not self.freado and mb > self.alto:
            self.freado, self.desde = True, agora
            self.vezes += 1
            self.log("freio de memória: aguardando (%.0f MiB)" % mb)
        return self.freado

    def total_s(self):
        return self.acumulado + (self.relogio() - self.desde if self.freado and self.desde is not None else 0.0)

    def resumo(self):
        return {"ligado": self.ligado, "limite_mib": self.alto, "solta_mib": self.baixo, "vezes": self.vezes,
                "freado_s": round(self.total_s(), 1), "abertas_acima_sem_nada_em_curso": self.acima}


def modo_ondas():
    """CONECTOR_ONDAS=1: a barreira de onda antiga (comparação); senão a fila por dependência."""
    return os.environ.get("CONECTOR_ONDAS") == "1"


def caminho_critico(suc, pesos, total):
    """V1: {i: peso de i + a maior cadeia de pesos entre as que dependem de i (`suc`)}. As dependentes vêm depois no
    plano (`refs` só liga a tabelas anteriores), por isso basta percorrer do fim para o começo; uma ligação fora dessa
    ordem (não esperada) não quebra nada, só conta com o valor que a dependente já tem."""
    prio = {}
    for i in range(total - 1, -1, -1):
        prio[i] = float(pesos.get(i, 0) or 0) + max((prio.get(s, 0.0) for s in suc.get(i, ())), default=0.0)
    return prio


def fila_critico():
    """V1: CONECTOR_FILA_CRITICO=0 volta à ordem da maior pronta (comparação)."""
    return os.environ.get("CONECTOR_FILA_CRITICO", "1") != "0"


def ritmo_padrao():
    """V1: linhas/s de uma tabela sem ritmo medido (`cm.ritmos`), para o peso em segundos (padrão 1000)."""
    return max(1.0, _num_env("CONECTOR_RITMO_PADRAO", 1000.0))


def pesos_fila(plano, contagens, ritmos=None):
    """V1: o peso de cada tabela do plano em segundos estimados: linhas da origem / ritmo (o medido em `ritmos`
    {tabela: linhas/s}, quando houver; senão o padrão)."""
    rp, ritmos = ritmo_padrao(), ritmos or {}
    return {i: int(contagens.get(p["tabela"], 0) or 0) / max(1.0, float(ritmos.get(p["tabela"]) or rp))
            for i, p in enumerate(plano)}


class _Fila:
    """Estado puro do escalonamento por dependência (sem processos; testado com grafo sintético).
    `refs` ({i: tabelas ligadas a i antes no plano}, de `ondas`) é o grafo; `partes_de(i)` devolve as tarefas da
    tabela i quando ela fica pronta: [(linhas estimadas, chave (i, parte), tarefa)]. Uma tabela fica PRONTA quando todas
    as de `refs[i]` estão concluídas e JUNTADAS (`juntar`); relatada (`relatar`) não basta: o estado dela ainda está no
    gravador. `pegar` dá a maior pronta livre (empate: ordem do plano e da parte, como a fila da onda).

    K1 (exclusão em vez de precedência):
    - `conflitos` ({i: {j}}, de `ondas`): i e j nunca correm ao mesmo tempo (trava do InnoDB), em qualquer ordem;
      `pegar` recusa a tarefa cujo conflito tem parte pegada e ainda não relatada (relatada = commitada, sem trava).
    - `grupo` ({i: destino}, só as pequenas e inteiras): o gravador que terminou i segue (`seguir`) com a próxima pequena
      do mesmo destino ligada a i, sem devolver o estado, quando tudo de que ela depende já estava juntado no nascimento
      dele ou foi feito por ele mesmo. É a ordem do plano no mesmo processo (a carga em série): mesmos ids, mesmo
      de-para; paga o custo fixo do gravador uma vez para N tabelas pequenas do mesmo destino.

    V1 (caminho crítico, ensaio 12: em 69% do tempo havia uma tabela só em curso e 5 gravadores parados): com `pesos`
    ({i: trabalho estimado da tabela i}), `pegar` dá primeiro a pronta com a MAIOR CADEIA DE TRABALHO RESTANTE (`prio`:
    o peso dela mais a maior cadeia entre as que dependem dela, `caminho_critico`); a tabela grande cujas filhas estão no
    caminho crítico começa o mais cedo possível. Só a ordem muda: a precedência (`refs`), a exclusão (`conflitos`) e a
    memória (`cabe`) ficam como estavam. Sem `pesos` (CONECTOR_FILA_CRITICO=0), a maior pronta, como antes."""

    def __init__(self, refs, total, puladas, partes_de, conflitos=None, grupo=None, pesos=None):
        self.total, self.partes_de = total, partes_de
        self.conf = {j: set(x) for j, x in (conflitos or {}).items() if x}
        self.grupo = dict(grupo or {})
        self.em_curso = {}  # tabela -> partes pegadas e ainda não relatadas
        self.refs = {j: set(refs.get(j, ())) for j in range(total)}
        self.suc = {j: set() for j in range(total)}
        for j, ds in self.refs.items():
            for d in ds:
                self.suc[d].add(j)
        self.feitas = set(puladas)  # concluídas e juntadas (ou concluídas pela execução interrompida)
        self.preparadas, self.relatadas, self.juntas, self.nparte, self.tarefa = set(), {}, {}, {}, {}
        self.livres = set()  # chaves das tarefas prontas que nenhum gravador pegou
        self.prio = caminho_critico(self.suc, pesos, total) if pesos else {}  # V1
        self.preparar(j for j in range(total) if j not in self.feitas and self.refs[j] <= self.feitas)

    def preparar(self, novas):
        for i in sorted(set(novas)):
            if i in self.preparadas or i in self.feitas:
                continue
            self.preparadas.add(i)
            ps = list(self.partes_de(i))
            self.nparte[i] = len(ps)
            for est, ch, t in ps:
                self.tarefa[ch] = (est, t)
                self.livres.add(ch)

    def bloqueada(self, i):
        """Alguma tabela em conflito com i está correndo (parte pegada e não relatada)."""
        return any(k in self.em_curso for k in self.conf.get(i, ()))

    def pegaveis(self, elegiveis=None):
        cs = self.livres if elegiveis is None else self.livres & elegiveis
        return {c for c in cs if not self.bloqueada(c[0])} if self.conf else set(cs)

    def pegar(self, elegiveis=None, cabe=None, pais_mb=None, ocupado=False):
        """A maior pronta livre. D2 (trava de memória): com `cabe(linhas estimadas)`, só a que cabe na memória (a maior
        que cabe); nenhuma cabendo, espera (None) enquanto outra corre (ela termina e solta memória); com nada correndo,
        a maior (a carga nunca para por memória). D5: `pais_mb(i)`, o de-para dos pais que a tarefa da tabela i relê do
        banco, soma à estimativa. D8: `ocupado` (gravador que terminou e ainda não soltou a memória) conta como correndo."""
        cs = self.pegaveis(elegiveis)
        if not cs:
            return None
        if cabe is not None:
            ok = {c for c in cs if (cabe(self.tarefa[c][0]) if pais_mb is None else cabe(self.tarefa[c][0], pais_mb(c[0])))}
            if ok:
                cs = ok
            elif self.em_curso or ocupado:
                self.esperou_memoria = getattr(self, "esperou_memoria", 0) + 1
                return None
        ch = min(cs, key=lambda c: (-self.prio.get(c[0], 0), -self.tarefa[c][0], c))  # V1: caminho crítico, maior
        self.livres.discard(ch)
        self.em_curso[ch[0]] = self.em_curso.get(ch[0], 0) + 1
        return ch, self.tarefa[ch][1]

    def seguir(self, i, base, feitas_aqui):
        """Próxima pequena do mesmo destino de i (já relatada pelo gravador) que o mesmo gravador pode fazer sem devolver
        o estado: ligada depois de i, ainda não preparada, sem conflito correndo, e com tudo de que depende em `base`
        (juntadas no nascimento do gravador) ou em `feitas_aqui` (relatadas por ele). Devolve a tabela ou None."""
        g = self.grupo.get(i)
        if g is None:
            return None
        ok = set(base) | set(feitas_aqui)
        for s in sorted(self.suc[i]):
            if self.grupo.get(s) != g or s in self.preparadas or s in self.feitas:
                continue
            if self.refs[s] <= ok and not self.bloqueada(s):
                self.preparadas.add(s)
                self.nparte[s] = 1
                self.tarefa[(s, 0)] = (0, s)
                self.em_curso[s] = 1
                return s
        return None

    def relatar(self, i):
        """Parte (ou tabela) i terminada e commitada pelo gravador; True quando todas as partes terminaram."""
        self.relatadas[i] = self.relatadas.get(i, 0) + 1
        if i in self.em_curso:
            self.em_curso[i] -= 1
            if self.em_curso[i] <= 0:
                del self.em_curso[i]
        return self.relatadas[i] == self.nparte[i]

    def espera(self, i):
        """Há tabela ligada a i depois dela ainda não concluída (o gravador deve devolver o estado já)."""
        return any(s not in self.feitas for s in self.suc[i])

    def juntar(self, feitas):
        """Partes juntadas no coordenador (uma entrada por parte): (tabelas concluídas agora, tabelas que ficaram
        prontas). A agenda faz o fim da tabela e depois `preparar` as prontas."""
        concl = []
        for i in feitas:
            self.juntas[i] = self.juntas.get(i, 0) + 1
            if self.juntas[i] == self.nparte[i]:
                self.feitas.add(i)
                concl.append(i)
        novas = sorted({s for i in concl for s in self.suc[i]
                        if s not in self.preparadas and s not in self.feitas and self.refs[s] <= self.feitas})
        return concl, novas

    def livre(self, j):
        """O de-para da tabela j já não é usado: ela e todas as ligadas a ela (antes e depois) concluídas."""
        return j in self.feitas and self.refs[j] <= self.feitas and self.suc[j] <= self.feitas

    def acabou(self):
        return len(self.feitas) >= self.total


class _Agenda:
    """Coordenador da fila sem barreira: cria os gravadores (da matriz) com o estado atual, dá a próxima tarefa, junta
    e faz o fim de cada tabela concluída (`_fim_onda` por tabela).

    K2 (gravador reutilizado): o gravador que devolveria o estado (filho esperando, ou sem tarefa) recebe `_JUNTAR`,
    manda a diferença, que o coordenador junta (`sincronizar`), e recebe só o que os outros juntaram desde a última
    sincronização dele (`diario`, sem o de-para, relido do banco sob demanda); segue pegando tarefas. Sem tarefa e sem
    nada a devolver, fica ocioso até `distribuir` (acordado antes de nascer outro) ou o fim.
    E1 (gravador ocioso): parado (ocioso ou esperando memória) há CONECTOR_GRAVADOR_OCIOSO_S segundos ou mais (padrão
    30; negativo desliga), já sincronizado (nada a devolver além da diferença pendente), ele termina e devolve a memória
    ao sistema (~1,85 GB cada na projeção); a vaga volta a `lancar`, que faz nascer outro da matriz quando houver tarefa
    que caiba. Histerese: o tempo parado e pelo menos um gravador vivo fica (o que cede a maior sem nada correndo).
    Termina também no fim, na pausa ou no erro. CONECTOR_GRAVADOR_POR_TABELA=1 volta ao anterior (um gravador novo a
    cada devolução)."""

    def __init__(self, cm, contagens, mz, n, refs, ws, pular, conflitos=None):
        self.cm, self.contagens, self.mz, self.n, self.refs = cm, contagens, mz, n, refs
        self.base = {}  # gravador -> tabelas juntadas no nascimento dele
        self.pos = {i: k for k, o in enumerate(ws) for i in o}
        self.nondas = len(ws)
        self.vivos, self.nasc, self.eleg, self.do_grav, self.cons = {}, {}, {}, {}, []
        self.prox, self.somar, self.seq = {}, set(), 0
        self.completas, self.marcadas = set(), set()
        self.feitos = [sum(1 for p in cm.plano if p["tabela"] in pular)]
        self.criados = 0
        cm.divididas = getattr(cm, "divididas", {})
        # D1: o de-para pelo leitor real e o de-para grande fora do coordenador (`banco`: só os nomes, relidos do
        # conector_origem pelo gravador); CONECTOR_DEPARA_ANTIGO=1 volta ao anterior
        self.antigo = depara_antigo()
        self.banco = None if self.antigo else set()
        self.leit = None if self.antigo else leitores(cm.plano, cm.mapa_exec)
        lim = estado_min()
        self.grandes = frozenset() if self.antigo else frozenset(
            p["tabela"] for p in cm.plano if int(contagens.get(p["tabela"], 0) or 0) >= lim)
        _GRANDES[0] = self.grandes  # U-b: vai aos gravadores na mensagem do estado (`_estado_gravador`)
        self.tocadas = {}  # tabela grande -> chaves do de-para que a diferença trouxe (e o coordenador não guardou)
        puladas = {i for i, p in enumerate(cm.plano) if p["tabela"] in pular}
        # V1: a fila dá primeiro a pronta com a maior cadeia de trabalho restante (pesos em segundos estimados)
        pesos = pesos_fila(cm.plano, contagens, getattr(cm, "ritmos", None)) if fila_critico() else None
        self.fila = _Fila(refs, len(cm.plano), puladas, self._partes, conflitos, self._grupo(), pesos)
        # B1: freio de memória do contêiner antes de abrir tabela nova (ou parte) e de nascer gravador
        self.freio = Freio(log=lambda texto: (_linha_log(cm, texto), print("conector " + texto, file=sys.stderr,
                                                                           flush=True)))
        self.seguidas = 0
        # K2: gravador reutilizado (`sincronizar`); `diario`: diferenças juntadas (seq, gravador, bytes) que algum vivo
        # ainda não recebeu; `sinc`: a última junção que cada gravador já tem; `ociosos`: (canal, pedido) sem resposta
        self.reusar = not gravador_por_tabela()
        self.trava = Trava(lambda: self.vivos.values())  # D2: memória no `pegar`
        # D5: os pais cujo de-para a tarefa da tabela i relê do banco (os leitores do D1; antes, o grafo) e os pequenos
        # que cada gravador já tem (os grandes ele solta ao fim de cada tarefa, D2)
        self.pais = {i: set() for i in range(len(cm.plano))}
        for j, ls in (self.leit or {j: {i for i, d in refs.items() if j in d} for j in range(len(cm.plano))}).items():
            for i in ls:
                self.pais[i].add(j)
        self.tem = {}
        self.diario, self.sinc, self.ociosos, self.sincronizacoes, self.a_pegar = [], {}, [], 0, set()
        # D8: `esperam` (canal, pedido) esperando memória: fora de `ociosos` (o `distribuir` não os acorda; acordam no
        # fim de uma tarefa ou no `vigiar`); `segura`: gravadores que ainda guardam o da última tarefa (soltam ao saber
        # a próxima, ou com `_SOLTAR` antes de esperar); `n_depara`: entradas do de-para de cada tabela concluída
        self.esperam, self.segura, self.n_depara, self.repede = [], set(), {}, set()
        # E1: `parado` {canal: (pedido, desde)} dos ociosos e dos que esperam; `saindo`: mandados terminar (até o "fim")
        self.parado, self.saindo, self.encerrados = {}, set(), 0
        # ensaio 6 (30/11): nomes dos atributos do coordenador que cada gravador já tem (no nascimento ou na última
        # sincronização); o atributo criado depois no coordenador vai inteiro na sincronização (`_novos_para`)
        self.nomes = {}

    def _livre(self, j):
        """O de-para de j já não é lido: j e (D1) os leitores dele concluídos; antes, todas as ligadas a j."""
        if self.antigo:
            return self.fila.livre(j)
        f = self.fila.feitas
        return j in f and self.leit[j] <= f

    def _propria(self, j):
        return j in self.fila.feitas

    def _pais_no_coordenador(self, i, js):
        """Antes da D1: o de-para de i e das ligadas a ela carregado no coordenador (o gravador recebe os nomes e relê
        do banco). D1: só o de i; o das ligadas que não está em memória vai só pelo NOME (`banco`)."""
        cm = self.cm
        for t in sorted({cm.plano[j]["tabela"] for j in js}):
            if t in cm.existente:
                continue
            if self.antigo or t == cm.plano[i]["tabela"]:
                cm._carregar_existente(t)
            else:
                self.banco.add(t)

    def sem_depara_grande(self, ops):
        """D1: a diferença do de-para de tabela grande (CONECTOR_ESTADO_MIN linhas estimadas ou mais) não entra no
        coordenador: o gravador já gravou no conector_origem (commit antes da junção), e o coordenador fica só com o
        nome (`banco`); o que ele tinha da tabela sai (ficaria velho)."""
        if self.antigo or not self.grandes:
            return ops
        fora = {o[3] for o in ops if o[0] == "" and o[1] == "existente" and o[3] in self.grandes}
        if not fora:
            return ops
        ex = self.cm.existente
        for t in fora:
            if dict.__contains__(ex, t):
                del ex[t]
            self.banco.add(t)
        for o in ops:
            if o[0] == "" and o[1] == "existente" and o[3] in fora:
                self.tocadas[o[3]] = self.tocadas.get(o[3], 0) + (
                    int(o[4]) if isinstance(o[4], _NoBanco) else len(o[4]) if isinstance(o[4], dict) else 1)
        return [o for o in ops if not (o[0] == "" and o[1] == "existente" and o[3] in fora)]

    def _grupo(self):
        """Pequenas do mesmo destino que um gravador encadeia (`_Fila.seguir`): abaixo de CONECTOR_SEGUIR_MAX linhas
        (padrão 5 mil) e abaixo da divisão por faixa (inteiras). Desligado com CONECTOR_FILA_PRECEDENCIA=1."""
        if precedencia():
            return {}
        lim, m = int(os.environ.get("CONECTOR_SEGUIR_MAX") or 5000), _faixa_min()
        g = {}
        for i, p in enumerate(self.cm.plano):
            est = int(self.contagens.get(p["tabela"], 0) or 0)
            if est < lim and (m is None or est < m) and p["destinos"]:
                g[i] = p["destinos"][0]
        return g

    def _partes(self, i):
        """Tarefas da tabela i que ficou pronta. Antes: o de-para dela e das ligadas a ela no coordenador (os gravadores
        recebem só os nomes e releem do banco), como no começo da onda."""
        cm, p = self.cm, self.cm.plano[i]
        self._pais_no_coordenador(i, [i] + sorted(self.refs.get(i, ())))
        est = int(self.contagens.get(p["tabela"], 0) or 0)
        fx = cm._faixas_divisao(p) if divisivel(cm, p, self.contagens) else []
        q = min(self.n, len(fx))
        if q <= 1:
            return [(est, (i, 0), i)]
        partes = [fx[j * len(fx) // q:(j + 1) * len(fx) // q] for j in range(q)]
        cm.divididas[p["tabela"]] = q
        self.somar.add(p["tabela"])
        return [(est / q, (i, j), (i, j, q, None if j == 0 else pt[0][0], None if j == q - 1 else partes[j + 1][0][0],
                                    pt)) for j, pt in enumerate(partes)]

    def _texto(self, i):
        return "carregando %s (onda %d de %d)" % (self.cm.plano[i]["destinos"][0], self.pos[i] + 1, self.nondas)

    def lancar(self, limite=None):
        """Gravadores novos (até N vivos) para as tarefas prontas livres, com o estado atual do coordenador."""
        cm, pl = self.cm, _placar(self.cm)
        if pl is not None and pl.pausa_pedida:
            return
        q = min(self.n - len(self.vivos), len(self.fila.pegaveis()), len(self.cm.plano) if limite is None else limite)
        if q > 0 and self.vivos and self._freado():  # B1: freado, nenhum gravador novo (os ociosos acordam depois)
            return
        if q > 1 and self.freio.ligado and self.freio.freado:  # B1 (revisão): acima do limite nasce um só gravador
            q = 1
        if q > 0 and self.vivos:  # D2: gravador novo só se cabe (sem nenhum vivo, nasce um: a carga nunca para)
            q = self.trava.novos(q, *min(((self.fila.tarefa[c][0], self._pais_mb(c[0])) for c in self.fila.pegaveis()),
                                         key=lambda x: self.trava.mb(*x)))  # D8: a de menor soma
        if q <= 0:
            return
        cm._commit()  # o que os gravadores juntados gravaram fica visível aos novos
        _rastrear(cm)
        estado = _estado_gravador(cm, self.banco or ())
        nomes = frozenset(vars(cm))
        eleg = frozenset(self.fila.livres)
        for _ in range(q):
            pai, pid = self.mz.gravador()
            self.cons.append(pai)
            self.vivos[pai], self.nasc[pai], self.eleg[pai], self.do_grav[pai] = pid, self.seq, eleg, []
            self.base[pai] = frozenset(self.fila.feitas)
            self.sinc[pai] = self.seq
            self.nomes[pai] = nomes
            self.trava.nascer(pai, pid)
            self.a_pegar.add(pai)
            pai.send_bytes(estado)
            self.criados += 1
        cm.progresso(self.feitos[0] / len(cm.plano), "carregando %d tabelas em paralelo" % len(self.vivos))

    def _sem_tarefa(self, con, rid, memoria=False):
        """O gravador não tem tarefa agora. Antes da K2 (ou na pausa): termina (None). Reutilizado: devolve o que fez
        e se sincroniza (`_JUNTAR`) quando tem tabela não devolvida ou há tarefa pronta mais nova que ele; senão fica
        ocioso (sem resposta) até `distribuir` ou o fim."""
        pl = _placar(self.cm)
        if not self.reusar or rid is None or (pl is not None and pl.pausa_pedida):
            return None
        if self.do_grav.get(con) or (self.fila.pegaveis() and not memoria):
            self.segura.discard(con)  # solta antes da diferença
            return _JUNTAR
        if con in self.segura:  # D8: antes de esperar, solta o que guardou da última tarefa e pede de novo
            self.segura.discard(con)
            self._soltou(con)
            self.repede.add(con)
            return _SOLTAR
        if memoria:  # D8: espera memória fora dos ociosos (sem o ciclo de sincronizações do `distribuir`)
            self.esperam.append((con, rid))
        else:
            self.ociosos.append((con, rid))
        self._parou_em(con, rid)
        return _OCIOSO

    def _parou_em(self, con, rid):
        """E1: o instante em que o pedido `rid` do gravador ficou sem resposta (passar de esperar a ocioso não zera)."""
        if self.parado.get(con, (None,))[0] != rid:
            self.parado[con] = (rid, time.monotonic())

    def _encerrar_ociosos(self):
        """E1: os gravadores parados há CONECTOR_GRAVADOR_OCIOSO_S ou mais terminam (resposta None: mandam a diferença
        pendente, o "fim", e a memória volta ao sistema); fica pelo menos um vivo. Os mais antigos primeiro."""
        lim = ocioso_s()
        if lim < 0 or not self.reusar:
            return
        agora, fora = time.monotonic(), set()
        for con, rid in sorted(self.ociosos + self.esperam, key=lambda o: self.parado.get(o[0], (None, 0))[1]):
            if len(self.vivos) - len(self.saindo) - len(fora) <= 1:
                break
            r, t = self.parado.get(con, (None, agora))
            if r == rid and agora - t >= lim:
                fora.add(con)
                _enviar(con, (rid, True, None))
        if fora:
            self.ociosos = [o for o in self.ociosos if o[0] not in fora]
            self.esperam = [o for o in self.esperam if o[0] not in fora]
            self.saindo |= fora
            self.encerrados += len(fora)

    def _soltou(self, con):
        """D8: o gravador soltou o de-para grande que tinha: fica só o pequeno."""
        lim = estado_min()
        if con in self.tem:
            self.tem[con] = {j for j in self.tem[con] if self._n_depara(j) < lim}

    def _pegar(self, con):
        """A tarefa que cabe para `con` (`_Fila.pegar` com a trava), com a reserva da projeção (D8) e o que ele passa a
        ter; None se nenhuma."""
        cm, pl = self.cm, _placar(self.cm)
        if self._freado():
            return None
        cabe = self.trava.cabe()
        # D8: quem terminou e ainda não soltou (`segura`, ele mesmo incluído) conta como correndo: a maior sem caber só
        # vai depois que a memória dele volta (o `_JUNTAR` solta antes da diferença)
        r = self.fila.pegar(self.eleg[con], cabe, lambda i: self._pais_mb(i, con), bool(self.segura))
        if r is None:
            return None
        i = r[0][0]
        self.trava.reservar(con, self.vivos.get(con), self.fila.tarefa[r[0]][0], self._pais_mb(i, con))
        self._passa_a_ter(con, i)
        if pl is not None:
            pl.onda, pl.ondas = max(pl.onda or 0, self.pos[i] + 1), self.nondas
            pl.inicio(cm.plano[i]["tabela"])
        return r[1]

    def _freado(self):
        """B1: o freio está acionado e há tarefa em curso (ela termina e solta memória). Sem nada em curso, abre mesmo
        acima do limite (a carga nunca trava) e conta no resumo."""
        if not self.freio.frear():
            return False
        if self.fila.em_curso:
            return True
        self.freio.acima += 1
        return False

    def _passa_a_ter(self, con, i):
        """D8: com a tarefa de i, o gravador guarda o de-para de todos os pais dela (os grandes até soltar)."""
        lim = estado_min()
        self.tem[con] = {j for j in self.tem.get(con, ()) if self._n_depara(j) < lim} | set(self.pais.get(i, ()))
        self.segura.discard(con)

    def _acordar(self):
        """D8: quem espera memória tenta de novo (fim de uma tarefa, ou `vigiar` com todos parados: o `pegar` cede a
        maior). Sem nada pegável na própria lista, sincroniza (`_JUNTAR`, uma vez) se há pronta mais nova, ou fica
        ocioso."""
        pl = _placar(self.cm)
        if pl is not None and pl.pausa_pedida:
            return
        fica = []
        for con, rid in self.esperam:
            r = self._pegar(con)
            if r is not None:
                _enviar(con, (rid, True, r))
            elif self.fila.pegaveis(self.eleg[con]):
                fica.append((con, rid))
            elif self.fila.pegaveis():
                self.a_pegar.add(con)
                _enviar(con, (rid, True, _JUNTAR))
            else:
                self.ociosos.append((con, rid))
                self._parou_em(con, rid)
        self.esperam = fica

    def proxima(self, con, feito, rid=None):
        cm, pl = self.cm, _placar(self.cm)
        self.a_pegar.discard(con)
        self.trava.soltar(con)  # D8: a tarefa dele terminou: a projeção dela sai (o que cresceu já está medido)
        if con in self.repede:  # D8: soltou a memória da última tarefa: quem espera tenta de novo
            self.repede.discard(con)
            self._acordar()
        if feito is not None:
            i = feito if isinstance(feito, int) else feito[0]
            self.do_grav[con].append(i)
            self.segura.add(con)
            self.feitos[0] += 1 if isinstance(feito, int) else 1 / feito[1]
            if self.fila.relatar(i):
                self.completas.add(i)
                if pl is not None:
                    pl.fim(cm.plano[i]["tabela"])
            cm.progresso(self.feitos[0] / len(cm.plano), self._texto(i))
            self._liberadas(con)
            self._acordar()  # D8: fim de tarefa: quem espera memória tenta de novo
            if self.fila.espera(i):  # filho esperando por esta: o estado vai ao coordenador agora
                s = None
                if isinstance(feito, int) and not (pl is not None and pl.pausa_pedida) and not self._freado():
                    s = self.fila.seguir(i, self.base.get(con, ()), self.do_grav[con])
                if s is None:
                    return self._sem_tarefa(con, rid)
                # a pequena seguinte do mesmo destino, no mesmo gravador (o estado de i está nele): o de-para dela e das
                # ligadas já juntadas no coordenador, como em `_partes`; as feitas aqui voltam na junção deste gravador
                self._pais_no_coordenador(s, [j for j in [s] + sorted(self.refs.get(s, ()))
                                              if j == s or j in self.fila.feitas])
                self.seguidas += 1
                # D10: a seguida também reserva a projeção (soltar no fim dela), como a pegada em `_pegar`
                self.trava.reservar(con, self.vivos.get(con), max(self.fila.tarefa.get((s, 0), (0,))[0] or 0,
                                                                  self._linhas(s)), self._pais_mb(s, con))
                self._passa_a_ter(con, s)
                if pl is not None:
                    pl.onda, pl.ondas = max(pl.onda or 0, self.pos[s] + 1), self.nondas
                    pl.inicio(cm.plano[s]["tabela"])
                return s
        if pl is not None and pl.pausa_pedida:  # nenhuma tarefa nova; o gravador devolve o estado e termina
            return None
        r = self._pegar(con)
        if r is None:
            # D2: esperou por memória (a trava da projeção ou, B1, o freio do contêiner)
            if (self.trava.ativa() or self.freio.freado) and self.fila.pegaveis(self.eleg[con]):
                self.trava.espera += 1
                return self._sem_tarefa(con, rid, memoria=True)
            return self._sem_tarefa(con, rid)
        return r

    def _linhas(self, j):
        return int(self.contagens.get(self.cm.plano[j]["tabela"], 0) or 0)

    def _n_depara(self, j):
        """D8: entradas do de-para de j (o que o gravador relê): a contagem da diferença juntada (grande), o tamanho no
        coordenador (pequena) ou, antes de concluída, as linhas estimadas da origem."""
        t = self.cm.plano[j]["tabela"]
        if t in self.n_depara:
            return self.n_depara[t]
        ex = getattr(self.cm, "existente", None)
        v = dict.get(ex, t) if isinstance(ex, dict) else None
        return len(v) if v is not None and hasattr(v, "__len__") else self._linhas(j)

    def _pais_mb(self, i, con=None):
        """D5: MB do de-para dos pais que a tarefa da tabela i relê do banco no gravador (`_carregar_existente`, em
        fluxo, inteiro na 1ª consulta): as linhas da origem de cada pai, menos os pais que o gravador `con` já tem.
        D10: o pai por bloco (`depara_bloco`, CONECTOR_DEPARA_BLOCO_MIN entradas ou mais) custa no máximo o LRU dele
        (CONECTOR_DEPARA_LRU_MB), nunca a tabela inteira."""
        from . import depara_bloco
        tem = self.tem.get(con, ()) if con is not None else ()
        mn, lru = depara_bloco.minimo(), depara_bloco.lru_mb()
        mb = 0.0
        for j in self.pais.get(i, ()):
            if j not in tem:
                n = self._n_depara(j)
                mb += min(self.trava.depara_mb(n), lru) if 0 < mn <= n else self.trava.depara_mb(n)
        return mb

    def _liberadas(self, con):
        """Conflito relatado: as tarefas que ele segurava vão a um gravador ocioso ou novo (se houver vaga além deste)."""
        pl = _placar(self.cm)
        if self.fila.conf and not (pl is not None and pl.pausa_pedida):
            meu = self.fila.pegaveis(self.eleg.get(con, frozenset()))
            if self.fila.pegaveis() - meu:
                self.distribuir(reservar=len(meu))

    def distribuir(self, reservar=0):
        """Tarefas prontas: primeiro aos gravadores ociosos (acordados com `_JUNTAR`: sincronizam e pegam), depois a
        gravadores novos nas vagas. Descontadas as que vão pegar os gravadores já avisados que ainda não pediram tarefa
        (`a_pegar`: nascidos, acordados ou recém-sincronizados) e `reservar` (as que o gravador que pediu vai pegar)."""
        pl = _placar(self.cm)
        if pl is not None and pl.pausa_pedida:
            return
        k = len(self.fila.pegaveis()) - reservar - (len(self.a_pegar) if self.reusar else 0)
        while k > 0 and self.ociosos:
            con, rid = self.ociosos.pop(0)
            self.a_pegar.add(con)
            _enviar(con, (rid, True, _JUNTAR))
            k -= 1
        if k > 0:
            self.lancar(k)

    def vigiar(self):
        """A cada volta do atendimento: na pausa, ou com todos os vivos ociosos e nada pronto, os ociosos terminam."""
        if not self.ociosos and not self.esperam:
            return
        pl = _placar(self.cm)
        if self.freio.ligado and not self.freio.frear() and self.freio.solto and not (pl is not None and
                                                                                      pl.pausa_pedida):
            self.freio.solto = False
            self._acordar()  # B1: a memória desceu abaixo do limiar menor: quem esperava pega, e as vagas voltam
            self.distribuir()
            return
        parados = len(self.ociosos) + len(self.esperam)
        if not (pl is not None and pl.pausa_pedida) and parados >= len(self.vivos) and self.fila.pegaveis() \
                and not self.a_pegar:  # D2: todos parados e nada correndo: acorda (o `pegar` cede a maior)
            if self.esperam:
                self._acordar()
            else:
                self.distribuir()
            return
        if (pl is not None and pl.pausa_pedida) or (parados >= len(self.vivos) and not self.fila.pegaveis()):
            for con, rid in self.ociosos + self.esperam:
                _enviar(con, (rid, True, None))
            self.ociosos, self.esperam = [], []
            return
        self._encerrar_ociosos()

    def registrar(self, con, ops):
        """Diferença juntada: guardada (sem o de-para, que se relê do banco; `Compacto` como `_Longe`) para os
        outros gravadores vivos, que a recebem na próxima sincronização. Serializada já: a junção seguinte altera no
        lugar os objetos guardados no coordenador."""
        if not self.reusar or not ops or not any(c is not con for c in self.vivos):
            return
        fora = []
        for quem, n, op, k, x in ops:
            if quem == "" and n == "existente":
                continue
            if quem == "" and n in _COMPACTAVEIS and k is not None and isinstance(x, Compacto) and \
                    not isinstance(x, _Longe):
                x = _Longe(n, k, len(x))
            fora.append((quem, n, op, k, x))
        if fora:
            self.diario.append((self.seq, con, pickle.dumps(fora, protocol=pickle.HIGHEST_PROTOCOL)))

    def _novos_para(self, con):
        """Ensaio 6 (30/11, execução 38: AttributeError do gravador na sincronização, tabela MFCABECLANC): o atributo de
        estado que o coordenador ganhou depois do nascimento ou da última sincronização do gravador vai INTEIRO, com o
        valor do coordenador (que já tem tudo o que foi juntado, inclusive o do próprio gravador). O diário só traz as
        operações por chave dele, e o gravador que não o tem (nasceu antes; o que o coordenador cria por conta própria
        nunca vira "set" no diário) quebrava no getattr de `_juntar`. Com o gravador ocioso que termina (E1), os
        nascimentos no meio da carga ficaram frequentes e a janela apareceu. {nome: bytes}; o gravador ignora as
        operações desses nomes e fica com o valor inteiro."""
        cm, conhecidos = self.cm, self.nomes.get(con)
        atual = frozenset(vars(cm))
        self.nomes[con] = atual
        if conhecidos is None:
            return {}
        out = {}
        for n in atual - conhecidos:
            if n in _NAO_ENVIA or n in _FORA:
                continue
            v = getattr(cm, n)
            if n in _COMPACTAVEIS and isinstance(v, dict):
                v = {k: (_Longe(n, k, len(x)) if isinstance(x, Compacto) else x) for k, x in dict.items(v)}
            try:
                out[n] = pickle.dumps(v, protocol=pickle.HIGHEST_PROTOCOL)
            except Exception:  # noqa: BLE001 - função ou objeto do processo: não vai (como no nascimento)
                continue
        return out

    def sincronizar(self, con):
        """Junção do gravador reutilizado (K2): fim das tabelas dele, e a resposta com o que os outros juntaram desde a
        última sincronização dele; ele passa a ser como um gravador nascido agora (`nasc`, `base`, `eleg`)."""
        cm = self.cm
        self.juntou(con, vivo=True)
        s0 = self.sinc.get(con, 0)
        ex = getattr(cm, "existente", None)
        livres = [p["tabela"] for j, p in enumerate(cm.plano) if self._livre(j)
                  and isinstance(ex, dict) and p["tabela"] not in ex and p["tabela"] not in (self.banco or ())]
        est = {"ops": [b for s, c, b in self.diario if s > s0 and c is not con], "somar": set(self.somar),
               "divididas": dict(getattr(cm, "divididas", {})), "livres": livres,
               "existente": _nomes_depara(ex, self.banco or ()) or [], "novos": self._novos_para(con)}
        self.sinc[con] = self.nasc[con] = self.seq
        self.base[con] = frozenset(self.fila.feitas)
        self.eleg[con] = frozenset(self.fila.livres)
        self.do_grav[con] = []
        self.tem.pop(con, None)  # D8: a sincronização solta o de-para relido: o gravador relê sob demanda
        self.segura.discard(con)
        self.sincronizacoes += 1
        m = min((self.sinc.get(c, self.seq) for c in self.vivos), default=self.seq)
        self.diario = [e for e in self.diario if e[0] > m]
        self.a_pegar.add(con)
        self._acordar()  # D8: ele soltou o que guardava antes da diferença: quem espera memória tenta (sem sincronizar)
        self.distribuir()
        return pickle.dumps(est, protocol=pickle.HIGHEST_PROTOCOL)

    def _esquecer(self, con):
        self.ociosos = [o for o in self.ociosos if o[0] is not con]
        self.esperam = [o for o in self.esperam if o[0] is not con]
        self.segura.discard(con)
        self.repede.discard(con)
        self.trava.soltar(con, tudo=True)
        self.sinc.pop(con, None)
        self.a_pegar.discard(con)
        self.parado.pop(con, None)
        self.saindo.discard(con)
        self.nomes.pop(con, None)

    def fechou(self, con):  # canal do gravador terminado, já fechado por _servir
        self.cons = [c for c in self.cons if c is not con]
        self._esquecer(con)

    def parou(self, con):  # pausa no meio: o estado do gravador não volta (as relatadas são marcadas no fim)
        self.do_grav.pop(con, None)
        self._esquecer(con)

    def juntou(self, con, vivo=False):
        """Estado do gravador juntado: fim de cada tabela concluída e as que ficaram prontas a gravadores (`vivo`: o
        gravador reutilizado, que segue; quem distribui é `sincronizar`)."""
        cm, pl = self.cm, _placar(self.cm)
        if not vivo:
            self.eleg.pop(con, None)
            self.tem.pop(con, None)
            self.base.pop(con, None)
            self.segura.discard(con)
            self.trava.soltar(con, tudo=True)
        if pl is not None:
            cm._placar_rebase()  # o estado juntado já foi contado pelo canal
        concl, novas = self.fila.juntar(self.do_grav.pop(con, []))
        if concl:
            cm._commit()
            for i in concl:
                for dt in cm.plano[i]["destinos"]:  # o próximo bloco do destino começa do MAX+1 de novo
                    self.prox.pop(dt, None)
                t = cm.plano[i]["tabela"]
                # D1: estimada grande, mas a diferença trouxe menos de CONECTOR_ESTADO_MIN chaves: o coordenador teria
                # guardado o de-para (pequeno); relido do banco (igual à memória depois do commit), como antes
                if self.tocadas.get(t, estado_min()) < estado_min() and t not in cm.existente:
                    self.banco.discard(t)
                    cm._carregar_existente(t)
                if t in self.tocadas:  # D8: o tamanho do de-para que o gravador relê
                    self.n_depara[t] = self.tocadas[t]
                self.tocadas.pop(t, None)
                _fim_onda(cm, self.pos[i], [i], None, livre=self._livre, propria=self._propria, banco=self.banco)
                self.marcadas.add(i)
        self.fila.preparar(novas)
        if not vivo:
            self.distribuir()

    def marcar_relatadas(self):
        """Pausa: as tabelas terminadas e commitadas ainda sem marca (gravador parado antes de devolver o estado)."""
        from . import continuar
        cm, faltam = self.cm, sorted(self.completas - self.marcadas)
        if not faltam or not isinstance(getattr(cm, "cr", None), pymysql.connections.Connection) or \
                getattr(cm, "_sem_marca", False):
            return
        por_onda = {}
        for i in faltam:
            por_onda.setdefault(self.pos[i], []).append(cm.plano[i]["tabela"])
        try:
            for k, tabs in sorted(por_onda.items()):
                continuar.marcar(cm, tabs, k)
        except pymysql.err.ProgrammingError as e:
            if not (e.args and e.args[0] == 1146):
                raise
        self.marcadas.update(faltam)


def _carregar_fila(cm, contagens, mz, n, refs, ws, pular, conflitos=None):
    """Carga paralela pela fila sem barreira de onda (ver FILA SEM BARREIRA no docstring do módulo)."""
    pl = _placar(cm)
    ag = _Agenda(cm, contagens, mz, n, refs, ws, pular, conflitos)
    try:
        ag.lancar()
        pausados = _servir(cm, ag.vivos, [], None, ag.somar, agenda=ag)
    except BaseException as e:
        # qualquer saída com erro: nenhum gravador fica vivo gravando no cliente, nem como zumbi
        _matar_vivos(ag)
        from .carga import PausaPedida
        if isinstance(e, PausaPedida):
            # X-2 (ensaio pc17, exec 114: a evento_auditoria_registro, 17,1 M linhas, terminou e foi relatada, mas a
            # pausa levantou no commit do coordenador em `juntou` (ou no batimento) dentro de `_servir`, e esta saída
            # pulava a marca: a continuação releu a tabela inteira, ~2h40). As relatadas já estão commitadas pelo
            # gravador; a marca delas é a mesma da pausa pelo caminho normal (`marcar_relatadas`)
            try:
                cm._parando = True
                cm._commit()
                ag.marcar_relatadas()
            except Exception as e2:  # noqa: BLE001 - a saída continua sendo a pausa (só o tipo do erro no log)
                _linha_log(cm, "pausa: marca das relatadas falhou (%s); a continuação relê o que ficou sem marca"
                           % type(e2).__name__)
        raise
    finally:
        for con in ag.cons:
            con.close()
    _depois_de_servir(cm, ag, pl, pausados)


def _matar_vivos(ag):
    for pid in ag.vivos.values():
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            _esperar_fim(pid)
        except OSError:
            pass


def _depois_de_servir(cm, ag, pl, pausados):
    if pl is not None and (pausados or pl.pausa_pedida):
        cm._parando = True  # o commit e a marca seguem; a pausa vem depois deles
        cm._commit()
        ag.marcar_relatadas()
        _parar_na_pausa(cm, max([ag.pos[i] for i in ag.completas] or [0]), ())
    if ag.freio.ligado:  # B1: o tempo freado vai ao resumo da carga (carga.memoria.freio) e ao log
        cm.__dict__.setdefault("memoria", {})["freio"] = ag.freio.resumo()
        _linha_log(cm, "freio de memória: %.0f s freado no total (%d vezes; %d abertas acima sem nada em curso)"
                   % (ag.freio.total_s(), ag.freio.vezes, ag.freio.acima))
    if not ag.fila.acabou():
        raise RuntimeError("fila sem barreira terminou com %d tabelas sem concluir"
                           % (ag.fila.total - len(ag.fila.feitas)))
    cm._commit()
    print("conector fila sem barreira: %d tabelas, %d gravadores criados, %d sincronizações, %d seguidas no mesmo"
          " gravador, %d pares em conflito, %d ociosos encerrados" % (
              len(cm.plano), ag.criados, ag.sincronizacoes, ag.seguidas, sum(map(len, ag.fila.conf.values())) // 2,
              ag.encerrados),
          file=sys.stderr, flush=True)
