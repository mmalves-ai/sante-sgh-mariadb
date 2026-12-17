"""Carga dirigida pelo mapa (F4 L5 a L8): qualquer tabela carregável do mapa, sem código por tabela.

Entrada: o mapa da execução (`mapa.carregar_execucao`): `tabelas.tsv` (destinos, chave, ordem), `colunas.tsv` (regra,
referência e de-para gerados por nome e tipo), `declarado/colunas.tsv` + `declarado/colunas.d/*.tsv` (as colunas
APROVEITADAS, com o destino `tabela.coluna`; regra e de-para declarados valem por cima dos gerados) e
`dependencias.tsv` (arestas em duas fases). Só entra a tabela que tem ao menos uma coluna declarada com destino; as do
L3 (`carga.ORDEM`) seguem na carga própria (`carga.py`).

Mesmas garantias do L3 (herda `carga.Carga`):
- toda linha lida fica em `conector_origem` (hash dos bytes crus das colunas lidas); recusa com regra e gravidade,
  pendência no mesmo commit; SAVEPOINT por linha (restrição do destino recusa só a linha: `restricao_destino_<código>`);
- cadastro provisório do L3 (fonte pagadora criada pelo atendimento, `PROVISORIO`): a linha real o completa (UPDATE do
  mesmo id), sem virar alteração; recusada, o provisório fica como estava, com a regra;
- linha igual é pulada; alterada na origem fica com `alteracao_aguarda_sincronizar` (hash guardado intocado); apagada
  na origem, `apagada_aguarda_sincronizar`; diferente no destino com rastro de edição, `edicao_no_destino`;
- regra de coluna (`sentinela.aplicar`): a pendência da regra vai para a linha (data_sentinela, hora_sem_data,
  valor_fora_do_dominio...), o valor vira NULL; de-para oficial (`depara.Depara`): código ausente ou inválido vira
  pendência `catalogo_codigo_*` (catálogo oficial nunca é criado nem gravado);
- referência (`chave_origem` com `referencia`): id de destino do pai pelo `conector_origem`. Pai recusado ou pendente:
  a linha é recusada com `pai_pendente` (gravidade e raiz da cadeia pelo `pendencia.Propagador`); pai nunca visto:
  NULL com pendência `pai_inexistente` (coluna NOT NULL no destino recusa a linha pela restrição). Autorreferência e
  aresta declarada em duas fases (`declarado/ciclos.tsv`): a linha entra com NULL e a referência é gravada no fim
  (fase 2), por UPDATE;
- colunas especiais (L5): `=<texto>` literal convertido ao tipo do destino; `=~<texto>` literal PRESUMIDO (grava e
  deixa por linha a pendência baixa `valor_presumido`, para o cliente revisar); `@estabelecimento` id do único
  estabelecimento do cliente (nenhum ou vários: recusa com `estabelecimento_indefinido`; com coluna de unidade na
  origem, use a referência declarada); `#seq:<COLUNA>` 1..n dentro do mesmo valor da coluna, na ordem da chave
  (contada em toda leitura, estável no diferencial);
- referência declarada no campo `via` (`ref:<TABELA>`, ex.: login do usuário pela chave do pai), por cima da gerada;
- de-para de valores próprio (`depara=valores`, pares em `declarado/valores.tsv` por tabela, coluna e destino):
  aplicado depois da regra; valor sem par vira NULL com `valor_fora_do_dominio`;
- código `codigo_char` gravado em coluna de chave única do destino sem distinção de caixa: os grupos que só diferem
  pela caixa (`sentinela.colisoes_caixa`) são recusados TODOS com `codigo_colisao_caixa` antes de gravar (nenhum
  vence pela ordem de leitura);
- valor da origem convertido ao tipo do destino antes da soma de controle (inteiro gravado em texto entra como
  texto, literal numérico entra como número);
- vários destinos por tabela: o primeiro destino declarado (na ordem de `tabelas_destino`) é o principal; cada um
  dos outros é uma entidade com chave `<chave>/<tabela destino>` em `conector_origem`; `@id` liga ao principal;
- coluna `origem` do destino, se existir e não for declarada, recebe 'migracao'; `criado_em` vem do relógio do banco;
  valor nulo em coluna NOT NULL com padrão no destino fica com o padrão (contado em `padrao_do_destino`; o resumo usa
  o valor relido do banco);
- conciliação por entidade (tabela de destino): contagem lida = gravada (relida do banco) + recusada e soma de
  controle do resumo dos campos gravados (texto em bytes CP1252, decimal normalizado, data e hora na precisão do
  destino), calculada da origem convertida e relida do destino. A coluna em duas fases fica fora do resumo.
- mede linhas por segundo por tabela (`carga.por_tabela`). Só contagens e regras saem daqui, nunca valores.

Mecanismos genéricos da cobertura total (F4, rodada de cobertura; prova em `sintetica_d/exemplo_cob.py`):
- referência declarada por chave composta `ref:T(C1,C2)`, por chave alternativa `ref:T.K` e encadeada `ref:T>X>U`
  (`mapa.passos_ref`): a origem do pai é lida só nas colunas da chave e das usadas (cache por execução); valor
  repetido na chave alternativa vira `pai_ambiguo`;
- `=@data_carga` (data UTC da carga; `=~@data_carga`, presumida) e `@vigencia_carga` (vigência sem fonte = data da
  carga com a pendência baixa `vigencia_sem_fonte`); estáveis no diferencial (a linha igual é pulada);
- `#sha256:<COLUNA>` (SHA-256 hex do texto convertido), `#codigo_derivado:<COLUNA>:<n>[:<prefixo>]` (prefixo de domínio + valor se couber em n; senão
  prefixo + '~' + 8 hex do SHA-256, pendência baixa `codigo_derivado`) e `#cofre:<COLUNA>` (segredo NUNCA gravado em
  claro: o conector não tem cofre; o destino fica NULL e a linha com segredo leva `segredo_aguarda_cofre`, para o
  cliente cadastrar a credencial no cofre do produto);
- `#data:<ANO>,<MES>[,<DIA>]`: data composta de colunas numéricas (competência: dia 1 se não houver DIA); data
  inválida vira NULL com valor_fora_do_dominio;
- `#retrato`: JSON (chaves em ordem) das colunas lidas da linha, convertidas pela regra declarada ou gerada, sem as
  colunas de segredo (`#cofre`); data em ISO, decimal e número como texto, binário como SHA-256 (histórico da origem
  guardado como retrato da versão);
- opções do destino na `via` de uma coluna dele: `opcional` (destino secundário sem nenhum valor da origem não
  grava linha), `adotar:<c1>,<c2>` (rodada 6: com `adotar_maior:<c>` a coluna adotada guarda o maior, e combina com `agrupar:`
  no principal) (linha que já existe no destino com as mesmas colunas, ex.: CPF ou código, é
  ADOTADA: o conector_origem aponta para ela, nada é sobrescrito, pendência baixa `adotado_existente`; o resumo é o
  relido do destino) e `desdobrar:<COL>=<rótulo>,...` (uma linha do destino por coluna da origem com valor: `#item`
  recebe o valor pela regra declarada nele e `#rotulo` o rótulo; falso ou vazio não gera linha) e `complementa`
  (a tabela COMPLETA a linha que o pai já gravou: a coluna com `ref:` e destino `<tabela>.id` acha a linha, e as
  outras colunas são gravadas nela por UPDATE, sem linha nova; pai não carregado recusa com `pai_inexistente`);
- dependências declaradas (`declarado/dependencias.tsv`) entram na ordem do gerador do mapa.

Mecanismos da rodada 2 de cobertura (prova em `sintetica_d/exemplo_r2.py`):
- `cod:<tabela>.<coluna>` na `via`: o valor da coluna (depois da regra e do de-para de valores) ou o literal (`=x`,
  `=~x`) é procurado em `<tabela>.<coluna>` do DESTINO (cadastro do produto ou já carregado) e grava o id; ausente:
  NULL com `codigo_inexistente_destino`; mais de uma linha: NULL com `pai_ambiguo` (coluna NOT NULL recusa a linha);
- `@unico:<tabela>`: id da única linha ativa (`ativo`, se houver; `excluido_em` nulo, se houver) da tabela do
  destino (cadastro sem fonte na origem); nenhuma ou várias: recusa com `cadastro_unico_indefinido` (alta);
- referência por chave alternativa COMPOSTA `ref:T.(K1,K2)=(C1,C2)` e ao destino SECUNDÁRIO do pai `ref:T/<destino>`
  (`mapa.passos_ref`);
- `#data_hora:<COLUNA_DATA>,<COLUNA_HORA>`: data e hora de duas colunas (data pela regra `data`; hora HHMM em inteiro
  ou texto, TIME ou TIMESTAMP de só hora); sem data: NULL (data sentinela: data_sentinela); sem hora: meia-noite; hora
  inválida: NULL com hora_invalida;
- opção de destino `antes` (secundário gravado ANTES do principal; com `adotar:` cria uma vez e adota depois) e
  especial `@id:<destino>` (o id da linha gravada ou adotada nesse secundário, ex.: a pessoa física do profissional
  criada pelo nome e CPF da própria linha);
- data da origem em coluna DATETIME do destino vira data e hora à meia-noite (e data e hora em coluna DATE, a data), e
  o literal em coluna TIME/DATE/DATETIME vira hora/data antes de gravar e da soma de controle (`tipar`; inválido: NULL
  com valor_fora_do_dominio); regras `minutos_hhmm` e `email`; `hora_hhmm` aceita o texto cru da origem.

Mecanismos da rodada 3 de cobertura, regras de data e hora (prova em `sintetica_d/exemplo_r3.py`):
- `#data_hora:<DATA>,<HORA>,<HORA_REF>`: com a terceira coluna (a hora de início da mesma data), a hora menor que a
  de referência passa para o dia seguinte (virada da meia-noite, pendência baixa `virada_de_dia`);
- `#dias:<VALOR>,<UNIDADE>` (ou `#dias:<VALOR>,=<unidade>`): quantidade com a unidade em outra coluna vira dias
  inteiros (`sentinela.periodo_em_dias`: minuto, hora, dia, semana, mes = 30, ano = 365; mês, ano e fração truncada
  com `periodo_aproximado`, baixa). A unidade pode vir do pai (`ref:T>COLUNA` na via, terminada em coluna) e passar
  pelo de-para de valores da linha (`depara=valores`: valor da origem -> unidade canônica); a regra declarada na
  linha vale para o VALOR antes da conta (ex.: `inteiro_zero_nulo`). Sem unidade: NULL com `unidade_ausente`;
- regras de recorrência `ano_recorrente:<ano>`, `data_nao_recorrente:<ano>`, `dia_recorrente:<ano>` e
  `mes_recorrente:<ano>` (a mesma coluna de data declarada para vários destinos: data repetida todo ano pelo ano-marca);
- `desdobrar` em PARES e no destino PRINCIPAL: `desdobrar:A_INI+A_FIM=2|0,...` gera uma linha por item com `#item`
  (1ª coluna), `#item2` (2ª)... e `#rotulo`, `#rotulo2`... (partes do rótulo separadas por '|'; parte vazia = NULL);
  item sem valor em nenhuma das colunas não gera linha. No principal, cada item fica no conector_origem como
  `<chave>/<destino>/<rótulo>` e a linha como `<chave>` (id do primeiro item); a conciliação confere as linhas
  (lidas = com item + recusadas) e os itens (soma de controle por item); linha sem nenhum item é recusada com a
  pendência baixa `sem_item_a_gravar`. Uma restrição do destino num item recusa a linha inteira (SAVEPOINT da linha).

Mecanismos da rodada 3 de cobertura, regras de estrutura (prova em `sintetica_d/exemplo_r3b.py`):
- retrato COMPLETO da linha (histórico HT*): `#retrato:*` (todas as colunas da tabela da origem, lidas também para o
  hash da linha; sem segredo: colunas de `#cofre` e nomes de segredo, `mapa.SEGREDO_NOME`), `#retrato:*-A,B` (todas
  menos A e B), `#retrato:A,B` (as lidas mais A e B); `#sha256:#retrato[...]`: SHA-256 hex do MESMO texto JSON
  gravado (o produto deduplica versões pelo hash dos dados). Coluna sem regra gerada: BLOB binário em SHA-256, o
  resto como texto;
- referência ao destino secundário do pai e colunas CONCORRENTES: várias colunas da origem declaradas para a mesma
  coluna do destino (ex.: o item faturável pelo procedimento, pela diária ou pelo material, `ref:T/<destino>` em
  cada uma) gravam a PRIMEIRA com valor, na ordem declarada (as outras só deixam a pendência que tiverem);
- cópia de coluna de outra tabela: `ref:T@<coluna>` (ou `ref:T/<destino>@<coluna>`, também no fim da encadeada)
  grava o valor da coluna da linha do DESTINO que o pai gravou (lida do banco, o que o cliente vê), não o id; pai
  pendente ou inexistente como na referência comum;
- divisão do destino principal com o item FALSO: opção `com_falso` no `desdobrar` (o 'N' de uma marcação S/N também
  gera a linha, ex.: herda = falso; vazio continua sem linha);
- agrupamento de linhas sob um cabeçalho (parcelas de um título): opção `antes;agrupar:C1,C2` num destino
  SECUNDÁRIO: as linhas da origem com os mesmos valores em C1, C2 (todas vazias: a linha é o próprio grupo) gravam UM
  cabeçalho (a primeira linha gravada do grupo o cria, as outras o usam, sem pendência) e o principal liga a ele por
  `@id:<destino>`. Agregados do grupo, de todas as linhas lidas do grupo: `#grupo_contar`, `#grupo_seq` (posição da
  linha no grupo, na ordem da chave), `#grupo_somar:C`, `#grupo_min:C`, `#grupo_max:C` (pela regra declarada na
  linha especial, ou a gerada da coluna). Cabeçalho de execução anterior cujos agregados mudaram (parcela nova na
  origem): usado como está, com a pendência `grupo_divergente_aguarda_sincronizar` (a origem vence no Sincronizar).

Mecanismos da rodada 4 de cobertura (pedidos das fatias; prova em `sintetica_d/exemplo_r4.py`):
- `#data_hora_mais:<DATA>,<HORA>,<MINUTOS>`: data + hora HHMM somadas da duração (pela regra declarada na linha, ex.
  `minutos_hhmm`); sem duração na linha, a de outra tabela pela `ref:` da via (encadeada terminada em coluna, ou
  `ref:T.(..)=(..)@coluna`, a que o pai gravou no destino); sem nenhuma: NULL com `duracao_ausente`; fim no dia
  seguinte: pendência baixa `virada_de_dia`;
- condições (`mapa.condicao`): `se:COL[>T>X][=v1,v2][@cod:tab.col]` na via de uma coluna (fora: NULL sem pendência; a próxima
  concorrente é tentada), `destino_se:...` num destino SECUNDÁRIO (fora: o destino não grava, como `opcional`) e
  `so_se:...[!regra]` na tabela (linha fora do filtro: recusada com a pendência BAIXA da regra, nunca gravada; ex.:
  item de referência comercial sem licença do cliente);
- `cod:<tabela>.(c1,c2)=(v1,v2)`: id do destino por chave composta (cada v: `valor` ou literal `=x`);
- `#item`/`#item2` com `ref:` encadeada ou composta e `cod:`; `#rotulo` com `cod:` (o rótulo acha o id no destino);
- `agrupar:C1,..` no destino PRINCIPAL (uma linha do destino por grupo; os membros apontam para ela) e
  `#grupo_json:C1,C2` (lista JSON das colunas de todas as linhas lidas do grupo, sem segredo);
- grupos de leitura sem cabeçalho: `#grupo_seq@C1,C2` (posição na leitura pela chave; `#grupo_seq@*`: na tabela
  inteira, rodada 6) e `#grupo_razao:V@C1,C2`
  (V / soma de V do grupo x 100, na escala do destino; soma zero: NULL com valor_fora_do_dominio);
- S9-A2: `#grupo_pausa:V@C1,C2`: V numérico em que 0 é "não informado", SALVO depois de um V > 0 do mesmo grupo (as
  demais colunas da chave, numéricas, dão a ordem): aí 0 é fato (a pausa da infusão titulada) e grava 0 sem aviso;
  0 sem V > 0 anterior (ou vazio): NULL (o aviso vem do `pendencia_se_nulo` da coluna); negativo: NULL com
  valor_fora_do_dominio;
- agregados das tabelas FILHAS da origem: `#filhos_min|max|somar|contar:T1.C1|T2.C2@FK` (linhas de T com FK = chave
  desta linha; min/max sem valor: NULL com `sem_filho_com_valor`; somar sem filho: 0); CPE-D5: `#filhos_moda` (o valor
  mais frequente, empate pelo menor; mais de um valor distinto: pendência baixa `escolha_pela_moda`) e NETOS por uma
  tabela intermediária `@FK>TI(KI).FKI` (linhas de T cuja FK é a chave KI de uma linha de TI com FKI = chave desta
  linha; ex.: a unidade dos atendimentos dos leitos do quarto);
- `#codigo_derivado:C1+C2:<n>[:prefixo]` (valores unidos por '_'; com a opção `juntar_nao_vazios`, só os com valor);
- recusas-fase3 (R4): item do `desdobrar` condicionado, `COLS?P1+P2!A1=rótulo` (`mapa.desdobrar_cond`: existe se
  alguma P tem valor, mesmo com as colunas do item nulas, e só com todas as A vazias); `#codigo_item:<n>[:prefixo]`
  (o código das colunas CRUAS do item, como o `#codigo_derivado:A+B`); e o `@id:<secundário desdobrado>` no item
  do principal desdobrado pega o item do secundário com o MESMO rótulo (nunca o de outro lado);
- referência: literal na chave alternativa composta, `max:`/`min:` (escolha entre vários pais, pendência baixa
  `escolha_pelo_maior`/`escolha_pelo_menor`), chave composta num passo seguinte `>(C1,C2)>U`, e vários pais da chave
  alternativa que apontam para a MESMA linha do destino (parcelas do mesmo título agrupado) não são `pai_ambiguo`.

Resíduo do motor da rodada 4 (pedidos que ainda bloqueavam tabelas; prova em `sintetica_d/exemplo_r4b.py`):
- `=@data_carga` (e `=~@data_carga`) com regra declarada na linha: a regra vale para a data da carga (ex.:
  `data_primeiro_dia_mes` = competência do mês da carga; estável no diferencial dentro do mês);
- `#dif:A,B` (A - B) e `#soma:A,B,..`: aritmética entre colunas da linha (nulo = 0; todas nulas: NULL; texto não
  numérico: NULL com valor_fora_do_dominio); a regra declarada vale para o RESULTADO (ex.: `piso:0`);
- `#texto_junto:A,B,..` (recusas-e2 R2): texto composto pelas colunas da linha, na ordem, sem separador; a parte
  pode vir do pai pela chave (`COL>TABELA>COLUNA`, ex.: o DDD do telefone `ID_TBDDD>TBDDD>COD_DDD`); parte vazia
  fica de fora; pai ausente: a parte fica de fora com `pai_inexistente` (média, visível); todas vazias: NULL;
- opção de coluna `exige_dominio` (com `depara=valores`): valor sem par recusa a linha (valor_fora_do_dominio) em vez
  de cair no padrão do destino;
- coluna concorrente (várias declarações do mesmo destino): vale a primeira com valor; as seguintes nem são avaliadas
  quando a coluna já está preenchida (sem pendência nem recusa de um caminho não usado; `marca` continua avisando);
- opção de coluna `senao`: concorrente que preenche o destino apaga a pendência valor_fora_do_dominio das
  declarações anteriores da mesma coluna (o valor certo veio por outro caminho);
- literal presumido `=~x` em coluna concorrente: a pendência valor_presumido só quando o literal é o valor gravado
  (opção de coluna `marca`: em toda linha, para o aviso deliberado, ex. hora local sem UTC);
- opção de coluna `presumida` numa concorrente que não é literal (ex.: `ref:...;se:...`): quando é ELA que grava o
  valor (estimado por outro caminho), a linha deixa a pendência baixa valor_presumido, como o `=~x` (C10 revisado);
- opção `por_pai` na via de uma coluna do destino PRINCIPAL com `ref:T.K` (ou `ref:T.(K1,K2)=(C1,C2)`): a chave
  alternativa repetida (a mesma pergunta em vários modelos) grava UMA linha do destino POR PAI (item `<chave>/<dt>/<chave
  do pai>`, conciliado como o desdobrado); pai pendente recusa a linha (`pai_pendente`), nenhum pai: `pai_inexistente`.

O hash da linha cobre as colunas lidas (chave + declaradas): declarar uma coluna nova numa tabela já carregada faz as
linhas aparecerem como alteradas (ficam para o Sincronizar), nunca regravadas em silêncio.
"""
import array
import bisect
import datetime
import decimal
import hashlib
import heapq
import itertools
import pickle
import re
import tempfile
import zlib
import os
import json
import sys
import time
import unicodedata

import pymysql

from . import sincronizar as sincronizar_mod
from . import carga, conciliar_fluxo, continuar, continuidade, depara, depara_bloco, mapa, memoria, paralelo, sentinela
from . import publicar_modelos
from .carga import AGORA, ErroCarga, chave_txt, soma
from .depara_compacto import DePara, ResumoOrigem, tabela
from .leitor import hash_bloco, hash_linha
from .pendencia import GRAVIDADES, Propagador
from .texto import texto_para_cp1252

VERSAO = "mapa-2026-11-21"
LOTE_COMMIT = 2000
_AD_COMPACTO = 200000  # CPE-E2: a partir daqui as chaves de adoção do destino ficam compactas (`_ChavesAdocao`)
# X-3: intervalo das linhas de andamento da conferência no log da execução
CONCILIACAO_LOG_S = 60

# Ordenação da tabela lida inteira (sem chave inteira de faixa) com transbordo em disco (importação inteira da
# ProntoCardio, execução 27, 28/11/2026): a tabela de auditoria sem chave (17 milhões de linhas) era ordenada por
# `sorted` com todas as linhas e resumos na memória e levou o container ao teto (24 GB) e a VM à troca. Passado o
# limite (CONECTOR_ORDENAR_MEMORIA, em linhas), cada bloco é ordenado e gravado comprimido num arquivo temporário
# anônimo (CONECTOR_TRABALHO_DIR; apagado ao fechar), e os blocos são fundidos (heapq.merge): a mesma ordem total do
# `sorted`, logo as mesmas chaves e a mesma numeração por pai da execução anterior.
ORDENAR_MEMORIA = 300000
_DESPEJO_LOTE = 5000
# S15-P: `_adotadas_conc` lê só pelo índice ix(entidade_destino, id_destino) (entradas por página) e vai à linha pela
# chave primária, em ordem, em lotes de ids
_ADOTADAS_PAGINA = 50000
_ADOTADAS_LOTE_ID = 5000
# S15-PC: tabela com até tantas linhas no controle, e menos que as linhas dos registros repetidos da entidade, vai à
# linha só pelos ids dela (índice uq), sem percorrer as linhas das outras tabelas da entidade (PRRESPOSTA x PREVOLPAC)
_ADOTADAS_FILTRO_MAX = 5000000


def _ordenar_memoria():
    try:
        return max(1, int(os.environ.get("CONECTOR_ORDENAR_MEMORIA") or ORDENAR_MEMORIA))
    except ValueError:
        return ORDENAR_MEMORIA


def _despejar(f, itens):
    """Grava um bloco ordenado no fim do arquivo de trabalho, em lotes comprimidos; devolve a faixa [início, fim)."""
    f.seek(0, 2)
    ini = f.tell()
    for i in range(0, len(itens), _DESPEJO_LOTE):
        b = zlib.compress(pickle.dumps(itens[i:i + _DESPEJO_LOTE], protocol=pickle.HIGHEST_PROTOCOL), 1)
        f.write(len(b).to_bytes(8, "big"))
        f.write(b)
    return ini, f.tell()


def _ler_despejo(f, ini, fim):
    """Um bloco do arquivo, lote a lote (posição própria: os blocos são lidos intercalados na fusão)."""
    pos = ini
    while pos < fim:
        f.seek(pos)
        n = int.from_bytes(f.read(8), "big")
        lote = pickle.loads(zlib.decompress(f.read(n)))
        pos += 8 + n
        yield from lote


def ordenar(itens, key=None):
    """`sorted(itens, key=key)` em fluxo: até o limite, na memória (igual ao `sorted`); passado o limite, blocos
    ordenados num único arquivo temporário anônimo e fundidos na mesma ordem (estável: empate segue a ordem de
    entrada, e os blocos entram na fusão na ordem em que foram lidos)."""
    lim, bloco, f, faixas = _ordenar_memoria(), [], None, []
    try:
        for x in itens:
            bloco.append(x)
            if len(bloco) >= lim:
                bloco.sort(key=key)
                if f is None:
                    f = tempfile.TemporaryFile(dir=os.environ.get("CONECTOR_TRABALHO_DIR") or None)
                faixas.append(_despejar(f, bloco))
                bloco = []
        bloco.sort(key=key)
        if f is None:
            yield from bloco
            return
        if bloco:
            faixas.append(_despejar(f, bloco))
        bloco = None
        yield from heapq.merge(*(_ler_despejo(f, i, j) for i, j in faixas), key=key)
    finally:
        if f is not None:
            f.close()


def salto_ligado(ambiente=None):
    """CONECTOR_SALTO_BLOCOS (padrão ligado; 0/nao/false desliga): no diferencial, o bloco de 10 mil ids igual ao
    guardado é pulado inteiro (CargaMapa._saltar_bloco)."""
    ambiente = os.environ if ambiente is None else ambiente
    return (ambiente.get("CONECTOR_SALTO_BLOCOS") or "1").strip().lower() not in ("0", "n", "nao", "não", "false")
GRAVIDADE_REGRA = {"valor_presumido": "baixa", "codigo_colisao_caixa": "media", "estabelecimento_indefinido": "alta",
                   "data_sentinela": "baixa", "hora_com_data": "baixa", "hora_sem_data": "media",
                   "valor_fora_do_dominio": "media", "hora_invalida": "media", "catalogo_codigo_inexistente": "media",
                   "catalogo_codigo_invalido": "media", "pai_inexistente": "media"}
GRAVIDADE_REGRA.update({"valor_elevado_ao_minimo": "baixa", "texto_resumido": "baixa", "codigo_derivado": "baixa",
                        "segredo_aguarda_cofre": "media", "adotado_existente": "baixa", "vigencia_sem_fonte": "baixa",
                        "pai_ambiguo": "media", "documento_invalido": "media"})
GRAVIDADE_REGRA.update({"codigo_inexistente_destino": "media", "cadastro_unico_indefinido": "alta"})
GRAVIDADE_REGRA.update({"identificador_repetido_outro_registro": "media"})  # S11-C: `nulo_na_colisao`
GRAVIDADE_REGRA.update({"adocao_por_valor_presumido": "alta"})
# recusas-fase3: o presumido retirado para não fundir pessoas; o secundário que não grava sem a coluna exigida
GRAVIDADE_REGRA.update({"valor_presumido_retirado": "media", "secundario_sem_pai": "media"})
GRAVIDADE_REGRA.update({"idade_sem_limite": "baixa"})
GRAVIDADE_REGRA.update({"texto_controle_removido": "baixa"})  # CPE-C6: texto_em_blob sem os bytes de controle
GRAVIDADE_REGRA.update({"fim_do_dia": "baixa", "periodo_invertido": "media", "destino_alternativo": "baixa",
                        "destino_alternativo_principal_mantido": "media", "pai_inexistente_criado": "baixa",
                        "periodo_aproximado": "baixa", "unidade_ausente": "media", "virada_de_dia": "baixa",
                        "sem_item_a_gravar": "baixa", "ponto_apos_alta": "media"})
GRAVIDADE_REGRA.update({"grupo_divergente_aguarda_sincronizar": "media"})
GRAVIDADE_REGRA.update({"armazenamento_indefinido": "alta", "arquivo_divergente_no_armazenamento": "alta"})
GRAVIDADE_REGRA.update({"duracao_ausente": "media", "escolha_pela_moda": "baixa", "escolha_pelo_maior": "baixa", "escolha_pelo_menor": "baixa",
                        "sem_filho_com_valor": "media", "fora_do_filtro_da_carga": "baixa"})
GRAVIDADE_REGRA.update({carga.DESCARTADA_LIXO: "baixa", "sem_conteudo_util": "baixa", "item_sem_intervalo": "baixa",
                        "unidade_cirurgica_indefinida": "media"})  # recusas-fase3
GRAVIDADE_REGRA.update({"preferencia_sem_usuario_na_origem": "media",  # rodada K (decisão do orquestrador)
                        "evento_repasse_inexistente_na_origem": "media"})
GRAVIDADE_REGRA.update({"agenda_web_sem_janela": "baixa", "sala_nao_informada_na_origem": "media",
                        "fonte_pagadora_nao_informada": "media",
                        "lote_tiss_numero_reemitido": "baixa",
                        "item_sem_objeto_na_origem": "media"})  # rodada F (C2); rodada G (G3-3)
GRAVIDADE_REGRA.update({"formula_sem_expressao": "baixa", "diaria_nao_informada": "media",
                        "ocupacao_nao_informada": "media"})  # recusas-fase3 (R2d)
GRAVIDADE_REGRA.update({"item_faturavel_criado_do_termo": "media"})  # recusas-fase3 (R4): item próprio do termo
# S9-A2 (10/12): gravidade própria do aviso `pendencia_se_nulo` (o padrão segue média). Dado ausente da solução prescrita
# no passado (quantidade a dispensar, velocidade e volume da infusão gravados 0 na origem): nenhuma ação possível por
# linha (prescrição já administrada não se reescreve), ~229 mil linhas na ProntoCardio: baixa e agregada (decisão 65,
# carga.AGREGADAS), com a contagem e a amostra; a coluna nula fica marcada pela origem 'migracao' (decisão 72).
# S9-A2C: a mesma regra na quantidade do item material/medicamento da prescrição (PRITENSGERAL.QTDE_DOSE, 302 zeros de
# 1.240.202, nenhum nulo nem negativo) segue a mesma razão (prescrição do passado). No PROTOCOLO (modelo vivo, que o
# hospital corrige e reaplica) há ação por linha: o aviso segue médio por linha (`gravidade_psn`)
GRAVIDADE_PSN = {"quantidade_nao_informada_na_origem": "baixa", "velocidade_nao_informada_na_origem": "baixa",
                 "volume_nao_informado_na_origem": "baixa"}
PSN_DESTINO_COM_ACAO = "protocolo_"  # prefixo do destino em que o dado ausente tem ação por linha


def gravidade_psn(regra, dt):
    """S9-A2C: gravidade do aviso `pendencia_se_nulo` da regra no destino `dt` (média fora de GRAVIDADE_PSN)."""
    if str(dt).startswith(PSN_DESTINO_COM_ACAO):
        return "media"
    return GRAVIDADE_PSN.get(regra, "media")


GRAVIDADE_REGRA.update({"ligado_espelho": "baixa", "ligacao_espelho_desfeita": "media",
                        "espelho_nao_carregado": "alta", "personalizacao_hospital_sem_destino": "media"})
GRAVIDADE_REGRA.update({"ligado_tuss": "baixa", "tuss_nao_carregado": "media", "tuss_ambiguo": "media"})  # Y1
GRAVIDADE_REGRA.update({"ligacao_catalogo_ambiguo": "media", "ligacao_espelho_disponivel": "media"})  # Y3

# conta-itens-2: colunas que o hospital personaliza sobre o item licenciado (o item do espelho não as guarda)
PERSONALIZACAO_HOSPITAL = ("situacao", "fator_divisao", "unidade_medida_id")


def personalizacao_perdida(nomes, hosp, esp):
    """Colunas personalizáveis em que o valor do hospital (não nulo, não presumido) difere do item do espelho."""
    return [n for n, a, b in zip(nomes, hosp, esp) if n in PERSONALIZACAO_HOSPITAL and a is not None
            and not isinstance(a, _PADRAO) and canon(a) != canon(b)]
# CPE-A: duas chaves da mesma tabela da origem com o mesmo id da mesma entidade, sem adoção declarada no mapa
GRAVIDADE_REGRA.update({"id_destino_repetido": "alta"})
# opções do destino que DECLARAM várias linhas da origem num mesmo registro (adoção, cabeçalho, complemento)
_OPCOES_ID_COMPARTILHADO = ("adotar", "agrupar", "complementa", "aplicar_em", "somar_chave", "adotar_maior",
                            "adotar_ativo")
GRAVIDADE_REGRA.update({"rascunho_sem_autor": "alta", "espelho_codigo_inexistente": "media",
                        "espelho_edicao_inexistente": "media", "espelho_ambiguo": "media",
                        "senha_hash_invalido": "media", "senha_aguarda_argon2": "media",
                        "vigencia_pelo_registro_mais_antigo": "baixa", "vigencia_pela_origem": "baixa",
                        "vigencia_sem_evidencia": "media", "mescla_conflito_origem_guardada": "baixa",
                        "prova_nao_conferida": "alta", "filho_pai_divergente": "alta"})
FILTRO_PADRAO = "fora_do_filtro_da_carga"
# destino de vigência: `@vigencia_carga` e `=@data_carga` nela valem pela EVIDÊNCIA (ADR 0007, item 16)
_DESTINO_VIGENCIA = re.compile(r"vigencia|vigente")
TIPOS_INT = (7, 8, 16)
INT_DESTINO = {"tinyint", "smallint", "mediumint", "int", "bigint"}
DEC_DESTINO = {"decimal"}
TXT_DESTINO = {"char", "varchar", "text", "tinytext", "mediumtext", "longtext"}


# cadastro provisório do L3 (carga._provisorio): tabela da origem -> tabela do destino do provisório. Só é completado
# pela linha real quando o destino principal declarado é o mesmo (TBCBOPRO cria profissional, mas carrega inscrição)
PROVISORIO = {"TBCONVEN": "fonte_pagadora", "TBCBOPRO": "profissional"}

# carga-velocidade V1-a: opções do destino que tiram a tabela com `adotar:` da gravação em bloco (fica linha a linha)
# S11-B: inversão do período até a qual a ocupação com a alta no início ou antes colapsa no fim (início = fim)
_INVERSAO_CURTA = datetime.timedelta(days=2)
# S12-B2C: até onde o ponto do colapso pode ir além da alta (fim de outra ocupação do grupo; medido na cópia: 1 e 5 dias).
# Mais longe que isso, o fim do outro período é erro de digitação provável: não se arrasta a ocupação até ele (fica a
# recusa pelo CHECK, como na inversão longa). Dentro do teto, o aviso próprio `ponto_apos_alta` acompanha a linha.
_ALEM_DA_ALTA = datetime.timedelta(days=7)


def _ponto_fora_dos_periodos(ponto, periodos):
    """S11-BC: o instante do período colapsado (início = fim) fora de todo período (início, fim) do grupo: enquanto
    algum o cobre (início <= ponto < fim), o ponto vai ao fim dele (a troca de leito no mesmo instante vale)."""
    mudou = True
    while mudou:
        mudou = False
        for a, b in periodos:
            if a <= ponto < b:
                ponto, mudou = b, True
    return ponto

class _CheckOutro(Exception):
    """M2: CHECK fora da gramática simples (função, tipo misto): avaliada no servidor."""


# M2: coluna preenchida depois (id); avaliação em Python impossível; D3: coluna ausente da linha (chave da memória)
class _Sentinela:
    """D5: sentinela que sobrevive ao pickle com a identidade (volta como o objeto do módulo, pelo nome)."""
    __slots__ = ("nome",)

    def __init__(self, nome):
        self.nome = nome

    def __reduce__(self):
        return self.nome

    def __repr__(self):
        return self.nome


_NAO_NULO, _NAO_SEI, _SEM_VALOR = _Sentinela("_NAO_NULO"), _Sentinela("_NAO_SEI"), _Sentinela("_SEM_VALOR")
# D5: CHECK avaliada no servidor com função de tempo ou não determinística: o resultado não se memoriza
_CHECK_VOLATIL = re.compile(r"\b(?:CURDATE|CURTIME|NOW|SYSDATE|CURRENT_[A-Z_]+|LOCALTIME[A-Z_]*|UTC_[A-Z_]+|UNIX_TIMESTAMP"
                            r"|RAND|UUID[A-Z_]*|CONNECTION_ID|USER|DATABASE)\b", re.I)
_CHECK_TOK = re.compile(r"\s*(?:(`[^`]+`)|('(?:[^']|'')*')|(-?\d+(?:\.\d+)?)|(<>|!=|>=|<=|=|<|>|\(|\)|,)|([A-Za-z_]+))")


def _check_tokens(cl):
    """M2: os símbolos da CHECK do MariaDB (colunas entre crases, textos, números, operadores, palavras), ou None.
    A CHECK das colunas JSON (`json_valid(coluna)`) vira o símbolo único ("json", coluna)."""
    m = re.fullmatch(r"\s*json_valid\(`([^`]+)`\)\s*", cl, re.I)
    if m:
        return [("json", m.group(1))]
    toks, i = [], 0
    while i < len(cl):
        if not cl[i:].strip():
            break
        m = _CHECK_TOK.match(cl, i)
        if not m:
            return None
        col, txt, num, op, pal = m.groups()
        if col:
            toks.append(("col", col[1:-1]))
        elif txt:
            toks.append(("lit", txt[1:-1].replace("''", "'")))
        elif num:
            toks.append(("lit", decimal.Decimal(num)))
        elif op:
            toks.append(("op", op))
        elif pal.upper() in ("OR", "AND", "NOT", "IS", "NULL", "IN", "BETWEEN", "TRUE", "FALSE"):
            toks.append(("op", pal.upper()))
        else:
            return None  # função ou palavra fora da gramática: avaliada no servidor
        i = m.end()
    return toks


def _check_igual(a, b):
    """Igualdade de três valores; texto pela colação (sem acento, sem caixa, sem espaço à direita): só o certo."""
    if a is _NAO_SEI or b is _NAO_SEI or a is _NAO_NULO or b is _NAO_NULO:
        return _NAO_SEI
    if a is None or b is None:
        return None
    if isinstance(a, str) and isinstance(b, str):
        if a == b:
            return True

        def n(x):
            return "".join(ch for ch in unicodedata.normalize("NFKD", x) if not unicodedata.combining(ch)).casefold().rstrip()
        return _NAO_SEI if n(a) == n(b) else False
    if not _check_numeros(a, b):
        return _NAO_SEI
    return a == b


def _check_numeros(a, b):
    """Comparáveis em Python como no servidor: dois números (não booleanos) ou duas datas do mesmo tipo."""
    num = (int, float, decimal.Decimal)
    if isinstance(a, bool) or isinstance(b, bool):
        return False
    return isinstance(a, num) and isinstance(b, num) or type(a) is type(b) and isinstance(a, (datetime.date, datetime.time, datetime.timedelta))


def _check_ou(r, b):
    return True if r is True or b is True else _NAO_SEI if r is _NAO_SEI or b is _NAO_SEI else (
        None if r is None or b is None else False)


def _check_e(r, b):
    return False if r is False or b is False else _NAO_SEI if r is _NAO_SEI or b is _NAO_SEI else (
        None if r is None or b is None else True)


def _check_avaliar(toks, vals):
    """M2: avalia a CHECK (OR, AND, NOT, IS [NOT] NULL, [NOT] IN, BETWEEN, comparação) com a lógica de três valores do
    SQL; `_NAO_SEI` quando o resultado depende do que o Python não sabe dizer (a CHECK vai ao servidor)."""
    if toks and toks[0][0] == "json":  # JSON válido no Python estrito (sem NaN): válido no servidor; senão, ele decide
        x = vals[toks[0][1]]
        if x is None:
            return None
        if not isinstance(x, str):
            return _NAO_SEI
        try:
            json.loads(x, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
            return True
        except ValueError:
            return _NAO_SEI
    pos = [0]

    def ver():
        return toks[pos[0]] if pos[0] < len(toks) else ("fim", None)

    def tomar(x=None):
        t = ver()
        if x is not None and t != ("op", x):
            raise _CheckOutro()
        pos[0] += 1
        return t

    def ou():
        r = e()
        while ver() == ("op", "OR"):
            tomar()
            r = _check_ou(r, e())
        return r

    def e():
        r = nao()
        while ver() == ("op", "AND"):
            tomar()
            r = _check_e(r, nao())
        return r

    def nao():
        if ver() == ("op", "NOT"):
            tomar()
            r = nao()
            return r if r is None or r is _NAO_SEI else not r
        return pred()

    def termo():
        t = tomar()
        if t[0] == "col":
            return vals[t[1]]
        if t[0] == "lit":
            return t[1]
        if t == ("op", "NULL"):
            return None
        if t == ("op", "("):
            r = ou()
            tomar(")")
            return r
        raise _CheckOutro()

    def comparar(a, op, b):
        if op in ("=", "<>", "!="):
            r = _check_igual(a, b)
            return r if op == "=" or r is None or r is _NAO_SEI else not r
        if a is _NAO_SEI or b is _NAO_SEI or a is _NAO_NULO or b is _NAO_NULO:
            return _NAO_SEI
        if a is None or b is None:
            return None
        if not _check_numeros(a, b):
            return _NAO_SEI
        return {">=": a >= b, "<=": a <= b, "<": a < b, ">": a > b}[op]

    def pred():
        a = termo()
        t = ver()
        if t == ("op", "IS"):
            tomar()
            neg = ver() == ("op", "NOT") and tomar() is not None
            tomar("NULL")
            if a is _NAO_SEI:
                return _NAO_SEI
            return (a is not None) if neg else (a is None)
        neg = ver() == ("op", "NOT") and tomar() is not None
        if ver() == ("op", "IN"):
            tomar()
            tomar("(")
            xs = [termo()]
            while ver() == ("op", ","):
                tomar()
                xs.append(termo())
            tomar(")")
            r = False
            for x in xs:
                r = _check_ou(r, _check_igual(a, x))
        elif ver() == ("op", "BETWEEN"):
            tomar()
            lo = termo()
            tomar("AND")
            r = _check_e(comparar(a, ">=", lo), comparar(a, "<=", termo()))
        elif neg:
            raise _CheckOutro()
        elif t[0] == "op" and t[1] in ("=", "<>", "!=", ">=", "<=", "<", ">"):
            tomar()
            return comparar(a, t[1], termo())
        else:
            return a if a is True or a is False or a is None or a is _NAO_SEI else _NAO_SEI
        return r if not neg or r is None or r is _NAO_SEI else not r
    r = ou()
    if pos[0] != len(toks):
        raise _CheckOutro()
    return r


def _check_padrao(z):
    """O padrão da coluna (COLUMN_DEFAULT do MariaDB): None (NULL), o literal (texto ou número) ou `_NAO_SEI`."""
    if z is None or z == "NULL":
        return None
    m = re.fullmatch(r"'((?:[^'\\]|'')*)'", z)
    if m:
        return m.group(1).replace("''", "'")
    if re.fullmatch(r"-?\d+(\.\d+)?", z):
        return decimal.Decimal(z)
    return _NAO_SEI


_ADOTAR_FORA_DO_LOTE = ("agrupar", "complementa", "adotar_ativo", "adotar_maior", "aplicar_em", "somar_chave",
                        "senao_destino", "ultima_vence")


class _ChavesAdocao:
    """CPE-E2: as chaves de adoção do destino (`_ad_carregar`) compactas: o hash de 64 bits de cada chave num vetor
    ordenado (8 B por linha do destino; o conjunto de tuplas eram ~300 B por linha, 6,28 M linhas no horário de
    administração) e as chaves inseridas nesta execução num conjunto. Hash igual de chaves diferentes só manda a linha
    linha a linha (o banco decide, como antes): nunca põe no bloco uma linha que casaria."""
    __slots__ = ("_base", "_novas", "_nulo")

    def __init__(self, hashes, nulo):
        import array
        self._base = array.array("q", sorted(hashes))
        self._novas, self._nulo = set(), nulo

    def __contains__(self, k):
        if k is None:
            return self._nulo
        if k in self._novas:
            return True
        import bisect
        h, b = hash(k), self._base
        i = bisect.bisect_left(b, h)
        return i < len(b) and b[i] == h

    def add(self, k):
        if k is None:
            self._nulo = True
        else:
            self._novas.add(k)


# carga-velocidade V6: código do espelho em que a igualdade `_ci` do banco é a do lower() (atalho do pré-carregado)
_COD_ESPELHO = re.compile(r"[0-9A-Za-z]+")

# revisão W1: texto com formato de data ou hora (o MariaDB compara com DATE/DATETIME/TIME convertendo o texto)
_TEXTO_DATA_HORA = re.compile(r"\s*[+-]?\d{1,4}\s*[-/.:]\s*\d{1,2}")


def _chave_adocao(vs):
    """Chave de adoção NORMALIZADA (carga-velocidade V1-a), mais larga que a igualdade do MariaDB: dois valores que o
    `coluna=%s` da adoção acha iguais (caixa, acento, espaço no fim, número em texto, data e data e hora) dão sempre
    a mesma chave. Chave ausente do conjunto = nenhuma linha do destino casa (a linha vai ao bloco); chave presente =
    talvez case (a linha vai linha a linha e o banco decide, como antes).
    None = "talvez case" sem chave (revisão W1): sobrou caractere fora do ASCII depois da normalização (a colação do
    banco pode igualá-lo a outro), texto com formato de data ou hora, ou TIME (timedelta/time). A linha com None vai
    linha a linha; None no conjunto do destino (linha já gravada assim) põe toda linha do destino linha a linha."""
    out = []
    for v in vs:
        if v is None:  # G1 (`adotar_nulo:`): NULA casa só com NULA (`<=>`); a marca não sai de texto normalizado
            out.append("\x00nulo")
            continue
        if isinstance(v, (bytes, bytearray)):
            v = bytes(v).decode("latin-1")
        if isinstance(v, bool):
            v = int(v)
        if isinstance(v, (datetime.timedelta, datetime.time)):
            return None
        if isinstance(v, (int, float, decimal.Decimal)):
            try:
                out.append(format(decimal.Decimal(repr(v) if isinstance(v, float) else v).normalize(), "f"))
            except (decimal.InvalidOperation, ValueError):
                out.append(str(v))
            continue
        if isinstance(v, datetime.datetime) and (v.hour, v.minute, v.second) != (0, 0, 0):
            # CPE-E2 (J-20): data e hora fora da meia-noite com a hora até o segundo (sem a fração, que o banco pode
            # truncar): `coluna=%s` não iguala horas diferentes do mesmo dia (antes a chave era só o dia, e todo
            # horário do mesmo item e dia ia linha a linha); a meia-noite segue igual à data
            out.append(v.strftime("%Y%m%d%H%M%S"))
            continue
        if isinstance(v, (datetime.date, datetime.datetime)):
            out.append(v.strftime("%Y%m%d"))
            continue
        s = str(v).strip()
        try:
            out.append(format(decimal.Decimal(s).normalize(), "f"))
            continue
        except (decimal.InvalidOperation, ValueError):
            pass
        if _TEXTO_DATA_HORA.match(s):
            return None
        s = unicodedata.normalize("NFKD", s).casefold()
        k = "".join(ch for ch in s if ch.isalnum() and not unicodedata.combining(ch))
        if not k.isascii():
            return None
        out.append(k)
    return tuple(out)


# recusas-fase3: rótulo do item `por_pai` sem pai numa coluna que aceita nulo (nunca chave de pai: as chaves da
# origem são números)
POR_PAI_SEM_PAI = "sem_pai"

class _Sentinela:
    """Marca única que volta a ser ELA MESMA depois de passar por pickle (estado juntado dos gravadores)."""
    def __init__(self, nome):
        self.nome = nome

    def __reduce__(self):
        return self.nome


_AMBIGUO = _Sentinela("_AMBIGUO")          # valor repetido na chave alternativa do pai (`ref:T.K`)
# texto não numérico em coluna numérica do destino (L6-06): o chamador grava NULL com valor_fora_do_dominio
NAO_NUMERICO = _Sentinela("NAO_NUMERICO")


def tipar(x, tipo):
    """Valor no tipo da coluna de destino (o que o banco devolve na releitura): literal numérico em coluna numérica
    vira número; inteiro ou decimal em coluna de texto vira texto. Sem tipo conhecido, fica como está."""
    if x is None or tipo is None or isinstance(x, bool):
        return x
    if isinstance(x, str) and tipo in ("time", "date", "datetime", "timestamp"):  # literal (`=~23:59:59`)
        try:
            if tipo == "time":
                m = re.fullmatch(r"(\d{2,3}):([0-5]\d):([0-5]\d)", x.strip())
                if m and 24 <= int(m.group(1)) <= 838:  # S14-B2: o TIME do MariaDB vai a 838:59:59 (`=24:00:00`, a
                    # faixa até a meia-noite): `time` do Python para em 23:59:59 e o literal virava NULL (1048)
                    return datetime.timedelta(hours=int(m.group(1)), minutes=int(m.group(2)), seconds=int(m.group(3)))
                return datetime.time.fromisoformat(x.strip())
            if tipo == "date":
                return datetime.date.fromisoformat(x.strip())
            return datetime.datetime.fromisoformat(x.strip())
        except ValueError:
            return NAO_NUMERICO
    if tipo in ("datetime", "timestamp") and type(x) is datetime.date:
        return datetime.datetime.combine(x, datetime.time())
    if tipo == "date" and isinstance(x, datetime.datetime):
        return x.date()
    if tipo in INT_DESTINO and isinstance(x, str):
        try:
            return int(x.strip())
        except ValueError:
            return NAO_NUMERICO
    if tipo in DEC_DESTINO and isinstance(x, (str, int, float)):
        try:
            return decimal.Decimal(str(x).strip())
        except decimal.InvalidOperation:
            return NAO_NUMERICO
    if tipo in TXT_DESTINO and isinstance(x, (int, decimal.Decimal)):
        return str(x)
    return x


_ASSINATURAS = ((b"%PDF", "application/pdf", ".pdf"), (b"\x89PNG", "image/png", ".png"),
                (b"\xff\xd8\xff", "image/jpeg", ".jpg"), (b"GIF8", "image/gif", ".gif"),
                (b"BM", "image/bmp", ".bmp"), (b"II*\x00", "image/tiff", ".tif"), (b"MM\x00*", "image/tiff", ".tif"),
                (b"PK\x03\x04", "application/zip", ".zip"), (b"{\\rtf", "application/rtf", ".rtf"))


def _tipo_arquivo(v):
    """Tipo (MIME, extensão) pelos primeiros bytes do binário; desconhecido: application/octet-stream."""
    for ass, mime, ext in _ASSINATURAS:
        if v.startswith(ass):
            return mime, ext
    return "application/octet-stream", ".bin"


def _especial(nome):
    return nome[:1] in ("=", "@", "#")


def fonte_especial(nome):
    """Coluna da origem lida por uma coluna especial (`#seq:X`, `#sha256:X`, `#cofre:X`, `#codigo_derivado:X:n`,
    `#grupo_somar:X`, `#grupo_min:X`, `#grupo_max:X`). `#sha256:#retrato...` não lê coluna própria."""
    if nome.startswith("#sha256:#"):
        return None
    for pre in ("#seq:", "#sha256:", "#cofre:", "#codigo_derivado:", "#grupo_somar:", "#grupo_min:", "#grupo_max:",
                "#arquivo:", "#senha:", "#senha_hash:"):
        if nome.startswith(pre):
            return nome[len(pre):].split(":")[0]
    return None


def fontes_especial(nome):
    """Todas as colunas da origem lidas por uma coluna especial (rodada 4: várias em `#codigo_derivado:A+B:n`,
    `#grupo_json:A,B`, `#grupo_seq@A,B`, `#grupo_razao:V@A,B` e `#data_hora_mais:D,H,M`)."""
    if nome.startswith("#codigo_derivado:"):
        return nome.split(":")[1].split("+")
    if nome.startswith("#grupo_json:"):
        return nome[12:].split(",")
    if nome.startswith("#grupo_seq@"):
        return [x for x in nome[11:].split(",") if x != "*"]
    if nome.startswith("#grupo_razao:") or nome.startswith("#grupo_pausa:"):
        v, cols = nome[13:].split("@", 1)
        return [v] + cols.split(",")
    if nome.startswith("#data_hora_mais:"):  # recusas-fase3: a duração literal `=<minutos>` não é coluna da origem
        return [x for x in nome[16:].split(",") if not x.startswith("=")]
    if nome.startswith("#dif:") or nome.startswith("#soma:"):
        return nome.split(":", 1)[1].split(",")
    if nome.startswith("#texto_junto:"):  # recusas-e2 R2: a parte do pai (`COL>T>X`) lê a COL desta linha
        return [x.split(">")[0] for x in nome[13:].split(",")]
    if nome.startswith("#seq_livre:"):  # recusas-fase2 (M3): colunas do grupo + a coluna numerada
        _, g, col = nome.split(":")
        return g.split("+") + [col]
    if nome.startswith("#seq_faixa:"):  # recusas-fase2 (R10): colunas da chave que recebe o número
        return nome[11:].split("+")
    x = fonte_especial(nome)
    return [x] if x else []


def _valor_json(x):
    if isinstance(x, (bytes, bytearray)):
        return "sha256:" + hashlib.sha256(x).hexdigest()
    if isinstance(x, (datetime.date, datetime.time)):
        return x.isoformat()
    if isinstance(x, (decimal.Decimal, float)):
        return canon(decimal.Decimal(str(x)))
    return x


def _grupo_em_fluxo(cm, p, cg):
    """V3-c: a leitura do laço (`_linhas_mapa`, caminho da chave composta: `ordenar` pela tupla `_chave` das
    colunas da chave) já traz as linhas de cada grupo juntas quando as colunas do grupo são o começo da chave e
    são inteiras (o grupo é a mesma tupla `_chave`, sem o `sentinela` de texto). Desligado com
    CONECTOR_GRUPO_FLUXO=0 (volta às duas leituras)."""
    if os.environ.get("CONECTOR_GRUPO_FLUXO", "1") == "0":
        return False
    ch = list(p.get("chave") or ())
    if len(ch) < 2 or not cg or list(cg) != ch[:len(cg)] or getattr(cm, "_faixa_lim", None) is not None:
        return False
    lt = getattr(cm, "lt", None)
    if lt is None:
        return False
    try:
        cols = {c["nome"]: c for c in lt.colunas(p["tabela"])}
    except Exception:  # noqa: BLE001 - sem o dicionário da origem: o caminho de sempre
        return False
    return all(c in cols and cols[c].get("codigo_tipo") in TIPOS_INT for c in cg)


def _grupo_json_linha(cm, p, c, linha):
    """O JSON da linha na lista `#grupo_json:` (as mesmas opções do `json.dumps` da lista), seguido de ","."""
    d = {}
    for col in c["coluna"][12:].split(","):
        if col in p.get("segredos", ()) or mapa.SEGREDO_NOME.search(col):
            continue
        r = (p.get("regras_geradas") or {}).get(col) or "texto"
        # a evidência guarda a origem: chave e código de negócio (decisão 61) entram como texto, sem normalizar
        r = "texto" if r in ("chave_origem", "codigo_maiusculo") else r
        d[col] = _valor_json(sentinela.aplicar(sentinela.regra_efetiva(r, cm.subtipo.get(col, 0)),
                                               linha[col])[0])
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8", "surrogatepass") + b","


def _grupo_valor(cm, p, c, linha):
    """O valor da linha que entra em `#grupo_somar/min/max:C` (None: não entra)."""
    col = fonte_especial(c["coluna"])
    if not col:
        return None
    r = c["regra"] or (p.get("regras_geradas") or {}).get(col) or "texto"
    return sentinela.aplicar(sentinela.regra_efetiva(r, cm.subtipo.get(col, 0)), linha[col])[0]


def _grupo_agregados(n_g, especs, xs_de):
    """Os agregados `#grupo_*` de um grupo de `n_g` linhas; `xs_de(coluna)`: os valores do grupo (ou None)."""
    ag = {"#grupo_contar": n_g}
    for c in especs:
        n = c["coluna"]
        xs = xs_de(n)
        if n.startswith("#grupo_somar:"):
            ag[n] = sum(decimal.Decimal(str(x)) for x in xs) if xs else None
        elif n.startswith("#grupo_min:"):
            ag[n] = min(xs) if xs else None
        elif n.startswith("#grupo_max:"):
            ag[n] = max(xs) if xs else None
        elif n.startswith("#grupo_json:"):  # X-5: lido do despejo na linha que pede (`_agregado`)
            ag[n] = xs if xs is not None else "[]"
    return ag


class _JsonGrupo:
    """X-5: a lista `#grupo_json` de um grupo, no arquivo de despejo (`_montar_grupos`), em vez de um dicionário por
    linha na memória. Ensaio 14 (PREVOLPACTMP, 7,5 M linhas, uma lista por rascunho): o gravador passou de 3,3 GB a
    21 GB (~75 MB/s) montando os grupos. Cada linha vira o seu JSON (as mesmas opções do `json.dumps` da lista) seguido
    de ",", gravado em sequência; o grupo guarda só as faixas (posição, tamanho) e funde as contíguas. `texto()` devolve
    exatamente `json.dumps(lista, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`."""
    __slots__ = ("arq", "faixas")

    def __init__(self, arq):
        self.arq, self.faixas = arq, []

    def juntar(self, pos, n):
        fx = self.faixas
        if fx and fx[-1][0] + fx[-1][1] == pos:
            fx[-1] = (fx[-1][0], fx[-1][1] + n)
        else:
            fx.append((pos, n))

    def texto(self):
        fd, partes = self.arq.fileno(), []
        for pos, n in self.faixas:
            feito = 0
            while feito < n:
                b = os.pread(fd, n - feito, pos + feito)
                if not b:
                    raise OSError("despejo do #grupo_json truncado")
                partes.append(b)
                feito += len(b)
        return "[" + b"".join(partes)[:-1].decode("utf-8", "surrogatepass") + "]"


def _ord_chave(cp):
    """Ordem natural de uma chave da origem ('2' antes de '10')."""
    return tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in cp.split("|"))


def data_composta(ano, mes, dia=1):
    """(data, pendência) de colunas numéricas; vazio/zero: (None, None); inválida: (None, valor_fora_do_dominio)."""
    try:
        if ano in (None, 0, "") or mes in (None, 0, ""):
            return None, None
        return datetime.date(int(str(ano).strip()), int(str(mes).strip()), int(str(dia or 1).strip())), None
    except (TypeError, ValueError):
        return None, "valor_fora_do_dominio"


def data_hora_composta(data, hora, hora_ref=None, com_ref=False):
    """(data e hora, pendência) de uma coluna de data e outra de hora (`#data_hora:D,H`). Com `com_ref` (`#data_hora:
    D,H,R`), a hora MENOR que a hora de referência R válida (início na mesma data) cai no dia seguinte, com a
    pendência baixa virada_de_dia."""
    x, pr = _data_hora(data, hora)
    if x is None or not com_ref or not _tem_hora(hora):
        return x, pr
    r, prr = _data_hora(data, hora_ref)
    if r is None or prr or not _tem_hora(hora_ref) or x >= r:
        return x, pr
    return x + datetime.timedelta(days=1), "virada_de_dia"


def data_hora_fim_do_dia(data, hora, data_ini, hora_ini):
    """S10-R1: (fim, pendência) de `#data_hora:DATA_FIM,HORA_FIM,DATA_INI,HORA_INI`: a hora final 00:00 na MESMA data
    do início quer dizer "até o fim do dia" (a origem grava o dia inteiro indisponível como 00:00 a 00:00): o fim vira
    00:00 do dia seguinte, com a pendência baixa `fim_do_dia`. Fora disso, o `#data_hora:D,H` de sempre (o fim antes
    do início segue recusado pelo CHECK, visível)."""
    x, pr = _data_hora(data, hora)
    if x is None or not _tem_hora(hora) or x.time() != datetime.time():
        return x, pr
    i, _ = _data_hora(data_ini, hora_ini)
    if i is None or i.date() != x.date():
        return x, pr
    return x + datetime.timedelta(days=1), "fim_do_dia"


def _tem_hora(h):
    return h is not None and not (isinstance(h, (str, bytes, bytearray)) and not sentinela.aplicar("texto", h)[0])


def _data_hora(data, hora):
    d, pr = sentinela.aplicar("data", data)
    if d is None:
        return None, pr
    if isinstance(d, datetime.datetime):
        d = d.date()
    if hora is None or (isinstance(hora, (str, bytes, bytearray)) and not sentinela.aplicar("texto", hora)[0]):
        return datetime.datetime.combine(d, datetime.time()), None
    if isinstance(hora, datetime.datetime):
        h, pr = hora.time(), None
    elif isinstance(hora, datetime.time):
        h, pr = hora, None
    else:
        h, pr = sentinela.aplicar("hora_hhmm", hora)
    return (None, pr) if h is None else (datetime.datetime.combine(d, h), None)


class _Marca(str):
    """Marca de item desdobrado no modelo da linha (`#item`, `#item2`.., `#rotulo`, `#rotulo2`..)."""


def codigo_derivado(texto, n, prefixo=""):
    """(código, mudou): `prefixo` + texto se couber em n (o prefixo de domínio separa códigos de tabelas da origem que
    vão para o mesmo cadastro, sem pendência); senão prefixo + início + '~' + 8 hex do SHA-256 do texto (estável),
    com mudou=True (pendência baixa codigo_derivado)."""
    if texto is None:
        return None, False
    if len(prefixo) + len(texto) <= n:
        return prefixo + texto, False
    h = hashlib.sha256(texto.encode("utf-8")).hexdigest()[:8]
    return (prefixo + texto)[:max(0, n - 9)].rstrip() + "~" + h, True


class _TodasFk(frozenset):
    """recusas-e2 U1: conjunto de FKs que contém toda coluna (conta o que a trava conferiria se soubesse as FKs)."""
    def __contains__(self, _):
        return True


def preparar_fks(mapa_exec, cr, esquema=None):
    """recusas-e2 U1: sem DDL no container, as FKs do banco de destino (information_schema) entram em
    `mapa_exec["fks_colunas"]` antes do `planejar`, para a trava da referência gerada com regra explícita
    (regra_desliga_referencia) valer também no plano de quem tem conexão. `cr` no banco do cliente ou, com `esquema`,
    em qualquer banco (o do cliente pelo nome). Sem `cr` ou com a fonte já presente: nada."""
    if cr is None or mapa_exec.get("ddl") or "fks_colunas" in mapa_exec:
        return mapa_exec
    if esquema is None:
        mapa_exec["fks_colunas"] = paralelo.fk_colunas_banco(cr)
    else:
        with cr.cursor() as c:
            c.execute("SELECT DISTINCT TABLE_NAME, COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE"
                      " WHERE TABLE_SCHEMA=%s AND REFERENCED_TABLE_NAME IS NOT NULL", (esquema,))
            mapa_exec["fks_colunas"] = frozenset((t, col) for t, col in c.fetchall())
    return mapa_exec


def planejar(mapa_exec, presentes, excluir=frozenset(carga.ORDEM)):
    """Plano de carga em ordem do mapa: uma entrada por tabela carregável PRESENTE na origem com coluna declarada.
    Sem banco e sem Firebird (teste de unidade). recusas-e2 U1: sem DDL e sem `fks_colunas` (ver `preparar_fks`), a
    trava da referência gerada não sabe quais colunas são FK: as colunas que ela deixaria de conferir saem num AVISO
    explícito no stderr (log do worker), nunca caladas."""
    geradas = {}
    for c in mapa_exec.get("colunas", []):
        geradas.setdefault(c["tabela"], {})[c["coluna"]] = c
    valores = {}
    for v in mapa_exec.get("valores", []):
        valores.setdefault((v["tabela"], v["coluna"], v["destino"]), {})[v["valor_origem"]] = v["valor_destino"]
    decl = {}
    for c in mapa_exec.get("colunas_decl", []):
        if (c.get("destino") or "").count(".") == 1:
            decl.setdefault(c["tabela"], []).append(c)
    quebras = {(d["tabela"], d["depende_de"]) for d in mapa_exec.get("deps", []) if d.get("quebra")}
    derivados = {c["tabela"] for c in mapa_exec.get("colunas_decl", []) if c["coluna"].startswith("#codigo_derivado:")}
    plano = []
    desliga = []  # recusas-e2 R1
    sem_fk = not mapa_exec.get("ddl") and "fks_colunas" not in mapa_exec  # U1: a trava gerada sem fonte de FKs
    nao_conferidas = []
    for r in sorted(mapa_exec["tabelas"], key=lambda r: int(r["ordem"]) if (r.get("ordem") or "").isdigit() else 10**9):
        t = r["tabela"]
        if not r.get("tabelas_destino") or t in excluir or t not in presentes or t not in decl:
            continue
        dts = mapa.principal_e_destinos(r["tabelas_destino"], decl[t])
        opcoes = mapa.opcoes_destino(decl[t])
        cols = {dt: [] for dt in dts}
        for c in decl[t]:
            dt, dc = c["destino"].split(".")
            g = geradas.get(t, {}).get(c["coluna"], {})
            rd = mapa.referencia_declarada(c)
            passos = mapa.passos_ref(rd) if rd and not mapa.ref_simples(rd) else None
            rx = mapa.regra_desliga_referencia(c, g, mapa_exec.get("ddl") or mapa_exec.get("fks_colunas"))
            if rx:  # recusas-e2 R1: a regra explícita desligaria a referência (código cru gravado como id): recusa
                desliga.append("%s.%s -> %s (regra %s)" % (t, c["coluna"], c["destino"], rx))
            elif sem_fk and mapa.regra_desliga_referencia(c, g, _TodasFk()):
                nao_conferidas.append("%s.%s -> %s" % (t, c["coluna"], c["destino"]))
            dp = c.get("depara") or g.get("depara") or ""
            termina_em_coluna = bool(passos) and "coluna" in passos[-1]
            # terminada em coluna, o valor vem do pai: a regra gerada da coluna desta tabela não vale para ele
            regra = c.get("regra") or ("texto" if termina_em_coluna else "chave_origem" if rd else g.get("regra") or "")
            col = {"coluna": c["coluna"], "destino": dc, "regra": regra or ("texto" if passos else ""),
                   "depara": dp, "referencia": rd or g.get("referencia") or "",
                   "valores": valores.get((t, c["coluna"], c["destino"]), {}) if dp == "valores" else None}
            if passos:  # só a referência composta, alternativa ou encadeada leva os passos
                col["passos"] = passos
            if c["coluna"].startswith("#dias:"):  # a regra declarada vale para o VALOR (nunca a gerada/da referência)
                col["regra"] = c.get("regra") or ""
            if c["coluna"].startswith("#data_hora_mais:"):  # a regra declarada vale para os MINUTOS
                col["regra"] = c.get("regra") or ""
            if c["coluna"].startswith(("#dif:", "#soma:", "#texto_junto:")):  # a regra vale para o RESULTADO
                col["regra"] = c.get("regra") or ""
            via = (c.get("via") or "").split(";")
            for o in mapa.OPCOES_COLUNA + ("por_pai",):
                if o in via:
                    col[o] = True
            cod = [x[4:] for x in via if x.startswith("cod:")]
            if cod:
                col["cod"] = mapa.cod_spec(cod[0])
            cdp = [x[11:] for x in via if x.startswith("cod_depois:")]
            if cdp:  # recusas-fase3 (R3a, correção): o id achado pelo `cod:` acha a linha de outra tabela pela FK
                col["cod_depois"] = mapa.cod_spec(cdp[0])
            ctiss = [x[9:] for x in via if x.startswith("cod_tiss:")]
            if ctiss:  # recusas-fase3 (R4, correção): o termo só na terminologia de número TISS declarado
                col["cod_tiss"] = ctiss[0]
            fpp = [x[17:] for x in via if x.startswith("fim_pela_proxima:")]
            if fpp:  # S10-R1: fim invertido = início da próxima do grupo, ou o fim do pai (ex.: a alta), ou vigente
                col["fim_pela_proxima"] = fpp[0]
            psq = [x[23:] for x in via if x.startswith("pendencia_se_reemissao:")]
            if psq:  # rodada G (G3-3): `#grupo_seq@` maior que 1 (o mesmo número reemitido na origem) deixa o aviso
                col["pendencia_se_reemissao"] = psq[0]
            pem = [x[7:] for x in via if x.startswith("pai_em:")]
            if pem:  # rodada J (J-2b): a referência liga ao pai gravado no alternativo <destino> (a FK aponta para ele)
                col["pai_em"] = pem[0]
            psn = [x[18:] for x in via if x.startswith("pendencia_se_nulo:")]
            if psn:  # recusas-fase2: valor final NULL deixa a pendência nomeada (o destino continua NULL)
                col["pendencia_se_nulo"] = psn[0]
            pfs = [x[18:] for x in via if x.startswith("pendencia_fora_se:")]
            if pfs:  # CPE-D3: a coluna anulada pelo próprio `se:` deixa a pendência média nomeada
                col["pendencia_fora_se"] = pfs[0]
            ppd = [x[20:] for x in via if x.startswith("presumida_pendencia:")]
            if ppd:  # G1: a presumida que grava deixa também esta pendência média (ver mapa._PRESUMIDA_PENDENCIA)
                col["presumida_pendencia"] = ppd[0]
            pse = [mapa.condicao(x[13:]) for x in via if x.startswith("pendencia_se:")]
            if pse and pse[0]:  # recusas-fase3 (R2g, correção): condição só da pendência, não do valor
                col["pendencia_se"] = pse[0]
            nse = [mapa.condicao(x[11:]) for x in via if x.startswith("nulo_so_se:")]
            if nse:  # rodada J (J-16): a referência sem par só fica NULL onde a condição vale; fora, recusa
                col["nulo_so_se"] = nse[0] or {"invalida": True}
            se = [mapa.condicao(x[3:]) for x in via if x.startswith("se:")]
            if se and se[0]:
                col["se"] = se[0]
            rse = [mapa.condicao(x[14:]) for x in via if x.startswith("redundante_se:")]
            if rse:  # correção R2b: prova do redundante por linha (todas valem)
                col["redundante_se"] = [x or {"invalida": True} for x in rse]
            lse = [mapa.condicao(x[8:]) for x in via if x.startswith("lixo_se:")]
            if lse:  # R3a: prova do lixo por linha (todas valem)
                col["lixo_se"] = [x or {"invalida": True} for x in lse]
            rg = [x[17:] for x in via if x.startswith("redundante_gemea:")]
            if rg:  # correção R2b: outra linha desta tabela com os mesmos valores já gravada
                col["redundante_gemea"] = tuple(y for y in rg[0].split(",") if y)
            esp = [mapa.espelho_spec(x) for x in via if x.startswith("espelho:")]
            if esp and esp[0]:
                col["espelho"] = esp[0]
            if c["coluna"] == "@vigencia_carga" or c["coluna"].startswith("#vigencia") or (
                    c["coluna"] in ("=@data_carga", "=~@data_carga") and _DESTINO_VIGENCIA.search(dc)):
                col["vigencia"] = c["coluna"][10:].split(",") if c["coluna"].startswith("#vigencia:") else None
            tabs = [x["tabela"] for x in passos or [] if "tabela" in x]
            pai = (tabs[-1] if tabs and not termina_em_coluna else "") if passos else \
                (rd or g.get("referencia") or "") if not _especial(c["coluna"]) else ""
            if pai in derivados:
                col["pai_derivado"] = pai  # conciliação filho -> pai (ADR 0007, item 19)
            cols[dt].append(col)
        filtros = [f for c in decl[t] for x in (c.get("via") or "").split(";") if x.startswith("so_se:")
                   for f in [mapa.condicao(x[6:])] if f]
        for c in decl[t]:  # recusas-fase3: o so_se da própria coluna sem encadeada conhece a regra dela
            for f in filtros:
                if f["coluna"] == c.get("coluna") and not f.get("passos") and c.get("regra") in ZERO_NULO \
                        and any(x.startswith("so_se:") for x in (c.get("via") or "").split(";")):
                    f["regra_coluna"] = c["regra"]
        chave = [x for x in (r.get("chave") or "").split(",") if x]
        lidas = list(chave)

        def ler(nome):
            if nome and nome not in lidas:
                lidas.append(nome)
        for dt in dts:  # J-14: a coluna que ordena as versões (`ultima_vence:`) é lida mesmo sem destino
            ler((opcoes.get(dt) or {}).get("ultima_vence"))
        for dt in dts:
            for c in cols[dt]:
                n = c["coluna"]
                if n.startswith("#data:") or n.startswith("#data_hora:") or n.startswith("#dias:"):
                    for x in n.split(":", 1)[1].split(","):
                        ler(None if x.startswith("=") else x)
                for x in (fontes_especial(n) if _especial(n) else [n]):
                    ler(x)
                if c.get("passos"):
                    for x in mapa.colunas_da_linha(c["passos"][0]):
                        ler(x)
                if c.get("se"):
                    _ler_cond(c["se"], ler)
                if c.get("pendencia_se") and "coluna" in c["pendencia_se"]:  # rodada G (G1): as colunas do aviso
                    _ler_cond(c["pendencia_se"], ler)
                if c.get("nulo_so_se") and "coluna" in c["nulo_so_se"]:  # J-16
                    _ler_cond(c["nulo_so_se"], ler)
                for cd in list(c.get("redundante_se") or ()) + list(c.get("lixo_se") or ()):  # R2b, R3a
                    if "coluna" in cd:
                        _ler_cond(cd, ler)
                for x in c.get("redundante_gemea") or ():
                    ler(x)
                if c.get("espelho") and c["espelho"]["edicao_coluna"]:
                    ler(c["espelho"]["edicao_coluna"])
            if (opcoes.get(dt) or {}).get("se") and "coluna" in opcoes[dt]["se"]:
                _ler_cond(opcoes[dt]["se"], ler)
            ae = ((opcoes.get(dt) or {}).get("aplicar_em") or {}).get("se")  # recusas-fase3 (R2b)
            if ae and "coluna" in ae:
                _ler_cond(ae, ler)
            for spec, _ in opcoes.get(dt, {}).get("desdobrar", []):
                for col in spec.split("+"):
                    ler(col)
            for pres, aus in (opcoes.get(dt, {}).get("desdobrar_cond") or {}).values():  # R4
                for col in pres + aus:
                    ler(col)
            for col in opcoes.get(dt, {}).get("agrupar", []):
                ler(col)
        for f in filtros:
            _ler_cond(f, ler)
        ligacoes = [lg for c in decl[t] for x in (c.get("via") or "").split(";") if x.startswith("ligar_espelho:")
                    for lg in [mapa.ligar_espelho_spec(x)] if lg]
        for lg in ligacoes:
            _ler_cond(lg["cond"], ler)
            ler(lg["coluna"])
        retratos = {}
        for dt in dts:
            for c in cols[dt]:
                sr = mapa.spec_retrato(c["coluna"])
                if sr is not None:
                    retratos[c["coluna"][8:] if c["coluna"].startswith("#sha256:") else c["coluna"]] = sr
                    for x in sr["extras"]:
                        ler(x)
        regras = {n: (geradas.get(t, {}).get(n, {}).get("regra") or "texto") for n in lidas}
        for c in decl[t]:
            if c.get("regra") and not _especial(c["coluna"]) and c["coluna"] in regras \
                    and not mapa.referencia_declarada(c):
                regras[c["coluna"]] = c["regra"]
        segredos = {fonte_especial(c["coluna"]) for c in decl[t] if c["coluna"].startswith(("#cofre:", "#senha"))}
        plano.append({"tabela": t, "chave": chave, "destinos": dts, "colunas": cols, "lidas": lidas,
                      "retrato": {n: r for n, r in regras.items() if n not in segredos},
                      "retratos": retratos, "segredos": segredos,
                      "regras_geradas": {n: g.get("regra") or "" for n, g in geradas.get(t, {}).items()},
                      "estrategia": r.get("estrategia", ""), "opcoes": {dt: opcoes.get(dt, {}) for dt in dts},
                      "filtros": filtros, "ligacoes": ligacoes,
                      "ordem_gravacao": mapa.ordem_gravacao(dts, {dt: [c["coluna"] for c in cols[dt]] for dt in dts},
                                                            opcoes)[0],
                      "duas_fases": {p for f, p in quebras if f == t} | {t},
                      "gemeas": sorted({c["redundante_gemea"] for dt in dts for c in cols[dt]
                                        if c.get("redundante_gemea")})})
    if nao_conferidas:  # U1: a trava não some calada
        print("AVISO planejar: sem DDL e sem as FKs do banco (fks_colunas), a trava da referência gerada com regra "
              "explícita NÃO conferiu %d coluna(s): %s" % (len(nao_conferidas), "; ".join(nao_conferidas[:20])),
              file=sys.stderr, flush=True)
    if desliga:  # recusas-e2 R1: nunca grava o código cru da origem no lugar do id; o mapa é corrigido antes
        raise ErroCarga("mapa recusado no preparo do plano: regra explícita desliga a referência em %d coluna(s) "
                        "(o motor gravaria o código cru da origem como id; tire a regra ou use chave_origem): %s"
                        % (len(desliga), "; ".join(desliga[:20])))
    return plano


def _inteiro(v):
    """Inteiro de um número ou texto de dígitos (recusas-fase2, `#seq_livre`); None se não for inteiro."""
    try:
        x = v if isinstance(v, decimal.Decimal) else decimal.Decimal(str(v).strip())
    except (decimal.InvalidOperation, ValueError, TypeError):
        return None
    return int(x) if x.is_finite() and x == x.to_integral_value() else None


def _eh_zero(v):
    return isinstance(v, (int, float, decimal.Decimal)) and not isinstance(v, bool) and v == 0


def _ordem_versao(data, chave):
    """J-14 (decisão 128): ordem da versão da origem em texto comparável: a data (vazia antes de qualquer data) e, no
    empate, a chave da origem (numérica comparada como número)."""
    if data is None:
        d = "0000-00-00 00:00:00.000000"
    elif isinstance(data, datetime.datetime):
        d = data.strftime("%Y-%m-%d %H:%M:%S.%f")
    elif isinstance(data, datetime.date):
        d = data.strftime("%Y-%m-%d 00:00:00.000000")
    elif isinstance(data, int) and not isinstance(data, bool) and data >= 0:
        d = str(data).rjust(40, "0")  # J-20 (decisão 142): `ultima_vence:` pela chave numérica da origem (ex.: ID)
    else:
        d = str(data)
    k = str(chave)
    return "%s|%s" % (d, k.rjust(40, "0") if k.isdigit() else k)


def _valor_legivel(x):
    """Valor da origem como o cliente o lê no histórico da mescla (texto; data ISO; número canônico)."""
    if isinstance(x, (bytes, bytearray)):
        return "sha256:" + hashlib.sha256(x).hexdigest()
    if isinstance(x, (datetime.date, datetime.time)):
        return x.isoformat()
    if isinstance(x, (int, decimal.Decimal, float, bool)):
        return canon(x)
    return str(x)


def _ao_menos(a, b):
    """Estado do mecanismo: o do destino vale pelo menos o da origem (numérico) ou é igual."""
    try:
        return decimal.Decimal(str(a)) >= decimal.Decimal(str(b))
    except (decimal.InvalidOperation, ValueError, TypeError):
        return canon(a) == canon(b)


def _passos_em_duas_fases(c, p):
    """Referência por passos (chave alternativa, composta ou encadeada) terminada na tabela de uma aresta declarada em
    duas fases (`declarado/ciclos.tsv`) e sem `@coluna`: a chave do pai sai da origem agora e o id é gravado no fim
    (fase 2), como a referência simples (rodada 4: unidade -> profissional pelo CPF, ciclo com o profissional)."""
    ps = c.get("passos")
    return bool(ps) and not _especial(c["coluna"]) and "tabela" in ps[-1] and not ps[-1].get("coluna_destino") \
        and ps[-1]["tabela"] in p["duas_fases"] and ps[-1]["tabela"] != p["tabela"] and not c.get("cod")


def _ler_cond(cond, ler):
    for sub in cond.get("ou") or cond.get("todas") or ():  # rodada J (J-4): condição composta
        _ler_cond(sub, ler)
    ler(cond["coluna"])
    if cond.get("difere"):  # rodada F (C2): a outra coluna do `COL<>OUTRA`
        ler(cond["difere"])
    if cond.get("igual"):  # rodada G (G1): a outra coluna do `COL==OUTRA`
        ler(cond["igual"])
    if cond.get("alguma"):  # rodada K (K2): a outra coluna do `COL|OUTRA`
        ler(cond["alguma"])
    if cond.get("ordem"):  # CPE-D3: a outra coluna do `COL<=OUTRA`
        for x in cond["ordem"][1:]:
            if x:
                ler(x)
    if cond.get("comparar_pai"):  # rodada J (J1): a coluna da encadeada do `COL<=[OUTRA>T>X]`
        ler(cond["comparar_pai"][1])
    if cond.get("passos"):
        for x in mapa.colunas_da_linha(cond["passos"][0]):
            ler(x)


# recusas-fase3: regras de coluna em que o zero é "sem valor"; o `so_se:` sem lista da mesma coluna as aplica antes
ZERO_NULO = frozenset(("inteiro_zero_nulo",))


class _PendCol(tuple):
    """recusas-fase3 (R3a, correção): pendência (regra, gravidade) com `col` = (destino, coluna) da declaração que a
    gerou. Igual à tupla comum em todo o resto (comparação, `in`, desempacotar no _pendencia)."""


def _classe_valor(v, dominio=False):
    """W1 (diagnóstico): a classe do valor da origem para o detalhe da pendência, nunca o dado de pessoa: `vazio`,
    `num(N)` (N dígitos), `txt(N)` (N caracteres), `data`, `bin(N)`; o próprio valor (`cod=X`) só em coluna de domínio
    (com de-para) e código curto (até 3 caracteres alfanuméricos), que não identifica ninguém."""
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "bin(%d)" % len(v)
    if isinstance(v, (datetime.date, datetime.time)):
        return "data"
    s = "" if v is None else ("1" if v is True else "0" if v is False else str(v)).strip()
    if not s:
        return "vazio"
    if dominio and len(s) <= 3 and s.isalnum():
        return "cod=%s" % s
    if isinstance(v, (int, float, decimal.Decimal)) or re.fullmatch(r"[+-]?\d+([.,]\d+)?", s):
        return "num(%d)" % sum(ch.isdigit() for ch in s)
    return "txt(%d)" % len(s)


def _detalhe_coluna(nome, dt, dc, cls):
    """W1: `<coluna da origem>><destino>.<coluna>:<classe>` no limite do `detalhe` (VARCHAR(80)); corta a origem."""
    cauda = ">%s.%s:%s" % (dt, dc, cls)
    return (str(nome)[:max(8, 80 - len(cauda))] + cauda)[:80]


def _detalhar(pend, n0, col):
    """W1: as pendências acrescentadas a `pend` a partir de `n0` pela declaração `col` = (destino, coluna, nome da
    origem, valor cru, de domínio) ganham o detalhe (`det`); a classe vem do valor que a regra testou (`val`, posto
    no ponto da pendência) ou do valor cru da coluna."""
    if col is None:
        return
    dt, dc, nome, raw, dom = col
    for i in range(n0, len(pend)):
        x = pend[i]
        if len(x) != 2 or getattr(x, "det", None) is not None:
            continue
        if not isinstance(x, _PendCol):
            x = _PendCol(x)
            pend[i] = x
        v = getattr(x, "val", None)
        x.det = _detalhe_coluna(nome, dt, dc, v if v is not None else _classe_valor(raw, dom))


def _pa(x):
    """W1: os argumentos do `_pendencia` de uma pendência (regra, gravidade[, detalhe])."""
    d = getattr(x, "det", None)
    return (x[0], x[1], d) if d is not None and len(x) == 2 else x


def _usados_pelo(p, alt):
    """rodada J (J-2b): destinos da tabela que o alternativo `alt` usa por `@id:<destino>` (o `senao_destino` os
    mantém: a unidade de prescrição gravada ou adotada na linha vale para o principal e para o alternativo)."""
    return {c["coluna"][4:] for c in (p.get("colunas") or {}).get(alt, ()) if c["coluna"].startswith("@id:")}


def _alternativos(p):
    """Destinos alternativos (`senao_destino:`) das opções da tabela."""
    return {(o or {}).get("senao_destino", {}).get("destino") for o in (p.get("opcoes") or {}).values()} - {None}


def _colunas_cond(cond):
    """Colunas da origem que a condição de linha lê; None se alguma vem pela encadeada (`>`)."""
    out = set()
    for sub in (cond.get("ou") or ()) + tuple(cond.get("todas") or ()):
        r = _colunas_cond(sub)
        if r is None:
            return None
        out |= r
    for k in ("coluna", "difere", "alguma"):
        if cond.get(k):
            if ">" in cond[k]:
                return None
            out.add(cond[k])
    return out


def _fora_do_bloco(p):
    """`aplicar_em` ou `senao_destino` numa opção: a adoção segue linha a linha. J-2b (revisão, decisão 122): o
    `senao_destino` só vai à gravação em bloco na tabela da lista explícita `CONECTOR_SENAO_BLOCO_TABELAS` (padrão
    vazio: todas linha a linha; a tabela entra na lista só com a equivalência bloco x linha a linha provada no banco,
    test_j2b_componente_protocolo.BlocoIgualLinhaALinha), com pelo menos um destino adotado e todos os adotados usados
    (`@id:`) pelo alternativo (a linha grava o mesmo secundário no principal e no alternativo)."""
    ops = p.get("opcoes") or {}
    lista = frozenset(x for x in os.environ.get("CONECTOR_SENAO_BLOCO_TABELAS", "").split(",") if x)
    adotados = [d for d, od in ops.items() if (od or {}).get("adotar")]
    return any((o or {}).get("aplicar_em") or ((o or {}).get("senao_destino") and not (
        p["tabela"] in lista and adotados and all(
            d in _usados_pelo(p, o["senao_destino"]["destino"]) for d in adotados))) for o in ops.values())


def _marcar_coluna(pend, n0, dt, dc):
    """recusas-fase3 (R3a, correção): as `pai_inexistente` acrescentadas a `pend` a partir de `n0` pela declaração da
    coluna `dc` de `dt` ganham a identidade da coluna (o `senao_destino` olha só as da coluna declarada)."""
    for i in range(n0, len(pend)):
        if pend[i][0] in ("pai_inexistente", "pai_desviado") and getattr(pend[i], "col", None) is None:
            x = _PendCol(pend[i])
            x.col = (dt, dc)
            x.dest = getattr(pend[i], "dest", None)
            x.det, x.val = getattr(pend[i], "det", None), getattr(pend[i], "val", None)
            pend[i] = x


def _nulos_por_pendencia(pend):
    """J-20: `destino.coluna` que ficou nula nesta linha por referência não resolvida (pai pendente, ambíguo ou
    inexistente), pelo detalhe da pendência (`<origem>><destino>.<coluna>:<classe>`)."""
    return frozenset(x.det.rsplit(">", 1)[-1].rsplit(":", 1)[0] for x in pend
                     if x[0] in ("pai_pendente", "pai_ambiguo", "pai_inexistente") and getattr(x, "det", None))


def _adocao_barrada(op, dt, pnul):
    """J-20 (decisões 141 e 142): na adoção com `ultima_vence:`, a coluna de `adotar_nulo:` que ficou NULL por
    referência não resolvida não casa com o NULL da origem (seria vínculo presumido: o horário de um componente não
    achado adotaria o do item inteiro): a linha grava a própria e a colisão segue visível."""
    return bool(op.get("ultima_vence")) and any("%s.%s" % (dt, a) in pnul for a in op.get("adotar_nulo") or ())


def _marcar_destino(pend, n0, dt):
    """recusas fase 3 (motor da suíte): as pendências acrescentadas a `pend` a partir de `n0` ganham o destino que as
    gerou (`dest`); o `senao_destino` descartado tira as do alternativo (nunca gravado)."""
    for i in range(n0, len(pend)):
        if getattr(pend[i], "dest", None) is None:
            x = _PendCol(pend[i])
            x.col = getattr(pend[i], "col", None)
            x.dest = dt
            x.det, x.val = getattr(pend[i], "det", None), getattr(pend[i], "val", None)
            pend[i] = x


def _regra_sem_id(pend, idx):
    """CPE-D2: regra da recusa do complemento cujo `id` nenhuma declaração achou: `pai_ambiguo` quando alguma achou
    vários pais (chave alternativa repetida), senão `pai_inexistente`."""
    return "pai_ambiguo" if any(pend[i][0] == "pai_ambiguo" for i in idx) else "pai_inexistente"


_ID_CRIADO = object()  # recusas fase 3: posição `id` do resumo da linha criada (`complementa_ou_cria`), trocada pelo id


def _valor_ordem(x, linha, hora):
    """CPE-D4 (revisão do D3): o lado do `COL<=OUTRA` pronto para comparar. Data sentinela ou nula: None. Com `+HORA`,
    a data e hora montada como o `#data_hora:COL,HORA` (o mesmo valor gravado no destino); data sem hora contra data e
    hora: a data vira 00h00 do dia (em Python, date <= datetime é TypeError)."""
    if x is None or _data_sentinela(x):
        return None
    if hora:
        return _data_hora(x, linha.get(hora))[0]
    if isinstance(x, datetime.date) and not isinstance(x, datetime.datetime):
        return datetime.datetime.combine(x, datetime.time())
    return x


def _data_sentinela(v):
    """recusas-fase3 (R3a, correção): o valor é a data sentinela da origem (1899-12-30, 1900-01-01 ou ano < 1800)."""
    if isinstance(v, datetime.datetime):
        v = v.date()
    if isinstance(v, str):
        try:
            v = datetime.date.fromisoformat(v.strip()[:10])
        except ValueError:
            return False
    return isinstance(v, datetime.date) and (v in sentinela.SENTINELAS_DATA or v.year < 1800)


def _fecho(c):
    """recusas-fase3: regra de fechamento do pai inexistente declarada na coluna (lixo ou redundante) ou None."""
    return carga.DESCARTADA_LIXO if c.get("pai_inexistente_lixo") else \
        carga.DESCARTADA_REDUNDANTE if c.get("pai_inexistente_redundante") else None


def _texto_cmp(v):
    """rodada F (C2): valor comparável do `COL<>OUTRA` (texto aparado; bytes decodificados; hora e data pelo ISO)."""
    if isinstance(v, (bytes, bytearray)):
        v = bytes(v).decode("utf-8", "replace")
    return v.isoformat() if hasattr(v, "isoformat") else str(v).strip()


def _comparar(v, op, lim):
    """recusas-fase3 (R2b): comparador numérico do `so_se:`/`se:` (`>`, `>=`, `<`, `<=`)."""
    if v is None or isinstance(v, bool):
        return False
    try:
        x = decimal.Decimal(_texto_cmp(v).replace(",", "."))  # V-2 (101a): bytes do leitor decodificados
    except (decimal.InvalidOperation, ValueError):
        return False
    if not x.is_finite():
        return False
    lim = decimal.Decimal(lim)
    return {">": x > lim, ">=": x >= lim, "<": x < lim, "<=": x <= lim}[op]


def canon(v, precisao=None):
    """Forma canônica de um campo na soma (mesma dos dois lados): texto em bytes CP1252, decimal normalizado, hora
    como TIME, data e hora truncadas à precisão do destino."""
    tv = type(v)  # carga-velocidade V1-b: os tipos mais comuns pelo tipo exato, antes da cadeia de isinstance
    if tv is str or v is None:
        return carga.fmt(v)
    if tv is int or tv is decimal.Decimal:
        d = decimal.Decimal(v).normalize()
        return format(d, "f") if d else "0"
    if isinstance(v, datetime.timedelta):  # TIME relido do MariaDB
        s = int(v.total_seconds())
        v = datetime.time(s // 3600 % 24, s // 60 % 60, s % 60, v.microseconds)
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, decimal.Decimal)) and not isinstance(v, bool):
        d = decimal.Decimal(v).normalize()
        return format(d, "f") if d else "0"
    if isinstance(v, datetime.time):
        return v.isoformat()
    return carga.fmt(v)


_HD_RELER = bytes(32)  # ESC-C: resumo do destino a reler no bloco, depois do UPDATE em lote (`_rl_reler`)


class _AvisoNoLote(Exception):
    """INSERT de várias linhas que gerou aviso (conversão silenciosa): o lote é desfeito e refeito em pedaços."""


class _PADRAO(str):
    """Marca, no resumo, a coluna que ficou com o padrão do destino (trocada pelo valor relido depois do INSERT)."""


_OCUPADO = object()  # #seq_livre: número do grupo já gravado por uma linha carregada


def _truncar(v, precisao, escala=None):
    """Data e hora na precisão de fração do destino (o que volta do banco é igual ao que foi gravado). PAR-D: decimal
    com mais casas que a escala da coluna DECIMAL vai arredondado como o MariaDB grava (metade para longe do zero);
    sem isso o resumo da origem (ex.: 4 casas do ponto flutuante) nunca bate com o relido (2 casas) e a linha vira
    edição no destino e conflito a cada Sincronizar."""
    if type(v) is decimal.Decimal:
        if escala is not None and v.is_finite() and v.as_tuple().exponent < -int(escala):
            return v.quantize(decimal.Decimal(1).scaleb(-int(escala)), rounding=decimal.ROUND_HALF_UP)
        return v
    if precisao is None or not isinstance(v, (datetime.datetime, datetime.time)):
        return v
    q = 10 ** (6 - min(6, int(precisao)))
    return v.replace(microsecond=(v.microsecond // q) * q)


# V3b (recusas-fase2): concorrentes avaliadas mesmo com a coluna já preenchida, pelo efeito fora dela (o segredo vai
# ao cofre, o arquivo ao armazenamento, o número livre é reservado)
_CONCORRENTE_COM_EFEITO = ("#cofre:", "#arquivo:", "#seq_livre:")

# carga-velocidade V1-b: o tipo de cada declaração em `_valores` (antes uma cadeia de `startswith` a cada linha),
# classificado uma vez por (tabela, destino) em `_plano_colunas`, na MESMA ordem de prioridade da cadeia antiga
(_K_CONV, _K_PULA, _K_ITEM, _K_PRES, _K_POR_PAI, _K_CONST, _K_VIG, _K_ESTAB, _K_UNICO, _K_SEQ, _K_SEQ_LIVRE,
 _K_SEQ_FAIXA, _K_RETRATO, _K_GRUPO_LEIT, _K_GRUPO, _K_FILHOS, _K_DH_MAIS, _K_SHA, _K_COD_DER, _K_DATA, _K_DATA_HORA,
 _K_DIAS, _K_ARIT, _K_ARQ, _K_COFRE, _K_SENHA, _K_SENHA_HASH) = range(27)
_K_TUSS = 27  # recusas-e2 (Y1): `@tuss` / `@tuss_codigo`, o termo TUSS achado pela ligação `ligar_espelho:tuss:`
_TUSS_COD = re.compile(r"[0-9]{8,10}")
# Y3: o termo TUSS que a ligação aceita: terminologia ativa (não excluída), termo oficial (não item do hospital) ativo,
# sem fim de vigência vencido e da edição vigente da terminologia (quando ela está registrada)
_TUSS_UTIL = (" AND g.ativo AND g.excluido_em IS NULL AND t.ativo AND NOT t.item_hospital"
              " AND (t.vigencia_fim IS NULL OR t.vigencia_fim >= CURDATE())"
              " AND (g.edicao_vigente_terminologia_edicao_id IS NULL"
              " OR t.terminologia_edicao_id = g.edicao_vigente_terminologia_edicao_id)")


_SEM_DESP = {}  # V1-b: leitura só (instância sem `__init__`, nos testes)


def _tipo_declaracao(c):
    """V1-b: o ramo de `_valores` da declaração `c` (só depende do nome e das chaves fixas da declaração)."""
    nome = c["coluna"]
    if nome == "@id" or nome.startswith("@id:") or nome.startswith("#item@"):
        return _K_PULA
    if nome in ("@tuss", "@tuss_codigo"):
        return _K_TUSS
    if mapa.eh_item(nome) or nome.startswith("#codigo_item:"):
        return _K_ITEM
    if nome.startswith("=~"):
        return _K_PRES
    if c.get("por_pai"):
        return _K_POR_PAI
    if nome.startswith("="):
        return _K_CONST
    if c.get("vigencia", False) is not False and "vigencia" in c:
        return _K_VIG
    for k, pre in ((_K_ESTAB, None), (_K_UNICO, "@unico:"), (_K_SEQ, "#seq:"), (_K_SEQ_LIVRE, "#seq_livre:"),
                   (_K_SEQ_FAIXA, "#seq_faixa:"), (_K_RETRATO, None), (_K_GRUPO_LEIT, ("#grupo_seq@", "#grupo_razao:", "#grupo_pausa:")),
                   (_K_GRUPO, "#grupo_"), (_K_FILHOS, "#filhos_"), (_K_DH_MAIS, "#data_hora_mais:"),
                   (_K_SHA, "#sha256:"), (_K_COD_DER, "#codigo_derivado:"), (_K_DATA, "#data:"),
                   (_K_DATA_HORA, "#data_hora:"), (_K_DIAS, "#dias:"), (_K_ARIT, ("#dif:", "#soma:", "#texto_junto:")),
                   (_K_ARQ, "#arquivo:"), (_K_COFRE, "#cofre:"), (_K_SENHA, "#senha:"), (_K_SENHA_HASH, "#senha_hash:")):
        if k == _K_ESTAB:
            if nome == "@estabelecimento":
                return k
        elif k == _K_RETRATO:
            if mapa.spec_retrato(nome) is not None:
                return k
        elif nome.startswith(pre):
            return k
    return _K_CONV

# B3: opções do destino SECUNDÁRIO com que a tabela grande continua na poda da X-1 (`_x1_fora`); provado pelo
# test_b3_memoria_varredura (o mesmo resultado que a carga sem a poda, CONECTOR_X1=0)
X1_OPCOES_SEGURAS = frozenset({"opcional", "se", "exige", "antes", "adotar", "agrupar"})
# ESC-D2: a soma no PRINCIPAL (`somar_na_adocao:`) não lê o de-para: a parcela acha o registro pela chave única no
# destino (`_somar_na_adocao`) e as outras parcelas pelo controle (`_parcelas_outras`, índice do id do destino)
# S10-VC (X-1, PRCHKGERAL 6,28 M fora da poda): a adoção no PRINCIPAL também não lê o de-para de outra chave: o destino
# adotado é achado no banco pela chave de adoção (`_adotar_implicita`, `_ad_chaves`), o dono pelo controle
# (`conector_origem` por id) e as versões de `ultima_vence:` por `versao_mescla_migracao` (`_ultima_vence`,
# `_rl_prefetch`); a linha só lê o próprio registro, que o prefetch do bloco traz
X1_PRINCIPAL_SEGURAS = frozenset({"somar_chave", "somar", "somar_fonte", "adotar", "adotar_nulo", "ultima_vence"})


def pendencias_coluna(r):
    """J-10: a coluna `pendencias` da conciliação é tudo o que a origem leu e o destino não tem como linha desta
    entidade: recusadas, descartadas com prova (lixo, redundante, coberta pelo espelho) e, no principal, as desviadas
    para o alternativo (J-8). Assim origem = destino + pendências fecha na tabela. Antes só as recusadas: execução 48,
    solicitante_externo 7.660 = 7.659 + 1 descartada_lixo (TBMEDSOL) aparecia como +1 (35 entidades com sobra)."""
    return (r["recusados"] + r.get("descartados_provados", 0)
            + (r.get("desviados", 0) if r.get("principal") else 0))


def principal_da_origem(mapa_exec, tab):
    """Destino principal de uma tabela da origem (o de `planejar`; sem declaração, o primeiro do mapa): a tabela que
    `ref:...@coluna` lê no destino (CargaMapa._principal; a conferência cria a mesma tabela no banco da fatia)."""
    r = next((r for r in mapa_exec.get("tabelas", []) if r["tabela"] == tab), {})
    decl = [c for c in mapa_exec.get("colunas_decl", [])
            if c["tabela"] == tab and (c.get("destino") or "").count(".") == 1]
    dts = mapa.principal_e_destinos(r.get("tabelas_destino") or "", decl) if decl else \
        [x for x in (r.get("tabelas_destino") or "").split(";") if x]
    if not dts:
        raise ErroCarga("ref:...@coluna a tabela sem destino no mapa: %s" % tab)
    return dts[0]


class _RidsVistos:
    """S8-CC (2): ids de registro já vistos numa tabela, um bit por id em faixas de 32.768 ids (4 KiB por faixa usada;
    ~0,1 B por id na numeração densa do destino), nunca um `int` num `set` (~60 B por linha). Id não inteiro ou
    negativo: sempre "já visto" (consulta o controle: correto, só mais lento)."""
    __slots__ = ("f",)

    def __init__(self):
        self.f = {}

    def ver(self, rid):
        """Marca `rid`; True se já estava marcado."""
        if not isinstance(rid, int) or rid < 0:
            return True
        b, i = divmod(rid, 32768)
        a = self.f.get(b)
        if a is None:
            a = self.f[b] = bytearray(4096)
        j, m = i >> 3, 1 << (i & 7)
        antes = a[j] & m
        a[j] = a[j] | m
        return bool(antes)


class CargaMapa(carga.Carga):
    def __init__(self, leitor, cr, ctl, eid, imagem_id, mapa_exec, progresso=None, entidades_usadas=(),
                 sincronizar=False, limite_exclusao=None, confirmar_exclusao_em_massa=False, limite_global=None,
                 pular=(), continuar_de=None, placar=None, pular_assinatura=None):
        super().__init__(leitor, cr, ctl, eid, imagem_id, progresso, placar=placar)
        # L9: Sincronizar (a origem vence; edição do destino guardada; exclusão lógica com reativação)
        self.sinc = bool(sincronizar)
        self.limite_exclusao = limite_exclusao or sincronizar_mod.LIMITE_EXCLUSAO
        self.confirmar_massa = bool(confirmar_exclusao_em_massa)
        self.limite_global = sincronizar_mod.LIMITE_GLOBAL if limite_global is None else limite_global
        self._excluidas = {}                # tabela -> chaves com exclusão lógica (conector_origem.excluido_em)
        self._estado = {}                   # (dt, chave em conector_origem) -> sha256 do destino antes da execução
        self._atualizar = None              # linha da origem sendo reaplicada (Sincronizar)
        self._desfeito = None               # conta-itens-3: linha cuja ligação ao espelho foi desfeita (Sincronizar)
        self.sinc_res = {"atualizadas": 0, "conflitos": 0, "conflitos_itens": [], "excluidas": 0, "reativadas": 0,
                         "alertas_exclusao_em_massa": [], "blocos": {}, "sequencias": {}}
        self.mapa_exec = mapa_exec
        self.prop = Propagador()
        self.deparas = {}
        self.adiadas = []                   # (dt, coluna, id_linha, tabela_pai, chave_pai, tabela, chave)
        self.info = {}                      # dt -> {coluna: (nulo, tipo, precisao)}
        self.ent = {}                       # (tabela, dt) -> nome da entidade na conciliação
        self.usadas = set(entidades_usadas)
        self.plano = []
        self.cont.update(fase2_gravadas=0, fase2_pendentes=0)
        self._bloco = None
        self.seq = {}                       # posição da linha no grupo de `#seq:<COLUNA>` (linha atual)
        self._estab = False
        self.por_tabela = {}
        self.data_carga = datetime.datetime.now(datetime.timezone.utc).date()
        self.chaves = {r["tabela"]: [x for x in (r.get("chave") or "").split(",") if x]
                       for r in mapa_exec.get("tabelas", [])}
        self._origem_pai = {}               # (tabela, coluna) -> {chave do pai: valor} (referência encadeada)
        self._alt = {}                      # (tabela, coluna) -> {valor canônico: chave do pai ou AMBIGUO}
        self._cod = {}                      # (tabela, coluna, valor) -> id do destino, None ou AMBIGUO (`cod:`)
        self._unico = {}                    # tabela -> id da única linha ativa ou None (`@unico:`)
        self._princ = {}                    # tabela da origem -> destino principal (`ref:T@coluna`)
        self._col_dest = {}                 # (destino, coluna) -> {id: valor} (`ref:T@coluna`, cache limitado)
        self._cab = {}                      # (tabela, grupo) -> id do cabeçalho agrupado gravado nesta execução
        self._grupos = None                 # (destino agrupado, {chave: (grupo, pos.)}, {grupo: (agregados, membros)})
        self._grp = None                    # (grupo, posição) da linha atual
        self.tipos = {}                     # coluna da origem -> código do tipo (tabela atual)
        self._alt_lista = {}                # (tabela, coluna) -> {valor: [chaves do pai]} (valor repetido)
        self._leit = {}                     # grupos de leitura sem cabeçalho (`#grupo_seq@`, `#grupo_razao:`)
        self._filhos = {}                   # (tabela filha, coluna, FK) -> {FK: [valores]} (`#filhos_*`)
        # rodada 5 (ADR 0006 e 0007)
        self._linha = None                  # (tabela, chave) da linha em gravação (mescla, cofre)
        self._vig = {}                      # (tabela, colunas) -> ({chave: data mais antiga}, data mais antiga)
        self._vig_origem = False            # data do registro mais antigo da origem (evidência declarada)
        self._esp = {}                      # (catálogo, código, edição) -> id no espelho do cliente, None ou AMBIGUO
        self._criadas = set()               # tabelas de continuidade já garantidas no banco do cliente
        self._regravar = set()              # recusas-fase3 (R2c): tabelas regravadas no lugar (remapear.tsv, assinatura)
        self._assin = {}                    # recusas-fase3 (R2c): tabela -> assinatura do mapa a guardar no fim
        self._cobertos_espelho = {}         # recusas-fase3 (R2c): tabela -> chaves cujo preço a semente gravou
        self._recusas_semente = {}          # recusas-fase3 (R2c): tabela -> {chave: regra da semente}
        self._presumidos_espelho = {}       # K3: tabela -> chaves cobertas gravadas pela semente com valor presumido
        self._fila = []                     # linhas novas com a gravação adiada (bloco), na ordem
        self._adiando = self._esvaziando = False
        self._adiar_linha = False           # a linha atual pode ser adiada (decidido em _tabela)
        self._prox_id = {}                  # destino -> próximo id reservado no bloco
        self._conv_desp = {}  # V1-b: id(declaração) -> (declaração, subtipo, regra efetiva, de-para conhecido)
        self._ad_lote, self._ad_chaves, self._ad_nulo = {}, {}, {}  # V1-a: destino adotado em bloco -> colunas / chaves normalizadas
        # tabela grande dividida por faixa de chave entre gravadores (paralelo.py): as faixas deste gravador, os
        # limites [lo, hi) da chave (None = aberto), os destinos e a reserva de id por bloco do coordenador
        self._faixas_so, self._faixa_lim, self._faixa_dts, self._reservar = None, None, frozenset(), None
        self._autoinc = {}                  # destino -> tem `id` autoincremento
        self._filho_pai = {}                # (dt, coluna, tabela do pai) -> [(id da filha, id esperado do pai)]
        # X-2: (dt, coluna, tabela do pai, "v"|"d") -> verificados/divergentes já conferidos durante a tabela grande
        self._filho_pai_contas = {}
        self.chave_cofre = continuidade.chave_mestra()
        self.pular = frozenset(pular)       # continuação: tabelas concluídas pela execução interrompida (continuar.py)
        # {tabela pulada: execução que a concluiu} (cadeia de continuações); lista simples: a interrompida
        self.pular_de = dict(pular) if isinstance(pular, dict) else {t: continuar_de for t in self.pular}
        self.pular_assinatura = dict(pular_assinatura or {})  # decisão 121: assinatura da marca herdada (continuar)
        self.continuar_de = continuar_de
        self.memoria = {}                   # medição do estado por onda (paralelo.medir)
        # J-2/I-2: desvio por tabela (`senao_destino`) criado aqui, para estar na base da onda: a junção dos gravadores
        # (paralelo._delta) leva a chave da tabela alterada ("upd", soma), e não o dicionário inteiro de um só gravador
        self._desvio = {}

    # ----- destino -----
    def _info(self, dt):
        if dt not in self.info:
            rs = self._todas("SELECT COLUMN_NAME, IS_NULLABLE, DATA_TYPE, DATETIME_PRECISION, COLUMN_DEFAULT,"
                             " NUMERIC_SCALE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND"
                             " TABLE_NAME=%s", (dt,))
            if not rs:
                raise ErroCarga("tabela de destino inexistente no banco do cliente: %s" % dt)
            self.info[dt] = {c: (n == "YES", t, p, n != "YES" and d is not None and d != "NULL", e)
                             for c, n, t, p, d, e in rs}
        return self.info[dt]

    def _estabelecimento(self):
        """Id do único estabelecimento do cliente (None: nenhum ou vários). Nunca fixo por cliente."""
        if self._estab is False:
            ids = [r[0] for r in self._todas("SELECT id FROM estabelecimento LIMIT 2")] if self._um(
                "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND"
                " TABLE_NAME='estabelecimento'") else []
            self._estab = ids[0] if len(ids) == 1 else None
        return self._estab

    def _id_por_codigo(self, tab, col, v):
        """Id da linha de `tab` do destino com `col` = v (`cod:`): None se ausente, _AMBIGUO se várias."""
        k = (tab, col, v)
        if k not in self._cod:
            ids = self._todas("SELECT id FROM `%s` WHERE `%s`=%%s LIMIT 2" % (tab, col), (v,))
            self._cod[k] = ids[0][0] if len(ids) == 1 else (_AMBIGUO if ids else None)
        return self._cod[k]

    def _id_por_codigos(self, tab, cols, vals):
        """`cod:<tabela>.(c1,c2)=(v1,v2)`: id da linha com todas as colunas; None se ausente, _AMBIGUO se várias."""
        k = (tab, tuple(cols), tuple(vals))
        if k not in self._cod:
            ids = self._todas("SELECT id FROM `%s` WHERE %s LIMIT 2" % (tab, " AND ".join("`%s`=%%s" % c for c in cols)),
                              tuple(vals))
            self._cod[k] = ids[0][0] if len(ids) == 1 else (_AMBIGUO if ids else None)
        return self._cod[k]

    def _resolver_cod(self, cod, x, pend):
        """Valor -> id pelo `cod:` (simples ou composto); ausente ou repetido: NULL com a pendência."""
        if x is None:
            return None
        x = x if not isinstance(x, bool) else int(x)
        if len(cod) == 3:
            vs = [v[1:] if v.startswith("=") else x for v in cod[2]]
            r = self._id_por_codigos(cod[0], cod[1], vs)
        else:
            r = self._id_por_codigo(cod[0], cod[1], x)
        if r is None or r is _AMBIGUO:
            pend.append(("pai_ambiguo" if r is _AMBIGUO else "codigo_inexistente_destino", "media"))
            return None
        return r

    def _resolver_termo_tiss(self, numero, x, pend):
        """`cod:termo_terminologia.codigo_termo` com `cod_tiss:<n>` (R4): o termo só na terminologia de número TISS
        <n>; ausente ou repetido: NULL com a pendência, como o `cod:`."""
        if x is None:
            return None
        x = x if not isinstance(x, bool) else int(x)
        k = ("termo_terminologia#tiss", numero, x)
        if k not in self._cod:
            ids = self._todas("SELECT t.id FROM termo_terminologia t JOIN terminologia g ON g.id = t.terminologia_id"
                              " WHERE g.numero_tabela_tiss = %s AND t.codigo_termo = %s LIMIT 2", (numero, x))
            self._cod[k] = ids[0][0] if len(ids) == 1 else (_AMBIGUO if ids else None)
        r = self._cod[k]
        if r is None or r is _AMBIGUO:
            pend.append(("pai_ambiguo" if r is _AMBIGUO else "codigo_inexistente_destino", "media"))
            return None
        return r

    GRUPO_ITEM_DO_TERMO = "migracao_termo_sem_item"

    def _criar_item_do_termo(self, termo, pend):
        """`cria_item_do_termo` (R4): o item faturável PRÓPRIO ativo do termo que não tem item (código `tuss_<código>`,
        descrição do termo, tipo procedimento, grupo de migração para o cliente reclassificar), com a pendência visível
        `item_faturavel_criado_do_termo`. Idempotente: o código único devolve o item já criado (outra execução ou outro
        gravador paralelo), e a execução seguinte o acha pelo termo (`cod_depois`)."""
        t = self._todas("SELECT codigo_termo, descricao FROM termo_terminologia WHERE id = %s", (termo,))
        if not t:
            pend.append(("codigo_inexistente_destino", "media"))
            return None
        codigo, descricao = str(t[0][0]), (t[0][1] or "")
        with self._c() as c:
            c.execute("INSERT INTO grupo_faturamento (codigo, descricao, tipo_grupo, criado_em) VALUES (%s, %s,"
                      " 'honorario', UTC_TIMESTAMP(3)) ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)",
                      (self.GRUPO_ITEM_DO_TERMO, "Itens criados na migração a partir do termo (reclassificar)"))
            grupo = c.lastrowid
            c.execute("INSERT INTO item_faturavel (codigo, descricao, tipo_item, grupo_faturamento_id,"
                      " termo_terminologia_id, situacao, origem, criado_em) VALUES (%s, %s, 'procedimento', %s, %s,"
                      " 'ativo', 'migracao', UTC_TIMESTAMP(3)) ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)",
                      (("tuss_" + codigo)[:20], (descricao.strip() or "Procedimento " + codigo)[:250], grupo, termo))
            r = c.lastrowid
        self._cod[("item_faturavel", "termo_terminologia_id", termo)] = r
        pend.append(("item_faturavel_criado_do_termo", "media"))
        return r

    def _cond(self, linha, cond, pend=None):
        """Condição de linha (`mapa.condicao`): a coluna (ou a do pai pela encadeada) tem um dos valores.
        Pai inexistente ou ambíguo pela encadeada NUNCA é "valor vazio" (F4 conferidor: o nulo casava com o vazio de
        `REF_BRA=N,F,` e a linha de tabela licenciada fora do recorte passava como própria): a condição fica FORA e a
        regra do pai vai para `pend` (visível; ADR 0007, 19)."""
        if cond.get("ou"):  # rodada J (J-4): alguma vale; fora, a pai_inexistente das encadeadas é a prova
            pp = []
            for sub in cond["ou"]:
                q = []
                if self._cond(linha, sub, q):
                    return True
                pp.extend(q)
            if pend is not None:
                pend.extend(x for x in pp if x[0] != "pai_inexistente")
            return False
        if cond.get("todas"):  # rodada J (J-4): todas valem
            return all(self._cond(linha, sub, pend) for sub in cond["todas"])
        v = linha.get(cond["coluna"])
        if cond.get("difere"):  # rodada F (C2): `COL<>OUTRA`; alguma nula: dentro; iguais: fora
            w = linha.get(cond["difere"])
            return v is None or w is None or _texto_cmp(v) != _texto_cmp(w)
        if cond.get("ordem"):  # CPE-D3: `COL[+HORA]<=OUTRA[+HORA]`; alguma nula ou data sentinela: dentro
            op, outra, h1, h2 = cond["ordem"]
            v, w = _valor_ordem(v, linha, h1), _valor_ordem(linha.get(outra), linha, h2)
            if v is None or w is None:
                return True
            try:
                return {"<=": v <= w, ">=": v >= w, "<": v < w, ">": v > w}[op]
            except TypeError:  # CPE-D4: tipos que não se comparam nunca ficam "fora" em silêncio (o CHECK mostra)
                return True
        if cond.get("alguma"):  # rodada K (K2): `COL|OUTRA`; alguma com valor (aparado): dentro; as duas vazias: fora
            return any(x is not None and _texto_cmp(x) != "" for x in (v, linha.get(cond["alguma"])))
        if cond.get("igual"):  # rodada G (G1): `COL==OUTRA`; as duas com valor e iguais: dentro; alguma nula: fora
            w = linha.get(cond["igual"])
            return v is not None and w is not None and _texto_cmp(v) == _texto_cmp(w)
        if cond.get("comparar_pai"):  # rodada J (J1): `COL<=[OUTRA>T>X]`; nulo, não numérico ou sem pai: fora
            op, outra, passos = cond["comparar_pai"]
            w, _, pr = self._seguir(linha, outra, passos)
            if pr and pend is not None and op not in ("==", "<>"):  # K1: a guarda de texto não gera pendência
                pend.append((pr, "media"))
            if pr:
                return False
            if op in ("==", "<>"):  # rodada K (K1): texto aparado; nulo e vazio iguais entre si
                igual = ("" if v is None else _texto_cmp(v)) == ("" if w is None else _texto_cmp(w))
                return igual if op == "==" else not igual
            if w is None or isinstance(w, bool):
                return False
            try:
                lim = decimal.Decimal(_texto_cmp(w).replace(",", "."))  # V-2 (101a)
            except (decimal.InvalidOperation, ValueError):
                return False
            return lim.is_finite() and _comparar(v, op, lim)
        if cond.get("comparar"):  # recusas-fase3 (R2b): `COL>0`; nulo ou não numérico: fora
            return _comparar(v, *cond["comparar"])
        if cond.get("passos"):
            v, _, pr = self._seguir(linha, cond["coluna"], cond["passos"])
            if cond.get("negar"):  # recusas-fase3: `~` = o pai NÃO existe (ambíguo: falsa, com a pendência)
                if pr == "pai_inexistente":
                    return True
                if not pr and cond.get("vazio_ausente"):  # S11-B: `?vazio=ausente`, a chave vazia não acha pai
                    cru = linha.get(cond["coluna"])
                    # S13-M: o leitor entrega o texto em bytes crus (OCTETS): `b""` também é a chave vazia
                    if cru is None or (isinstance(cru, (str, bytes, bytearray)) and not self._chave(cru).strip()):
                        return True
                if pr and pend is not None:
                    pend.append((pr, "media"))
                return False
            if pr == "pai_inexistente" and "~sem_pai" in (cond.get("valores") or ()):
                return True  # recusas-fase3: `~sem_pai` casa o pai inexistente (a referência já deixa a pendência)
            if pr == "pai_inexistente" and cond.get("pai_ausente_dentro"):  # recusas-fase3: só onde declarado
                if pend is not None:
                    pend.append(("pai_inexistente", "baixa"))
                return True
            if pr:
                if pend is not None:
                    pend.append((pr, "media"))
                return False
        elif cond.get("regra_coluna") in ZERO_NULO and cond["valores"] is None:
            try:  # recusas-fase3: o so_se vê a coluna como a linha declarada a tipa (0 = sem valor)
                v = sentinela.aplicar(cond["regra_coluna"], v)[0]
            except Exception:  # noqa: BLE001 - valor que a regra não converte segue cru (a coluna o recusa adiante)
                pass
        if cond["valores"] == ["~sentinela"]:  # R3a (correção): `COL=~sentinela`, a data sentinela da origem
            return _data_sentinela(v) != bool(cond.get("negar"))
        if isinstance(v, (str, bytes, bytearray)):
            v = sentinela.aplicar("texto", v)[0]
        s = None if v is None else self._chave(v).strip()
        if cond.get("cod"):  # `@cod:`: o valor acha uma linha do destino (sem pendência: a coluna do `cod:` a deixa)
            ng = bool(cond.get("negar"))  # R3a: `~COL@cod:t.c` = o valor NÃO acha a linha (ambíguo acha)
            if not s or s == "0" or (cond["valores"] is not None and s not in cond["valores"]):
                return ng
            r = self._id_por_codigo(cond["cod"][0], cond["cod"][1], s)
            return (r is None) if ng else (r is not None and r is not _AMBIGUO)
        if cond["valores"] is None:
            return bool(s) != bool(cond.get("negar"))
        return ((s or "") in cond["valores"]) != bool(cond.get("negar"))

    def _unica(self, tab):
        """Id da única linha ativa de `tab` (`@unico:`); None se nenhuma ou várias. Nunca fixo por cliente."""
        if tab not in self._unico:
            info = self._info(tab)
            filtro = " AND ".join((["`ativo`"] if "ativo" in info else []) +
                                  (["`excluido_em` IS NULL"] if "excluido_em" in info else [])) or "1"
            ids = self._todas("SELECT id FROM `%s` WHERE %s LIMIT 2" % (tab, filtro))
            self._unico[tab] = ids[0][0] if len(ids) == 1 else None
        return self._unico[tab]

    def _unicos_sem_caixa(self, dt):
        """Colunas de `dt` com índice único de uma coluna só e colação que não distingue caixa."""
        # duas consultas filtradas pela tabela (a junção das duas visões do information_schema levava ~2,5 s cada)
        idx = {}
        for nome, col in self._todas("SELECT INDEX_NAME, COLUMN_NAME FROM information_schema.STATISTICS WHERE"
                                     " TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND NON_UNIQUE=0", (dt,)):
            idx.setdefault(nome, []).append(col)
        colac = dict(self._todas("SELECT COLUMN_NAME, COLLATION_NAME FROM information_schema.COLUMNS WHERE"
                                 " TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (dt,)))
        rs = [(nome, min(cols), len(cols), colac.get(min(cols))) for nome, cols in idx.items()]
        return {col for _, col, n, coll in rs if n == 1 and coll and not coll.endswith("_bin")
                and "_cs" not in coll}

    def _colisoes(self, p):
        """Chaves das linhas cujo código `codigo_char` colide pela caixa num destino de chave única sem caixa."""
        # recusas-fase2 V3a: `#codigo_derivado:X:n[:prefixo]` de uma coluna só também entra (o prefixo de domínio não
        # tira a colisão pela caixa: 'GA' e 'Ga' colidem como 'A' e 'a'), senão a primeira lida vencia pela ordem
        self._colide_sec = {}
        opcoes = p.get("opcoes") or {}
        alvo, sec = [], {}  # sec: coluna -> (destino, coluna destino) do secundário `opcional`
        for dt in p["destinos"]:
            for c in p["colunas"][dt]:
                if c["regra"] == "codigo_char" and c["destino"] in self._unicos_sem_caixa(dt) \
                        and (not _especial(c["coluna"]) or (c["coluna"].startswith("#codigo_derivado:")
                                                            and len(fontes_especial(c["coluna"])) == 1)):
                    if dt != p["destinos"][0] and (opcoes.get(dt) or {}).get("opcional"):
                        # s13-b: no secundário opcional a colisão não recusa a linha (o principal é dela)
                        sec.setdefault(c["coluna"], (dt, c["destino"]))
                    else:
                        alvo.append(c["coluna"])
        alvo = list(dict.fromkeys(alvo))
        alvo_sec = [c for c in sec if c not in alvo]
        if not alvo and not alvo_sec:
            return set()
        por_col = {c: {} for c in alvo + alvo_sec}
        for linha, ch_sem in self._linhas_mapa(p):
            chave = ch_sem or "|".join(self._chave(linha[c]) for c in p["chave"])
            for c in por_col:
                if c.startswith("#codigo_derivado:"):
                    _, fonte, n, pre = (c.split(":") + [""])[:4]
                    y = sentinela.aplicar("codigo_char", linha[fonte])[0]
                    x = codigo_derivado(None if y is None else str(y), int(n), pre)[0]
                else:
                    x = sentinela.aplicar("codigo_char", linha[c])[0]
                if x is not None:
                    por_col[c].setdefault(x, []).append(chave)
        saida = set()
        for c, cods in por_col.items():
            for grupo in sentinela.colisoes_caixa(cods):
                if c in sec:
                    # fica com o secundário só a variante igual, com a mesma caixa, ao código que já existe no
                    # destino (a adoção por código acharia a mesma linha para todas); nenhuma igual: nenhuma grava
                    dt, dc = sec[c]
                    ja = {str(r[0]) for r in self._todas(
                        f"SELECT `{dc}` FROM `{dt}` WHERE `{dc}` IN ({','.join(['%s'] * len(grupo))})", tuple(grupo))}
                    for cod in grupo:
                        if cod not in ja:
                            self._colide_sec.setdefault(dt, set()).update(cods[cod])
                    continue
                for cod in grupo:
                    saida.update(cods[cod])
        return saida

    def _colisoes_maiusculo(self, p):
        """{(coluna, chave)} das linhas cujo `codigo_maiusculo` repete o de outra linha num destino de chave única de
        uma coluna (decisão 61): 'Evam' e 'EVAM' viram o mesmo código. Essas linhas não gravam o código (NULL com a
        pendência média codigo_colisao_reserva) e a concorrente seguinte (a reserva) preenche; nenhuma é recusada."""
        alvo = []
        for dt in p["destinos"]:
            unicos = None
            for c in p["colunas"][dt]:
                if c["regra"] != "codigo_maiusculo" or _especial(c["coluna"]):
                    continue
                if unicos is None:
                    idx = {}
                    for nome, col in self._todas("SELECT INDEX_NAME, COLUMN_NAME FROM information_schema.STATISTICS"
                                                 " WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND NON_UNIQUE=0",
                                                 (dt,)):
                        idx.setdefault(nome, []).append(col)
                    unicos = {cols[0] for cols in idx.values() if len(cols) == 1}
                if c["destino"] in unicos:
                    alvo.append(c["coluna"])
        if not alvo:
            return set()
        por_col = {c: {} for c in alvo}
        for linha, ch_sem in self._linhas_mapa(p):
            chave = ch_sem or "|".join(self._chave(linha[c]) for c in p["chave"])
            for c in alvo:
                x = sentinela.aplicar("codigo_maiusculo", linha[c])[0]
                if x is not None:
                    por_col[c].setdefault(x, []).append(chave)
        return {(c, k) for c, cods in por_col.items() for ks in cods.values() if len(ks) > 1 for k in ks}

    def _depara(self, cat):
        if cat not in self.deparas:
            existe = self._um("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND"
                              " TABLE_NAME=%s", (depara.catalogo(cat)["tabela"],))
            pares = self._todas(depara.consulta(cat)) if existe else []
            if not pares:
                self._pendencia("-", None, "catalogo_oficial_ausente_%s" % cat, "alta")
            self.deparas[cat] = depara.Depara(cat, pares)
        return self.deparas[cat]

    # ----- leitura -----
    def _refs_bloco(self, p):
        """D7: (tabela, [(pai, colunas)], [colunas com passos]) das referências da tabela em curso a pais por bloco
        (`depara_bloco.DeParaBloco`, só no gravador), ou None. As simples dão a chave pela coluna; as com passos (chave
        alternativa, composta, encadeada, destino secundário `/`, `por_pai`) vão pelo coletor (`_d7_coletar`). O pai
        entra agora (por bloco ou inteiro), como entraria na 1ª linha que o cita."""
        if not getattr(self.existente, "depara_bloco", False):
            return None
        refs, comp = {}, []
        for dt in p["destinos"]:
            for c in p["colunas"][dt]:
                if c.get("passos"):
                    tabs = [s["tabela"] for s in c["passos"] if "tabela" in s]
                    alvo = c["passos"][0]["tabela"] if c.get("por_pai") else (tabs[-1] if tabs else None)
                    if alvo is not None and alvo != p["tabela"]:
                        comp.append((alvo, c))
                elif c.get("referencia") and c["referencia"] != p["tabela"]:
                    refs.setdefault(c["referencia"], set()).add(c["coluna"])
        for r in sorted(set(refs) | {a for a, _c in comp}):
            if dict.get(self.existente, r) is None:
                if r in self.existente:
                    self.existente.get(r)  # relido sob demanda (`_DeParaSobDemanda`)
                else:
                    self._carregar_existente(r)
        eh = lambda r: isinstance(dict.get(self.existente, r), depara_bloco.DeParaBloco)
        refs = [(r, sorted(cs)) for r, cs in sorted(refs.items()) if eh(r)]
        comp = [c for a, c in comp if eh(a)]
        if refs or comp:
            depara_bloco.ROTULO[0] = p["tabela"]
        return (p["tabela"], refs, comp) if refs or comp else None

    def _d7_iter(self, t, nomes, it, n=depara_bloco.LOTE, sel=None):
        """D7: as tuplas da leitura da tabela em curso em blocos de `n`; antes de cada bloco, as chaves dos pais por
        bloco que as referências citam vão ao banco numa consulta por lote (as mesmas chaves que `_referencia` e
        `_seguir` montariam; o resto segue chave a chave, com a mesma resposta). Só lê adiante dentro do mesmo iterador
        da faixa (nada do estado por linha muda); sem pai por bloco, passa direto. `sel`: a tupla da linha está nessa
        posição do item (o caminho sem chave, com o hash)."""
        rf = self.__dict__.get("_d7_refs")
        rf = rf if rf and rf[0] == t else None
        px = self._x1_chaves(t, nomes, sel)  # X-1: a própria chave, com o de-para da tabela grande no banco
        rl = self._rl_pre(t, nomes, sel)  # ESC-C: o lido da regravação em bloco, por bloco de linhas
        if rf is None and px is None and rl is None:
            yield from it
            return
        ix = [(r, [nomes.index(c) for c in cs if c in nomes]) for r, cs in rf[1]] if rf else []

        def pre(buf):
            if rf:
                self._prefetch_bloco(ix, buf if sel is None else [y[sel] for y in buf], nomes, rf[2])
            if px:
                px(buf)
            if rl:
                rl(buf)
        buf = []
        for x in it:
            buf.append(x)
            if len(buf) >= n:
                pre(buf)
                yield from buf
                buf = []
        if buf:
            pre(buf)
            yield from buf

    def _d7_dentro(self, buf, nomes):
        """W-1: só as linhas do bloco que passam no `so_se:` simples da tabela (sem passos nem `@cod:`): a linha fora do
        filtro nunca segue as referências (o laço a recusa antes de `_valores`), então o prefetch e o coletor não
        pedem os pais dela (GECTRVMM: 97,5% das linhas sem lote)."""
        fs = self.__dict__.get("_d7_filtros")
        if not fs or not nomes:
            return buf
        out = []
        for x in buf:
            linha = x if isinstance(x, dict) else dict(zip(nomes, x))
            try:
                if all(self._cond(linha, f, None) for f in fs):
                    out.append(x)
            except Exception:  # noqa: BLE001 - na dúvida, a linha segue no prefetch (a resposta não muda)
                out.append(x)
        return out

    def _prefetch_bloco(self, ix, buf, nomes=None, comp=()):
        buf = self._d7_dentro(buf, nomes)
        alvo, compl = self.__dict__.get("_compl_alvo") or {}, {}
        for r, cols in ix:
            ks = []
            for x in buf:
                for i in cols:
                    v = x.get(i) if isinstance(x, dict) else x[i]
                    if v is None:
                        continue
                    if _eh_zero(v):
                        ks.append("0")
                        continue
                    k = self._chave(v)
                    if k.strip():
                        ks.append(k)
            self.prefetch_depara(r, ks)
            if r in alvo:
                compl.setdefault(r, []).extend(ks)
        if comp:
            self._d7_coletar(buf, nomes, comp)
        if alvo:
            self._compl_prefetch(compl)  # S15-M: o registro que o complemento completa, em lote (depois do de-para)

    def _d7_coletar(self, buf, nomes, comp):
        """D10: as chaves dos pais por bloco que as referências com passos do bloco vão pedir, juntadas antes numa
        consulta por lote. Segue os mesmos passos (`_seguir`, sem pendência) ou monta os pais de `por_pai`; o que
        `_desambiguar` pediria ao de-para do pai é anotado pelo próprio dicionário em modo coleta (nada vai ao banco
        nem muda: a ausência anotada não fica no LRU). A chave `pai/destino` leva também a do pai (o pai recusado da
        `_referencia_chave`). Falha do coletor não muda nada: a linha segue chave a chave, com a mesma resposta."""
        # E2: até o ponto fixo. A chave que um passo intermediário pediu a um pai por bloco (a encadeada
        # `ref:EXE_F1>PAI>EXE_PAI` pede a de EXE_F1 antes) só dá a chave do passo seguinte depois de lida: uma volta
        # só deixava a do último pai para a linha, uma consulta pontual por linha (EXE_F3 a 1 M: 3.809 consultas para
        # ~400). Cada volta lê, em lote, o que a anterior anotou; para quando nada mais falta (no máximo uma volta
        # por passo da referência mais longa, mais uma).
        voltas = 1 + max((len(c.get("passos") or ()) for c in comp), default=0)
        for _v in range(voltas):
            if not self._d7_coletar_volta(buf, nomes, comp):
                break

    def _d7_coletar_volta(self, buf, nomes, comp):
        """Uma volta do coletor (`_d7_coletar`); devolve se o modo coleta anotou chave que faltava (outra volta)."""
        bl = [d for d in dict.values(self.existente) if isinstance(d, depara_bloco.DeParaBloco)]
        ks, novas = {}, False
        for d in bl:
            d._coleta = []
        try:
            for x in buf:
                linha = x if isinstance(x, dict) else dict(zip(nomes, x))
                for c in comp:
                    try:
                        if c.get("por_pai"):
                            alvos = self._d7_pais_por_pai(linha, c)
                        else:
                            _v, alvo, pr = self._seguir(linha, c["coluna"], c["passos"], None,
                                                        zero=bool(c.get("zero_e_chave")))
                            alvos = [alvo] if alvo is not None and not pr else []
                    except Exception:  # noqa: BLE001 — só a coleta antecipada; a linha refaz o caminho
                        continue
                    for tab, k in alvos:
                        ks.setdefault(tab, []).append(k)
                        if "/" in k:
                            ks[tab].append(k.split("/", 1)[0])
        finally:
            for d in bl:
                novas = novas or bool(d._coleta)
                ks.setdefault(d.tab, []).extend(d._coleta)
                d._coleta = None
        for tab, lst in ks.items():
            self.prefetch_depara(tab, lst)
        return novas

    def _d7_pais_por_pai(self, linha, c):
        """D10: [(tabela, chave do pai)] que `_por_pai` vai consultar (a mesma montagem, sem pendência)."""
        s = c["passos"][0]
        if s["modo"] == "alt":
            v = linha.get(c["coluna"])
            if v is None or (isinstance(v, (str, bytes)) and not self._chave(v).strip()):
                return []
            if _eh_zero(v) and not (c.get("zero_e_chave") and self._chave_zero(s["tabela"], s["arg"])):
                return []
            k, va = (s["tabela"], s["arg"]), self._chave(v).strip()
        else:
            partes = [x[1:] if x.startswith("=") else linha[x] for x in (s.get("cols") or s["arg"])]
            if all(x is None for x in partes):
                return []
            k, va = (s["tabela"], tuple(s["arg"])), "|".join(self._chave(x).strip() for x in partes)
        cp = self._chave_alternativa(*k).get(va)
        cands = (getattr(self, "_alt_lista", None) or {}).get(k, {}).get(va, []) if cp is _AMBIGUO else \
            ([cp] if cp is not None else [])
        suf = "/" + s["destino"] if s.get("destino") else ""
        return [(s["tabela"], x + suf) for x in cands]

    def _linhas_mapa(self, p):
        t = p["tabela"]
        cols = {c["nome"]: c for c in self.lt.colunas(t)}
        faltam = [c for c in p["lidas"] if c not in cols]
        if faltam:
            raise ErroCarga("tabela %s sem as colunas do mapa: %s" % (t, ", ".join(faltam)))
        self.subtipo = {n: c.get("subtipo") or 0 for n, c in cols.items()}
        self.tipos = {n: c.get("codigo_tipo") for n, c in cols.items()}
        ch = p["chave"]
        if len(ch) == 1 and self.lt.chave_primaria(t) == ch and cols[ch[0]]["codigo_tipo"] in TIPOS_INT:
            # só a leitura do laço da tabela (armada em _tabela, consumida aqui na primeira linha): leituras aninhadas
            # de outra tabela (pai, grupos) nunca saltam
            salto = self.__dict__.pop("_salto_armado", None)
            for ini, fim in (self._faixas_so if self._faixas_so is not None else self.lt.faixas(t, ch[0])):
                nomes, it = self.lt.ler_faixa(t, ch[0], ini, fim, colunas=p["lidas"])
                self._bloco = ini
                if salto is None:
                    for x in self._d7_iter(t, nomes, it):
                        yield dict(zip(nomes, x)), None
                    continue
                # diferencial: o bloco inteiro é lido, resumido e comparado com o guardado antes de qualquer linha
                ls = [dict(zip(nomes, x)) for x in it]
                hs = [self._hash_dependente(self._chave(d[ch[0]]), bytes.fromhex(hash_linha([d[c] for c in p["lidas"]])))
                      for d in ls]  # S10-V: a pausa depende da linha anterior do grupo
                px = self._x1_chaves(t, nomes)  # X-1: a própria chave (o salto também a lê), com o de-para no banco
                if px:  # X-1b: o bloco inteiro de uma vez (o prefetch parte em lotes; `_x1_ult` cobre o bloco todo)
                    px(ls)
                if self._saltar_bloco(p, ini, ls, hs):
                    continue
                rf = self.__dict__.get("_d7_refs")
                if rf and rf[0] == t:  # D7: as chaves do bloco que não saltou, numa consulta por lote
                    for k in range(0, len(ls), depara_bloco.LOTE):
                        self._prefetch_bloco([(r, cs) for r, cs in rf[1]], ls[k:k + depara_bloco.LOTE], p["lidas"],
                                             rf[2])

                for d, h in zip(ls, hs):
                    self._h_salto = h  # o hash já calculado (o laço da tabela não recalcula)
                    yield d, None
                self._h_salto = None
            self._bloco = None
            return
        self._bloco = None
        if not ch and getattr(self, "_faixa_lim", None) is not None:
            # L2 (carga-velocidade): parte de tabela sem chave dividida pela faixa do pai (`paralelo.coluna_pai`): só as
            # linhas dos pais da faixa (a 1ª parte leva também o pai nulo); a ordem do hash e a ocorrência abaixo são
            # as da tabela inteira, porque as linhas idênticas têm o mesmo pai
            from .paralelo import coluna_pai
            lo, hi = self._faixa_lim
            nomes, it = self.lt.ler_faixa_pai(t, coluna_pai(p), lo, hi, colunas=p["lidas"])
        else:
            nomes, it = self.lt.ler_tudo(t, colunas=p["lidas"])
        if ch:  # ordem fixa pela chave: decisões de duplicidade estáveis
            ix = [nomes.index(c) for c in ch]
            for x in self._d7_iter(t, nomes, ordenar(it, key=lambda x: tuple(self._chave(x[i]) for i in ix))):
                yield dict(zip(nomes, x)), None
            return
        # sem chave: a chave é o hash da linha mais a ocorrência (multiconjunto de hashes). Na ordem do hash, as
        # ocorrências do mesmo hash vêm juntas: basta contar a sequência corrente (não um dicionário por linha)
        ant, n = None, 0
        for h, x in self._d7_iter(t, nomes, ordenar(((hash_linha(list(x)), x) for x in it), key=lambda y: y[0]),
                                  sel=1):
            n = n + 1 if h == ant else 1
            ant = h
            yield dict(zip(nomes, x)), "h:%s#%d" % (h, n)

    def _faixas_divisao(self, p):
        """Faixas de chave da tabela inteira (ordem da chave), para dividir entre gravadores (paralelo.py)."""
        from .paralelo import coluna_divisao
        return list(self.lt.faixas(p["tabela"], coluna_divisao(p)))

    @staticmethod
    def _chave(v):
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if isinstance(v, decimal.Decimal) and v == v.to_integral_value():
            v = int(v)
        return chave_txt(v) if v is not None else ""

    # ----- valores -----
    def _referencia(self, t, chave, coluna, ref, raw, zero=False):
        """(id, regra, gravidade): id do pai já carregado; pai recusado/pendente: ('pai_pendente', gravidade)."""
        if raw is None or (isinstance(raw, (str, bytes, bytearray)) and not self._chave(raw).strip()):
            return None, None, None  # recusas-fase2 (R9, M15): texto vazio (só espaços) é sem pai, nunca pai inexistente
        if _eh_zero(raw):
            if not (zero and self._chave_zero(ref)):  # M5: o 0 só liga com `zero_e_chave` e a chave 0 no pai
                return None, None, None
            return self._referencia_chave(t, chave, coluna, ref, "0")
        return self._referencia_chave(t, chave, coluna, ref, self._chave(raw))

    def _pai_branco_lixo(self, ref, raw):
        """rodada K (K2): a referência em branco (só espaços) cujo pai de chave em branco foi descartado como lixo
        (ex.: o usuário sem login, nome nem documento) é filho de lixo; sem esse pai, o branco segue "sem pai"."""
        if not isinstance(raw, (str, bytes, bytearray)) or self._chave(raw).strip():
            return False
        if ref not in self.existente:
            self._carregar_existente(ref)
        for k in dict.fromkeys((self._chave(raw), self._chave(raw).strip())):
            ant = self.existente[ref].get(k)
            if ant is not None and ant[0] is None and ant[3] == carga.DESCARTADA_LIXO:
                return True
        return False

    def _chave_zero(self, tab, alt=None):
        """A chave 0 (ou o valor 0 da chave alternativa `alt`) existe na origem do pai (recusas-fase2, M5)."""
        k = (tab, alt)
        cache = self.__dict__.setdefault("_zero", {})
        if k not in cache:
            cache[k] = (self._chave_alternativa(tab, alt).get("0") is not None) if alt else \
                any(cp == "0" for cp, _ in self._ler_pai(tab, []))
        return cache[k]

    # ----- referência composta, alternativa e encadeada (mapa.passos_ref) -----
    def _ler_pai(self, tab, colunas):
        """Linhas da origem de `tab` só com a chave e `colunas`, EM FLUXO: (chave do pai, {coluna: valor}) uma a uma.
        J-7 (execução 48, PREXTRATOITEM_SUBST): a lista da tabela do pai inteira, antes do dicionário de quem a usa
        (`_coluna_pai`, `_chave_alternativa`), era um dente de ~300 B por linha do pai por coluna lida (pico 22.224
        MiB). A chave do mapa é conferida já, como antes; a leitura só começa no primeiro passo do gerador."""
        ch = self.chaves.get(tab) or []
        if not ch:
            raise ErroCarga("referência declarada a tabela sem chave no mapa: %s" % tab)
        if tab not in set(self.lt.tabelas()):
            return []
        nomes, it = self.lt.ler_tudo(tab, colunas=list(dict.fromkeys(ch + list(colunas))))

        def linhas():
            for x in it:
                d = dict(zip(nomes, x))
                yield "|".join(self._chave(d[c]) for c in ch), d
        return linhas()

    def _coluna_pai(self, tab, col):
        k = (tab, col)
        if k not in self._origem_pai:
            self._origem_pai[k] = {cp: d[col] for cp, d in self._ler_pai(tab, [col])}
        return self._origem_pai[k]

    def _chave_alternativa(self, tab, col):
        """{valor canônico da coluna (ou das colunas, tupla, unidas por '|'): chave do pai ou _AMBIGUO}."""
        k = (tab, col)
        cols = list(col) if isinstance(col, tuple) else [col]
        if k not in self._alt:
            m, lista = {}, {}  # J-7: lista só do valor repetido (antes uma por valor, filtrada no fim)
            for cp, d in self._ler_pai(tab, cols):
                if all(d[c] is None for c in cols):
                    continue
                v = "|".join(self._chave(d[c]).strip() for c in cols)
                if v not in m:
                    m[v] = cp
                elif v in lista:
                    lista[v].append(cp)
                else:
                    lista[v], m[v] = [m[v], cp], _AMBIGUO
            self._alt[k] = m
            self._alt_lista[k] = lista
        return self._alt[k]

    def _desambiguar(self, s, k, v, ultimo, pend):
        """Vários pais na chave alternativa (rodada 4): `max:`/`min:` escolhe pelo valor da coluna (empate: menor
        chave; pendência baixa); no ÚLTIMO passo, todos apontando para a MESMA linha do destino (parcelas de um título
        agrupado) valem por ela. Senão _AMBIGUO."""
        cands = (getattr(self, "_alt_lista", None) or {}).get(k, {}).get(v)
        if not cands:
            return _AMBIGUO
        if s.get("escolha"):
            tipo, col = s["escolha"]
            ig = s.get("escolha_igual")
            if ig:  # S10-R1C: candidatos com conteúdo diferente (ou nulo) em IGUAL: nunca escolhe, fica ambíguo
                vi = self._coluna_pai(s["tabela"], ig)
                iguais = {self._chave(vi.get(cp)) if vi.get(cp) is not None else None for cp in cands}
                if None in iguais or len(iguais) != 1:
                    return _AMBIGUO
            vals = self._coluna_pai(s["tabela"], col)
            validos = [(vals.get(cp), cp) for cp in cands if vals.get(cp) is not None]
            if validos:
                alvo = (max if tipo == "max" else min)(x for x, _ in validos)
                cp = min((cp for x, cp in validos if x == alvo), key=_ord_chave)
            else:
                cp = min(cands, key=_ord_chave)
            if pend is not None:
                pend.append(("escolha_pelo_maior" if tipo == "max" else "escolha_pelo_menor", "baixa"))
            return cp
        if not ultimo:
            return _AMBIGUO
        tab = s["tabela"]
        if tab not in self.existente:
            self._carregar_existente(tab)
        suf = "/" + s["destino"] if s.get("destino") else ""
        ids = {(self.existente[tab].get(cp + suf) or (None,))[0] for cp in cands}
        return min(cands, key=_ord_chave) if len(ids) == 1 and None not in ids else _AMBIGUO

    def _regra_coluna_pai(self, c, regra):
        """J-17: a referência terminada numa coluna do pai (`ref:PAI>COLUNA`) converte o valor pelo subtipo da COLUNA DO
        PAI no dicionário vivo, nunca pelo da coluna da linha (a chave, inteira: subtipo 0). Pelo da linha, um
        `texto_longo` (BLOB de texto, SUB_TYPE 1) virava `blob` e seguia em bytes CP1252 crus, que o MariaDB recusa
        (1366) num texto acentuado. Sem o dicionário (motor de teste), vale a regra declarada."""
        ps = c["passos"]
        if not ps or "coluna" not in ps[-1] or not any("tabela" in x for x in ps):
            return regra
        tab = [x["tabela"] for x in ps if "tabela" in x][-1]
        cache = self.__dict__.setdefault("_subtipo_pai", {})
        if tab not in cache:
            lt = getattr(self, "lt", None)
            try:
                cache[tab] = {d["nome"]: d.get("subtipo") or 0 for d in lt.colunas(tab)} if lt is not None else None
            except Exception:  # noqa: BLE001 - sem o dicionário do pai: a regra declarada
                cache[tab] = None
        sub = cache[tab]
        base = c["regra"] or "texto"
        if sub is None or ps[-1]["coluna"] not in sub:
            return base
        return sentinela.regra_efetiva(base, sub[ps[-1]["coluna"]])

    def _seguir(self, linha, nome, passos, pend=None, zero=False, _de=None):
        """Segue os passos de uma referência declarada. (valor, (tabela, chave do pai) ou None, regra ou None):
        terminada em tabela devolve a chave do pai a resolver; terminada em coluna, o valor da origem do pai.
        recusas-fase2: `zero` (`zero_e_chave`, M5) liga o 0 do PRIMEIRO passo ao pai de chave 0 quando ele existe;
        `_de` = (passo, valor, atual) retoma a corrente (leque da corrente reversa, M2)."""
        v, atual = linha.get(nome), None
        i0 = 0
        if _de is not None:
            i0, v, atual = _de
        ult_tab = max(i for i, x in enumerate(passos) if "tabela" in x) if any("tabela" in x for x in passos) else -1
        for i, s in enumerate(passos):
            if i < i0:
                continue
            if "colunas" in s:  # chave composta do próximo passo pelas colunas da linha do pai (rodada 4)
                partes = []
                for col in s["colunas"]:
                    m = self._coluna_pai(atual[0], col)
                    if atual[1] not in m:
                        return None, None, "pai_inexistente"
                    partes.append(m[atual[1]])
                if all(x is None for x in partes):
                    return None, None, None
                v, atual = "|".join(self._chave(x) for x in partes), None
                continue
            if "coluna" in s:
                if atual[1] not in self._coluna_pai(atual[0], s["coluna"]):
                    return None, None, "pai_inexistente"
                v, atual = self._coluna_pai(atual[0], s["coluna"])[atual[1]], None
                continue
            if i == 0 and s["modo"] in ("composta", "alt_composta"):
                partes = [c[1:] if c.startswith("=") else linha[c] for c in (s.get("cols") or s["arg"])]
                for j, sub in (s.get("cadeias") or {}).items():  # componente encadeado `COL>T>X` (rodada 5)
                    vj, _, rj = self._seguir(linha, (s.get("cols") or s["arg"])[j], sub, pend)
                    if rj:
                        return None, None, rj
                    partes[j] = vj
                if all(x is None for x in partes):
                    return None, None, None
                if s["modo"] == "composta":
                    cp = "|".join(self._chave(x) for x in partes)
                else:
                    va = "|".join(self._chave(x).strip() for x in partes)
                    cp = self._chave_alternativa(s["tabela"], tuple(s["arg"])).get(va)
                    if cp is _AMBIGUO:
                        cp = self._desambiguar(s, (s["tabela"], tuple(s["arg"])), va, i == ult_tab, pend)
                    if cp is None:
                        return None, None, "pai_inexistente"
                    if cp is _AMBIGUO and i != ult_tab and not s.get("escolha"):
                        return self._seguir_leque(linha, nome, passos, pend, i, (s["tabela"], tuple(s["arg"])), va, v)
                    if cp is _AMBIGUO:
                        return None, None, "pai_ambiguo"
            else:
                zero_aqui = zero and i == 0 and _eh_zero(v) and self._chave_zero(
                    s["tabela"], s["arg"] if s["modo"] == "alt" else None)
                if v is None or (_eh_zero(v) and not zero_aqui) or \
                        (isinstance(v, (str, bytes)) and not self._chave(v).strip()):
                    return None, None, None
                if s["modo"] == "alt":
                    va = self._chave(v).strip()
                    cp = self._chave_alternativa(s["tabela"], s["arg"]).get(va)
                    if cp is _AMBIGUO:
                        cp = self._desambiguar(s, (s["tabela"], s["arg"]), va, i == ult_tab, pend)
                    if cp is None:
                        return None, None, "pai_inexistente"
                    if cp is _AMBIGUO and i != ult_tab and not s.get("escolha"):
                        return self._seguir_leque(linha, nome, passos, pend, i, (s["tabela"], s["arg"]), va, v)
                    if cp is _AMBIGUO:
                        return None, None, "pai_ambiguo"
                else:
                    cp = self._chave(v)
            atual = (s["tabela"], cp)
        if atual is not None and passos[-1].get("destino"):  # id do destino secundário que o pai gravou
            atual = (atual[0], "%s/%s" % (atual[1], passos[-1]["destino"]))
        return v, atual, None

    def _seguir_leque(self, linha, nome, passos, pend, i, k, va, v):
        """Corrente reversa (recusas-fase2, M2): o passo `i` (chave alternativa, sem `max:`/`min:`, antes do último
        passo de tabela) acha vários pais. A corrente segue por TODOS: liga quando todos levam ao mesmo resultado
        (mesmo pai final ou mesmo valor), senão `pai_ambiguo`. Um ramo que não chega a nada também desempata contra."""
        s = passos[i]
        cands = sorted((getattr(self, "_alt_lista", None) or {}).get(k, {}).get(va) or [], key=_ord_chave)
        if not cands:
            return None, None, "pai_ambiguo"
        res, pr = set(), []
        for cp in cands:
            p1 = []
            r = self._seguir(linha, nome, passos, p1, _de=(i + 1, v, (s["tabela"], cp)))
            if r[2]:
                return None, None, "pai_ambiguo"
            res.add((None if r[0] is None else self._chave(r[0]), r[1]))
            pr += [x for x in p1 if x not in pr]
            if len(res) > 1:
                return None, None, "pai_ambiguo"
        if pend is not None:
            pend += [x for x in pr if x not in pend]
        r = self._seguir(linha, nome, passos, None, _de=(i + 1, v, (s["tabela"], cands[0])))
        return r

    def _referencia_chave(self, t, chave, coluna, ref, cpai):
        if ref not in self.existente:
            self._carregar_existente(ref)
        ant = self.existente[ref].get(cpai)
        if ant is None and "/" in cpai:  # recusas-fase2 (M6): `chave/destino` de pai RECUSADO responde pai_pendente
            base = self.existente[ref].get(cpai.split("/", 1)[0])
            if base is not None and base[0] is None and base[3]:
                ant, cpai = base, cpai.split("/", 1)[0]
        if ant is None:
            return None, "pai_inexistente", "media"
        if ant[0] is None and ant[3] == carga.DESCARTADA_LIXO:  # recusas-fase3: filho de pai lixo é lixo
            return None, carga.DESCARTADA_LIXO, "baixa"
        if ant[0] is None and ant[3]:  # decisão 89: nada por filha no propagador (cresce só com as raízes)
            return None, "pai_pendente", self.prop.gravidade_pai(ref, cpai, ant[4])
        if ant[0] is None:  # CPE-F2: pai sem id e sem recusa (solto pelo reparo, à espera da inserção): nunca NULL calado
            return None, "pai_pendente", "media"
        if "/" not in cpai:  # rodada J (J-2): pai gravado no destino ALTERNATIVO (`senao_destino`)
            alt = self._desvio_de(ref, cpai)
            if alt is not None:
                ca = self.__dict__.get("_col_atual")
                if ca is None or (ca[0] != alt and (self.__dict__.get("_pai_em") or {}).get((ca[0], ca[1])) != alt):
                    # o id é de OUTRO destino: nunca liga (seria FK para a linha errada). A coluna que declara o mesmo
                    # `senao_destino` segue o pai (pai_desviado, R3a); as outras ficam como antes (pai_pendente)
                    if ca is not None and (ca[0], ca[1]) in (self.__dict__.get("_sd_cols") or ()):
                        return None, "pai_desviado", "baixa"
                    return None, "pai_pendente", "media"
        return ant[0], None, None

    def _desvio_de(self, ref, cpai):
        """rodada J (J-2): destino alternativo em que a linha `cpai` de `ref` foi gravada (`senao_destino`), ou None.
        Só as tabelas com `senao_destino` no mapa têm o que ler (as outras: dicionário vazio, sem consulta); a leitura
        do controle é uma vez por tabela e processo, e o desvio desta execução entra em `_registrar_desvio`."""
        d = self.__dict__.get("_desvio")
        if d is None:  # carga montada sem o __init__ (testes); a de produção já o tem desde o __init__ (I-2)
            d = self._desvio = {}
        m = d.get(ref)
        if m is None:
            m = d[ref] = self._ler_desvio(ref)
        return m.get(cpai) if m else None

    def _alts_da_tabela(self, ref):
        """Destinos alternativos (`senao_destino:`) declarados nas colunas de `ref`."""
        alts = set()
        for c in (getattr(self, "mapa_exec", None) or {}).get("colunas_decl", []):
            if c.get("tabela") == ref and "senao_destino:" in (c.get("via") or ""):
                alts.update(x[14:] for x in (c.get("via") or "").split(";") if x.startswith("senao_destino:"))
        return alts

    def _ler_desvio(self, ref):
        alts = sorted(self._alts_da_tabela(ref))
        if not alts:
            return {}
        r = self._todas("SELECT chave_original, entidade_destino FROM %s.conector_origem WHERE tabela_origem=%%s"
                        " AND entidade_destino IN (%s)" % (self.ctl, ",".join(["%s"] * len(alts))), [ref] + alts)
        return {k: e for k, e in r if "/" not in k}

    def _registrar_desvio(self, t, chave, alt):
        self._desvio_de(t, chave)  # lê antes o controle (linhas desviadas de execuções anteriores)
        # I-2: pela chave de cima (setdefault anota `t` no dicionário rastreado da onda): o mesmo dicionário alterado no
        # lugar vai à junção como "upd" e se soma ao dos outros gravadores; `self._desvio[t][chave] = alt` sozinho não
        # anotava nada e o desvio do gravador se perdia
        self._desvio.setdefault(t, {})[chave] = alt

    def _prop_recusa(self, t, chave, regra, gravidade):
        """Recusa da linha no propagador. Carga-m M3 (decisão 89, achados ALTA da revisão M2): a recusa em cascata
        (`pai_pendente`, sempre de pai recusado) não guarda nada por filha (`prop._pend` cresce só com as raízes); o
        neto lê a gravidade da filha no de-para dela (`gravidade_pai`), igual ao que o registro dava."""
        if regra == "pai_pendente":
            return
        # W-1 (ensaio 10, exec 43: o gravador da GECTRVMM a 10,85 GB com 2,03 M linhas fora do `so_se`): a raiz cuja
        # recusa o de-para da própria linha já guarda (a mesma regra e gravidade) não entra no propagador. Só
        # `gravidade_pai` o lê, e ele cai na gravidade do de-para (o máximo das duas); antes eram ~660 B por linha
        # recusada em `prop._pend`, para sempre no gravador e, pela diferença, no coordenador
        ant = (self.existente.get(t) or {}).get(chave)
        if ant is not None and ant[0] is None and ant[3] == regra and (ant[4] or "alta") == gravidade \
                and not self.prop.pendente(t, chave):
            return
        self.prop.registrar(t, chave, regra, gravidade)
    def _principal(self, tab):
        """Destino principal de uma tabela da origem (o de `planejar`; sem declaração, o primeiro do mapa)."""
        if tab not in self._princ:
            self._princ[tab] = principal_da_origem(self.mapa_exec, tab)
        return self._princ[tab]

    def _coluna_destino(self, dt, col, rid):
        """Valor de `col` na linha `rid` de `dt` no DESTINO (o que o cliente vê), com cache limitado."""
        m = self._col_dest.setdefault((dt, col), {})
        if rid not in m:
            if len(m) > 200000:
                m.clear()
            r = self._todas("SELECT `%s` FROM `%s` WHERE id=%%s" % (col, dt), (rid,))
            m[rid] = r[0][0] if r else None
        return m[rid]

    def _converter(self, t, chave, p, linha, c, raw, pend, pode_adiar=False, anulavel=False):
        """Uma coluna da origem pela referência (simples, composta, alternativa ou encadeada), de-para oficial ou de
        valores e regra. (valor, recusa ou None, chave do pai adiada ou None)."""
        nome = c["coluna"]
        cd = self.__dict__.get("_conv_desp") or _SEM_DESP
        e = cd.get(id(c))  # V1-b: regra efetiva e de-para conhecido da declaração do plano
        if e is not None and e[0] is c and e[1] is self.subtipo:
            regra, dp_ok = e[2], e[3]
        else:
            regra = sentinela.regra_efetiva(c["regra"] or "texto", self.subtipo.get(nome, 0))
            dp_ok = bool(c["depara"]) and depara.conhecido(c["depara"])
            if e is not None and e[0] is c:  # declaração do plano com o subtipo de outra tabela/execução: refeita
                cd[id(c)] = (c, self.subtipo, regra, dp_ok)
        if regra == "codigo_maiusculo" and (nome, chave) in getattr(self, "_colide_maiusculo", ()):
            pend.append(("codigo_colisao_reserva", "media"))
            return None, None, None  # decisão 61: o código repetido não grava; a concorrente (reserva) preenche
        if c.get("passos"):
            raw, alvo, pr = self._seguir(linha, nome, c["passos"], pend, zero=bool(c.get("zero_e_chave")))
            if pr == "pai_inexistente" and self._fecho_l(t, chave, linha, c):
                return None, (self._fecho_l(t, chave, linha, c), "baixa"), None  # recusas-fase3: pai que nunca existiu (lixo/redundante)
            if alvo is None and not pr and not anulavel and c.get("lixo_se") and \
                    not any(x.get("escolha") for x in c["passos"]) and \
                    _fecho(c) == carga.DESCARTADA_LIXO and self._fecho_l(t, chave, linha, c):
                # S13-C: a encadeada que para no 0 ou no vazio (sem pai a seguir) em coluna obrigatória fecha como lixo
                # só com a prova `lixo_se:` declarada e conferida na linha (como o CPE-C3 da referência simples); sem a
                # prova, NULL e a recusa visível como antes. S14-C: nunca com `min:`/`max:` na corrente (a escolha pode
                # parar no 0 de um candidato com outro pai real, ex.: TBESPPRO PROCTO > TBTABTHM.COD > min:ID_TBPROCTO)
                return None, (carga.DESCARTADA_LIXO, "baixa"), None
            if pr and self._nulo_fora(linha, c, pr):  # J-16: sem par fora do `nulo_so_se:` recusa a linha
                return None, (pr, GRAVIDADE_REGRA.get(pr, "media")), None
            if pr:
                pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
                return None, None, None
            if alvo is not None and pode_adiar and _passos_em_duas_fases(c, p):
                return None, None, alvo  # rodada 4: pai por chave alternativa/encadeada em duas fases (UPDATE no fim)
            if alvo is not None:
                x, pr, g = self._referencia_chave(t, chave, nome, alvo[0], alvo[1])
                if pr and self._nulo_fora(linha, c, pr):  # J-16
                    return None, (pr, g), None
                if pr == "pai_pendente" and anulavel:  # recusas-fase2 (R9, M15): NULL com a pendência, linha gravada
                    pend.append((pr, g))
                    return None, None, None
                if pr == "pai_pendente":
                    return None, (pr, g), None
                if pr == carga.DESCARTADA_LIXO or (pr == "pai_inexistente" and self._fecho_l(t, chave, linha, c)):
                    return None, (self._fecho_l(t, chave, linha, c) if pr == "pai_inexistente" else carga.DESCARTADA_LIXO, "baixa"), None  # recusas-fase3
                if pr:
                    pend.append((pr, g))
                ult = c["passos"][-1]
                if x is not None and ult.get("coluna_destino"):  # cópia da coluna do destino que o pai gravou
                    x = self._coluna_destino(ult.get("destino") or self._principal(alvo[0]), ult["coluna_destino"], x)
                return x, None, None
            regra = self._regra_coluna_pai(c, regra)
            if regra == "chave_origem":
                regra = "texto"
        pr = None
        if dp_ok:
            x, pr = self._depara(c["depara"]).resolver(raw)
            if pr:
                pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
        elif regra == "chave_origem" and c["referencia"] and not c.get("passos"):
            if c["referencia"] in p["duas_fases"]:
                if isinstance(raw, (str, bytes, bytearray)) and not self._chave(raw).strip():
                    return None, None, ""  # recusas-fase2 (M15): texto vazio é sem pai
                if raw is not None and not _eh_zero(raw):
                    return None, None, self._chave(raw)
                if raw is not None and c.get("zero_e_chave") and self._chave_zero(c["referencia"]):
                    return None, None, "0"  # recusas-fase2 (R4, M5): a chave 0 do pai também na fase 2
                return None, None, ""  # sem pai: nada a adiar, mas a coluna segue fora do resumo
            x, pr, g = self._referencia(t, chave, nome, c["referencia"], raw, zero=bool(c.get("zero_e_chave")))
            if pr == "pai_desviado":  # rodada J (J-2): segue o pai no alternativo (R3a), coluna NULL
                pend.append((pr, g))
                return None, None, None
            if x is None and not pr and not anulavel and self._pai_branco_lixo(c["referencia"], raw):
                return None, (carga.DESCARTADA_LIXO, "baixa"), None  # rodada K (K2): branco -> pai em branco lixo
            if x is None and not pr and not anulavel and _eh_zero(raw) and _fecho(c) == carga.DESCARTADA_LIXO and \
                    self._fecho_l(t, chave, linha, c):
                # CPE-C3: o 0 (sem chave 0 no pai) em coluna obrigatória com `pai_inexistente_lixo` é o pai que nunca
                # existiu (ex.: aplicação do protocolo 0: 12 de 8.215); fecha como lixo, nunca 1048 em silêncio
                return None, (carga.DESCARTADA_LIXO, "baixa"), None
            if pr == "pai_inexistente" and c.get("normalizar"):  # recusas-fase3 (R2b): UPPER/TRIM, par único
                kn = self._chave_normalizada(c["referencia"], raw)
                if kn is not None:
                    x, pr, g = self._referencia_chave(t, chave, nome, c["referencia"], kn)
                    if not pr:
                        pend.append(("chave_normalizada", "baixa"))
            if pr and self._nulo_fora(linha, c, pr):  # J-16
                return None, (pr, g), None
            if pr == "pai_pendente" and anulavel:  # recusas-fase2 (R9, M15): NULL com a pendência, linha gravada
                pend.append((pr, g))
                return None, None, None
            if pr == "pai_pendente":
                return None, (pr, g), None
            if pr == carga.DESCARTADA_LIXO and anulavel and c.get("pai_lixo_nulo"):
                pend.append(("pai_descartado_lixo", "baixa"))  # rodada K (K2): o pai vazio (lixo) não leva o filho
                return None, None, None
            if pr == carga.DESCARTADA_LIXO or (pr == "pai_inexistente" and self._fecho_l(t, chave, linha, c)):
                return None, (self._fecho_l(t, chave, linha, c) if pr == "pai_inexistente" else carga.DESCARTADA_LIXO, "baixa"), None  # recusas-fase3
            if pr:
                pend.append((pr, g))
        else:
            x, pr = sentinela.aplicar(regra, raw)
            if pr:
                pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
        if c.get("valores") is not None and not pr:
            k = "" if x is None else ("1" if x is True else "0" if x is False
                                      else chave_txt(x) if isinstance(x, (bytes, bytearray)) else str(x))
            if not k.strip():  # D3: o texto da origem em bytes era lido por str() ("b''": txt(3) sem par); branco é ''
                k = ""
            if k in c["valores"]:
                x = c["valores"][k] or None
            elif x is not None:
                fd = _PendCol(("valor_fora_do_dominio", "media"))
                fd.val = _classe_valor(k, True)  # W1: o código sem par (curto) ou a classe dele
                if c.get("exige_dominio"):  # o código tem sentido de estado: sem par, a linha é recusada
                    return None, fd, None
                x = None
                pend.append(fd)
        return x, None, None

    def _nulo_fora(self, linha, c, pr):
        """Rodada J (J-16): com `nulo_so_se:<condição>`, a referência sem par (pai_inexistente, pai_ambiguo,
        pai_pendente) só deixa a coluna NULL onde a condição vale (ex.: a origem não tem a ligação); fora dela a linha
        é recusada com a regra da referência (o NULL de uma ligação ambígua ou quebrada nunca é gravado)."""
        cd = c.get("nulo_so_se")
        return cd is not None and pr in ("pai_inexistente", "pai_ambiguo", "pai_pendente") and \
            ("invalida" in cd or not self._cond(linha, cd))

    def _chave_normalizada(self, ref, raw):
        """recusas-fase3 (R2b, `normalizar`): a única chave do pai igual a `raw` com maiúsculas e sem espaços nas
        pontas dos dois lados; None se nenhuma ou várias (nunca escolhe entre duas)."""
        idx = self.__dict__.setdefault("_idx_normalizado", {})
        if ref not in idx:
            m = {}
            for k in self.existente.get(ref, {}):
                if "/" not in k:
                    m.setdefault(k.strip().upper(), []).append(k)
            idx[ref] = m
        ks = idx[ref].get(self._chave(raw).strip().upper(), [])
        return ks[0] if len(ks) == 1 else None

    @staticmethod
    def _senao_destino(p, dts, vals, campos, pend, recusa):  # noqa: C901
        """recusas-fase3 (R3a, `senao_destino:<alt>`): (destino que ficou sem gravar, alt) ou None. Gatilho: todas as
        linhas do destino com a coluna declarada NULL e a pendência `pai_inexistente` DA COLUNA (marcada por
        `_marcar_coluna`: as referências declaradas dela não acharam o pai na origem; a de outra coluna não conta), ou,
        no principal, a recusa `aplicar_em_sem_linha`; e o alternativo com o que gravar (o `exige:` dele já resolvido).
        Com o gatilho: o destino sai (no principal, todos os outros também), SÓ as `pai_inexistente` da coluna saem da
        linha (pela identidade) e fica a pendência baixa `destino_alternativo`. Sem o gatilho: o alternativo sai (nunca
        grava junto com o destino)."""
        ops = p.get("opcoes") or {}
        achou = None
        for dt in dts:
            sd = (ops.get(dt) or {}).get("senao_destino")
            if not sd or sd["destino"] not in vals or sd["destino"] == dt:
                continue
            alt = sd["destino"]
            if achou is None and vals.get(alt):
                da_col = [x for x in pend if x[0] in ("pai_inexistente", "pai_desviado")
                          and getattr(x, "col", None) == (dt, sd["coluna"])]
                # rodada J (J-2): a coluna NULL porque o pai foi gravado no alternativo dele (`pai_desviado`), ou o
                # alternativo com `destino_se:` que vale (a ausência na origem é a prova; ex.: o item de protocolo, sem
                # prescrição nem planejamento): o destino também sai
                alt_se = bool((ops.get(alt) or {}).get("se"))
                novo = any(x[0] == "pai_desviado" for x in da_col) or alt_se
                if recusa is not None:
                    sem = recusa[0] == "aplicar_em_sem_linha" and dt == dts[0]
                else:
                    sem = bool(vals[dt]) and all(v.get(sd["coluna"]) is None for _, v in vals[dt]) and (
                        bool(da_col) or alt_se)
                if sem:
                    sai = [x for x in dts if x != alt and x not in _usados_pelo(p, alt)] if dt == dts[0] else [dt]
                    for d in sai:
                        vals[d], campos[d] = [], []
                    pend[:] = [x for x in pend if not any(x is y for y in da_col)]
                    if novo:  # J-2: as pendências dos destinos que saíram saem com eles (nunca gravados)
                        pend[:] = [x for x in pend if getattr(x, "dest", None) not in sai]
                    else:  # S9-A2C: a mesma regra também no alternativo, que grava: a do destino que saiu é a cópia
                        no_alt = {x[0] for x in pend if getattr(x, "dest", None) == alt}
                        pend[:] = [x for x in pend if not (getattr(x, "dest", None) in sai and x[0] in no_alt)]
                    pend.append(("destino_alternativo", "baixa"))
                    achou = (dt, alt)
                    continue
            if achou is None or achou[1] != alt:
                vals[alt], campos[alt] = [], []
                # recusas fase 3 (motor da suíte): o alternativo nunca grava: as pendências das colunas dele saem
                # (ex.: `vigencia_sem_fonte` do #vigencia da trilha numa linha que grava no principal)
                pend[:] = [x for x in pend if getattr(x, "dest", None) != alt]
        return achou

    def _reparar_desviadas(self, p, ent0):
        """CPE-A (ensaio_pc14, PRLANGERAL: 8.496 itens de protocolo com o id do protocolo_prescricao_item registrados
        na entidade prescricao_item). Causa: o registro (ON DUPLICATE KEY) não trocava a entidade da linha já
        registrada (recusada como prescricao_item antes da J-2, gravada depois no alternativo). Reparo com prova, no
        controle (CPE-A2): a linha da origem com a condição do alternativo (`destino_se`) valendo (o principal nunca a
        recebe), registrada na entidade principal com um id que existe no destino do alternativo. Só a entidade muda.
        CPE-F (PRITENSGERAL: 24 materiais de item de protocolo com os ids 1..24 do componente, registrados como
        prescricao_item_material, cada um no id de um material real): a outra prova é o pai DESVIADO da coluna que
        declara o `senao_destino` (o motor grava a linha no alternativo, `pai_desviado`). A linha movida e a do
        principal que ficou no mesmo id têm o hash zerado (a linha do principal pode ter sido sobrescrita pela movida:
        o próximo Sincronizar a regrava) e os filhos da movida também (`_zerar_filhos`: o pai certo é refeito).
        Fora: o principal que declara registro compartilhado (adoção, cabeçalho...) ou ligação ao espelho."""
        t, dts, ops = p["tabela"], p["destinos"], p.get("opcoes") or {}
        op0 = (ops.get(dts[0]) or {}) if dts else {}
        if not dts or p.get("ligacoes") or any(op0.get(o) for o in _OPCOES_ID_COMPARTILHADO):
            return 0
        sd = op0.get("senao_destino") or {}
        alt = sd.get("destino")
        cond = (ops.get(alt) or {}).get("se") if alt else None
        cols = _colunas_cond(cond) if cond else None
        pai = next(((c["coluna"], c["referencia"]) for c in (p.get("colunas") or {}).get(dts[0], ())
                    if alt and c.get("destino") == sd.get("coluna") and c.get("referencia")
                    and c["coluna"][:1] not in "#@="), None)
        if pai and (not p.get("chave") or not self._ids_repetidos(p, ent0)):
            pai = None  # CPE-F: a varredura da origem pelo pai desviado só com a trava acusando (custo no Sincronizar)
        if not (cols or pai) or not p.get("chave"):
            return 0
        ler = list(p["chave"]) + sorted(cols or ()) + ([pai[0]] if pai else [])
        nomes, it = self.lt.ler_tudo(t, colunas=list(dict.fromkeys(ler)))
        cand, so_pai = [], set()
        for x in it:
            d = dict(zip(nomes, x))
            pc = bool(cols) and self._cond(d, cond)
            if pc or (pai and d.get(pai[0]) is not None and self._desvio_de(pai[1], self._chave(d[pai[0]])) is not None):
                cand.append("|".join(self._chave(d[c]) for c in p["chave"]))
                if not pc:
                    so_pai.add(cand[-1])
        mover, ids_mov = [], set()
        for i in range(0, len(cand), 1000):
            b = cand[i:i + 1000]
            reg = self._todas("SELECT chave_original, id_destino FROM %s.conector_origem WHERE tabela_origem=%%s AND"
                              " entidade_destino=%%s AND id_destino IS NOT NULL AND chave_original IN (%s)"
                              % (self.ctl, ",".join(["%s"] * len(b))), [t, ent0] + b)
            ids = sorted({int(r) for _, r in reg})
            if not ids:
                continue
            no_alt = {int(x[0]) for x in self._todas("SELECT id FROM `%s` WHERE id IN (%s)" % (
                alt, ",".join(["%s"] * len(ids))), ids)}
            if so_pai:  # CPE-F2: o pai desviado só prova com o id repetido no principal e SEM dono no alternativo
                ph = ",".join(["%s"] * len(ids))
                rep = {int(x[0]) for x in self._todas(
                    "SELECT id_destino FROM %s.conector_origem WHERE entidade_destino=%%s AND id_destino IN (%s) GROUP BY"
                    " id_destino HAVING COUNT(*)>1" % (self.ctl, ph), [ent0] + ids)}
                com_dono = {int(x[0]) for x in self._todas(
                    "SELECT id_destino FROM %s.conector_origem WHERE entidade_destino=%%s AND id_destino IN (%s)"
                    % (self.ctl, ph), [alt] + ids)}
                reg = [(k, r) for k, r in reg if k not in so_pai or (int(r) in rep and int(r) not in com_dono)]
            mover += [k for k, r in reg if int(r) in no_alt]
            ids_mov |= {int(r) for k, r in reg if int(r) in no_alt}
        for i in range(0, len(mover), 1000):
            b = mover[i:i + 1000]
            with self._c() as c:
                c.execute("UPDATE %s.conector_origem SET entidade_destino=%%s, alterado_em=%s, versao=versao+1 WHERE"
                          " tabela_origem=%%s AND entidade_destino=%%s AND chave_original IN (%s)"
                          % (self.ctl, AGORA, ",".join(["%s"] * len(b))), [alt, t, ent0] + b)
        if mover:
            self.cont["desviadas_reparadas"] = self.cont.get("desviadas_reparadas", 0) + len(mover)
            (self.__dict__.get("_desvio") or {}).pop(t, None)  # relido do controle já reparado
            # CPE-F: quem ficou no id (o real) e a movida são regravados; os filhos da movida, repontados
            ids_mov = sorted(ids_mov)
            fica = []
            for i in range(0, len(ids_mov), 1000):
                b = ids_mov[i:i + 1000]
                fica += [k for k, in self._todas(
                    "SELECT chave_original FROM %s.conector_origem WHERE entidade_destino=%%s AND tabela_origem=%%s"
                    " AND id_destino IN (%s)" % (self.ctl, ",".join(["%s"] * len(b))), [ent0, t] + b)]
            self._zerar_hash(t, fica + mover)
            self._zerar_filhos(t, mover)
        return len(mover)

    def _zerar_hash(self, t, chaves, soltar=()):
        """CPE-F: hash zerado (`carga.HASH_ZERO`, nunca igual ao da linha): o próximo Sincronizar regrava a linha pelo
        id registrado. As chaves de `soltar` perdem também o id (o Sincronizar as insere como linhas novas). O de-para
        já carregado da tabela é acertado junto (o controle e a memória iguais)."""
        soltar, ks = set(soltar), list(dict.fromkeys(chaves))
        for i in range(0, len(ks), 1000):
            b = ks[i:i + 1000]
            for grupo, sql_id in (([k for k in b if k not in soltar], ""), ([k for k in b if k in soltar],
                                                                             " id_destino=NULL,")):
                if grupo:
                    with self._c() as c:
                        c.execute("UPDATE %s.conector_origem SET%s hash_linha=%%s, alterado_em=%s, versao=versao+1"
                                  " WHERE tabela_origem=%%s AND chave_original IN (%s)"
                                  % (self.ctl, sql_id, AGORA, ",".join(["%s"] * len(grupo))),
                                  [carga.HASH_ZERO, t] + grupo)
        ex = self.existente.get(t)
        if ex is not None:
            for k in ks:
                a = ex.get(k)
                if a is not None:
                    ex[k] = (None if k in soltar else a[0], carga.HASH_ZERO) + tuple(a[2:])
        return len(ks)

    def _filhos_de(self, t):
        """CPE-F2: {tabela filha: (chave, colunas que citam `t`)} pelas dependências do MAPA (colunas com `referencia`
        a `t` e destino declarado), independente do plano da execução (CONECTOR_SO sem a filha); sem o mapa, o plano."""
        out, me = {}, getattr(self, "mapa_exec", None)
        if me:
            decl = {(c.get("tabela"), c.get("coluna")) for c in me.get("colunas_decl") or () if c.get("destino")}
            chave = {r["tabela"]: [x.strip() for x in (r.get("chave") or "").split(",") if x.strip()]
                     for r in me.get("tabelas") or ()}
            for c in me.get("colunas") or ():
                q = c.get("tabela")
                if c.get("referencia") == t and q != t and (q, c.get("coluna")) in decl and chave.get(q):
                    out.setdefault(q, (chave[q], set()))[1].add(c["coluna"])
        for q in getattr(self, "plano", None) or ():
            cs = {c["coluna"] for dt in q.get("destinos") or () for c in (q.get("colunas") or {}).get(dt, ())
                  if c.get("referencia") == t and c["coluna"][:1] not in "#@="}
            if cs and q.get("chave") and q["tabela"] != t:
                out.setdefault(q["tabela"], (list(q["chave"]), set()))[1].update(cs)
        return out

    def _zerar_filhos(self, t, chaves):
        """CPE-F: as linhas das tabelas filhas (`_filhos_de`) que citam uma das `chaves` de `t` têm o hash zerado: o
        Sincronizar as reconverte e a referência é refeita pelo de-para reparado (nenhuma linha do destino é apagada).
        CPE-F2: a filha é lida filtrada pela coluna de referência, em blocos de chaves (`ler_por_valores`)."""
        chaves, n = set(chaves), 0
        vals = [int(k) for k in chaves if k.lstrip("-").isdigit()]
        filtra = len(vals) == len(chaves) and getattr(self.lt, "ler_por_valores", None) is not None
        for q, (ch, cols) in sorted(self._filhos_de(t).items()):
            cols, fil = sorted(cols), []
            lidas = [self.lt.ler_por_valores(q, c, vals, colunas=list(dict.fromkeys(ch + cols))) for c in cols] \
                if filtra else [self.lt.ler_tudo(q, colunas=list(dict.fromkeys(ch + cols)))]
            for nomes, it in lidas:
                for x in it:
                    d = dict(zip(nomes, x))
                    if any(d.get(c) is not None and self._chave(d[c]) in chaves for c in cols):
                        fil.append("|".join(self._chave(d[c]) for c in ch))
            n += self._zerar_hash(q, fil) if fil else 0
        if n:
            self.cont["filhos_repontados"] = self.cont.get("filhos_repontados", 0) + n
        return n

    def _reparar_ids_repetidos(self, p, ent0):
        """CPE-F: id do destino que o controle ainda dá a duas ou mais chaves da tabela na entidade principal, sem a
        prova do desvio (`_reparar_desviadas` já moveu as que a têm). Dono do id: a chave registrada PRIMEIRO (menor id
        do controle: foi ela que criou a linha do destino; a outra só pode ter herdado o id), com o hash zerado (a
        linha pode ter sido sobrescrita pela outra). As demais perdem o id e o hash: o Sincronizar as insere como
        linhas novas. Os filhos das soltas têm o hash zerado (repontados ao id novo). Nenhuma linha do destino apagada."""
        if not ent0 or not self._ids_repetidos(p, ent0):
            return 0
        t = p["tabela"]
        reg = self._todas("SELECT o.id, o.chave_original, o.id_destino FROM %s.conector_origem o JOIN (SELECT id_destino"
                          " FROM %s.conector_origem WHERE entidade_destino=%%s AND id_destino IS NOT NULL GROUP BY"
                          " id_destino HAVING COUNT(*)>1) r ON r.id_destino=o.id_destino WHERE o.entidade_destino=%%s"
                          " AND o.tabela_origem=%%s" % (self.ctl, self.ctl), (ent0, ent0, t))
        por_id = {}
        for cid, k, idd in reg:
            por_id.setdefault(int(idd), []).append((int(cid), k))
        donos, soltas = [], []
        for idd, ks in por_id.items():
            if len(ks) < 2:
                continue
            ks.sort()
            donos.append(ks[0][1])
            soltas += [k for _, k in ks[1:]]
        if not soltas:
            return 0
        self._zerar_hash(t, donos + soltas, soltar=soltas)
        self.cont["ids_repetidos_reparados"] = self.cont.get("ids_repetidos_reparados", 0) + len(soltas)
        self._zerar_filhos(t, soltas)
        return len(soltas)

    def _reparo_no_inicio(self, p, ent0):
        """CPE-A: tabela com `senao_destino`; dividida por faixa, só a primeira parte repara (uma vez), com commit.
        CPE-F: depois do desvio, o id ainda repetido (`_reparar_ids_repetidos`)."""
        if p.get("destinos") and _alternativos(p) and (self._faixa_lim is None or self._faixa_lim[0] is None):
            n = self._reparar_desviadas(p, ent0)
            n += self._reparar_ids_repetidos(p, ent0)
            n += self._reparar_registro_duplo(p, ent0)
            n += self._reparar_pai_desviado(p, ent0)
            n += self._reparar_retirado_sem_exclusao(p, ent0)
            if n:
                self._commit()

    def _reparar_registro_duplo(self, p, ent0):
        """ESC-B2 (exec 82, PRITENSGERAL: 8.549 chaves registradas no principal E em `<chave>/<alt>`, as duas gravadas
        antes da J-2): a mesma linha da origem não pode viver nas duas entidades. Só uma vale, pela condição de hoje:
        o pai na condição do alternativo (item de protocolo) fica no alternativo e o principal sai; o pai item de
        paciente fica no principal e o alternativo sai. O hash zerado faz o Sincronizar decidir linha a linha
        (`_retirar_anterior` no `gravar`) e os filhos têm o hash zerado (referência refeita, J-2 visível).
        Idempotente: depois do Sincronizar não sobra `<chave>/<alt>` com id; antes dele, a chave já zerada fica fora."""
        dts, ops = p.get("destinos") or (), p.get("opcoes") or {}
        alt = ((ops.get(dts[0]) or {}).get("senao_destino") or {}).get("destino") if dts else None
        if not ent0 or not alt or not p.get("chave"):
            return 0
        t = p["tabela"]
        ks = [k for k, in self._todas(
            "SELECT a.chave_original FROM %s.conector_origem a JOIN %s.conector_origem b ON b.tabela_origem="
            "a.tabela_origem AND b.chave_original=CONCAT(a.chave_original, %%s) WHERE a.tabela_origem=%%s AND"
            " a.entidade_destino=%%s AND a.id_destino IS NOT NULL AND b.id_destino IS NOT NULL AND a.hash_linha<>%%s"
            % (self.ctl, self.ctl), ("/" + alt, t, ent0, carga.HASH_ZERO))]
        if not ks:
            return 0
        self._zerar_hash(t, ks)
        self._zerar_filhos(t, ks)
        self.cont["registros_duplos"] = self.cont.get("registros_duplos", 0) + len(ks)
        return len(ks)

    def _reparar_retirado_sem_exclusao(self, p, ent0):
        """S10-VC (ensaio_pc14, PRVELOCINFUSAO: 827 velocidades do principal sem dono no controle): a retirada pela
        condição (`_retirar_anterior`) que falhou por falta de `excluido_em` no destino deixou a pendência
        `destino_retirado_sem_exclusao` e a linha antiga viva; o registro `<chave>` passou ao alternativo e a linha do
        principal perdeu o dono, e nada a achava de novo. Com a coluna presente, a linha é achada pelo pai retirado
        (registro `<pai>/<entidade do pai>` com `excluido_em`), pelas demais colunas da chave que vão ao destino e pela
        chave da pendência; só com UM candidato ela sai como em `_retirar_anterior`: exclusão lógica e o registro
        `<chave>/<principal>` com `excluido_em` (a conciliação a conta como apagada). Ambígua: nada sai e a pendência
        volta, visível. Idempotente (a linha com registro fica fora)."""
        dts = p.get("destinos") or ()
        if not ent0 or not dts or not p.get("chave"):
            return 0
        t, dt0, chave = p["tabela"], dts[0], list(p["chave"])
        cols = {c["coluna"]: c for c in (p.get("colunas") or {}).get(dt0, ())
                if c.get("coluna") in chave and c.get("destino")}
        pai = next((c for c in cols.values() if c.get("referencia") and c["destino"].endswith("_id")), None)
        if pai is None:
            return 0
        pend = [k for k, in self._todas(
            "SELECT DISTINCT chave_original FROM %s.pendencia WHERE tabela_origem=%%s AND regra=%%s AND"
            " chave_original IS NOT NULL" % self.ctl, (t, "destino_retirado_sem_exclusao"))]
        info = self._info(dt0) if pend else {}
        if not pend or "excluido_em" not in info or "origem" not in info:
            return 0
        pos, outras = {c: i for i, c in enumerate(chave)}, [c for c in chave if c in cols and c != pai["coluna"]]
        idx = {}
        for k in pend:
            ps = k.split("|")
            if len(ps) == len(chave):
                idx.setdefault((ps[pos[pai["coluna"]]],) + tuple(ps[pos[c]] for c in outras), []).append(k)
        orf = self._todas(
            "SELECT %s FROM `%s` v JOIN %s.conector_origem o ON o.tabela_origem=%%s AND o.entidade_destino=%%s AND"
            " o.id_destino=v.`%s` AND o.excluido_em IS NOT NULL AND o.chave_original=CONCAT(SUBSTRING_INDEX("
            "o.chave_original, '/', 1), '/', o.entidade_destino) WHERE v.excluido_em IS NULL AND v.origem='migracao'"
            " AND NOT EXISTS (SELECT 1 FROM %s.conector_origem c WHERE c.entidade_destino=%%s AND c.id_destino=v.id)"
            % (", ".join(["v.id", "SUBSTRING_INDEX(o.chave_original, '/', 1)"] +
                         ["v.`%s`" % cols[c]["destino"] for c in outras]), dt0, self.ctl, pai["destino"], self.ctl),
            (pai["referencia"], pai["destino"][:-3], ent0))
        alvo, amb = [], set()
        for x in orf:
            ks = idx.get((str(x[1]),) + tuple(self._chave(v) for v in x[2:])) or []
            if len(ks) == 1:
                alvo.append((int(x[0]), ks[0]))
            else:
                amb.update(ks)
        reg, alts, n, ex = {}, _alternativos(p), 0, self.existente.get(t)
        for i in range(0, len(alvo), 500):
            b = [k for _, k in alvo[i:i + 500]]
            b += ["%s/%s" % (k, dt0) for k in b]
            reg.update((k, (e, h)) for k, e, h in self._todas(
                "SELECT chave_original, entidade_destino, hash_linha FROM %s.conector_origem WHERE tabela_origem=%%s"
                " AND chave_original IN (%s)" % (self.ctl, ",".join(["%s"] * len(b))), [t] + b))
        for rid, k in alvo:
            ks = "%s/%s" % (k, dt0)
            if ks in reg:  # já retirada (idempotente)
                continue
            if (reg.get(k) or (None,))[0] not in alts:  # o registro da chave não está no alternativo: sem prova
                amb.add(k)
                continue
            if not self._excluir_logico(dt0, rid):
                continue
            self._executar("INSERT INTO %s.conector_origem (tabela_origem, chave_original, entidade_destino, id_destino,"
                           " hash_linha, imagem_id, excluido_em, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%s,%s)"
                           % (self.ctl, AGORA, AGORA), (t, ks, ent0, rid, reg[k][1], getattr(self, "img", None)))
            self.__dict__.setdefault("_excluidas", {}).setdefault(t, set()).add(ks)
            if ex is not None:
                ex[ks] = (rid, reg[k][1], None, None, None)
            self._pendencia(t, k, "destino_retirado_pela_condicao", "media")
            n += 1
        for k in sorted(amb):
            self._pendencia(t, k, "destino_retirado_sem_exclusao", "media")
        self.cont["retiradas_sem_dono_reparadas"] = self.cont.get("retiradas_sem_dono_reparadas", 0) + n
        return n

    def _reparar_pai_desviado(self, p, ent0):
        """PAR-C (ensaio_pc14, PRCARACTLAN: 485 características de dieta de item de PROTOCOLO só no principal; os pais,
        359 dietas PRPRESCDIETA, também no principal, com o id do item de protocolo em `prescricao_item_id`): a linha
        registrada no principal cujo pai (a coluna que declara o `senao_destino`) está registrado num alternativo dele.
        Gravada antes do desvio do pai, nunca foi reavaliada: o hash não mudou e o Sincronizar a pulava. O hash zerado
        faz o Sincronizar decidir pela condição de hoje (`pai_desviado`: vai ao alternativo e o principal errado sai,
        `_retirar_anterior`); os filhos também (o pai que muda de entidade repõe a referência deles). A recusada (sem
        id) volta a ser tentada. Idempotente: depois do Sincronizar a linha está no alternativo, fora do principal."""
        dts, ops = p.get("destinos") or (), p.get("opcoes") or {}
        sd = ((ops.get(dts[0]) or {}).get("senao_destino") or {}) if dts else {}
        if not ent0 or not sd.get("destino") or not p.get("chave"):
            return 0
        pai = next(((c["coluna"], c["referencia"]) for c in (p.get("colunas") or {}).get(dts[0], ())
                    if c.get("destino") == sd.get("coluna") and c.get("referencia") and c["coluna"][:1] not in "#@="),
                   None)
        if not pai:
            return 0
        self._desvio_de(pai[1], None)  # carrega o desvio do pai (controle, uma vez por tabela e processo)
        pais = [k for k, a in ((self.__dict__.get("_desvio") or {}).get(pai[1]) or {}).items() if a]
        if not pais:
            return 0
        t, vals = p["tabela"], [int(k) for k in pais if k.lstrip("-").isdigit()]
        cols = list(dict.fromkeys(list(p["chave"]) + [pai[0]]))
        if len(vals) == len(pais) and getattr(self.lt, "ler_por_valores", None) is not None:
            nomes, it = self.lt.ler_por_valores(t, pai[0], vals, colunas=cols)
        else:
            nomes, it = self.lt.ler_tudo(t, colunas=cols)
        sp, cand = set(pais), []
        for x in it:
            d = dict(zip(nomes, x))
            if d.get(pai[0]) is not None and self._chave(d[pai[0]]) in sp:
                cand.append("|".join(self._chave(d[c]) for c in p["chave"]))
        ks = []
        for i in range(0, len(cand), 1000):
            b = cand[i:i + 1000]
            ks += [k for k, in self._todas(
                "SELECT chave_original FROM %s.conector_origem WHERE tabela_origem=%%s AND entidade_destino=%%s AND"
                " excluido_em IS NULL AND hash_linha<>%%s AND chave_original IN (%s)"
                % (self.ctl, ",".join(["%s"] * len(b))), [t, ent0, carga.HASH_ZERO] + b)]
        if not ks:
            return 0
        self._zerar_hash(t, ks)
        self._zerar_filhos(t, ks)
        self.cont["pai_desviado_reavaliadas"] = self.cont.get("pai_desviado_reavaliadas", 0) + len(ks)
        return len(ks)

    def _excluir_logico(self, dt, rid):
        """ESC-B2: exclusão lógica da linha do destino (como `sincronizar._marcar`), nunca DELETE físico. Sem
        `excluido_em` no destino: False (nada muda; a pendência fica visível)."""
        info = self._info(dt)
        if "excluido_em" not in info:
            return False
        extra = "".join(s for c, s in (("versao", ", versao=versao+1"), ("alterado_em", ", alterado_em=%s" % AGORA))
                        if c in info)
        self._executar("UPDATE `%s` SET excluido_em=%s%s WHERE id=%%s AND excluido_em IS NULL" % (dt, AGORA, extra),
                       (rid,))
        return True

    def _retirar_anterior(self, t, chave, dt_alt, dt_sai, rid_sai, ent_sai, h_sai=None):
        """ESC-B2: a linha de carga anterior que a condição de hoje retira (registro duplo, `_reparar_registro_duplo`).
        A linha `rid_sai` de `dt_sai` tem exclusão lógica e o registro `<chave>/<alt>` sai do controle. Caso (b), sai o
        alternativo: o registro é apagado (a linha não é mais do alternativo). Caso (a), sai o principal: o registro
        vira a exclusão dele (`<chave>/<principal>` com `excluido_em`), como o motor registra a linha apagada na
        origem: a conciliação a conta como apagada, nunca como linha viva. Pendência média visível."""
        if not self._excluir_logico(dt_sai, rid_sai):
            self._pendencia(t, chave, "destino_retirado_sem_exclusao", "media")
            return False
        ka, ex = "%s/%s" % (chave, dt_alt), self.existente.get(t)
        if dt_sai == dt_alt:
            self._executar("DELETE FROM %s.conector_origem WHERE tabela_origem=%%s AND chave_original=%%s" % self.ctl,
                           (t, ka))
        else:
            ks = "%s/%s" % (chave, dt_sai)
            self._executar("DELETE FROM %s.conector_origem WHERE tabela_origem=%%s AND chave_original=%%s" % self.ctl,
                           (t, ks))
            if h_sai is not None:  # PAR-C: só o principal (sem `<chave>/<alt>`): o registro da exclusão é novo
                self._executar("INSERT INTO %s.conector_origem (tabela_origem, chave_original, entidade_destino,"
                               " id_destino, hash_linha, imagem_id, excluido_em, criado_em) VALUES (%%s,%%s,%%s,%%s,"
                               "%%s,%%s,%s,%s)" % (self.ctl, AGORA, AGORA), (t, ks, ent_sai, rid_sai, h_sai,
                                                                             getattr(self, "img", None)))
            else:
                self._executar("UPDATE %s.conector_origem SET chave_original=%%s, entidade_destino=%%s, id_destino=%%s,"
                               " excluido_em=%s, alterado_em=%s, versao=versao+1 WHERE tabela_origem=%%s AND"
                               " chave_original=%%s" % (self.ctl, AGORA, AGORA), (ks, ent_sai, rid_sai, t, ka))
            self.__dict__.setdefault("_excluidas", {}).setdefault(t, set()).add(ks)
            if ex is not None:
                ex[ks] = (rid_sai,) + (tuple((ex.get(ka) or (None,) * 5)[1:]) if h_sai is None else
                                       (h_sai, None, None, None))
        if ex is not None:
            ex.pop(ka, None)
        self._pendencia(t, chave, "destino_retirado_pela_condicao", "media")
        self.cont["retiradas_pela_condicao"] = self.cont.get("retiradas_pela_condicao", 0) + 1
        return True

    def _executar(self, sql, args):
        with self._c() as c:
            c.execute(sql, args)

    def _ent_do_id_antigo(self, p, t, chave, id_antigo, ent0):
        """CPE-A: o id antigo fica na entidade em que estava (a linha desviada ao alternativo segue nele)."""
        return (self._ent_registrada(t, chave) if id_antigo is not None and _alternativos(p) else None) or ent0

    def _ent_registrada(self, t, chave):
        """recusas-fase3 (R3a, correção): entidade de destino em que a linha está registrada no controle (ou None)."""
        r = self._todas("SELECT entidade_destino FROM %s.conector_origem WHERE tabela_origem=%%s AND chave_original=%%s"
                        % self.ctl, (t, chave))
        return r[0][0] if r else None

    def _fecho_l(self, t, chave, linha, c):
        """recusas-fase3 (R2b, correção): o fechamento do pai inexistente com a PROVA conferida na linha. Lixo vale como
        antes; o redundante só com todas as `redundante_se:` verdadeiras e, com `redundante_gemea:`, a linha gêmea já
        gravada. Sem a prova: None (o pai inexistente segue visível e retentável, nunca fechado em silêncio)."""
        f = _fecho(c)
        if f == carga.DESCARTADA_LIXO:  # R3a: `lixo_se:` (todas valem); sem ela, o lixo vale como antes
            return f if all("invalida" not in cd and self._cond(linha, cd) for cd in c.get("lixo_se") or ()) else None
        if f != carga.DESCARTADA_REDUNDANTE:
            return f
        for cd in c.get("redundante_se") or ():
            if "invalida" in cd or not self._cond(linha, cd):
                return None
        if c.get("redundante_gemea") and not self._gemea_gravada(t, chave, linha, c["redundante_gemea"]):
            self.__dict__["_gemea_falta"] = (t, chave)  # S14-R: a linha pode voltar na 2ª fase (fim da tabela)
            return None
        return f

    def _chave_gemea(self, linha, cols):
        return "|".join(self._chave(linha.get(x)).strip() for x in cols)

    def _marcar_gemeas(self, p, linha):
        """recusas-fase3 (R2b, correção): a linha gravada (nesta passada ou antes) entra no índice das gêmeas."""
        g = self.__dict__.setdefault("_gemeas", {})
        for cols in p.get("gemeas") or ():
            g.setdefault((p["tabela"], cols), set()).add(self._chave_gemea(linha, cols))

    def _gemea_gravada(self, t, chave, linha, cols):
        """Outra linha de `t` com os mesmos valores em `cols` já gravada nesta passada (ou carregada antes). A gêmea que
        vem DEPOIS na leitura é vista na 2ª fase (S14-R, `_linhas_com_gemeas`): a linha volta no fim da tabela."""
        return self._chave_gemea(linha, cols) in self.__dict__.get("_gemeas", {}).get((t, tuple(cols)), ())

    GEMEAS_ADIADAS_MAX = 100000  # S14-R: teto da 2ª fase por tabela; acima dele, o caminho de sempre (recusa visível)

    def _gemea_adiavel(self, p, seqs, sit, completar):
        """S14-R: a linha sem a gêmea lida antes volta na 2ª fase só se nada da 1ª passada depender de vê-la agora:
        linha nova (sem alteração a reaplicar nem provisório a completar), sem `#seq:` (contagem na ordem da leitura)
        nem cabeçalho agrupado, e dentro do teto (a memória é a das linhas adiadas, nunca a da tabela)."""
        g = self.__dict__.get("_gemeas_adiadas")
        return (isinstance(g, list) and len(g) < self.GEMEAS_ADIADAS_MAX and sit == "nova" and completar is None
                and self._atualizar is None and not seqs and not self._grupos and p["tabela"] not in PROVISORIO)

    def _linhas_com_gemeas(self, p):
        """S14-R (regra_documento_internacao RICONFIC 1048): as linhas da tabela e, no fim delas, a 2ª fase das linhas
        cuja prova `redundante_gemea:` faltou porque a gêmea vem DEPOIS na leitura (a ordem se repete em toda
        retentativa). Elas passam de novo pelo mesmo laço, com o índice das gêmeas completo: com a gêmea gravada, fecham
        como redundante; sem ela, seguem o caminho de sempre (nunca adiadas de novo). Sem reler a tabela; a memória é
        só a das linhas adiadas."""
        for linha, ch_sem in self._linhas_tabela(p):
            yield linha, ch_sem, None
        adiadas, self._gemeas_adiadas = self._gemeas_adiadas or [], None
        if adiadas:
            self.cont["gemea_segunda_fase"] = self.cont.get("gemea_segunda_fase", 0) + len(adiadas)
        for i in range(len(adiadas)):
            (linha, estado), adiadas[i] = adiadas[i], None
            yield linha, None, estado

    def _soma_das_variantes(self, t, chave, dt, op, v, rid, principal=None):
        """recusas-fase3 (R2b, correção, `somar_na_adocao` no Sincronizar): a linha que muda grava a SOMA de todas as
        linhas da origem ligadas ao mesmo id (a dela com o valor novo e as outras relidas da origem), nunca só o seu
        valor por cima da soma. Sem outra linha ligada, nada muda. ESC-D: no principal (`principal` = os destinos
        secundários da tabela), as chaves são as da própria linha, sem `/<destino>`."""
        fonte = op.get("somar_fonte") or {}
        cols = [x for x in op.get("somar") or () if x in fonte]
        if principal is not None:  # ESC-D2 (1): as outras parcelas pelo controle (índice do id), nunca o de-para inteiro
            if not cols:
                return v
            # PAR-A (3): só o registro com parcela (GROUP BY do controle, uma vez por tabela, mais os formados nesta
            # execução) consulta o controle; a linha comum não esvazia a fila do bloco
            novas = (self.__dict__.get("_parcelas_novas") or {}).get(t, ())
            if rid not in novas and rid not in self._parcelas_rids(t, dt):
                return v
            outras = self._parcelas_outras(t, dt, rid, chave)
            if not outras:
                return v
            return self._somar_parcelas(t, chave, op, v, outras)
        else:
            suf = "/" + dt
            outras = [k[:-len(suf)] for k, a in (self.existente.get(t) or {}).items()
                      if k.endswith(suf) and a and a[0] == rid and k[:-len(suf)] != chave]
        if not cols or not outras:
            return v
        orig = sorted({fonte[x][0] for x in cols})
        cache = self.__dict__.setdefault("_soma_origem", {})
        if (t, tuple(orig)) not in cache:
            cache[(t, tuple(orig))] = dict(self._ler_pai(t, orig))
        lidas = cache[(t, tuple(orig))]
        for x in cols:
            col, regra = fonte[x]
            tot, algum = decimal.Decimal(0), v.get(x) is not None
            if algum:
                tot += decimal.Decimal(str(v[x]))
            for k in outras:
                y = sentinela.aplicar(regra, (lidas.get(k) or {}).get(col))[0]
                if y is not None:
                    tot, algum = tot + decimal.Decimal(str(y)), True
            v[x] = tot if algum else None
        self._pendencia(t, chave, "lote_variante_grafia" if principal is None else "parcelas_somadas_no_registro",
                        "baixa")
        return v

    def _parcelas_outras(self, t, dt, rid, chave):
        """ESC-D2: as outras parcelas ATIVAS da mesma tabela da origem no registro `rid` do principal `dt`, pelo controle
        (ix_conector_origem_destino: entidade + id), sem percorrer o de-para (que a poda X-1 tira da memória)."""
        return [r[0] for r in self._todas(
            "SELECT chave_original FROM %s.conector_origem WHERE entidade_destino=%%s AND id_destino=%%s AND"
            " tabela_origem=%%s AND excluido_em IS NULL AND chave_original<>%%s" % self.ctl,
            (self._nome_ent(t, dt), rid, t, chave))]

    def _parcelas_rids(self, t, dt):
        """PAR-A (3): ids do principal `dt` com mais de uma parcela ativa da tabela `t` no controle (um GROUP BY por
        tabela); os registros que uma parcela somou nesta execução ficam em `_parcelas_novas` (`_somar_na_adocao`)."""
        rep = self.__dict__.setdefault("_parcelas_rep", {})
        if t not in rep:
            rep[t] = {r[0] for r in self._todas(
                "SELECT id_destino FROM %s.conector_origem WHERE tabela_origem=%%s AND entidade_destino=%%s AND"
                " excluido_em IS NULL AND id_destino IS NOT NULL GROUP BY id_destino HAVING COUNT(*)>1" % self.ctl,
                (t, self._nome_ent(t, dt)))}
        return rep[t]

    def _parcelas_origem(self, t, orig, ks):
        """ESC-D2: colunas `orig` da origem só das chaves `ks`. PAR-A (2): a falta (parcela reativada, grupo formado na
        própria execução) é lida filtrada pelas chaves (`_ler_chaves`), nunca a tabela inteira de novo."""
        cache = self.__dict__.setdefault("_parcelas_lidas", {}).setdefault((t, tuple(orig)), {})
        falta = [k for k in ks if k not in cache]
        if falta:
            alvo = set(falta)
            for k, d in self._ler_chaves(t, orig, falta):
                if k in alvo:
                    cache[k] = d
            for k in falta:
                cache.setdefault(k, None)
        return cache

    def _ler_chaves(self, t, colunas, ks):
        """PAR-A (2): (chave, {coluna: valor}) só das chaves `ks` de `t`: filtradas na origem (`ler_por_valores`) pela
        combinação exata das colunas inteiras da chave; quem chama confere a chave inteira. Sem coluna
        inteira (ou chave com '|' no valor): a leitura em fluxo da tabela (`_ler_pai`)."""
        ch = (getattr(self, "chaves", None) or {}).get(t) or []
        partes = [k.split("|") for k in ks]
        if ch and partes and all(len(x) == len(ch) for x in partes) \
                and getattr(self.lt, "ler_por_valores", None) is not None:
            if "_lt_tabelas" not in self.__dict__:  # PAR-A2 (4): a lista das tabelas da origem, lida uma vez
                self._lt_tabelas = set(self.lt.tabelas())
            if t not in self._lt_tabelas:
                return []
            # PAR-A2 (1): só coluna de TIPO inteiro (sem escala) entra no filtro; texto com cara de número (lote
            # "0123") nunca vira inteiro (a linha não seria achada e a soma sairia errada sem aviso)
            tipos = {c["nome"]: c for c in self.lt.colunas(t)}
            ints = [i for i in range(len(ch)) if (tipos.get(ch[i]) or {}).get("codigo_tipo") in TIPOS_INT
                    and not (tipos[ch[i]].get("escala") or 0) and all(x[i].lstrip("-").isdigit() for x in partes)]
            if ints:
                nomes, it = self.lt.ler_por_valores(t, tuple(ch[i] for i in ints),
                                                    [tuple(int(x[i]) for i in ints) for x in partes],
                                                    colunas=list(dict.fromkeys(ch + list(colunas))), lote=600)
                return (("|".join(self._chave(d[c]) for c in ch), d) for d in (dict(zip(nomes, x)) for x in it))
        return self._ler_pai(t, colunas)

    def _somar_parcelas(self, t, chave, op, v, outras):
        """ESC-D2: `v` recebe a soma da própria parcela (valor novo) e das `outras` relidas da origem."""
        fonte = op.get("somar_fonte") or {}
        cols = [x for x in op.get("somar") or () if x in fonte]
        lidas = self._parcelas_origem(t, sorted({fonte[x][0] for x in cols}), outras)
        for x in cols:
            col, regra = fonte[x]
            tot, algum = decimal.Decimal(0), v.get(x) is not None
            if algum:
                tot += decimal.Decimal(str(v[x]))
            for k in outras:
                y = sentinela.aplicar(regra, (lidas.get(k) or {}).get(col))[0]
                if y is not None:
                    tot, algum = tot + decimal.Decimal(str(y)), True
            v[x] = tot if algum else None
        if chave is not None:
            self._pendencia(t, chave, "parcelas_somadas_no_registro", "baixa")
        return v

    def _refazer_soma(self, t, dt, op, rid, restantes):
        """ESC-D2 (4): parcela apagada (ou reativada) na origem: o registro volta a ser a soma das parcelas `restantes`
        (relidas da origem), no mesmo cursor da transação da exclusão."""
        v = self._somar_parcelas(t, None, op, {}, list(restantes))
        cs = [x for x in op.get("somar") or () if x in v]
        if cs:
            with self._c() as c:
                c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join("`%s`=%%s" % x for x in cs)),
                          [v[x] for x in cs] + [rid])

    def _ad_chave_nova(self, dt, v):
        """ESC-D2 (3): no Sincronizar, a chave do registro ATUALIZADO entra nas chaves do bloco (a parcela nova com essa
        chave vai linha a linha e soma; nunca o 1062 no bloco)."""
        cols = (self.__dict__.get("_ad_lote") or {}).get(dt)
        ach = self.__dict__.get("_ad_chaves") or {}
        if cols and dt in ach and all(v.get(a) is not None for a in cols):
            ach[dt].add(_chave_adocao([v[a] for a in cols]))

    def _somar_complemento(self, t, chave, dt, op, v):
        """S8-C2 (`somar_no_complemento`): a linha que complementa o registro `v["id"]` grava nas colunas somadas a soma
        dela com as das OUTRAS chaves desta tabela ligadas ao mesmo registro, pelo controle (as de execuções anteriores
        e as desta execução já gravadas: a recusada fica no controle sem id e nunca entra na soma), relidas da origem;
        sem outra chave, o valor da própria linha. S8-CC (revisão RC2): (1) só o registro que pode ter parcela consulta
        o controle (pré-filtro PAR-A(3): mais de uma parcela desta tabela ou do pai no controle, parcela somada nesta
        execução, ou id já visto nesta tabela); a linha comum não consulta nem esvazia a fila do bloco; (2) o visto é um
        bit por id (`_RidsVistos`), sem guardar chave nem detalhe por linha, liberado ao fim da tabela."""
        rid = v["id"]
        vistos = self.__dict__.setdefault("_compl_vistos", {})
        bits = vistos.get((t, dt))
        if bits is None:
            bits = vistos[(t, dt)] = _RidsVistos()
        if not bits.ver(rid) and not self._compl_com_parcela(t, dt, rid, op):
            return v
        outras = self._parcelas_outras(t, dt, rid, chave)
        if outras:
            self._somar_parcelas(t, chave, op, v, sorted(outras))
        return v

    def _compl_com_parcela(self, t, dt, rid, op):
        """S8-CC (1): o registro `rid` tem (ou ganhou nesta execução) mais de uma parcela: desta tabela no controle, ou
        do pai (`ref:` da linha que complementa) no controle ou somada nesta execução (`_somar_na_adocao`)."""
        novas = self.__dict__.get("_parcelas_novas") or {}
        if rid in novas.get(t, ()) or rid in self._parcelas_rids(t, dt):
            return True
        pai = op.get("complementa_pai")
        return bool(pai) and (rid in novas.get(pai, ()) or rid in self._parcelas_rids(pai, dt))

    def _complementam(self, t, dt):
        """S9-M: as tabelas do plano que só complementam (`complementa` com `ref:` a `t`) o registro de `t` no destino
        `dt`; calculado uma vez por (t, dt)."""
        cache = self.__dict__.setdefault("_complementam_c", {})
        if (t, dt) not in cache:
            cache[(t, dt)] = sorted({p["tabela"] for p in (self.__dict__.get("plano") or ()) if p["tabela"] != t
                                     and dt in p.get("destinos", ())
                                     and ((p.get("opcoes") or {}).get(dt) or {}).get("complementa_pai") == t})
        return cache[(t, dt)]

    def _somar_na_adocao(self, t, chave, dt, v, op, regra=None):
        """recusas-fase3 (R2b, `somar_na_adocao:<chave>`): a linha do secundário com a mesma chave única já gravada
        recebe a SOMA das colunas declaradas (como o `#grupo_somar`); id dela ou None (nenhuma ou várias). ESC-D: no
        principal (`regra` = parcelas_somadas_no_registro), a outra linha da origem com a mesma chave única do destino
        (ex.: o mesmo lote dispensado em datas diferentes no mesmo movimento) soma no registro, nunca 1062."""
        ks = op.get("somar_chave") or ()
        if not ks or any(v.get(k) is None for k in ks):
            return None
        ids = self._todas("SELECT id FROM `%s` WHERE %s LIMIT 2" % (dt, " AND ".join("`%s`=%%s" % k for k in ks)),
                          tuple(v[k] for k in ks))
        if len(ids) != 1:
            return None
        if regra:  # ESC-D2 (5): só soma no registro criado pela MESMA tabela da origem (outro escritor: 1062 visível)
            # S9-M (movimento_lote 1062 das execs 81 e 93, GERASVALSAIDLOTE 6 + a cascata GEQTDELOTEVALLOTEDOCSAIDA 6): a
            # tabela que só COMPLEMENTA o registro desta (`complementa` com `ref:` a esta tabela, a quantidade líquida
            # do lote na saída) não é outro escritor: o registro segue sendo desta tabela e a parcela soma nele.
            mesmas = [t] + self._complementam(t, dt)
            n, outro = self._todas(
                "SELECT COUNT(*), COALESCE(SUM(tabela_origem NOT IN (%s)), 0) FROM %s.conector_origem WHERE id_destino=%%s"
                " AND (entidade_destino=%%s OR entidade_destino LIKE %%s) AND excluido_em IS NULL" % (
                    ", ".join(["%s"] * len(mesmas)), self.ctl),
                tuple(mesmas) + (ids[0][0], dt, dt.replace("_", "\\_") + "#%"))[0]
            if not n or outro:
                return None
            self.cont["parcelas_somadas"] = self.cont.get("parcelas_somadas", 0) + 1
            self.__dict__.setdefault("_parcelas_novas", {}).setdefault(t, set()).add(ids[0][0])  # PAR-A (3)
        # ESC-D2 (7): o UPDATE da soma e o registro da parcela no controle vão no mesmo cursor (`_c`, mesma conexão),
        # sob o SAVEPOINT da linha e no mesmo commit: a queda entre os dois desfaz os dois (nunca soma duas vezes)
        cs = [x for x in op.get("somar") or () if v.get(x) is not None]
        if cs:
            with self._c() as c:
                c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join("`%s`=COALESCE(`%s`,0)+%%s" % (x, x)
                                                                          for x in cs)), [v[x] for x in cs] + [ids[0][0]])
        self._pendencia(t, chave, regra or "lote_variante_grafia", "baixa")
        return ids[0][0]

    def _aplicar_em(self, t, chave, dt, v, op, ids):
        """recusas-fase3 (R2b, `aplicar_em:<coluna>`): as colunas com valor da linha (menos a coluna, o id, a origem e
        as de adoção) vão por UPDATE a TODAS as linhas `ids` do destino; nenhuma linha é criada."""
        fora = {"id", "origem", op["aplicar_em"]["coluna"]} | set(op.get("adotar") or ())
        cs = [k for k, x in v.items() if k not in fora and x is not None]
        if cs:
            with self._c() as c:
                c.execute("UPDATE `%s` SET %s WHERE id IN (%s)" % (dt, ", ".join("`%s`=%%s" % k for k in cs),
                                                                 ", ".join("%s" for _ in ids)),
                          [v[k] for k in cs] + list(ids))
        self._pendencia(t, chave, "aplicado_as_linhas_existentes", "baixa")
        return ids[0]

    def _alvos_aplicar(self, p, linha, vals):
        """recusas-fase3 (R2b): (ids das linhas do destino principal com a mesma `aplicar_em`, recusa ou None);
        ([], None) quando a opção não vale para a linha."""
        dt = p["destinos"][0]
        ae = ((p.get("opcoes") or {}).get(dt) or {}).get("aplicar_em")
        if not ae or not vals or not vals.get(dt) or (ae.get("se") and (
                "invalida" in ae["se"] or not self._cond(linha, ae["se"]))):
            return [], None
        kv = vals[dt][0][1].get(ae["coluna"])
        ids = [x[0] for x in self._todas("SELECT id FROM `%s` WHERE `%s`=%%s ORDER BY id" % (dt, ae["coluna"]),
                                          (kv,))] if kv is not None else []
        if ids:
            return ids, None
        fo, raw = ae.get("fonte"), linha.get(ae.get("origem") or "")
        if fo and raw is not None and self._chave(raw).strip() \
                and self._chave(raw).strip() in self._chave_alternativa(fo[0], fo[1]):
            # correção R2b: as linhas nascem depois, pela tabela-fonte, já com as colunas desta (referência a ela):
            # a linha é redundante; se mudar na origem, volta como nova e aplica às linhas que então existem
            return [], (carga.DESCARTADA_REDUNDANTE, "baixa")
        return [], ("aplicar_em_sem_linha", "media")

    def _aritmetica(self, linha, c, pend):
        """`#dif:A,B` (A - B) e `#soma:A,B,..`: nulo vale 0; todas nulas: NULL; texto não numérico: NULL com
        valor_fora_do_dominio. A regra declarada na linha vale para o resultado (ex.: `piso:0`)."""
        nome = c["coluna"]
        nums = []
        for col in nome.split(":", 1)[1].split(","):
            v = linha[col]
            if isinstance(v, (bytes, bytearray)):
                v = v.decode("cp1252", "replace")
            if v is None or (isinstance(v, str) and not v.strip()):
                nums.append(None)
                continue
            try:
                nums.append(v if isinstance(v, decimal.Decimal) else decimal.Decimal(str(v).strip().replace(",", ".")))
            except decimal.InvalidOperation:
                pend.append(("valor_fora_do_dominio", "media"))
                return None
        if all(n is None for n in nums):
            return None
        nums = [n if n is not None else decimal.Decimal(0) for n in nums]
        x = nums[0] - nums[1] if nome.startswith("#dif:") else sum(nums, decimal.Decimal(0))
        if c.get("regra"):
            x, pr = sentinela.aplicar(c["regra"], x)
            if pr:
                pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
        return x

    def _texto_junto(self, linha, c, pend):
        """`#texto_junto:A,B,..` (recusas-e2 R2): as partes em texto, na ordem, sem separador (ex.: DDD + número do
        telefone). `COL>T>X`: a coluna X do pai T pela chave COL desta linha. Parte vazia fica de fora; pai ausente
        também, com `pai_inexistente` (média, visível); todas vazias: NULL. A regra declarada vale para o resultado."""
        partes = []
        for comp in c["coluna"][13:].split(","):
            col, _, resto = comp.partition(">")
            v = linha.get(col)
            if resto and v is not None and self._chave(v).strip():
                tab, xc = resto.split(">")
                m = self._coluna_pai(tab, xc)
                if self._chave(v) not in m:
                    pend.append(("pai_inexistente", "media"))
                    v = None
                else:
                    v = m[self._chave(v)]
            elif resto:
                v = None
            if isinstance(v, (bytes, bytearray)):
                v = v.decode("cp1252", "replace")
            v = None if v is None else str(v).strip()
            if v:
                partes.append(v)
        if not partes:
            return None
        x = "".join(partes)
        if c.get("regra"):
            x, pr = sentinela.aplicar(c["regra"], x)
            if pr:
                pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
        return x

    def _sem_ref(self, linha, spec):
        """recusas-fase3 (`destino_se_sem_ref:`): a referência declarada, resolvida como o `ref:` da mesma forma, não
        acha o pai na origem (nunca visto no controle). Sem valor nenhum: falso (não há o que criar)."""
        s = spec["passos"][0]  # chave composta `T(C1,C2)` pelas colunas desta linha (mapa.opcoes_destino)
        partes = [x[1:] if x.startswith("=") else linha.get(x) for x in (s.get("cols") or s["arg"])]
        if all(x is None for x in partes):
            return False
        cpai = "|".join(self._chave(x) for x in partes)  # a mesma chave que `_seguir` monta para o `ref:`
        tab = s["tabela"]
        if tab not in self.existente:
            self._carregar_existente(tab)
        return self.existente[tab].get(cpai) is None

    def _por_pai(self, t, chave, linha, c, pend):
        """`por_pai`: todos os pais da chave alternativa (repetida ou não) da linha. ([(chave do pai, [id])] na ordem
        da chave do pai, recusa ou None). Sem valor: nenhum item (sem_item_a_gravar); valor sem pai: pai_inexistente;
        um pai pendente recusa a linha (pai_pendente, como a referência comum)."""
        s = c["passos"][0]
        if s["modo"] == "alt":
            v = linha.get(c["coluna"])
            zero_aqui = c.get("zero_e_chave") and _eh_zero(v) and self._chave_zero(s["tabela"], s["arg"])
            if v is None or (_eh_zero(v) and not zero_aqui) or \
                    (isinstance(v, (str, bytes)) and not self._chave(v).strip()):
                return [], None
            k, va = (s["tabela"], s["arg"]), self._chave(v).strip()
        else:
            partes = [x[1:] if x.startswith("=") else linha[x] for x in (s.get("cols") or s["arg"])]
            if all(x is None for x in partes):
                return [], None
            k, va = (s["tabela"], tuple(s["arg"])), "|".join(self._chave(x).strip() for x in partes)
        cp = self._chave_alternativa(*k).get(va)
        cands = self._alt_lista.get(k, {}).get(va, []) if cp is _AMBIGUO else ([cp] if cp is not None else [])
        if not cands:
            return None, ("pai_inexistente", "media")
        suf = "/" + s["destino"] if s.get("destino") else ""
        itens = []
        for cpai in sorted(cands, key=_ord_chave):
            x, pr, g = self._referencia_chave(t, chave, c["coluna"], s["tabela"], cpai + suf)
            if pr == "pai_pendente":
                return None, (pr, g)
            if pr:
                pend.append((pr, g))
            if x is not None:
                itens.append((cpai, [x]))
        return itens, (None if itens else ("pai_inexistente", "media"))

    def _arquivo(self, t, chave, dt, linha, nome, pend):
        """`#arquivo:<COLUNA>[:<finalidade>]` (conferidor r4, ADR 0004): o binário da coluna vai para o armazenamento
        de arquivos da instalação (`ARQUIVOS_RAIZ`, uma pasta por banco de cliente), gravado UMA vez (temporário +
        rename, somente leitura, endereçado pelo SHA-256: o mesmo conteúdo é o mesmo arquivo), e o registro em `arquivo`
        (hash, tamanho, tipo, origem migracao, imutável) dá o id. Sem valor: NULL. Sem armazenamento configurado: NULL
        com `armazenamento_indefinido` (alta). Nunca grava o binário no banco nem fora da raiz."""
        partes = nome.split(":")
        col, fin = partes[1], (partes[2] if len(partes) > 2 else "anexo")
        v = linha.get(col)
        if isinstance(v, str):
            v = v.encode("cp1252", errors="replace")
        if v is None or len(v) == 0:
            return None
        v = bytes(v)
        raiz = os.environ.get("ARQUIVOS_RAIZ") or ""
        if not raiz or not os.path.isdir(raiz):
            pend.append(("armazenamento_indefinido", "alta"))
            return None
        h = hashlib.sha256(v).hexdigest()
        mime, ext = _tipo_arquivo(v)
        rel = "migracao/%s/%s" % (h[:2], h)
        if not hasattr(self, "_banco_cliente"):
            self._banco_cliente = re.sub(r"[^A-Za-z0-9_]", "_", self._um("SELECT DATABASE()") or "cliente")
        destino = os.path.join(raiz, self._banco_cliente, rel)
        if os.path.exists(destino):
            if os.path.getsize(destino) != len(v):
                pend.append(("arquivo_divergente_no_armazenamento", "alta"))
                return None
        else:
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            tmp = "%s.%d.tmp" % (destino, os.getpid())
            with open(tmp, "xb") as fh:
                fh.write(v)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, 0o444)
            try:
                os.link(tmp, destino)  # criação exclusiva: nunca sobrescreve
            except FileExistsError:
                pass
            finally:
                os.unlink(tmp)
        r = self._um("SELECT id FROM arquivo WHERE chave_armazenamento=%s", (rel,))
        if r is None:
            with self._c() as c:
                c.execute("INSERT INTO arquivo (entidade, finalidade, nome_original, tipo_mime, tamanho_bytes, hash_sha256,"
                          " chave_armazenamento, imutavel, origem, criado_em) VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE,"
                          " 'migracao', UTC_TIMESTAMP(3))",
                          (dt, fin, ("%s-%s%s" % (t, chave, ext))[:255], mime, len(v), h, rel))
                r = c.lastrowid
        return r

    def _texto_fonte(self, c, linha):
        """Valor convertido da coluna de origem de uma especial (`#sha256`, `#codigo_derivado`), pela regra declarada
        na própria linha especial (padrão: texto)."""
        cols = fontes_especial(c["coluna"]) if c["coluna"].startswith("#codigo_derivado:") else \
            [fonte_especial(c["coluna"])]
        xs = [sentinela.aplicar(sentinela.regra_efetiva(c["regra"] or "texto", self.subtipo.get(col, 0)),
                                linha[col])[0] for col in cols]
        if len(xs) == 1:
            return xs[0]
        if c.get("juntar_nao_vazios"):  # recusas-fase3 (R2g): só as com valor (nenhum '_' solto)
            xs = [str(x) for x in xs if x is not None and str(x).strip() != ""]
            return "_".join(xs) or None
        return None if all(x is None for x in xs) else "_".join("" if x is None else str(x) for x in xs)

    def _preparar(self, p):
        """Na carga, com o dicionário vivo: `#retrato:*` lê TODAS as colunas da tabela (também no hash da linha)."""
        if p.get("_preparado"):
            return
        p["_preparado"] = True
        if any(r["todas"] for r in (p.get("retratos") or {}).values()):
            for c in self.lt.colunas(p["tabela"]):
                if c["nome"] not in p["lidas"]:
                    p["lidas"].append(c["nome"])

    def _regras_retrato(self, p, spec):
        """{coluna: regra} do retrato `spec` (`#retrato`, `#retrato:*...`, `#retrato:A,B`), sem segredo."""
        sr = (p.get("retratos") or {}).get(spec)
        if not sr or not sr["todas"]:
            return p["retrato"]
        saida = {}
        for n in p["lidas"]:
            if n in p.get("segredos", ()) or n in sr["exceto"] or mapa.SEGREDO_NOME.search(n):
                continue
            r = p["retrato"].get(n) or (p.get("regras_geradas") or {}).get(n)
            if not r:
                r = "blob" if self.tipos.get(n) == 261 and not self.subtipo.get(n) else \
                    "texto_longo" if self.tipos.get(n) == 261 else "texto"
            saida[n] = r
        return saida

    def _retrato(self, p, linha, spec="#retrato"):
        """JSON estável das colunas do retrato, convertidas (sem segredo)."""
        d = {}
        for n, r in sorted(self._regras_retrato(p, spec).items()):
            # a evidência guarda a origem: chave e código de negócio (decisão 61) entram como texto, sem normalizar
            r = "texto" if r in ("chave_origem", "codigo_maiusculo") else r
            x = sentinela.aplicar(sentinela.regra_efetiva(r, self.subtipo.get(n, 0)), linha[n])[0]
            if isinstance(x, (bytes, bytearray)):
                x = "sha256:" + hashlib.sha256(x).hexdigest()
            elif isinstance(x, (datetime.date, datetime.time)):
                x = x.isoformat()
            elif isinstance(x, (decimal.Decimal, float)):
                x = canon(decimal.Decimal(str(x)))
            d[n] = x
        return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def _em_dias(self, linha, c, pend):
        """`#dias:<VALOR>,<UNIDADE>`: quantidade (pela regra declarada na linha) e unidade (coluna, pai por `ref:T>COL`
        e de-para de valores; ou literal `=ano`) em dias inteiros (`sentinela.periodo_em_dias`)."""
        cv, cu = c["coluna"][6:].split(",", 1)
        v = linha[cv]
        if c.get("regra"):
            v, pr = sentinela.aplicar(sentinela.regra_efetiva(c["regra"], self.subtipo.get(cv, 0)), v)
            if pr:
                pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
                return None
        if v is None or (isinstance(v, (str, bytes, bytearray)) and not sentinela.aplicar("texto", v)[0]):
            return None
        if cu.startswith("="):
            u = cu[1:]
        else:
            u = linha[cu]
            if c.get("passos"):
                u, _, pr = self._seguir(linha, cu, c["passos"])
                if pr:
                    pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
                    return None
            u = sentinela.aplicar("texto", u)[0] if isinstance(u, (str, bytes, bytearray)) else u
            if u is not None and c.get("valores") is not None:
                k = str(u)
                if not c["valores"].get(k):
                    pend.append(("valor_fora_do_dominio", "media"))
                    return None
                u = c["valores"][k]
        x, pr = sentinela.periodo_em_dias(v, u)
        if pr:
            pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
        return x

    def _data_hora_mais(self, t, chave, linha, c, pend):
        """`#data_hora_mais:<DATA>,<HORA>,<MINUTOS>`: data + hora somadas da duração (regra declarada na linha; sem
        valor, a de outra tabela pela `ref:` da via). Sem duração: NULL com duracao_ausente."""
        cd, ch, cm = c["coluna"][16:].split(",")
        base, pr = data_hora_composta(linha[cd], linha[ch])
        if pr or base is None:
            if pr:
                pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
            return None
        if cm.startswith("="):  # recusas-fase3: duração literal em minutos (`#data_hora_mais:DATA,HORA,=15`)
            fim = base + datetime.timedelta(minutes=int(cm[1:]))
            if fim.date() > base.date():
                pend.append(("virada_de_dia", "baixa"))
            return fim
        regra = sentinela.regra_efetiva(c.get("regra") or "inteiro", self.subtipo.get(cm, 0))
        mins, pr = sentinela.aplicar(regra, linha[cm])
        if mins is None and not pr and c.get("passos"):
            raw, alvo, pr = self._seguir(linha, cm, c["passos"], pend)
            if not pr and alvo is not None:
                x, pr, g = self._referencia_chave(t, chave, c["coluna"], alvo[0], alvo[1])
                ult = c["passos"][-1]
                if pr:
                    pend.append((pr, g))
                    return None
                mins = self._coluna_destino(ult.get("destino") or self._principal(alvo[0]), ult["coluna_destino"],
                                            x) if ult.get("coluna_destino") else None
            elif not pr:
                mins, pr = sentinela.aplicar(regra, raw)
        if pr:
            pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
            return None
        if mins is None:
            pend.append(("duracao_ausente", "media"))
            return None
        try:
            mins = int(mins)
        except (TypeError, ValueError):
            mins = -1
        if mins < 0:
            pend.append(("valor_fora_do_dominio", "media"))
            return None
        fim = base + datetime.timedelta(minutes=mins)
        if fim.date() > base.date():
            pend.append(("virada_de_dia", "baixa"))
        return fim

    def _filhos_agregado(self, p, chave, c, pend):
        """`#filhos_min|max|somar|contar:T1.C1|T2.C2@FK`: agregado das linhas das tabelas FILHAS da origem cuja FK é
        a chave desta linha (só leitura da imagem; cache por execução)."""
        tipo, resto = c["coluna"][8:].split(":", 1)
        alvos, fk = resto.rsplit("@", 1)
        fk, _, via = fk.partition(">")  # CPE-D5: netos por `@FK>TI(KI).FKI`
        geradas = {}
        for g in self.mapa_exec.get("colunas", []):
            geradas[(g["tabela"], g["coluna"])] = g.get("regra") or ""
        xs = []
        for alvo in alvos.split("|"):
            tf, col = alvo.split(".")
            k = (tf, col, fk, via)
            if k not in self._filhos:
                m = {}
                ponte = None
                if via:  # chave da intermediária -> chave desta linha (TI pequena; T lida uma vez em fluxo)
                    ti, kc = via.split("(", 1)
                    ki, fki = kc.split(").", 1)
                    ponte = {}
                    if ti in set(self.lt.tabelas()):
                        nomes_i, it_i = self.lt.ler_tudo(ti, colunas=[ki, fki])
                        for x in it_i:
                            d = dict(zip(nomes_i, x))
                            if d[ki] is not None and d[fki] is not None:
                                ponte[self._chave(d[ki])] = self._chave(d[fki])
                if tf in set(self.lt.tabelas()):
                    regra = c.get("regra") or geradas.get((tf, col)) or "texto"
                    regra = "texto" if regra == "chave_origem" else regra
                    nomes, it = self.lt.ler_tudo(tf, colunas=[fk, col])
                    for x in it:
                        d = dict(zip(nomes, x))
                        if d[fk] is None:
                            continue
                        dono = self._chave(d[fk])
                        if ponte is not None:
                            dono = ponte.get(dono)
                            if dono is None:
                                continue
                        y = sentinela.aplicar(regra, d[col])[0]
                        m.setdefault(dono, []).append(y)
                self._filhos[k] = m
            xs += self._filhos[k].get(chave, [])
        if tipo == "contar":
            return len(xs)
        vs = [x for x in xs if x is not None]
        if tipo == "somar":
            return sum((decimal.Decimal(str(x)) for x in vs), decimal.Decimal(0))
        if not vs:
            pend.append(("sem_filho_com_valor", "media"))
            return None
        if tipo == "moda":
            n = {}
            for v in vs:
                n[v] = n.get(v, 0) + 1
            if len(n) > 1:
                pend.append(("escolha_pela_moda", "baixa"))
            return min(n, key=lambda v: (-n[v], str(v)))
        return min(vs) if tipo == "min" else max(vs)

    def _montar_leituras(self, p):
        """Grupos de leitura sem cabeçalho (`#grupo_seq@C1,C2`, `#grupo_razao:V@C1,C2`): posição da linha no grupo
        (ordem da chave) e soma de V do grupo, de todas as linhas lidas."""
        self._leit = {}
        self._pausa_nomes = ()
        # S10-V: a mesma declaração em dois destinos (PRVELOCINFUSAO: prescrição e item de protocolo) é UM grupo:
        # lida uma vez por linha (antes cada linha entrava duas vezes na lista do `#grupo_pausa` e contava duas vezes
        # no `#grupo_seq`/`#grupo_razao`)
        specs = list({c["coluna"]: c for dt in p["destinos"] for c in p["colunas"][dt]
                      if c["coluna"].startswith(("#grupo_seq@", "#grupo_razao:", "#grupo_pausa:"))}.values())
        if not specs:
            return
        pausa = {}  # S9-A2: `#grupo_pausa:` nome -> grupo -> [(ordem, chave, V)], resolvido depois da leitura
        for linha, ch_sem in self._linhas_mapa(p):
            chave = ch_sem or "|".join(self._chave(linha[c]) for c in p["chave"])
            for c in specs:
                n = c["coluna"]
                cols = [x for x in n.split("@", 1)[1].split(",") if x != "*"]  # `@*`: a tabela inteira (r6)
                partes = [sentinela.aplicar("texto", linha[x])[0] if isinstance(linha[x], (str, bytes, bytearray))
                          else linha[x] for x in cols]
                g = "|".join("" if x is None else self._chave(x) for x in partes)
                por, cont, soma_g = self._leit.setdefault(n, ({}, {}, {}))
                if n.startswith("#grupo_pausa:"):
                    col = n[13:].split("@")[0]
                    v = linha[col]
                    v = None if v is None else v if isinstance(v, decimal.Decimal) else decimal.Decimal(str(v))
                    ordem = tuple((x is not None, x) for x in (linha[y] for y in p["chave"] if y not in cols))
                    pausa.setdefault(n, {}).setdefault(g, []).append((ordem, chave, v))
                    continue
                cont[g] = cont.get(g, 0) + 1
                v = None
                if n.startswith("#grupo_razao:"):
                    col = n[13:].split("@")[0]
                    r = c.get("regra") or (p.get("regras_geradas") or {}).get(col) or "decimal"
                    v = sentinela.aplicar(sentinela.regra_efetiva(r, self.subtipo.get(col, 0)), linha[col])[0]
                    if v is not None:
                        v = decimal.Decimal(str(v))
                        soma_g[g] = soma_g.get(g, decimal.Decimal(0)) + v
                por[chave] = (g, cont[g], v)
        for n, grupos in pausa.items():  # S9-A2: 0 depois de V > 0 do mesmo grupo, na ordem numérica da chave
            por = self._leit[n][0]
            while grupos:
                g, ls = grupos.popitem()  # S10-V: a lista do grupo sai da memória assim que resolvida
                ls.sort(key=lambda x: x[0])
                antes = False
                for _, chave, v in ls:
                    por[chave] = (None, v == 0 and antes, v)  # o grupo não é lido de volta (`_leitura` usa pos e V)
                    antes = antes or (v is not None and v > 0)
        self._pausa_nomes = tuple(pausa)

    def _hash_dependente(self, chave, h):
        """S10-V: o 0 do `#grupo_pausa` que é pausa (há V > 0 antes no grupo) depende de OUTRA linha. O hash da linha
        leva essa dependência: o Sincronizar que relê a tabela regrava a linha quando a anterior muda (V > 0 vira 0 ou
        o contrário), como a carga completa. Só a linha pausa muda de hash; as demais seguem com o hash puro."""
        for n in self.__dict__.get("_pausa_nomes") or ():
            e = self._leit[n][0].get(chave)
            if e is not None and e[1]:
                return bytes.fromhex(hash_linha([h.hex(), "#grupo_pausa"]))
        return h

    def _leitura(self, nome, chave, escala, pend):
        por, _, soma_g = self._leit[nome]
        g, pos, v = por[chave]
        if nome.startswith("#grupo_seq@"):
            return pos
        if nome.startswith("#grupo_pausa:"):  # S9-A2: `pos` = há V > 0 anterior no grupo
            if v is None or (v == 0 and not pos):
                return None
            if v < 0:
                pend.append(("valor_fora_do_dominio", "media"))
                return None
            return v
        tot = soma_g.get(g)
        if v is None:
            return None
        if not tot:
            pend.append(("valor_fora_do_dominio", "media"))
            return None
        x = v / tot * 100
        return x.quantize(decimal.Decimal(1).scaleb(-int(escala)), rounding=decimal.ROUND_HALF_UP) \
            if escala is not None else x

    def _plano_colunas(self, p, dt, op=None):
        """carga-velocidade V1-b: o que `_valores` tirava das declarações do destino a cada linha (só depende do plano
        da tabela), calculado uma vez por (tabela, destino); refeito se a lista de colunas do plano mudar."""
        cache = self.__dict__.setdefault("_plano_col", {})
        cols = p["colunas"][dt]
        r = cache.get((p["tabela"], dt))
        if r is not None and r["cols"] is cols:
            return r
        if op is None:
            op = (p.get("opcoes") or {}).get(dt) or {}
        r = {"cols": cols, "psn": [c for c in cols if c.get("pendencia_se_nulo")],
             "pfs": [c for c in cols if c.get("pendencia_fora_se") and c.get("se")],
             "psn_regras": [c.get("pendencia_se_nulo") for c in cols],
             "sufixo": tuple(dict.fromkeys(c["destino"] for c in cols if c.get("sufixo_colisao")
                                           and c["destino"] not in (op.get("adotar") or ()))),
             "nulo_col": tuple(dict.fromkeys(c["destino"] for c in cols if c.get("nulo_na_colisao")
                                             and c["destino"] not in (op.get("adotar") or ()))),
             "cis": {mapa.posicao_item(c["coluna"]): c for c in cols
                     if c["coluna"].startswith("#item") and not c["coluna"].startswith("#item@")},
             "cis_col": {c["coluna"][6:]: c for c in cols if c["coluna"].startswith("#item@")},
             "so_cri": frozenset({c["destino"] for c in cols if c.get("so_criacao")} - {
                 c["destino"] for c in cols if not c.get("so_criacao")}),
             "periodo": frozenset(c["destino"] for c in cols if c.get("periodo_invertido")),
             "sai": [(c["destino"], c["coluna"][4:]) for c in cols
                     if c["coluna"].startswith("@id:") and (c.get("senao") or c.get("presumida"))],
             # V1-b: o ramo de cada declaração, se ela tem efeito fora da coluna (concorrente avaliada) e se é `=`
             "tipos": [(_tipo_declaracao(c), c["coluna"].startswith(_CONCORRENTE_COM_EFEITO),
                        c["coluna"].startswith("=")) for c in cols]}
        cache[(p["tabela"], dt)] = r
        sub = getattr(self, "subtipo", None)
        if sub is not None:  # V1-b: o despacho de `_converter` por declaração (conferido pela identidade em uso)
            cd = self.__dict__.setdefault("_conv_desp", {})
            for c in cols:
                if "regra" in c and "depara" in c:
                    cd[id(c)] = (c, sub, sentinela.regra_efetiva(c["regra"] or "texto", sub.get(
                        c["coluna"], 0)), bool(c["depara"]) and depara.conhecido(c["depara"]))
        return r

    def _valores(self, p, linha, chave):
        """{dt: [(sufixo, {coluna destino: valor})]}, {dt: [(colunas, resumo)]}, pendências [(regra, grav)], recusa
        (regra, grav) ou None, adiadas [(dt, coluna, ref, chave_pai)]. Sufixo '' é a linha única do destino; o
        destino desdobrado tem um sufixo (rótulo) por item; o opcional sem valor da origem fica com lista vazia."""
        t = p["tabela"]
        vals, campos, pend, adiadas = {}, {}, [], []
        sdc = p.get("_sd_cols")
        if sdc is None:  # rodada J (J-2): a guarda do pai desviado (`_referencia_chave`) lê estas colunas
            sdc = p["_sd_cols"] = frozenset((dt, o["senao_destino"]["coluna"]) for dt, o in (
                p.get("opcoes") or {}).items() if (o or {}).get("senao_destino"))
        self._sd_cols = sdc
        pem = p.get("_pai_em")
        if pem is None:  # rodada J (J-2b): colunas cuja FK aponta para o alternativo do pai (`pai_em:<destino>`)
            pem = p["_pai_em"] = {(dt, c["destino"]): c["pai_em"] for dt in p["destinos"]
                                  for c in (p.get("colunas") or {}).get(dt, ()) if c.get("pai_em")}
        self._pai_em = pem
        self._presumidas = set()  # (destino, coluna) gravada por valor presumido (`=~x`) nesta linha
        # recusas fase 3 (motor da suíte): (destino, coluna) cujo valor veio de constante ou presumida da declaração
        # (`=x`, `=~x`, `presumida`): não é valor da origem e nunca entra na mescla da adoção
        self._fixas = set()
        for dt in p["destinos"]:
            info = self._info(dt)
            op = (p.get("opcoes") or {}).get(dt) or {}
            if op.get("se") and not self._cond(linha, op["se"], pend):  # destino_se: o secundário não grava
                vals[dt], campos[dt] = [], []
                continue
            if dt != p["destinos"][0] and chave in (getattr(self, "_colide_sec", None) or {}).get(dt, ()):
                # s13-b: o código do secundário `opcional` colide pela caixa com o de outra linha e não é o que já
                # existe no destino com a mesma caixa: o secundário não grava (não adota o do vizinho nem cria) e a
                # linha fica, com o aviso codigo_colisao_caixa (ex.: 'm' Mês × 'M' Metro na unidade de dose)
                # (s14-v: só nos secundários; o principal que colide é recusado por `_colisoes`, nunca pulado aqui)
                vals[dt], campos[dt] = [], []
                pend.append(("codigo_colisao_caixa", GRAVIDADE_REGRA["codigo_colisao_caixa"]))
                continue
            if op.get("se_sem_ref") and not self._sem_ref(linha, op["se_sem_ref"]):
                vals[dt], campos[dt] = [], []  # recusas-fase3: o pai existe na origem (gravado ou recusado)
                continue
            n_dt = len(pend)                   # recusas-fase3 (`exige:`): pendências deste destino
            modelo, algum = [], False          # [(coluna destino, valor ou marca)] na ordem declarada
            pend_vig = []                      # pendências da vigência deste destino (saem se ele não grava)
            fora, apagar, pp_itens = {}, set(), None  # `senao`: pendências fora do domínio por coluna; `por_pai`
            fora_se = set()                    # recusas-fase3 (R2a): coluna com a condição `se:` fora
            pend_id = []                       # recusas-fase3 (R2a): pendências das declarações de `id` sem pai
            pos = {}                           # coluna destino -> posição no modelo (colunas concorrentes)
            marcas = {}                        # marca de item -> declaração (`cod:` no #item/#rotulo)
            tipos = self._plano_colunas(p, dt, op)["tipos"]  # V1-b
            n_col, self._col_atual = len(pend), None  # W1: a declaração em avaliação (detalhe das pendências)
            for ic_, c in enumerate(p["colunas"][dt]):
                _detalhar(pend, n_col, self._col_atual)
                nome, dc = c["coluna"], c["destino"]
                n_col, self._col_atual = len(pend), (dt, dc, nome, linha.get(nome), bool(c.get("depara")) or
                                                     c.get("valores") is not None)
                k, efeito, igual = tipos[ic_]
                if k == _K_PULA:
                    continue  # preenchido na gravação (id do principal ou do secundário `antes`); fora do resumo
                if k == _K_ITEM:  # R4: código pelas colunas do item
                    pos[dc] = len(modelo)
                    modelo.append((dc, _Marca(nome)))
                    marcas[nome] = c
                    continue
                n0 = len(pend)
                if dc in pos and modelo[pos[dc]][1] is not None and not c.get("marca") \
                        and not efeito:
                    # V3b (recusas-fase2): concorrente com a coluna já preenchida por declaração anterior não é
                    # avaliada: vale a primeira com valor, e a conversão, o `cod:`, o espelho e o de-para desta não
                    # deixam pendência de ruído (ex.: codigo_inexistente_destino ou valor_fora_do_dominio de um
                    # caminho que nem foi usado) nem recusam a linha. Exceção: declaração com efeito fora da coluna
                    # (cofre, arquivo, número livre), avaliada como antes
                    continue
                if c.get("so_criacao") and "id" in pos and modelo[pos["id"]][1] is not None:
                    # recusas-fase3 (R2a, `complementa_ou_cria`): coluna só da criação; o pai existe e o UPDATE não a
                    # toca (nem é avaliada: nada de pendência ou recusa de um caminho que não grava)
                    continue
                if c.get("se") and not self._cond(linha, c["se"], pend):
                    x = None  # condição da coluna fora: NULL sem pendência (a próxima concorrente é tentada)
                    fora_se.add(dc)
                elif k == _K_CONV:  # V1-b: o caso comum primeiro
                    x, recusa, adiada = self._converter(t, chave, p, linha, c, linha[nome], pend,
                                                        pode_adiar=(info.get(dc) or (True,))[0],
                                                        anulavel=(info.get(dc) or (False,))[0])
                    _marcar_coluna(pend, n0, dt, dc)  # R3a (correção): o pai inexistente desta coluna
                    if recusa:
                        return None, None, pend, recusa, []
                    if adiada is not None:
                        if isinstance(adiada, tuple):  # (tabela do pai, chave do pai) pelos passos
                            adiadas.append((dt, dc, adiada[0], adiada[1]))
                        elif adiada:
                            adiadas.append((dt, dc, c["referencia"], adiada))
                        continue  # coluna em duas fases: NULL agora, fora do resumo
                    if (info.get(dc) or (True,))[0] and _passos_em_duas_fases(c, p):
                        continue  # mesma coluna em duas fases sem pai a adiar: fica fora do resumo também
                    algum = algum or x is not None
                    if dc == "id" and op.get("complementa") and x is None:
                        # recusas-fase3 (R2a): a declaração seguinte do `id` (concorrente) é tentada; sem ela, o
                        # `complementa_ou_cria` cria a linha e o secundário `opcional` só não grava (decidido depois)
                        pend_id.extend(range(n0, len(pend)))
                        if not (any(o["destino"] == "id" for o in p["colunas"][dt][ic_ + 1:])
                                or op.get("cria") or op.get("opcional")):
                            # CPE-D2: a chave alternativa repetida (vários pais) recusa como pai_ambiguo, nunca como
                            # pai inexistente (o pai existe; o `~` do lixo_se e o painel contam a regra certa)
                            return None, None, pend, (_regra_sem_id(pend, pend_id), "media"), []
                elif k == _K_PRES:
                    x = nome[2:]
                    # presumida só quando é a gravada (`marca`: em toda linha, aviso deliberado da fatia)
                    gravada = not (dc in pos and modelo[pos[dc]][1] is not None)
                    if c.get("marca") or gravada:
                        pend.append(("valor_presumido", "baixa"))
                    if gravada:
                        self._presumidas.add((dt, dc))
                elif k == _K_POR_PAI:
                    pp_itens, recusa = self._por_pai(t, chave, linha, c, pend)
                    if recusa and recusa[0] == "pai_inexistente" and not pp_itens:
                        if any(o["destino"] == dc for o in p["colunas"][dt][ic_ + 1:]):
                            # recusas-fase3: sem pai pela ligação, a declaração seguinte da mesma coluna decide
                            pend.append(("pai_inexistente", "media"))
                            pp_itens = None
                            continue
                        if (info.get(dc) or (False,))[0]:
                            # recusas-fase3: coluna que aceita nulo: um item com a coluna nula, aviso visível
                            pend.append(("pai_inexistente", "baixa"))
                            pp_itens, recusa = [(POR_PAI_SEM_PAI, [None])], None
                    if recusa:
                        return None, None, pend, recusa, []
                    pos[dc] = len(modelo)
                    modelo.append((dc, _Marca("#item")))
                    continue
                elif k == _K_CONST:
                    x = nome[1:]
                elif k == _K_TUSS:  # Y1: o termo TUSS da ligação (linha que não ligou ao espelho licenciado)
                    tu = self._tentar_ligacoes(p, linha)[3]
                    x = None if tu is None else tu[0] if nome == "@tuss" else tu[1]
                elif k == _K_VIG:
                    # recusas-fase2 (U2): a vigência é derivada (evidência ou data estimada), não valor da origem: não
                    # conta para o `opcional`; se o secundário não grava, as pendências dela saem com ele
                    pv = []
                    x = self._vigencia(p, linha, chave, c["vigencia"], pv)
                    pend.extend(pv)
                    pend_vig.extend(pv)
                elif k == _K_ESTAB:
                    x = self._estabelecimento()
                    if x is None:
                        return None, None, pend, ("estabelecimento_indefinido", "alta"), []
                elif k == _K_UNICO:
                    x = self._unica(nome[7:])
                    if x is None and not c.get("pendencia_se_nulo"):
                        return None, None, pend, ("cadastro_unico_indefinido", "alta"), []
                    # recusas-fase3: com `pendencia_se_nulo:<regra>`, nenhuma ou várias: NULL com a pendência
                elif k == _K_SEQ:
                    x = self.seq[nome[5:]]
                elif k == _K_SEQ_LIVRE:
                    x = self._seq_livre_valor(nome, linha, chave, pend)
                elif k == _K_SEQ_FAIXA:
                    # concorrente: só consome um número quando nenhuma declaração anterior deu o valor
                    x = None if (dc in pos and modelo[pos[dc]][1] is not None) else self._seq_faixa_valor(
                        p, dt, dc, nome, linha)
                elif k == _K_RETRATO:  # `#retrato...` e `#sha256:#retrato...`
                    j = self._retrato(p, linha, nome[8:] if nome.startswith("#sha256:") else nome)
                    x = hashlib.sha256(j.encode("utf-8")).hexdigest() if nome.startswith("#sha256:") else j
                elif k == _K_GRUPO_LEIT:
                    x = self._leitura(nome, chave, (info.get(dc) or (None,) * 5)[4], pend)
                    if c.get("pendencia_se_reemissao") and isinstance(x, int) and x > 1:
                        pend.append((c["pendencia_se_reemissao"], GRAVIDADE_REGRA.get(c["pendencia_se_reemissao"], "baixa")))
                    algum = algum or x is not None
                elif k == _K_GRUPO:
                    x = self._agregado(nome)
                    algum = algum or x is not None
                elif k == _K_FILHOS:
                    x = self._filhos_agregado(p, chave, c, pend)
                    algum = algum or x is not None
                elif k == _K_DH_MAIS:
                    x = self._data_hora_mais(t, chave, linha, c, pend)
                    algum = algum or x is not None
                elif k == _K_SHA:
                    y = self._texto_fonte(c, linha)
                    x = None if y is None else hashlib.sha256(
                        y if isinstance(y, (bytes, bytearray)) else str(y).encode("utf-8")).hexdigest()
                    algum = algum or x is not None
                elif k == _K_COD_DER:
                    if c.get("passos") and "coluna" in c["passos"][-1]:
                        # I-4 (J-1): `#codigo_derivado:C:n:prefixo` com `ref:` encadeada terminada em coluna deriva
                        # do valor do PAI (a entrega acha o CONS pelo documento de saída), não da coluna da linha
                        y = self._seguir(linha, fonte_especial(nome), c["passos"])[0]
                        y = sentinela.aplicar(sentinela.regra_efetiva(c["regra"] or "texto", 0), y)[0]
                    else:
                        y = self._texto_fonte(c, linha)
                    _, _, n, pre = (nome.split(":") + [""])[:4]
                    x, mudou = codigo_derivado(None if y is None else str(y), int(n), pre)
                    if mudou:
                        pend.append(("codigo_derivado", "baixa"))
                    algum = algum or x is not None
                elif k == _K_DATA:
                    x, pr = data_composta(*[linha[y] for y in nome[6:].split(",")])
                    if pr:
                        pend.append((pr, "media"))
                    algum = algum or x is not None
                elif k == _K_DATA_HORA:
                    xs = [linha[y] for y in nome[11:].split(",")]
                    x, pr = data_hora_fim_do_dia(*xs) if len(xs) == 4 else data_hora_composta(*xs, com_ref=len(xs) == 3)
                    if pr:
                        pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
                    algum = algum or x is not None
                elif k == _K_DIAS:
                    x = self._em_dias(linha, c, pend)
                    algum = algum or x is not None
                elif k == _K_ARIT:
                    x = self._texto_junto(linha, c, pend) if nome.startswith("#texto_junto:") else \
                        self._aritmetica(linha, c, pend)
                    algum = algum or x is not None
                elif k == _K_ARQ:
                    x = self._arquivo(t, chave, dt, linha, nome, pend)
                    algum = algum or x is not None
                elif k == _K_COFRE:
                    # ADR 0007 (17): o segredo vai CIFRADO ao cofre do cliente; a coluna recebe a referência. Sem
                    # chave mestra ou sem a biblioteca de cifra: NULL e a pendência (falha fechada), nunca em claro
                    x = self._cofre(t, chave, dt, dc, linha[fonte_especial(nome)], pend)
                    algum = algum or x is not None
                elif k == _K_SENHA:  # senha legível ou reversível na origem: argon2id já na carga
                    y = sentinela.aplicar("texto", linha[fonte_especial(nome)])[0]
                    x = None if y is None else continuidade.argon2id(str(y))
                    if y is not None and x is None:
                        pend.append(("senha_aguarda_argon2", "media"))
                    algum = algum or x is not None
                elif k == _K_SENHA_HASH:  # hash conhecido: importado, a API regrava no 1º login
                    x, pr = continuidade.hash_importado(linha[fonte_especial(nome)], nome.split(":")[2])
                    if pr:
                        pend.append((pr, "media"))
                    algum = algum or x is not None
                if x == "@data_carga" and "vigencia" in c:  # vigência: nunca a data da carga (ADR 0007, 16)
                    pv = []  # T2 (corretor): como a `#vigencia`, sai com o secundário opcional que não grava
                    x = self._vigencia(p, linha, chave, None, pv)
                    pend.extend(pv)
                    pend_vig.extend(pv)
                elif x == "@data_carga":
                    x = self.data_carga
                    if c.get("regra") and nome in ("=@data_carga", "=~@data_carga"):  # ex.: competência da carga
                        x, pr = sentinela.aplicar(c["regra"], x)
                        if pr:
                            pend.append((pr, GRAVIDADE_REGRA.get(pr, "media")))
                if c.get("cod") and x is not None:  # id pelo código no cadastro do destino
                    x = (self._resolver_termo_tiss(c["cod_tiss"], x, pend) if c.get("cod_tiss")
                         else self._resolver_cod(c["cod"], x, pend))
                    if c.get("cod_depois") and x is not None:  # R3a (correção): segundo passo do código
                        termo, n1 = x, len(pend)
                        x = self._resolver_cod(c["cod_depois"], x, pend)
                        # R4 (correção): termo sem item (nunca o repetido) e sem valor da concorrente anterior: o
                        # item faturável próprio ativo do termo é criado, com a pendência visível
                        if x is None and c.get("cria_item_do_termo") and pend[n1:] == [
                                ("codigo_inexistente_destino", "media")] and not (
                                dc in pos and modelo[pos[dc]][1] is not None):
                            del pend[n1:]
                            x = self._criar_item_do_termo(termo, pend)
                if c.get("espelho") and x is not None:  # ligação ao espelho padrão da base (ADR 0006, 3)
                    x = self._ligar_espelho(c["espelho"], x, linha, pend)
                if dc == "id" and op.get("complementa") and x is None:
                    # CPE-D4: o `id` pelo código no destino (`cod:` em coluna especial, ex.: o quarto implícito do
                    # leito pelo código derivado) sem par entra nas pendências do `id`: na criação sai com as outras
                    pend_id.extend(range(n0, len(pend)))
                if c.get("autor") and x is None:  # rascunho: o autor pelo login/chave; sem autor, pendência própria
                    pend[n0:] = [y for y in pend[n0:] if y[0] not in (
                        "pai_inexistente", "codigo_inexistente_destino", "pai_ambiguo")]
                    pend.append(("rascunho_sem_autor", "alta"))
                fora.setdefault(dc, []).extend(i for i in range(n0, len(pend))
                                               if pend[i][0] == "valor_fora_do_dominio")
                if dc in pos:  # coluna concorrente: vale a primeira com valor, na ordem declarada
                    if modelo[pos[dc]][1] is None and x is not None:
                        modelo[pos[dc]] = (dc, x)
                        if c.get("presumida"):  # valor ESTIMADO por outro caminho: visível ao cliente (ADR 0007)
                            pend.append(("valor_presumido", "baixa"))
                            if c.get("presumida_pendencia"):
                                pend.append((c["presumida_pendencia"], "media"))
                            self._presumidas.add((dt, dc))
                        if c.get("senao"):  # o valor veio por outro caminho: a recusa de domínio anterior sai
                            apagar.update(i for i in fora[dc] if i < n0)
                        if igual or c.get("presumida"):
                            self._fixas.add((dt, dc))
                    continue
                if c.get("presumida") and x is not None:  # recusas-fase2: também a primeira (ou única) declaração
                    pend.append(("valor_presumido", "baixa"))
                    if c.get("presumida_pendencia"):
                        pend.append((c["presumida_pendencia"], "media"))
                    self._presumidas.add((dt, dc))
                if x is not None and (igual or c.get("presumida")):
                    self._fixas.add((dt, dc))
                pos[dc] = len(modelo)
                modelo.append((dc, x))
            _detalhar(pend, n_col, self._col_atual)
            self._col_atual = None
            sem_pai = cria = False             # recusas-fase3 (R2a): complemento cujo `id` nenhuma declaração achou
            if op.get("complementa") and "id" in pos:
                if modelo[pos["id"]][1] is None:
                    if any(pend[i][0] == "pai_ambiguo" for i in pend_id) or not (op.get("cria") or op.get("opcional")):
                        return None, None, pend, (_regra_sem_id(pend, pend_id), "media"), []  # ambíguo: nunca cria
                    cria, sem_pai = bool(op.get("cria")), not op.get("cria")
                    if cria:  # a linha nova substitui o aviso do pai que faltou
                        apagar.update(i for i in pend_id if pend[i][0] in ("pai_inexistente", "codigo_inexistente_destino"))
                else:  # uma concorrente achou o pai: os avisos das anteriores saem
                    apagar.update(i for i in pend_id if pend[i][0] in ("pai_inexistente", "pai_ambiguo"))
            if apagar:
                pend[:] = [x for i, x in enumerate(pend) if i not in apagar]
            if cria:
                pend.append(("pai_inexistente_criado", "baixa"))
            pc = self._plano_colunas(p, dt, op)
            for c in pc["psn"]:  # recusas-fase2: `pendencia_se_nulo:<regra>` pelo valor FINAL da coluna
                gp = gravidade_psn(c.get("pendencia_se_nulo"), dt)  # S9-A2: informativa sem ação: baixa
                if c.get("pendencia_se_nulo") and c["destino"] in pos and modelo[pos[c["destino"]]][1] is None \
                        and (c["pendencia_se_nulo"], gp) not in pend \
                        and not (c.get("se") and not c.get("pendencia_se") and not self._cond(linha, c["se"])) \
                        and not (c.get("pendencia_se") and not self._cond(linha, c["pendencia_se"])):
                    # R2g: só onde o `se:` da coluna e o `pendencia_se:` (condição só da pendência) valem; rodada G
                    # (G1): com `pendencia_se:`, ele governa a pendência no lugar do `se:` (aviso onde o `se:` anulou)
                    x = _PendCol((c["pendencia_se_nulo"], gp))
                    x.col, x.dest = (dt, c["destino"]), dt  # recusas fase 3: o `@id:` com `senao` ainda preenche
                    pend.append(x)
            for c in pc["pfs"]:  # CPE-D3: `pendencia_fora_se:<regra>` onde o `se:` da coluna a anulou
                if c["destino"] in pos and modelo[pos[c["destino"]]][1] is None and not self._cond(linha, c["se"]) \
                        and (c["pendencia_fora_se"], "media") not in pend:
                    x = _PendCol((c["pendencia_fora_se"], "media"))
                    x.col, x.dest = (dt, c["destino"]), dt
                    pend.append(x)
            sufixo = list(pc["sufixo"])  # J-17: também ao reaplicar a linha (a própria linha não é colisão)
            itens = [("", None)]
            crus = {}                          # R4: rótulo -> colunas CRUAS do item (`#codigo_item`)
            if pp_itens is not None:
                itens = pp_itens
            elif op.get("desdobrar"):
                itens = []
                conds = op.get("desdobrar_cond") or {}
                cis = pc["cis"]
                # conferidor r4: `#item@<COLUNA>` dá ao item daquela coluna a própria regra, de-para e referência
                cis_col = pc["cis_col"]
                for spec, rot in op["desdobrar"]:
                    cd = conds.get(rot)
                    if cd and (any(mapa.presente(linha.get(a)) for a in cd[1])
                               or (cd[0] and not any(mapa.presente(linha.get(a)) for a in cd[0]))):
                        continue  # R4: a condição do item decide antes da conversão (nenhuma pendência de ruído)
                    xs = []
                    for j, col in enumerate(spec.split("+")):
                        # rodada 4: a referência do #item (encadeada ou composta) e o `cod:` valem para o item
                        ci = cis_col.get(col, cis[j]) if j == 0 else cis[j]
                        x, recusa, _ = self._converter(t, chave, p, linha, dict(ci, coluna=col,
                                                                                passos=ci.get("passos")),
                                                       linha[col], pend)
                        if recusa:
                            return None, None, pend, recusa, []
                        if ci.get("cod") and x is not None:
                            x = self._resolver_cod(ci["cod"], x, pend)
                        xs.append(x)
                    if op.get("sem_vazios_iguais") and len(xs) > 1 and xs[0] is not None \
                            and all(x == xs[0] for x in xs):  # recusas-fase3: início = fim, dia sem expediente
                        pend.append(("item_sem_intervalo", "baixa"))
                        continue
                    if (cd and cd[0]) or any(x is not None and (x is not False or op.get("com_falso")) for x in xs):
                        itens.append((rot, xs))
                        crus[rot] = [linha.get(col) for col in spec.split("+")]
                if conds and not itens and dt != p["destinos"][0]:
                    # R4: secundário desdobrado por condição sem nenhum item: não grava, e as pendências das colunas
                    # dele (ex.: o tipo presumido) saem com ele
                    del pend[n_dt:]
                    adiadas[:] = [a for a in adiadas if a[0] != dt]
            elif sem_pai:
                # recusas-fase3 (R2a): secundário `opcional;complementa` sem o pai: não grava e a linha fica; com a
                # ligação na origem sem par, aviso visível (sem ligação nenhuma na origem, nada a avisar)
                itens = []
                tinha = len(pend) > n_dt and any(x[0] in ("pai_inexistente", "pai_ambiguo") for x in pend[n_dt:])
                del pend[n_dt:]
                if tinha:
                    pend.append(("secundario_sem_pai", GRAVIDADE_REGRA["secundario_sem_pai"]))
                adiadas[:] = [a for a in adiadas if a[0] != dt]
            elif op.get("exige") and any(x not in pos or modelo[pos[x]][1] is None for x in op["exige"]):
                # recusas-fase3: secundário sem a coluna exigida (ex.: o documento): não grava; as pendências das
                # colunas dele saem com ele e fica a do secundário sem pai
                itens = []
                del pend[n_dt:]
                pend.append(("secundario_sem_pai", "media"))
                adiadas[:] = [a for a in adiadas if a[0] != dt]
            elif op.get("opcional") and not algum:
                itens = []
                for y in pend_vig:  # a última ocorrência de cada uma (a desta vigência)
                    del pend[len(pend) - 1 - pend[::-1].index(y)]
            vals[dt], campos[dt] = [], []
            atualiza = op.get("complementa") and not cria
            # recusas fase 3 (motor da suíte): coluna só da criação (todas as declarações `so_criacao`) fica fora do
            # resumo dos dois lados (a linha completada não a tem; o _destino não a relê): vai só no INSERT
            so_cri = pc["so_cri"]
            for rot, item in itens:
                v, cs, nomes = {}, [], []
                for dc, x in modelo:
                    if cria and dc == "id":
                        # recusas-fase3 (R2a): linha nova, o id é do destino; no resumo, o id gravado (como o relido)
                        nomes.append(dc)
                        cs.append(_ID_CRIADO)
                        continue
                    if atualiza and dc in fora_se and x is None:
                        continue  # recusas-fase3 (R2a): coluna com a condição fora não entra no UPDATE do complemento
                    if isinstance(x, _Marca) and x.startswith("#codigo_item:"):
                        x, mudou = self._codigo_item(marcas.get(str(x)) or {}, str(x), crus.get(rot))
                        if mudou:
                            pend.append(("codigo_derivado", "baixa"))
                    elif isinstance(x, _Marca):
                        k = mapa.posicao_item(x)
                        if x.startswith("#item"):
                            x = item[k] if k < len(item) else None
                        else:
                            partes = rot.split("|")
                            cm = marcas.get(str(x)) or {}
                            x = (partes[k] if k < len(partes) else "") or None
                            if cm.get("cod") and x is not None:  # o rótulo acha o id no destino (rodada 4)
                                x = self._resolver_cod(cm["cod"], x, pend)
                    ic = info.get(dc) or (True, None, None, False, None)
                    x = tipar(x, ic[1])
                    if x is NAO_NUMERICO:
                        x = None
                        pend.append(("valor_fora_do_dominio", "media"))
                    if dc in so_cri:
                        if x is not None or not ic[3]:
                            v[dc] = _truncar(x, ic[2], ic[4] if len(ic) > 4 else None)
                        continue
                    nomes.append(dc)
                    if x is None and ic[3]:  # NOT NULL com padrão: o destino decide; o resumo usa o valor relido
                        cs.append(_PADRAO(dc))
                        continue
                    x = _truncar(x, ic[2], ic[4] if len(ic) > 4 else None)
                    v[dc] = x
                    cs.append(x)
                for dc in sufixo:  # recusas-fase2 (M11): colisão na chave única ganha o sufixo da chave da origem
                    self._sufixo_origem = t  # J-17: só o destino principal da origem é o registro reaplicado
                    x = self._sufixo_colisao(dt, dc, v, chave, pend)
                    if dc in v and x != v[dc]:
                        v[dc] = x
                        cs[nomes.index(dc)] = x
                for dc in pc["nulo_col"]:  # S11-C: identificador repetido em OUTRO registro fica NULL, com aviso
                    if v.get(dc) is not None and dc in nomes and self._colide_outro(dt, dc, v, op.get("adotar") or (), t):
                        v[dc] = None
                        cs[nomes.index(dc)] = None
                        pend.append(("identificador_repetido_outro_registro", "media"))
                if "origem" in info and "origem" not in v and not atualiza:
                    v["origem"] = "migracao"
                self._periodo_invertido(info, v, nomes, cs, pend, pc["periodo"])
                if self.__dict__.get("_fim_proxima"):
                    self._aplicar_fim_pela_proxima(dt, v, nomes, cs, pend, chave)
                vals[dt].append((rot, v))
                campos[dt].append((nomes, cs))
            _marcar_destino(pend, n_dt, dt)
        # recusas fase 3 (motor da suíte): `pendencia_se_nulo` de coluna que um `@id:<secundário>` com `senao` (ou
        # `presumida`) ainda preenche na gravação (o secundário tem o que gravar): marcada `adia`, a pendência só é
        # registrada se a coluna ficar nula na gravação, ou se a linha for recusada (como antes)
        sai = {(dt, dc) for dt in p["destinos"] for dc, ref in self._plano_colunas(p, dt)["sai"] if vals.get(ref)}
        # CPE-C6: só o secundário criado com valor presumido (`=~x`/`presumida`, sinal visível `valor_presumido`)
        pres_ref = {d for d, _ in getattr(self, "_presumidas", ())}
        sai_pres = {(dt, dc) for dt in p["destinos"] for dc, ref in self._plano_colunas(p, dt)["sai"]
                    if vals.get(ref) and ref in pres_ref}
        for x in pend:
            if getattr(x, "col", None) in sai and (x[0] in self._plano_colunas(p, x.col[0])["psn_regras"]
                                                   or (x[0] == "pai_inexistente" and x.col in sai_pres)):
                # CPE-C5: também o `pai_inexistente` da referência da coluna que o `@id:` (senao) preenche (a sala
                # ausente do cadastro criada pela linha): só fica se a coluna continuar nula na gravação. CPE-C6: só
                # quando o secundário criado marca `valor_presumido` (sem ele, o pai ausente ficaria sem sinal)
                x.adia = True
        return vals, campos, pend, None, adiadas

    def _codigo_item(self, c, nome, crus):
        """recusas-fase3 (R4): `#codigo_item:<n>[:prefixo]`: as colunas CRUAS do item do desdobrar, pela regra da
        declaração (padrão: texto), unidas por '_' como o `#codigo_derivado:A+B+C` (nulo vira vazio; todas nulas:
        NULL), com o prefixo e o limite dele: o mesmo código que outra tabela deriva das mesmas colunas (ex.: a conta
        encerrada `migracao_<banco>_<agência>_<conta>` adotada por código). (código, mudou)."""
        if not crus:
            return None, False
        partes = nome.split(":", 2)
        n, pre = int(partes[1]), (partes[2] if len(partes) > 2 else "")
        xs = [sentinela.aplicar(sentinela.regra_efetiva(c.get("regra") or "texto", 0), y)[0] for y in crus]
        if all(x is None for x in xs):
            return None, False
        return codigo_derivado("_".join("" if x is None else str(x) for x in xs), n, pre)

    @staticmethod
    def _periodo_invertido(info, v, nomes, cs, pend, declaradas):
        """recusas-fase3 (R2a): `<x>fim_em` antes de `<x>inicio_em` no registro migrado: o fim (anulável) vira NULL com
        a pendência `periodo_invertido` (período aberto, o hospital corrige), nunca a recusa pelo CHECK do período.
        Só nas colunas que DECLARAM a opção `periodo_invertido` (correção: onde fim NULL quer dizer "vigente", como a
        velocidade de infusão da prescrição, o período invertido segue recusado pelo CHECK, visível)."""
        for dc in [k for k in v if k.endswith("fim_em") and k in declaradas]:
            ini = dc[:-6] + "inicio_em"
            a, b = v.get(ini), v.get(dc)
            if a is None or b is None or not (info.get(dc) or (False,))[0]:
                continue
            if isinstance(a, datetime.datetime) != isinstance(b, datetime.datetime):
                a, b = [x if isinstance(x, datetime.datetime) else datetime.datetime.combine(x, datetime.time())
                        if isinstance(x, datetime.date) else x for x in (a, b)]
            try:
                invertido = b < a
            except TypeError:
                continue
            if invertido:
                v[dc] = None
                if dc in nomes:
                    cs[nomes.index(dc)] = None
                pend.append(("periodo_invertido", "media"))

    def _preparar_fim_pela_proxima(self, p):
        """S10-R1: `fim_pela_proxima:<GRUPO>[:<PAI>.<CHAVE_PAI>:<DATA>,<HORA>]` na coluna de fim `#data_hora:D,H` de um
        período em que o fim NULL quer dizer "vigente" (ex.: a ocupação de leito). O fim ANTES do início (registro
        migrado) passa a ser o início da PRÓXIMA linha do mesmo GRUPO (o menor início maior que o desta); sem próxima, o
        fim do pai (`#data_hora:DATA,HORA` da linha do PAI pela CHAVE_PAI = GRUPO, ex.: a alta da internação) quando
        posterior ao início; sem próxima e sem alta, NULL (vigente, situação 'ativa'); com a alta no início ou antes, nada
        (fica a recusa pelo CHECK: nem vigente nem fim coerente, S10-R1C), salvo a inversão curta (até 2 dias, S11-B):
        o período colapsa no menor entre a saída e a alta (início = fim). A pendência `periodo_invertido` fica aberta (o
        hospital confere). Lido da origem inteira em duas passadas (a 1ª acha os grupos com período invertido, a 2ª
        lê só os inícios desses grupos e o fim do pai deles): memória do tamanho dos grupos invertidos, nunca da
        tabela; o mesmo resultado na carga completa e no Sincronizar que relê só a linha mudada.
        {(destino, coluna): {chave da linha: fim novo (ou None)}}."""
        out = {}
        for dt in p["destinos"]:
            cols = p["colunas"][dt]
            for c in cols:
                spec = c.get("fim_pela_proxima")
                if not spec or not c["coluna"].startswith("#data_hora:"):
                    continue
                ini = c["destino"][::-1].replace("mif", "oicini", 1)[::-1]
                ci = [y for y in cols if y["destino"] == ini and y["coluna"].startswith("#data_hora:")]
                if not ci:
                    continue
                partes = spec.split(":")
                g = partes[0]
                di, hi = ci[-1]["coluna"][11:].split(",")[:2]
                df, hf = c["coluna"][11:].split(",")[:2]
                ch = list(p["chave"])
                # sem chave (ex.: RICTRLOC), a chave da linha é a do `_linhas`: o hash das colunas lidas + a ocorrência
                lidas = list(dict.fromkeys(ch + [g, di, hi, df, hf])) if ch else list(p["lidas"])
                nomes, it = self.lt.ler_tudo(p["tabela"], colunas=lidas)
                invertidas, ocorr = {}, {}
                for x in it:  # 1ª passada: só as linhas invertidas (chave, grupo, início)
                    d = dict(zip(nomes, x))
                    a, b = _data_hora(d[di], d[hi])[0], _data_hora(d[df], d[hf])[0]
                    if a is not None and b is not None and b < a:
                        if ch:
                            k = "|".join(self._chave(d[y]) for y in ch)
                        else:
                            h = hash_linha(list(x))
                            ocorr[h] = ocorr.get(h, 0) + 1
                            k = "h:%s#%d" % (h, ocorr[h])
                        invertidas[k] = (self._chave(d[g]), a, b)
                if not invertidas:
                    out[(dt, c["destino"])] = {}
                    continue
                grupos = {k: [] for k, _, _ in invertidas.values()}
                periodos = {k: [] for k in grupos}  # S11-BC: os períodos coerentes do grupo (início, fim)
                nomes, it = self.lt.ler_tudo(p["tabela"], colunas=list(dict.fromkeys([g, di, hi, df, hf])))
                for x in it:  # 2ª passada: os inícios (e os períodos coerentes) dos grupos invertidos
                    d = dict(zip(nomes, x))
                    k = self._chave(d[g])
                    if k in grupos:
                        a = _data_hora(d[di], d[hi])[0]
                        if a is not None:
                            grupos[k].append(a)
                            b = _data_hora(d[df], d[hf])[0]
                            if b is not None and b >= a:
                                periodos[k].append((a, b))
                fim_pai = {}
                if len(partes) == 3:
                    pt, pc = partes[1].split(".")
                    pd, ph = partes[2].split(",")
                    nomes, it = self.lt.ler_tudo(pt, colunas=list(dict.fromkeys([pc, pd, ph])))
                    for x in it:
                        d = dict(zip(nomes, x))
                        k = self._chave(d[pc])
                        if k in grupos:
                            fim_pai[k] = _data_hora(d[pd], d[ph])[0]
                m = {}
                for chv, (k, a, b) in invertidas.items():
                    prox = [y for y in grupos.get(k, ()) if y > a]
                    if prox:
                        m[chv] = min(prox)
                    else:
                        fp = fim_pai.get(k)
                        if fp is None:
                            m[chv] = None  # sem próxima e sem alta: vigente (situação ativa no `_aplicar`)
                        elif fp > a:
                            m[chv] = fp
                        elif a - b <= _INVERSAO_CURTA:
                            # S11-B: alta no início ou antes, inversão curta (até 2 dias; medido na cópia: as 3 linhas
                            # do grupo têm 1 a 2 dias, a saída no dia da alta ou um antes): o início registrado é
                            # posterior à alta (impossível); o período colapsa no menor entre a saída e a alta
                            # (início = fim, encerrada), dentro da internação, com o aviso aberto
                            # S11-BC: o ponto não pode cair dentro de outro período do grupo (o paciente em dois
                            # leitos ao mesmo tempo): coberto, vai ao fim do período que o cobre
                            # S12-B2 (medido na cópia: as 2 recusas que sobraram têm outra ocupação do grupo terminando
                            # 1 e 5 dias depois da alta): o ponto além da alta é sempre o fim de um período coerente
                            # do grupo (a troca de leito que a origem registrou; nenhuma data é inventada e a
                            # incoerência com a alta já é do outro período), então o colapso vale aqui
                            # S12-B2C: só até `_ALEM_DA_ALTA` além da alta e com o aviso próprio `ponto_apos_alta`;
                            # mais longe, fica a recusa pelo CHECK (fim vizinho digitado errado não arrasta a ocupação)
                            ponto = _ponto_fora_dos_periodos(min(b, fp), periodos.get(k, ()))
                            if ponto <= fp + _ALEM_DA_ALTA:
                                m[chv] = ("colapsa", ponto, ponto > fp)
                        # S10-R1C: alta no início ou antes: nem vigente nem fim coerente; fica o fim da origem e a
                        # recusa pelo CHECK do período (nunca "encerrada sem fim")
                out[(dt, c["destino"])] = m
        return out

    def _aplicar_fim_pela_proxima(self, dt, v, nomes, cs, pend, chave):
        """S10-R1: o fim preparado por `_preparar_fim_pela_proxima` na linha de período invertido, com a pendência
        `periodo_invertido` aberta (média) e o motivo (próxima, fim do pai ou vigente: fim nulo e situação 'ativa').
        S10-R1C: com a alta no início ou antes, a linha não está no preparo e fica a recusa pelo CHECK."""
        for (d, dc), m in self._fim_proxima.items():
            if d != dt or chave not in m or dc not in v:
                continue
            ini = dc[::-1].replace("mif", "oicini", 1)[::-1]
            a, b = v.get(ini), v.get(dc)
            if a is None or b is None or not b < a:
                continue  # o fim gravado não está invertido (já corrigido na origem): fica o da origem
            x = m[chave]
            if isinstance(x, tuple):  # S11-B: inversão curta com a alta no início ou antes: início = fim
                x = x[1]  # S11-BC: o ponto já sai do preparo fora dos outros períodos do grupo e até `_ALEM_DA_ALTA` além da alta
                v[ini] = v[dc] = x
                for y in (ini, dc):
                    if y in nomes:
                        cs[nomes.index(y)] = x
                pend.append(("periodo_invertido", "media", "inicio=fim=saida_ou_alta"))
                if len(m[chave]) > 2 and m[chave][2]:  # S12-B2C: o ponto ficou além da alta (fim de outra ocupação)
                    pend.append(("ponto_apos_alta", "media", "inicio=fim=fim_de_outra_ocupacao"))
                continue
            v[dc] = x
            if dc in nomes:
                cs[nomes.index(dc)] = x
            if x is None and v.get("situacao") == "encerrada":
                # S10-R1C: vigente é situação 'ativa' com fim nulo (internacao_vigente_id/leito_vigente_id da DDL);
                # a saída preenchida da origem tinha dado 'encerrada', que deixaria uma "encerrada sem fim"
                v["situacao"] = "ativa"
                if "situacao" in nomes:
                    cs[nomes.index("situacao")] = "ativa"
            pend.append(("periodo_invertido", "media", "fim=%s" % (
                "vigente" if x is None else "proxima_ou_fim_do_pai")))

    # ----- recusas-fase2 (C1): numeração livre no grupo, faixa própria e sufixo na colisão -----
    def _preparar_seq_livre(self, p):
        """`#seq_livre:<G1+G2..>:<COL>` (M3): lê a tabela inteira uma vez. No grupo (G1, G2..), o valor de COL único
        fica; o REPETIDO fica só na primeira linha (ordem da chave) e as outras (e as de COL nulo ou não inteiro)
        recebem o próximo livre, máximo do grupo + k, sem salto, na ordem estável da chave. Determinístico: a
        reexecução diferencial dá o mesmo número. {nome: {chave da linha: (número novo, original)}}.
        Reexecução diferencial (corretor do C1): a linha JÁ CARREGADA guarda o número gravado no destino (nunca é
        renumerada; o Sincronizar dela recebe esse número) e o ocupa no grupo; só as linhas ainda sem número no destino
        passam pela regra acima, com o maior do grupo contando também os números gravados (sem colisão)."""
        out, specs = {}, {}
        for dt in p["destinos"]:
            for c in p["colunas"][dt]:
                if c["coluna"].startswith("#seq_livre:"):
                    specs.setdefault(c["coluna"], (dt, c["destino"]))
        ex = self.existente.get(p["tabela"]) or {}
        for nome in sorted(specs):
            _, g, col = nome.split(":")
            gs = g.split("+")
            nomes, it = self.lt.ler_tudo(p["tabela"], colunas=list(dict.fromkeys(p["chave"] + gs + [col])))
            linhas = []
            for x in it:
                d = dict(zip(nomes, x))
                linhas.append((tuple(self._chave(d[c]) for c in gs), "|".join(self._chave(d[c]) for c in p["chave"]),
                               d[col]))
            gravado = self._seq_gravado(p, specs[nome][0], specs[nome][1], ex, [y[1] for y in linhas]) if ex else {}
            maior, primeira, outras, m = {}, {}, [], {}
            for k, ch, orig in linhas:  # a já carregada ocupa o número gravado
                n = gravado.get(ch)
                if n is None:
                    continue
                maior[k] = max(maior.get(k, n), n)
                primeira[(k, n)] = _OCUPADO
                if n != _inteiro(orig):
                    m[ch] = (n, orig)
            for k, ch, orig in linhas:
                if ch in gravado:
                    continue
                n = _inteiro(orig)
                if n is None:
                    outras.append((k, ch, orig))
                    continue
                maior[k] = max(maior.get(k, n), n)
                ant = primeira.get((k, n))
                if ant is None:
                    primeira[(k, n)] = ch
                elif ant is _OCUPADO:
                    outras.append((k, ch, n))
                elif _ord_chave(ch) < _ord_chave(ant):
                    primeira[(k, n)] = ch
                    outras.append((k, ant, n))
                else:
                    outras.append((k, ch, n))
            cont = {}
            for k, ch, orig in sorted(outras, key=lambda y: (y[0], _ord_chave(y[1]))):
                cont[k] = cont.get(k, 0) + 1
                m[ch] = (max(maior.get(k, 0), 0) + cont[k], orig)
            out[nome] = m
        return out

    def _seq_gravado(self, p, dt, dc, ex, chaves):
        """{chave da linha: número gravado em `dt`.`dc`} das linhas já carregadas (id no estado da tabela; o destino
        secundário pelo registro `<chave>/<destino>`). Lido em blocos pelo id, só para as linhas carregadas."""
        ids = {}
        for ch in chaves:
            e = ex.get(ch if dt == p["destinos"][0] else "%s/%s" % (ch, dt))
            if e is not None and e[0] is not None:
                ids[int(e[0])] = ch
        out, lst = {}, sorted(ids)
        for i in range(0, len(lst), 5000):
            b = lst[i:i + 5000]
            for rid, v in self._todas("SELECT id, `%s` FROM `%s` WHERE id IN (%s)" % (dc, dt, ",".join(["%s"] * len(b))),
                                      b):
                if int(rid) in ids:
                    out[ids[int(rid)]] = _inteiro(v)
        return out

    def _seq_livre_valor(self, nome, linha, chave, pend):
        novo = (self.__dict__.get("_seq_livre") or {}).get(nome, {}).get(chave)
        if novo is None:
            return linha.get(nome.split(":")[2])
        pend.append(("sequencia_renumerada", "baixa", "original=%s" % ("" if novo[1] is None else
                                                                       self._chave(novo[1]).strip()[:40])))
        return novo[0]

    def _seq_faixa_valor(self, p, dt, dc, nome, linha):
        """`#seq_faixa:<C1+C2..>` (R10): um número próprio por chave distinta (C1, C2..), piso + k na ordem em que
        as chaves aparecem (a da chave da origem). Piso: o maior número já gravado na coluna do destino e o maior que
        uma declaração concorrente da mesma coluna, por referência terminada em coluna, pode gravar (a origem do pai
        inteira). A reexecução diferencial não renumera: a linha já carregada é pulada, e a chave (C1, C2..) que uma
        linha já carregada numerou guarda esse número (o mapa chave -> número gravado é lido do destino na primeira
        chamada): a linha nova de uma chave antiga entra no MESMO documento (corretor do C1)."""
        k = tuple(self._chave(linha.get(x)) for x in nome[11:].split("+"))
        faixas = self.__dict__.setdefault("_faixa_seq", {})
        st = faixas.get((p["tabela"], dt, dc))
        if st is None:
            piso = _inteiro(self._um("SELECT MAX(CAST(`%s` AS UNSIGNED)) FROM `%s`" % (dc, dt)) or 0) or 0
            for c in p["colunas"][dt]:
                ps = c.get("passos") or []
                if c["destino"] == dc and len(ps) >= 2 and "coluna" in ps[-1] and "tabela" in ps[-2]:
                    vs = [_inteiro(x) for x in self._coluna_pai(ps[-2]["tabela"], ps[-1]["coluna"]).values()]
                    piso = max([piso] + [x for x in vs if x is not None])
            st = faixas[(p["tabela"], dt, dc)] = {"piso": piso, "n": 0, "map": {}}
            ex = self.existente.get(p["tabela"]) or {}
            if ex and p.get("chave") and p.get("destinos"):
                cols = nome[11:].split("+")
                nomes, it = self.lt.ler_tudo(p["tabela"], colunas=list(dict.fromkeys(p["chave"] + cols)))
                chs = {}
                for x in it:
                    d = dict(zip(nomes, x))
                    chs["|".join(self._chave(d[c]) for c in p["chave"])] = tuple(self._chave(d.get(y)) for y in cols)
                grav = self._seq_gravado(p, dt, dc, ex, list(chs))
                for ch in sorted(grav, key=_ord_chave):
                    if grav[ch] is not None:
                        st["map"].setdefault(chs[ch], grav[ch])
        if k not in st["map"]:
            st["n"] += 1
            st["map"][k] = st["piso"] + st["n"]
        return st["map"][k]

    def _unicos_com(self, dt, dc):
        """Chaves únicas (não primárias) do destino que têm a coluna `dc`: [[colunas]]."""
        cache = self.__dict__.setdefault("_unicos_dc", {})
        if (dt, dc) not in cache:
            idx = {}
            for nome, col, seq in self._todas(
                    "SELECT INDEX_NAME, COLUMN_NAME, SEQ_IN_INDEX FROM information_schema.STATISTICS WHERE"
                    " TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND NON_UNIQUE=0 AND INDEX_NAME<>'PRIMARY'", (dt,)):
                idx.setdefault(nome, []).append((int(seq), col))
            cache[(dt, dc)] = [[c for _, c in sorted(v)] for v in idx.values() if dc in {c for _, c in v}]
        return cache[(dt, dc)]

    def _colide_outro(self, dt, dc, v, adotar, t):
        """S11-C (`nulo_na_colisao`): o valor de `dc` já existe, numa chave única do destino, em OUTRO registro: nem o
        que a chave de adoção desta linha adota (todas as colunas dela com valor e iguais), nem o próprio registro
        reaplicado (Sincronizar), nem outra linha desta execução com a mesma chave de adoção."""
        at = getattr(self, "_atualizar", None)
        proprio = at[0] if at is not None and at[0] is not None and dt == self._principal(t) else None
        ad = [a for a in adotar if v.get(a) is not None] if all(v.get(a) is not None for a in adotar) else []
        vistos = self.__dict__.setdefault("_nulo_col_vistos", {})
        colide = False
        for cols in self._unicos_com(dt, dc):
            if any(v.get(c) is None for c in cols):
                continue
            k = (dt, tuple(cols), tuple(str(v[c]).strip().lower() for c in cols))
            dono = tuple(v[a] for a in ad) if ad else None
            if k in vistos and (dono is None or vistos[k] != dono):
                colide = True
            w = " AND ".join("`%s`=%%s" % c for c in cols)
            args = [v[c] for c in cols]
            if ad:
                w += " AND NOT (%s)" % " AND ".join("`%s`<=>%%s" % a for a in ad)
                args += [v[a] for a in ad]
            if proprio is not None:
                w += " AND id<>%s"
                args.append(proprio)
            if not colide and self._um("SELECT COUNT(*) FROM `%s` WHERE %s" % (dt, w), args):
                colide = True
            if not colide:
                vistos[k] = dono
        return colide

    def _sufixo_colisao(self, dt, dc, v, chave, pend, principal=None):
        """`sufixo_colisao` (M11): o texto que já existe numa chave única do destino (ou numa linha desta execução)
        ganha ' (<chave da origem>)', com a pendência baixa `sufixo_na_colisao`; os outros campos da chave valem.
        O texto-base é cortado para o resultado caber no tamanho da coluna (CHARACTER_MAXIMUM_LENGTH), e o valor final é
        conferido de novo: colidindo ainda, ' (<chave>-2)', ' (<chave>-3)'.. (corretor do C1).
        J-17: a parte da chave igual ao próprio texto não se repete no sufixo ('COMG' de '21|COMG' vira 'COMG (21)':
        cabe na sigla de 10 e o texto da origem fica inteiro), e a linha reaplicada (refazer, Sincronizar) não colide com
        o seu próprio registro no destino (antes ela gravava o texto sem sufixo e batia na chave única: 1062)."""
        x = v.get(dc)
        if not isinstance(x, str) or not x:
            return x
        at = getattr(self, "_atualizar", None)
        if principal is None and at is not None and self.__dict__.get("_sufixo_origem"):
            principal = self._principal(self._sufixo_origem)
        proprio = at[0] if at is not None and at[0] is not None and dt == principal else None
        partes = [k for k in str(chave).split("|") if k.strip().casefold() != x.strip().casefold()]
        chave = "|".join(partes) or chave
        vistos = self.__dict__.setdefault("_sufixo_vistos", {})
        tam = self.__dict__.setdefault("_sufixo_tam", {})
        if (dt, dc) not in tam:
            tam[(dt, dc)] = _inteiro(self._um(
                "SELECT CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND"
                " TABLE_NAME=%s AND COLUMN_NAME=%s", (dt, dc))) or None
        lim = tam[(dt, dc)]
        for cols in self._unicos_com(dt, dc):
            if any(v.get(c) is None for c in cols):
                continue
            vs = vistos.setdefault((dt, tuple(cols)), set())

            def existe(y, cols=cols, vs=vs):
                vv = [y if c == dc else v[c] for c in cols]
                if tuple(str(a).strip().lower() for a in vv) in vs:
                    return True
                w = " AND ".join("`%s`=%%s" % c for c in cols) + (" AND id<>%s" if proprio is not None else "")
                return bool(self._um("SELECT COUNT(*) FROM `%s` WHERE %s" % (dt, w),
                                     vv + ([proprio] if proprio is not None else [])))
            if existe(x):
                base, i = x, 1
                while True:
                    suf = " (%s)" % (chave if i == 1 else "%s-%d" % (chave, i))
                    y = (base[:max(lim - len(suf), 0)] if lim and len(base) + len(suf) > lim else base) + suf
                    y = y[:lim] if lim else y
                    if not existe(y) or i >= 9:
                        break
                    i += 1
                x = y
                pend.append(("sufixo_na_colisao", "baixa"))
            vs.add(tuple(str(x if c == dc else v[c]).strip().lower() for c in cols))
        return x

    # ----- M1: dependência não carregada adia a tabela -----
    def _adiar_dependentes(self, presentes, contagens):
        """Tabela do plano com dependência declarada (sem duas fases) que fica fora desta passada (CONECTOR_ADIAR,
        CONECTOR_SO) e que nenhuma execução concluiu é ADIADA também (transitivo): sai do plano, nunca é marcada
        como carregada e deixa UMA pendência `dependencia_nao_carregada` (tabela, chave '*'), em vez de uma recusa
        por linha (recusas-fase2, M1). Devolve {tabela adiada: dependência}."""
        origem = {t for t, n in (contagens or {}).items() if not isinstance(n, (int, float)) or n}
        no_plano = {p["tabela"] for p in self.plano}
        possiveis = {p["tabela"] for p in planejar(self.mapa_exec, set(presentes) | origem)}
        adiar_env = {x.strip() for x in (os.environ.get("CONECTOR_ADIAR") or "").split(",") if x.strip()}
        fora = (possiveis - no_plano) | (adiar_env & set(carga.ORDEM) & origem)
        if not fora:
            return {}
        try:
            concl = {r[0] for r in self._todas("SELECT DISTINCT tabela_origem FROM %s.conector_tabela_concluida"
                                               % self.ctl)}
        except Exception:  # controle sem a marca (base antiga): nenhuma conta como concluída
            concl = set()
        fora -= concl
        deps = {}
        for d in self.mapa_exec.get("deps", []):
            if not d.get("quebra"):
                deps.setdefault(d["tabela"], []).append(d["depende_de"])
        adiadas = {}
        for p in self.plano:
            dep = next((x for x in deps.get(p["tabela"], []) if x in fora or x in adiadas), None)
            if dep is not None and p["tabela"] not in self.pular:
                adiadas[p["tabela"]] = dep
        if adiadas:
            self.plano = [p for p in self.plano if p["tabela"] not in adiadas]
            self.tabelas = [p["tabela"] for p in self.plano]
            for t, dep in sorted(adiadas.items()):
                self._pendencia(t, "*", "dependencia_nao_carregada", "alta", "depende de %s" % dep)
            self.cont["adiadas_por_dependencia"] = sorted(adiadas)
        return adiadas

    def _montar_grupos(self, p):
        """Destino agrupado (`antes;agrupar:C1,C2`): lê a tabela uma vez e monta os grupos (linhas com os mesmos
        valores em C1, C2; todas vazias: a linha sozinha) e os agregados `#grupo_*` de cada um. V3-c: quando a leitura
        do laço já vem ordenada pela chave do grupo (`_grupo_em_fluxo`), não lê nada aqui: cada grupo fecha no laço
        (`_linhas_tabela`), quando a chave muda."""
        self._grupos = None
        self.__dict__.pop("_grupos_fluxo", None)
        dtg = next((dt for dt in p["destinos"] if ((p.get("opcoes") or {}).get(dt) or {}).get("agrupar")), None)
        if dtg is None:
            return
        cg = p["opcoes"][dtg]["agrupar"]
        especs = [c for dt in p["destinos"] for c in p["colunas"][dt] if c["coluna"].startswith("#grupo_")]
        # V-1 (memória do gravador, ensaio 10): sem o índice por linha (chave -> (grupo, posição), ~130 B por linha
        # com os membros na TBVLRMEM); o laço da tabela refaz o grupo da linha e a posição por um contador por grupo,
        # na mesma ordem de leitura (o salto de blocos fica desligado na tabela agrupada). A lista dos membros só é
        # guardada quando há de-para anterior da tabela (`_cabecalho` só varre membros já carregados antes); na 1ª
        # carga basta a contagem de cada grupo.
        guardar = bool(self.existente.get(p["tabela"]))
        if _grupo_em_fluxo(self, p, cg):
            self._grupos_fluxo = (p["tabela"], cg, especs, guardar)
            self._grupos = (dtg, (cg, {}), {})
            return
        contagem, membros, vals = {}, {}, {}
        arq, fim = None, 0  # X-5: as listas #grupo_json no despejo (_JsonGrupo), não na memória
        for linha, ch_sem in self._linhas_mapa(p):
            chave = ch_sem or "|".join(self._chave(linha[c]) for c in p["chave"])
            g = self._grupo_de(cg, linha, chave)
            contagem[g] = contagem.get(g, 0) + 1
            if guardar:
                membros.setdefault(g, []).append(chave)
            for c in especs:
                if c["coluna"].startswith("#grupo_json:"):  # rodada 4: lista das colunas de cada linha do grupo
                    if arq is None:
                        arq = tempfile.TemporaryFile(dir=os.environ.get("CONECTOR_TRABALHO_DIR") or None)
                    b = _grupo_json_linha(self, p, c, linha)
                    arq.write(b)
                    jg = vals.get((g, c["coluna"]))
                    if jg is None:
                        jg = vals[(g, c["coluna"])] = _JsonGrupo(arq)
                    jg.juntar(fim, len(b))
                    fim += len(b)
                    continue
                x = _grupo_valor(self, p, c, linha)
                if x is not None:
                    vals.setdefault((g, c["coluna"]), []).append(x)
        if arq is not None:
            arq.flush()
        grupos = {}
        for g, n_g in contagem.items():
            grupos[g] = (_grupo_agregados(n_g, especs, lambda n: vals.get((g, n))), membros.get(g, ()))
        self._grupos = (dtg, (cg, {}), grupos)

    def _linhas_tabela(self, p):
        """As linhas do laço da tabela. V3-c (decisão 117 c): na tabela agrupada em fluxo, as linhas de um grupo são
        guardadas até a chave do grupo mudar; aí o grupo fecha (os mesmos agregados e membros de `_montar_grupos`) e
        as suas linhas seguem ao laço, na ordem lida. Uma leitura só, e a memória é a do maior grupo, não a da tabela
        (antes: uma leitura inteira e ordenada a mais e o despejo das listas `#grupo_json`)."""
        fx = self.__dict__.get("_grupos_fluxo")
        if not fx or fx[0] != p["tabela"] or not self._grupos:
            yield from self._linhas_mapa(p)
            return
        _t, cg, especs, guardar = fx
        pos, grupos = self._grupos[1][1], self._grupos[2]
        buf, g_at, ant = [], None, None
        n_g, membros, vals = 0, [], {}

        def fechar():
            grupos.clear()
            pos.clear()
            self.__dict__.pop("_json_ultimo", None)
            vs = {n: ("[" + b"".join(xs)[:-1].decode("utf-8", "surrogatepass") + "]")
                  if n.startswith("#grupo_json:") else xs for n, xs in vals.items()}
            grupos[g_at] = (_grupo_agregados(n_g, especs, vs.get), tuple(membros) if guardar else ())

        for item in self._linhas_mapa(p):
            linha, ch_sem = item
            chave = ch_sem or "|".join(self._chave(linha[c]) for c in p["chave"])
            g = self._grupo_de(cg, linha, chave)
            if g != g_at:
                k = tuple(self._chave(linha[c]) for c in cg)
                if ant is not None and k < ant:  # a ordem da leitura não junta o grupo: defeito, nunca grupo partido
                    raise ErroCarga("V3-c: leitura de %s fora da ordem do grupo %s" % (p["tabela"], ",".join(cg)))
                ant = k
                if buf:
                    fechar()
                    yield from buf
                buf, g_at, n_g, membros, vals = [], g, 0, [], {}
            buf.append(item)
            n_g += 1
            if guardar:
                membros.append(chave)
            for c in especs:
                if c["coluna"].startswith("#grupo_json:"):
                    vals.setdefault(c["coluna"], []).append(_grupo_json_linha(self, p, c, linha))
                    continue
                x = _grupo_valor(self, p, c, linha)
                if x is not None:
                    vals.setdefault(c["coluna"], []).append(x)
        if buf:
            fechar()
            yield from buf

    def _grupo_de(self, cg, linha, chave):
        """Grupo da linha (`agrupar:C1,C2`): os valores de C1, C2; todas vazias, a linha sozinha."""
        partes = [sentinela.aplicar("texto", linha[x])[0] if isinstance(linha[x], (str, bytes, bytearray))
                  else linha[x] for x in cg]
        return ("linha:" + chave) if all(x is None for x in partes) else \
            "|".join("" if x is None else self._chave(x) for x in partes)

    def _grupo_linha(self, linha, chave):
        """(grupo, posição da linha no grupo) da linha atual do laço da tabela, ou None sem destino agrupado."""
        if not self._grupos:
            return None
        cg, pos = self._grupos[1]
        g = self._grupo_de(cg, linha, chave)
        pos[g] = pos.get(g, 0) + 1
        return g, pos[g]

    def _agregado(self, nome):
        g, i = self._grp
        if nome == "#grupo_seq":
            return i
        x = self._grupos[2][g][0].get(nome)
        if isinstance(x, _JsonGrupo):  # X-5: a lista do grupo vem do despejo; a última fica à mão (as linhas do grupo)
            u = self.__dict__.get("_json_ultimo")
            if u is None or u[0] is not x:
                u = self._json_ultimo = (x, x.texto())
            return u[1]
        return x

    def _cabecalho(self, t, dt, chave, principal=False):
        """(id do cabeçalho do grupo da linha ou None, de execução anterior): o gravado nesta execução ou o de um
        membro do grupo já carregado antes. No destino PRINCIPAL agrupado (rodada 4), a chave do membro é a dele."""
        g = self._grp[0]
        if (t, g) in self._cab:
            return self._cab[(t, g)], False
        # Varredura dos membros só uma vez por (tabela, grupo): sem cabeçalho achado, as linhas seguintes do mesmo grupo
        # não varrem de novo (antes era O(n) por linha: 1 milhão de membros num grupo davam 40 linhas/s na carga real).
        # O cabeçalho gravado depois nesta execução entra em self._cab e é achado antes daqui.
        varridos = self.__dict__.setdefault("_cab_varrido", set())
        if (t, g) in varridos:
            return None, False
        ex = self.existente.get(t, {})
        for m in self._grupos[2][g][1]:
            # Sincronizar de uma linha já carregada: o cabeçalho dela mesma vale (único membro do grupo)
            proprio = getattr(self, "_atualizar", None) is not None or getattr(self, "_desfeito", None) is not None
            e = ex.get(m if principal else "%s/%s" % (m, dt)) if m != chave or proprio else None
            if e and e[0] is not None:
                return e[0], True
        varridos.add((t, g))
        return None, False

    def _linha_nova(self, tab, chave, entidade, h, fazer):
        """Como na carga própria, e também desfaz os contadores do Sincronizar da linha recusada por restrição (o
        resumo só conta atualização e conflito que ficaram no banco)."""
        if self._adiar_linha:
            return self._linha_adiada(tab, chave, entidade, h, fazer)
        if self._fila:  # a linha linha a linha guarda índices de memória: o bloco é gravado antes
            self._esvaziar()
        r = self.sinc_res
        marca = ({k: x for k, x in r.items() if isinstance(x, int)}, len(r["conflitos_itens"]))
        ids = super()._linha_nova(tab, chave, entidade, h, fazer)
        if ids is None:
            r.update(marca[0])
            del r["conflitos_itens"][marca[1]:]
        return ids

    # ----- gravação em bloco (velocidade-carga, 2026-11-22) -----
    # A linha NOVA simples (sem cabeçalho agrupado, adoção, complemento, provisório, Sincronizar ou padrão do
    # destino) tem as inserções adiadas: id reservado em memória (MAX(id)+1 do destino), INSERT de várias linhas por
    # tabela e `conector_origem` em lote no fim do bloco (antes de qualquer outra conversa com o banco e de todo
    # commit), sob SAVEPOINT do bloco. Restrição do destino no bloco: ROLLBACK do bloco e o bloco refeito linha a
    # linha, cada uma sob o SAVEPOINT dela; só a linha que falhar é desfeita (banco, memória, pendências e
    # contadores) e recusada com `restricao_destino_<código>`, exatamente como na gravação linha a linha.
    LOTE_SQL_LINHAS = 500
    LOTE_SQL_BYTES = 4 << 20

    def _c(self):
        if self._fila and not self._esvaziando:
            self._esvaziar()
        return self.cr.cursor()

    # Regras que a fase 2 (`_fase2`, depois de todas as ondas) recalcula para uma linha já processada. A reemitida de
    # outra regra só é recalculada pela própria linha (`_situacao`, `_readiar_anulaveis`, secundárias), antes do
    # commit seguinte: no commit ela sai da memória (6,2 milhões de chaves numa tabela "igual" da ProntoCardio).
    REEMITIDAS_FASE2 = frozenset(("pai_pendente", "pai_inexistente"))

    def _podar_reemitidas(self):
        """Depois do commit (fim de linha: o laço da tabela, o bloco saltado e a fase 2 só fazem commit entre linhas),
        a janela das reemitidas guarda só o que a fase 2 ainda pode recalcular."""
        r = self._reemitidas
        if not r:
            return
        fim = self.__dict__.setdefault("_reemitidas_fim", {})
        for k, n in r.items():
            if n and k[2] in self.REEMITIDAS_FASE2:
                fim[k] = fim.get(k, 0) + n
        r.clear()

    def _commit(self):
        self._esvaziar()
        self._gravar_agregadas()  # decisão 65: antes do INSERT linha a linha, na mesma transação
        self._contar_cascata()  # decisão 89: a cascata só nas contagens (a linha da pendência vai abaixo)
        if self._buf:  # INSERT de várias linhas (o executemany não junta linhas com a função de data no VALUES)
            with self._c() as c:
                self._sql_lote(c, "INSERT INTO %s.pendencia (execucao_id, tabela_origem, chave_original, regra,"
                                  " gravidade, detalhe, criado_em) VALUES " % self.ctl,
                               "(%d, %%s, %%s, %%s, %%s, %%s, %s)" % (int(self.eid), AGORA), "", self._buf)
            self._buf = []
        try:
            super()._commit()
        finally:  # também na pausa (PausaPedida sai do commit já feito)
            self._podar_reemitidas()
        self._x1_podar()

    def _x1_podar(self):
        """X-1 (ensaio 11: o gravador da TBCABTRILHA, 32,9 M linhas, crescia ~290 B por linha DURANTE a tabela: ~91 B
        de `vistas[t]`, ~83 B do de-para `existente[t]`, ~52 B de `origem[ent]`; a V-1 só solta no fim). Depois do
        commit, na tabela INTEIRA grande em curso (`_x1_grande`, armada pelo gravador, `paralelo._GRANDES`), passadas
        `paralelo.x1_parte()` entradas em memória:
        - `vistas[t]` e `origem[ent]` vão ao disco por partes (`paralelo.CompactoPartes`; a conciliação as junta);
        - o de-para da tabela passa a ser lido do banco (`depara_bloco.DeParaBloco`, como o pai gigante da D7): o que
          este commit gravou já está no conector_origem (memória igual ao banco depois do commit, a mesma garantia da
          V-1 no fim da tabela). A linha da tabela lê o próprio de-para pelo prefetch do bloco (`_x1_chaves`).
        Só depois do commit: a fila do bloco adiado está vazia e o desfazer (`_esvaziar`) nunca alcança uma parte."""
        p = self.__dict__.get("_x1_grande")
        if p is None or self._fila or p["tabela"] != self.__dict__.get("_tab_atual"):
            return
        t, lim, soltou = p["tabela"], paralelo.x1_parte(), False
        if self._x1_filho_pai(p, lim):
            soltou = True
        alvos = [(self.vistas, t)] + [(self.origem, self._nome_ent(t, dt)) for dt in p["destinos"]]
        for d, k in alvos:
            v = d.get(k)
            if isinstance(v, (set, ResumoOrigem)) and len(v) >= lim:
                v = d[k] = paralelo.CompactoPartes(v)
            if isinstance(v, paralelo.CompactoPartes) and len(v.atual) >= lim:
                v.despejar()
                soltou = True
        if self._x1_depara(p, lim):
            soltou = True
        if soltou:
            memoria.devolver()

    def _x1_filho_pai(self, p, lim):
        """X-2 (medida X-2: o gravador da TBCABTRILHA retinha 84 B por linha, a tupla (id da filha, id do pai) e o int
        do id em `_filho_pai` até a conferência do fim da carga): depois do commit, com `lim` pares ou mais da tabela
        grande em curso, os pares desta tabela (os que entraram desde o início dela neste processo, `_x1_fp_ini`) são
        conferidos já (a mesma leitura de `_conferir_filho_pai`: a linha está no banco) e só as contagens ficam
        (`_filho_pai_contas`, contador que o canal soma). O começo da lista (o que veio antes desta tabela) fica."""
        ini = self.__dict__.get("_x1_fp_ini")
        if ini is None or ini.get("_t") != p["tabela"]:
            return False  # sem a marca do começo da tabela (armada pelo gravador): nada é conferido antes do fim
        soltou = False
        for k, pares in self._filho_pai.items():
            if k[0] not in p["destinos"]:
                continue
            i0 = ini.setdefault(k, 0)
            if len(pares) - i0 < lim:
                continue
            v, d = self._filho_pai_divergentes(k[0], k[1], pares[i0:])
            for sfx, x in (("v", v), ("d", d)):
                ck = k + (sfx,)
                self._filho_pai_contas[ck] = self._filho_pai_contas.get(ck, 0) + x
            del pares[i0:]
            soltou = True
        return soltou

    def _filho_pai_divergentes(self, dt, dc, pares):
        """(verificados, divergentes) dos pares (id da filha, id esperado do pai) contra o destino relido."""
        div = 0
        for i in range(0, len(pares), 1000):
            bloco = dict(pares[i:i + 1000])
            lido = dict(self._todas("SELECT id, `%s` FROM `%s` WHERE id IN (%s)" % (
                dc, dt, ",".join(["%s"] * len(bloco))), tuple(bloco)))
            div += sum(1 for r, esperado in bloco.items() if lido.get(r) != esperado)
        return len(pares), div

    def _x1_depara(self, p, lim):
        """X-1: o de-para da tabela grande em curso fica no banco. Só com o leitor por bloco do gravador (o
        `_DeParaSobDemanda`), chave declarada (a linha acha a própria chave pelo prefetch) e sem a soma da adoção (que
        percorre o de-para inteiro a cada linha)."""
        t = p["tabela"]
        if not getattr(self.existente, "depara_bloco", False) or self._x1_fora(p):
            return False
        d = dict.get(self.existente, t)
        if isinstance(d, depara_bloco.DeParaBloco) and d._cheio is not None:
            return False  # X-1b: já lido inteiro (alguém percorreu): os apagamentos estão só nele; fica em memória
        if isinstance(d, depara_bloco.DeParaBloco):
            if DePara.__len__(d._loc) < lim:
                return False
            # o gravado já está no conector_origem; o LRU (as chaves próprias já lidas, que a tabela não relê) também
            # sai: a memória fica em uma parte e um bloco, e não nos 256 MB do LRU
            d._loc = DePara()
            d._lru.clear()
            d._lru_b = 0
        else:
            if d is not None and len(d) < lim:
                return False
            if d is not None and not isinstance(d, depara_bloco.DeParaBloco):
                d.clear()  # outra referência ao de-para inteiro (o rastreio do gravador) não o segura na memória
            d = self.existente[t] = depara_bloco.DeParaBloco(
                t, lambda ks: self._depara_ler(t, ks), lambda: self._depara_inteiro(t),
                lambda: self._depara_contar(t))
        u = self.__dict__.get("_x1_ult")
        if u is not None:  # o resto do bloco em curso (já lido antes do commit) também por lote, não chave a chave
            d.prefetch(u[0](u[1]))
        return True

    @staticmethod
    def _x1_fora(p):
        """X-1b: na dúvida a tabela fica FORA da poda do de-para (caminho em memória): sem chave; opção no destino
        principal ou opção do secundário fora de `X1_OPCOES_SEGURAS` (desdobrar, por_pai, somar, complementa...: os
        índices `_itens_por_pai`/`_soma_das_variantes` percorrem o de-para inteiro); cadastro provisório (o `del` do
        completar); e a tabela que se cita nas colunas ou nos filtros (autorreferência, `_pai_branco_lixo`, passos): a
        linha leria o próprio de-para por chave que o prefetch não traz.
        B3 (X-4: PREVOLPAC 541 B/linha, FCLANEXT 513, TBVLRMEM): mais de um destino entra. A linha lê `chave/destino`
        dos secundários, que o prefetch do bloco já traz (`_x1_chaves`); `_sec_novas` é montado no começo da tabela,
        antes da 1ª poda; `_idx_sec` só no Sincronizar (o prefetch e a leitura pontual do `DeParaBloco` respondem igual
        ao dicionário, e o percurso do de-para o lê inteiro, `_cheio`, que a X-1b já deixa em memória). O destino
        adotado (`adotar`) é achado pelas chaves de adoção do destino (`_ad_chaves`, catálogo pequeno, em memória) e
        não pelo de-para; o agrupado acha o cabeçalho por `_cab` (nesta execução) e só varre os membros já carregados
        antes, um a um, por leitura pontual (uma vez por grupo)."""
        t, ops = p["tabela"], p.get("opcoes") or {}
        if not p["chave"] or t in PROVISORIO:
            return True
        for i, dt in enumerate(p["destinos"]):
            usadas = {k for k, v in (ops.get(dt) or {}).items() if v}
            # B3: mais de um destino entra; o principal sem opção, o secundário só com as opções de `X1_OPCOES_SEGURAS`
            if usadas - (X1_OPCOES_SEGURAS if i else X1_PRINCIPAL_SEGURAS):
                return True
        for c in [c for cs in (p.get("colunas") or {}).values() for c in cs] + list(p.get("filtros") or ()):
            if c.get("referencia") == t or t in mapa.tabelas_dos_passos(c.get("passos")) or (
                    c.get("cod") and t in json.dumps(c.get("cod"), default=str)):
                return True
        return False

    def _rl_pre(self, t, nomes, sel=None):
        """ESC-C: prefetch do que a regravação em bloco confere (`_rl_prefetch`), uma vez por bloco da leitura."""
        rl = self.__dict__.get("_rl")
        if rl is None or rl[0] != t or sel is not None or not rl[4] or not rl[6]:
            # no Sincronizar (quase tudo igual) o lido é por linha alterada, na decisão; na regravação, por bloco
            return None
        cs = rl[4]
        try:
            ix = [nomes.index(c) for c in cs]
        except ValueError:
            return None

        def pre(buf):
            # o lote anterior já foi todo decidido: o que sobrou no cache (linha recusada, filtrada ou que parou antes do
            # `_rl_decidir`) sai aqui, para a memória não crescer até o fim da tabela (revisão ESC-C, achado 2)
            self._rl_cache.clear()
            ks = ["|".join(self._chave(x[c]) for c in cs) if isinstance(x, dict) else
                  "|".join(self._chave(x[i]) for i in ix) for x in buf]
            self._rl_lote, self._rl_pos = ks, {k: n for n, k in enumerate(ks)}
            self._rl_prefetch(ks)
        return pre

    def _x1_chaves(self, t, nomes, sel=None):
        """X-1: prefetch das chaves da própria linha (principal e `chave/destino` dos secundários) quando o de-para da
        tabela em curso está no banco (`_x1_depara`); None fora disso. Uma consulta por bloco, como os pais da D7."""
        p = self.__dict__.get("_x1_grande")
        if p is None or p["tabela"] != t or not p["chave"] or sel is not None:
            return None
        try:
            ix = [nomes.index(c) for c in p["chave"]]
        except ValueError:
            return None
        cs, sufs = p["chave"], [""] + ["/" + dt for dt in p["destinos"][1:]]

        def chaves(buf):
            ks = []
            for x in buf:
                ch = "|".join(self._chave(x[c]) for c in cs) if isinstance(x, dict) else \
                    "|".join(self._chave(x[i]) for i in ix)
                ks.extend(ch + s for s in sufs)
            return ks

        def pre(buf):
            self._x1_ult = (chaves, buf)  # o bloco em curso: o de-para que vai ao banco no meio dele o relê
            d = dict.get(self.existente, t) if isinstance(self.existente, dict) else None
            if isinstance(d, depara_bloco.DeParaBloco):
                d.prefetch(chaves(buf))
        return pre

    def _adiavel(self, p, adotar=False, somar=None):
        """A tabela pode ter linhas adiadas: destinos com `id` autoincremento, nenhum destino agrupado ou
        complementado, e nenhuma menção à própria tabela nas colunas (autorreferência fica linha a linha). Destino com
        `adotar:` só com `adotar=True` (carga-velocidade V1-a, a carga em `_tabela`; a divisão por faixa chama sem) e
        sem as opções de `_ADOTAR_FORA_DO_LOTE` nem coluna da adoção preenchida na gravação (`@id`): grava `_ad_lote`
        {destino: colunas da adoção}."""
        t, ops = p["tabela"], p.get("opcoes") or {}
        if adotar:
            self._ad_lote, self._ad_nulo, self._ad_grupo, self._ad_cabeca = {}, {}, set(), {}
        if somar is None:  # ESC-D2: só a chamada do começo da tabela (`_tabela`) marca; a divisão por faixa nunca
            somar = bool(self.__dict__.get("_adiavel_somar"))
        if os.environ.get("CONECTOR_SEM_LOTE") == "1":  # chave de segurança: volta à gravação linha a linha
            return False
        ad, nul, grp = {}, {}, set()
        d0 = p["destinos"][0]
        op0 = ops.get(d0) or {}
        fresco = not (op0.get("adotar") or op0.get("agrupar") or op0.get("complementa"))  # `@id`: sempre id novo
        # V8 (revisão, achado 1): as duas aberturas do V6B (cabeçalho agrupado secundário e `@id` novo no bloco) valem só
        # nas tabelas com equivalência lote x linha a linha provada (test_v6b_lote_matmed); as outras seguem como antes
        v6b = t in frozenset(x for x in os.environ.get("CONECTOR_V6B_TABELAS", "TBMATMED,FCREFUND").split(",") if x)
        fora = _fora_do_bloco(p)
        for dt in p["destinos"]:
            op = ops.get(dt) or {}
            if op.get("complementa") or op.get("adotar_implicito"):  # CPE-C6: a adoção da implícita é linha a linha
                return False
            if op.get("agrupar"):
                # V6B: cabeçalho de grupo secundário (sem `adotar_maior:` e afins): a linha que o cria ou adota segue
                # linha a linha, como antes (mesma ordem, mesmos ids); as outras do grupo, com o cabeçalho já resolvido
                # nesta execução (`_cab`), vão ao bloco (`_grupo_pronto`)
                if not v6b or not adotar or dt == d0 or fora or t in PROVISORIO or any(
                        op.get(o) for o in _ADOTAR_FORA_DO_LOTE if o != "agrupar"):
                    return False
                grp.add(dt)
            elif op.get("adotar"):
                # CPE-E2 (J-20): `ultima_vence:` pela chave da origem vai ao bloco na linha sem adoção possível
                # (`_ad_livre`): a linha criada no bloco não grava versão; a primeira colisão a reconstrói pelo
                # controle (J-16, `_versoes_legado`), com a ordem tirada da própria chave
                if not adotar or t in PROVISORIO or any(op.get(o) for o in _ADOTAR_FORA_DO_LOTE if o != "ultima_vence"
                                                        or not self._ultima_pela_chave(t, op)) or fora or any(
                        c["destino"] in op["adotar"] and c["coluna"].startswith(("@", "#item@"))
                        and not (v6b and c["coluna"] == "@id" and fresco and self._fk_para(dt, c["destino"], d0))
                        for c in p["colunas"][dt]):
                    # V6B: `@id` do principal criado na linha (id novo, maior que todos os já citados no destino:
                    # nenhuma linha do destino o cita) não impede o bloco; na linha ligada, o id do espelho é conferido
                    # antes (`_ligado_adiavel`)
                    return False
                ad[dt] = tuple(op["adotar"])
                nul[dt] = frozenset(op.get("adotar_nulo") or ())
            elif op.get("somar_chave") and dt == d0:
                # ESC-D: principal que soma na chave única (`somar_na_adocao:`): a linha cuja chave já está no destino
                # (ou no bloco) vai linha a linha e soma (`_somar_na_adocao`); as outras, ao bloco. Sem a adoção em
                # bloco (divisão por faixa) ou com a chave preenchida na gravação: tudo linha a linha
                # ESC-D2 (3): também no Sincronizar (`somar`, sem as adoções em bloco): só a parcela nova cuja chave
                # já está no destino vai linha a linha
                if not (adotar or somar) or t in PROVISORIO or fora or any(
                        c["destino"] in op["somar_chave"] and c["coluna"].startswith(("@", "#item@"))
                        for c in p["colunas"][dt]):
                    return False
                ad[dt] = tuple(op["somar_chave"])
                nul[dt] = frozenset()
            if dt not in self._autoinc:
                with self.cr.cursor() as c:
                    c.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()"
                              " AND TABLE_NAME=%s AND COLUMN_NAME='id' AND EXTRA LIKE '%%auto_increment%%'", (dt,))
                    self._autoinc[dt] = bool(c.fetchone()[0])
            if not self._autoinc[dt]:
                return False
        if re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(t), json.dumps(p["colunas"], default=str)):
            return False
        if adotar or ad:  # ESC-D2: `ad` sem `adotar` só tem o principal que soma (as adoções já saíram acima)
            self._ad_lote, self._ad_nulo, self._ad_grupo = ad, nul, grp
            # M2 (FCREFUND): o destino adotado que o cabeçalho agrupado cita por `@id:` (a fonte da edição) é cabeçalho
            # também: a 1ª linha do grupo o cria ou adota linha a linha; as outras o adotam no bloco (`_ad_livre`)
            self._ad_cabeca = {dt: {} for dt in ad if v6b and dt != d0 and any(
                c["coluna"] == "@id:" + dt for g in grp for c in p["colunas"][g])}
        return True

    def _ultima_pela_chave(self, t, op):
        """CPE-E2: `ultima_vence:` ordena pela chave da origem da tabela (coluna única da chave)."""
        return bool(op.get("ultima_vence")) and list((getattr(self, "chaves", None) or {}).get(t) or ()) == [op["ultima_vence"]]

    def _fk_para(self, dt, col, ref):
        """V6B: nenhuma linha de `dt` cita, em `col`, um id que `ref` ainda vá criar: o maior valor de `col` é menor que o
        próximo id de `ref` (o maior entre MAX(id)+1 e o AUTO_INCREMENT), conferido no começo da tabela. Daí em diante
        os ids novos de `ref` só crescem e `col` só recebe esses ids ou os do espelho (já existentes)."""
        with self.cr.cursor() as c:
            c.execute("SELECT (SELECT COALESCE(MAX(`%s`), 0) FROM `%s`) < GREATEST((SELECT COALESCE(MAX(id), 0) + 1 FROM"
                      " `%s`), COALESCE((SELECT AUTO_INCREMENT FROM information_schema.TABLES WHERE"
                      " TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%%s), 0))" % (col, dt, ref), (ref,))
            return bool(c.fetchone()[0])

    def _grupo_pronto(self, t):
        """V6B: sem cabeçalho agrupado no bloco, ou o do grupo da linha já gravado ou adotado nesta execução."""
        return not getattr(self, "_ad_grupo", None) or (self._grp is not None and (t, self._grp[0]) in self._cab)

    def _ligado_adiavel(self, t, p, dts, ligado, vals, campos):
        """V6B: a linha ligada ao espelho com secundários (item faturável do item) vai ao bloco quando nada nela
        conversa com o banco: linha nova, cabeçalho do grupo já resolvido, nenhum padrão do destino e nenhuma adoção
        possível (o `@id` é o item do espelho, conferido contra as chaves do destino e do bloco)."""
        if (self._atualizar is not None or getattr(self, "_desfeito", None) is not None or not self._grupo_pronto(t)
                or any(isinstance(x, _PADRAO) for dt in dts[1:] for _, cs in campos[dt] for x in cs)):
            return False
        sub = {}
        for dt in self._ad_lote:
            if dt not in vals:
                return False
            ids = [c["destino"] for c in p["colunas"][dt] if c["coluna"] == "@id"]
            if any(c["coluna"].startswith(("@id:", "#item@")) and c["destino"] in self._ad_lote[dt]
                   for c in p["colunas"][dt]):
                return False
            sub[dt] = [(suf, dict(v, **{k: ligado for k in ids})) for suf, v in vals[dt]]
        return self._cabe_no_bloco(p, dts[1:], vals) and self._ad_livre(sub)

    def _cabe_no_bloco(self, p, dts, vals):
        """V6B (causa da divergência lote x linha a linha no FCPARAM da l8_03): a recusa de CAMPO (1048 coluna NOT NULL
        com NULL, 1364 sem valor nem padrão, 1406 texto longo demais) acontece antes da gravação no MariaDB e não
        consome o autoincremento; na linha adiada o id já estava reservado, e as linhas seguintes do bloco ficavam com
        o id deslocado. A linha que certamente cairia numa delas segue linha a linha (mesmos ids e mesma recusa)."""
        meta = self.__dict__.setdefault("_meta_campos", {})
        for dt in dts:
            if dt not in meta:
                with self.cr.cursor() as c:
                    c.execute("SELECT COLUMN_NAME, IS_NULLABLE='NO' AND COLUMN_DEFAULT IS NULL AND EXTRA NOT LIKE"
                              " '%%auto_increment%%' AND EXTRA NOT LIKE '%%GENERATED%%', IS_NULLABLE='NO',"
                              " CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS WHERE"
                              " TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (dt,))
                    meta[dt] = [(n, bool(o), bool(nn), lim) for n, o, nn, lim in c.fetchall() if n != "criado_em"]
            tardias = {c["destino"] for c in p["colunas"][dt] if c["coluna"].startswith(("@", "#item@"))}
            for _, v in vals.get(dt) or ():
                for n, obrig, nn, lim in meta[dt]:
                    if n in tardias:
                        continue
                    x = v.get(n)
                    if x is None and (nn and n in v or obrig and n not in v):
                        return False
                    if lim is not None and isinstance(x, str) and len(x) > lim:
                        return False
                if not self._cabe_check(dt, v, tardias):
                    return False
        return True

    def _cabe_check(self, dt, v, tardias):
        """M2 (causa da divergência lote x linha a linha na FCREFUND): a recusa por CHECK (4025, `algum preço` sem preço)
        também é do servidor antes da gravação e não consome o autoincremento. A linha cuja CHECK do destino é
        certamente FALSE (avaliada em Python, lógica de três valores do SQL; senão no servidor, sem esvaziar o bloco)
        segue linha a linha. Coluna preenchida depois (`@id`) ou ausente com padrão: linha a linha, por segurança."""
        chk = self.__dict__.setdefault("_meta_check", {})
        if dt not in chk:
            with self.cr.cursor() as c:
                c.execute("SELECT CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS WHERE"
                          " CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME=%s ORDER BY CONSTRAINT_NAME", (dt,))
                cls = [x[0] for x in c.fetchall()]
                c.execute("SELECT COLUMN_NAME, COLUMN_DEFAULT FROM information_schema.COLUMNS WHERE"
                          " TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (dt,))
                nulo = {n: (z, _check_padrao(z)) for n, z in c.fetchall()}
            chk[dt] = ([(cl, _check_tokens(cl)) for cl in cls], nulo)
        cls, nulo = chk[dt]
        # D3: resultado por tupla de valores das colunas da CHECK; D5: indexada pelo texto da cláusula (a ordem do
        # information_schema não é garantida) e local ao processo (fora do estado: `_FORA`/`_NAO_ENVIA` do paralelo)
        memo = self.__dict__.setdefault("_memo_check", {})
        for cl, toks in cls:
            nomes = memo.get((dt, cl))
            if nomes is None:
                nomes = memo[(dt, cl)] = (tuple(sorted({x[1] for x in toks or () if x[0] in ("col", "json")}
                                                      if toks is not None else set(re.findall(r"`([^`]+)`", cl)))), {})
            nomes, vistos = nomes
            try:  # o tipo entra na chave (1 x '1' x True); o decimal pelo texto (1.50 x 1.5); a ausência também
                ch = (tuple(n in tardias for n in nomes),
                      tuple(_SEM_VALOR if n not in v else (type(v[n]), str(v[n]) if isinstance(v[n], decimal.Decimal)
                                                           else v[n]) for n in nomes))
                hash(ch)
            except TypeError:
                ch = None
            if ch is not None and ch in vistos:
                r, serv = vistos[ch]
                if serv:
                    self.cont["lote_check_no_servidor"] = self.cont.get("lote_check_no_servidor", 0) + 1
                if r is False:
                    return False
                continue
            r, serv = self._cabe_check_uma(cl, toks, nomes, v, tardias, nulo)
            if ch is not None and not (serv and _CHECK_VOLATIL.search(cl)) and not (serv and any(nulo.get(n, (None, None))[1] is _NAO_SEI
                                                    for n in nomes if n not in v and n not in tardias)):
                if len(vistos) >= 65536:  # teto de memória: recomeça (a tabela de valores de um bloco cabe folgada)
                    vistos.clear()
                vistos[ch] = (r, serv)
            if r is False:
                return False
        return True

    def _cabe_check_uma(self, cl, toks, nomes, v, tardias, nulo):
        """Uma CHECK do destino para os valores da linha: (False | outro, avaliada_no_servidor)."""
        vals = {}
        for n in nomes:
            if n in tardias:
                vals[n] = _NAO_NULO
            elif n in v:
                vals[n] = v[n]
            elif n in nulo:  # o padrão da coluna: o literal, ou a expressão avaliada no servidor (`_NAO_SEI`)
                vals[n] = nulo[n][1]
            else:
                return False, False
        r = _NAO_SEI
        if toks is not None:
            try:
                r = _check_avaliar(toks, vals)
            except _CheckOutro:
                r = _NAO_SEI
        if r is _NAO_SEI:
            if any(x is _NAO_NULO for x in vals.values()):
                return False, False
            self.cont["lote_check_no_servidor"] = self.cont.get("lote_check_no_servidor", 0) + 1
            args = []

            def troca(m):
                if vals[m.group(1)] is _NAO_SEI:
                    return "(%s)" % nulo[m.group(1)][0].replace("%", "%%")
                args.append(vals[m.group(1)])
                return "%s"
            sql = re.sub(r"`([^`]+)`", troca, cl.replace("%", "%%"))
            r = self._sem_esvaziar("SELECT (%s) IS NOT FALSE" % sql, args)[0][0]
            r = None if r else False
            return r, True
        return r, False

    def _ad_completa(self, dt, v, cols):
        """A linha tem a chave de adoção inteira: toda coluna preenchida, menos as de `adotar_nulo:` (G1), que casam
        também NULA com NULA."""
        nul = (getattr(self, "_ad_nulo", None) or {}).get(dt) or ()
        return all(v.get(a) is not None or a in nul for a in cols)

    def _ad_carregar(self):
        """V1-a: as chaves de adoção (normalizadas) de todo o destino, numa consulta por destino no começo da tabela
        (bloco vazio). Daí em diante toda inserção no destino passa por `_inserir`, que acrescenta a chave dela; as
        ondas não juntam duas tabelas que gravam o mesmo destino, e os UPDATE da tabela (só a mescla, que preenche
        coluna vazia da linha que já casou) não mudam a chave."""
        self._ad_chaves = {}
        for dt, cols in self._ad_lote.items():
            # CPE-E2: cursor sem buffer (as tuplas do driver não ficam todas na memória ao mesmo tempo)
            with (self.cr.cursor(pymysql.cursors.SSCursor) if isinstance(self.cr, getattr(getattr(
                    pymysql, "connections", None), "Connection", ())) else self.cr.cursor()) as c:
                nul = (getattr(self, "_ad_nulo", None) or {}).get(dt) or ()
                c.execute("SELECT %s FROM `%s` WHERE %s" % (", ".join("`%s`" % a for a in cols), dt, " AND ".join(
                    ["`%s` IS NOT NULL" % a for a in cols if a not in nul] or ["1"])))
                lote = c.fetchmany(_AD_COMPACTO)
                ks = {_chave_adocao(r) for r in lote}
                if len(lote) < _AD_COMPACTO:  # revisão CPE-E3: pelas LINHAS lidas (o conjunto já não tem as repetidas)
                    self._ad_chaves[dt] = ks
                    continue
                # CPE-E2: destino grande (horário de administração no Sincronizar): o resto lido em blocos, compacto
                nulo, hs = None in ks, [hash(k) for k in ks if k is not None]
                del ks, lote
                while True:
                    bloco = c.fetchmany(50000)
                    if not bloco:
                        break
                    for r in bloco:
                        k = _chave_adocao(r)
                        if k is None:
                            nulo = True
                        else:
                            hs.append(hash(k))
                self._ad_chaves[dt] = _ChavesAdocao(hs, nulo)

    def _ad_livre(self, vals):
        """V1-a: nenhuma adoção possível na linha (chave fora do destino e não repetida entre os itens dela): pode ir
        ao bloco. Senão vai linha a linha, e o banco decide a adoção como antes. M2: a adoção do cabeçalho
        (`_ad_cabeca`) já resolvido nesta execução, com a mescla nula, vai ao bloco."""
        cab = getattr(self, "_ad_cabeca", None) or {}
        for dt, cols in self._ad_lote.items():
            ja, vis = self._ad_chaves.get(dt), set()
            if ja is None or None in ja:  # revisão W1: linha do destino sem chave segura: tudo linha a linha
                return False
            for _, v in vals.get(dt) or ():
                if self._ad_completa(dt, v, cols):
                    k = _chave_adocao([v[a] for a in cols])
                    if k is not None and k in ja and k not in vis and dt in cab and k in cab[dt] \
                            and self._mescla_nula(dt, cab[dt][k], v):
                        vis.add(k)
                        continue
                    if k is None or k in ja or k in vis:
                        return False
                    vis.add(k)
        return True

    def _mescla_nula(self, dt, rid, v):
        """M2: a adoção do cabeçalho `rid` não mudaria nada (`_mesclar`): toda coluna preenchida da linha já está igual
        e preenchida no destino (sem UPDATE, sem conflito). Lido sem esvaziar: o cabeçalho foi gravado linha a linha."""
        cols = tuple(sorted(k for k in v if k not in ("id", "origem") and v[k] is not None))
        if not cols:
            return True
        cache = self.__dict__.setdefault("_lido_cab", {})
        x = cache.get((dt, rid), {}).get(cols)
        if x is None:
            x = tuple(self._sem_esvaziar("SELECT %s FROM `%s` WHERE id=%%s" % (
                ", ".join("`%s`" % c for c in cols), dt), (rid,))[0])
            cache.setdefault((dt, rid), {})[cols] = x
        return all(a is not None and not (isinstance(a, str) and not a.strip()) and canon(a) == canon(v[c])
                   for c, a in zip(cols, x))

    def _inserir(self, tabela, valores):
        if tabela in ("item_referencia_matmed", "preco_referencia_matmed"):
            self._esp_inval(tabela, valores)
        ach = getattr(self, "_ad_chaves", None)
        if ach and tabela in ach:  # V1-a: a chave de adoção da linha nova (no bloco ou linha a linha)
            cols = self._ad_lote[tabela]
            if self._ad_completa(tabela, valores, cols):
                ach[tabela].add(_chave_adocao([valores[a] for a in cols]))
        if self._faixa_lim is not None and tabela in self._faixa_dts and valores.get("id") is None:
            # tabela dividida por faixa: o id vem do bloco reservado a este gravador pelo coordenador (sem colisão
            # com os outros gravadores do mesmo destino; o MAX+1 não vale com dois gravadores no destino)
            valores = dict(valores, id=self._reservar(tabela))
            if not self._adiando:
                if self._fila:
                    self._esvaziar()
                super()._inserir(tabela, valores)
                return valores["id"]
        if not self._adiando:
            if self._fila:
                self._esvaziar()
            self._prox_id.pop(tabela, None)  # o autoincremento andou fora da reserva
            return super()._inserir(tabela, valores)
        if valores.get("id") is not None:
            rid = valores["id"]
        else:
            if tabela not in self._prox_id:  # sem conversa pelo _c: a reserva não esvazia o bloco
                with self.cr.cursor() as c:
                    # carga-velocidade V1-a: o maior entre MAX(id)+1 e o AUTO_INCREMENT do destino. A linha refeita
                    # linha a linha que a restrição recusou consome o autoincremento (como sem o bloco): o id seguinte
                    # do bloco é o mesmo da gravação linha a linha (antes, MAX+1 reaproveitava o id consumido)
                    c.execute("SELECT GREATEST(COALESCE(MAX(id), 0) + 1, COALESCE((SELECT AUTO_INCREMENT FROM"
                              " information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%%s), 0))"
                              " FROM `%s`" % tabela, (tabela,))
                    self._prox_id[tabela] = int(c.fetchone()[0])
            rid = self._prox_id[tabela]
            valores = dict(valores, id=rid)
        self._prox_id[tabela] = max(self._prox_id.get(tabela, 0), rid + 1)
        cols = tuple(c for c in valores if c != "criado_em")
        com_data = valores.get("criado_em") is not None
        args = [valores[k] for k in cols] + ([valores["criado_em"]] if com_data else [])
        self._fila[-1]["ins"].append((tabela, cols + ("criado_em",), com_data, args))
        return rid

    def _registrar(self, tab, chave, entidade, id_destino, h, hd=None, recusa=None):
        if not self._adiando:
            return super()._registrar(tab, chave, entidade, id_destino, h, hd, recusa)
        regra, grav = recusa or (None, None)
        self._fila[-1]["reg"].append((tab, chave, entidade, id_destino, h, hd, regra, grav, self.img))
        t = tabela(self.existente, tab, DePara)
        self._diario.append((tab, chave, t.get(chave)))
        t[chave] = (id_destino, h, hd, regra, grav)

    def _linha_adiada(self, tab, chave, entidade, h, fazer):
        rec = {"linha": (tab, chave, entidade, h), "ins": [], "reg": [], "origem": [], "adiadas": None,
               "seq": len(self._fila),
               "ini": (len(self._diario), len(self.pend), len(self._buf)), "cont": dict(self.cont)}
        self._fila.append(rec)
        self._adiando = True
        try:
            ids = fazer()
        except BaseException:
            if self._fila and self._fila[-1] is rec:  # S14-F: nunca outra linha nem IndexError por cima do erro
                self._fila.pop()
            raise
        finally:
            self._adiando = False
        rec["fim"] = (len(self._diario), len(self.pend), len(self._buf))
        rec["dcont"] = {k: x - rec["cont"].get(k, 0) for k, x in self.cont.items()
                        if isinstance(x, int) and x != rec["cont"].get(k, 0)}
        del rec["cont"]
        return ids

    def _sql_lote(self, c, cab, tupla, fim, linhas):
        """INSERT de várias linhas em pedaços (até LOTE_SQL_LINHAS linhas e cerca de LOTE_SQL_BYTES)."""
        i = 0
        while i < len(linhas):
            j, tam = i, 0
            while j < len(linhas) and j - i < self.LOTE_SQL_LINHAS and (j == i or tam < self.LOTE_SQL_BYTES):
                tam += sum(len(x) for x in linhas[j] if isinstance(x, (bytes, str)))
                j += 1
            c.execute(cab + ",".join([tupla] * (j - i)) + fim, [x for a in linhas[i:j] for x in a])
            if j - i > 1 and getattr(getattr(c, "_result", None), "warning_count", 0):
                # no INSERT de várias linhas o MariaDB troca NULL em coluna NOT NULL pelo padrão implícito, com aviso
                # (linha a linha é o erro 1048): todo aviso desfaz o lote, que é refeito até a linha sozinha
                raise _AvisoNoLote()
            i = j

    def _sql_reg(self):
        cab = ("INSERT INTO %s.conector_origem (tabela_origem, chave_original, entidade_destino, id_destino,"
               " hash_linha, hash_destino, regra_recusa, gravidade_recusa, imagem_id, criado_em) VALUES " % self.ctl)
        fim = (" ON DUPLICATE KEY UPDATE entidade_destino=VALUES(entidade_destino), id_destino=VALUES(id_destino),"
               " hash_linha=VALUES(hash_linha),"
               " hash_destino=VALUES(hash_destino), regra_recusa=VALUES(regra_recusa),"
               " gravidade_recusa=VALUES(gravidade_recusa), imagem_id=VALUES(imagem_id), alterado_em=%s,"
               " versao=versao+1" % AGORA)
        return cab, "(%%s,%%s,%%s,%%s,%%s,%%s,%%s,%%s,%%s,%s)" % AGORA, fim

    @staticmethod
    def _sql_ins(tabela, cols, com_data):
        return ("INSERT INTO `%s` (%s) VALUES " % (tabela, ", ".join("`%s`" % x for x in cols)),
                "(%s)" % ", ".join(["%s"] * (len(cols) - 1) + ["%s" if com_data else AGORA]), "")

    def _gravar_recs(self, c, recs, ordem, falhas, nivel):
        """Grava as linhas adiadas `recs` sob um SAVEPOINT; restrição do destino: desfaz e divide ao meio, até chegar
        a pedaços pequenos refeitos linha a linha (cada linha sob o SAVEPOINT dela, como na gravação sem bloco)."""
        grupos = {}
        for rec in recs:
            for tabela, cols, com_data, args in rec["ins"]:
                grupos.setdefault((tabela, cols, com_data), []).append(args)
        c.execute("SAVEPOINT bloco_conector_%d" % nivel)
        try:
            for (tabela, cols, com_data) in sorted(grupos, key=lambda k: ordem[k[0]]):
                self._sql_lote(c, *self._sql_ins(tabela, cols, com_data), grupos[(tabela, cols, com_data)])
            self._rl_executar(c, recs, True)  # ESC-C: regravação em bloco, depois o relido e o controle
            self._rl_reler(c, recs)
            reg = [a for rec in recs for a in rec["reg"]]
            if reg:
                self._sql_lote(c, *self._sql_reg(), reg)
            if nivel == 0:
                self.cont["blocos_gravados"] = self.cont.get("blocos_gravados", 0) + 1
            return
        except (pymysql.err.MySQLError, _AvisoNoLote) as e:
            if not isinstance(e, _AvisoNoLote) and not (e.args and e.args[0] in carga.ERROS_LINHA):
                raise
            c.execute("ROLLBACK TO SAVEPOINT bloco_conector_%d" % nivel)
        if nivel == 0:
            self.cont["blocos_refeitos"] = self.cont.get("blocos_refeitos", 0) + 1
        if len(recs) > 16:
            meio = len(recs) // 2
            self._gravar_recs(c, recs[:meio], ordem, falhas, nivel + 1)
            self._gravar_recs(c, recs[meio:], ordem, falhas, nivel + 1)
            return
        sreg = self._sql_reg()
        for rec in recs:  # linha a linha, como na gravação sem bloco
            c.execute("SAVEPOINT linha_conector")
            i = 0
            try:
                for i, (tabela, cols, com_data, args) in enumerate(rec["ins"]):
                    cab, tupla, fim = self._sql_ins(tabela, cols, com_data)
                    c.execute(cab + tupla, args)
                i = len(rec["ins"])
                self._rl_executar(c, [rec], False)
                self._rl_reler(c, [rec])
                if rec["reg"]:
                    self._sql_lote(c, *sreg, rec["reg"])
            except pymysql.err.MySQLError as e:
                cod = e.args[0] if e.args and isinstance(e.args[0], int) else None
                if cod not in carga.ERROS_LINHA:
                    raise
                c.execute("ROLLBACK TO SAVEPOINT linha_conector")
                rec["falhou_em"] = i
                falhas.append((rec, cod, rec["seq"], carga.detalhe_erro(e)))

    def _esvaziar(self):
        """Grava o bloco adiado (`_gravar_recs`) e desfaz na memória só as linhas recusadas pela restrição do destino,
        que ficam recusadas com `restricao_destino_<código>` como na gravação linha a linha."""
        if not self._fila or self._esvaziando:
            return
        self._esvaziando = True
        try:
            fila, self._fila = self._fila, []
            # S14-F (queda do Sincronizar na GECTRVMM, exec 108): a consulta no meio da linha adiada (`_c`, ex.: as
            # outras parcelas do registro pelo controle, `_parcelas_outras`) grava só as linhas ANTERIORES do bloco; a
            # linha em montagem (a última da fila, `_adiando`) fica na fila, com os índices de memória corrigidos
            corrente = fila.pop() if self._adiando and fila else None
            ordem = {}  # destinos na ordem da primeira inserção (pai antes do filho dentro da linha)
            for rec in fila:
                for tabela, _, _, _ in rec["ins"]:
                    ordem.setdefault(tabela, len(ordem))
            falhas, desfeitos = [], set()
            with self.cr.cursor() as c:
                self._gravar_recs(c, fila, ordem, falhas, 0)
            falhas.sort(key=lambda x: x[2])
            for rec, _, _, _ in reversed(falhas):  # desfaz a memória da linha; do fim para o começo, os índices valem
                (d0, p0, b0), (d1, p1, b1) = rec["ini"], rec["fim"]
                for t, k, ant in reversed(self._diario[d0:d1]):
                    if ant is None:
                        self.existente[t].pop(k, None)
                    else:
                        self.existente[t][k] = ant
                del self._diario[d0:d1], self.pend[p0:p1], self._buf[b0:b1]
                for k, x in rec["dcont"].items():
                    self.cont[k] -= x
                for ent, k in rec["origem"]:
                    self.origem.get(ent, {}).pop(k, None)
                n_us = sum(1 for x in rec.get("upd") or () if x[0] == "us")
                if n_us:  # ESC-C: a reaplicação do secundário que não ficou no banco (como `_linha_nova`)
                    self.sinc_res["atualizadas"] -= n_us
                if rec["adiadas"]:
                    del self.adiadas[rec["adiadas"][0]:rec["adiadas"][1]]
                desfeitos.update((tb, a[cols.index("id")]) for tb, cols, _, a in rec["ins"][rec["falhou_em"]:])
                if corrente is not None:  # a memória desfeita estava antes da linha em montagem: os índices dela andam
                    di, pi, bi = corrente["ini"]
                    corrente["ini"] = (di - (d1 - d0), pi - (p1 - p0), bi - (b1 - b0))
                    for k, x in rec["dcont"].items():  # o contador desfeito não entra na conta da linha em montagem
                        corrente["cont"][k] = corrente["cont"].get(k, 0) - x
            if desfeitos:  # filho -> pai como linha a linha: só fica o que chegou ao banco
                for (dt, _, _), lst in self._filho_pai.items():
                    lst[:] = [x for x in lst if (dt, x[0]) not in desfeitos]
            # S14-F: a recusa das linhas anteriores é gravada como fora do bloco (`_registrar` direto, nunca na fila da
            # linha em montagem); a memória dela vai para ANTES da linha em montagem, e os contadores ficam fora dela
            marca = (len(self._diario), len(self.pend), len(self._buf), dict(self.cont))
            self._adiando = False
            try:
                for rec, cod, _, det in falhas:
                    tab, chave, entidade, h = rec["linha"]
                    self.cont["recusas_por_restricao"] += 1
                    self._recusar(tab, chave, entidade, h, "restricao_destino_%d" % cod, "critica", det)
                    if rec.get("ao_falhar"):  # ESC-C: regravação recusada: a linha antiga fica, como na linha a linha
                        rec["ao_falhar"]()
                        continue
                    self.prop.registrar(tab, chave, self.existente[tab][chave][3] or "recusada", "critica")
            finally:
                self._adiando = corrente is not None
            if corrente is not None:
                ini = list(corrente["ini"])
                for j, lst in enumerate((self._diario, self.pend, self._buf)):
                    novos = lst[marca[j]:]
                    del lst[marca[j]:]
                    lst[ini[j]:ini[j]] = novos
                    ini[j] += len(novos)
                corrente["ini"] = tuple(ini)
                for k, x in self.cont.items():
                    if isinstance(x, int) and x != marca[3].get(k, 0):
                        corrente["cont"][k] = corrente["cont"].get(k, 0) + x - marca[3].get(k, 0)
            if corrente is None:
                self._prox_id = {}
            else:  # os ids já reservados pela linha em montagem seguem reservados (o MAX+1 do banco não os vê)
                minhas = {x[0] for x in corrente["ins"]}
                self._prox_id = {tb: n for tb, n in self._prox_id.items() if tb in minhas}
                corrente["seq"] = 0
                self._fila = [corrente]
        finally:
            self._esvaziando = False

    def _adocao_presumida(self, p, vals, campos=None, pend=None):
        """ADR 0007 (18 e 20): valor presumido nunca é chave de identidade. No destino de adoção marcado `identidade`
        (a chave identifica uma pessoa), a linha cuja chave tem coluna presumida (`=~x`) e que ADOTARIA uma linha já
        gravada não funde as duas pessoas por um dado inventado: recusas-fase3, o valor presumido é RETIRADO (a coluna
        fica NULL, só no migrado) e a linha própria é gravada com a pendência média `valor_presumido_retirado` (sem
        valor); sem colisão, grava a linha própria com o presumido. Cadastro de configuração (tipo, plano) adota
        normalmente. Devolve sempre None (nenhuma recusa)."""
        pres = getattr(self, "_presumidas", set())
        for dt, itens in (vals or {}).items():
            op = (p.get("opcoes") or {}).get(dt) or {}
            ad = op.get("adotar") or ()
            if not ad or not op.get("identidade") or not any((dt, a) in pres for a in ad):
                continue
            for j, (_, v) in enumerate(itens):
                if all(v.get(a) is not None for a in ad) and self._todas(
                        "SELECT id FROM `%s` WHERE %s LIMIT 1" % (dt, " AND ".join("`%s`=%%s" % a for a in ad)),
                        tuple(v[a] for a in ad)):
                    for a in ad:
                        if (dt, a) not in pres:
                            continue
                        v[a] = None
                        pres.discard((dt, a))
                        if campos and dt in campos and j < len(campos[dt]):
                            nomes, cs = campos[dt][j]
                            if a in nomes and isinstance(cs, list):
                                cs[nomes.index(a)] = None
                    if pend is not None:
                        if ("valor_presumido", "baixa") in pend:
                            pend.remove(("valor_presumido", "baixa"))
                        pend.append(("valor_presumido_retirado", "media"))
        return None

    def _sem_esvaziar(self, sql, args=()):
        """V6B: leitura de linha que já estava no banco antes do bloco aberto (o bloco só INSERE linhas novas)."""
        with self.cr.cursor() as c:
            c.execute(sql, args)
            return c.fetchall()

    def _lido_cabecalho(self, dt, rid, nomes, maiores):
        """carga-velocidade V6: o cabeçalho agrupado relido para o resumo da linha, uma vez por cabeçalho e colunas na
        tabela (antes, uma ida por linha do grupo). Só o UPDATE do `adotar_maior:` (sem cache), a mescla e o
        Sincronizar mudam o cabeçalho, e descartam o relido; `CONECTOR_SEM_LOTE=1` desliga (caminho antigo)."""
        if not nomes:
            return []
        cache = self.__dict__.setdefault("_lido_cab", {})
        if maiores or os.environ.get("CONECTOR_SEM_LOTE") == "1":
            cache.pop((dt, rid), None)
        else:
            x = cache.get((dt, rid), {}).get(tuple(nomes))
            if x is not None:
                return list(x)
        # V6B: dentro da linha adiada, o cabeçalho (gravado antes, fora do bloco, que só tem INSERT) é lido sem esvaziar
        ler = self._sem_esvaziar if getattr(self, "_adiando", False) else self._todas
        lido = list(ler("SELECT %s FROM `%s` WHERE id=%%s" % (", ".join("`%s`" % c for c in nomes), dt), (rid,))[0])
        if not maiores:
            cache.setdefault((dt, rid), {})[tuple(nomes)] = tuple(lido)
        return lido

    def _gravar_ou_adotar(self, dt, v, adotar, complementa=False, maior=(), ativo=(), fixas=(), nulo=(), ultima=None,
                         ordem_col=None, implicito=()):
        """(id, adotado): com `adotar`, a linha do destino que já tem as mesmas colunas (uma só) é adotada; com
        `complementa`, a linha do pai (`id` resolvido pela referência) recebe as colunas por UPDATE. `fixas`:
        (destino, coluna) de constante ou presumida da declaração, fora da mescla da adoção (não é valor da origem)."""
        if complementa:
            rid = v["id"]
            cols = [c for c in v if c != "id"]
            if cols:
                with self._c() as c:
                    c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join("`%s`=%%s" % x for x in cols)),
                              [v[x] for x in cols] + [rid])
            return rid, False
        if ativo and all(v.get(a) is not None for a in ativo):
            # `adotar_ativo:` o ATIVO de menor id com estas colunas (o mesmo critério do produto) vence a adoção pelo
            # código: a configuração do cliente não é duplicada nem mesclada
            ids = self._todas("SELECT id FROM `%s` WHERE %s AND ativo ORDER BY id LIMIT 1" % (
                dt, " AND ".join("`%s`=%%s" % a for a in ativo)), tuple(v[a] for a in ativo))
            if ids:
                return ids[0][0], True
            if v.get("ativo") is not None and not v["ativo"] and adotar and any(
                    v.get(a) is None and a not in nulo for a in adotar):
                # S14-B1 (decisão N?, GETABVIA: a via INATIVA sem código, com a gêmea de mesma descrição também
                # inativa): a linha inativa que não tem a própria chave de adoção (gravaria NULL na chave: 1048) adota
                # a ÚNICA linha com as mesmas colunas, mesmo inativa (redundante provado por elas); duas ou mais:
                # ambíguo, segue para a gravação (recusa visível). A linha ativa nunca adota a inativa
                ids = self._todas("SELECT id FROM `%s` WHERE %s ORDER BY id LIMIT 2" % (
                    dt, " AND ".join("`%s`=%%s" % a for a in ativo)), tuple(v[a] for a in ativo))
                if len(ids) == 1:
                    return ids[0][0], True
        if adotar and all(v.get(a) is not None or a in nulo for a in adotar):
            rl = self.__dict__.get("_rl_rid")
            if rl is not None and ultima is not None and getattr(self, "_adiando", False):
                # ESC-C: regravação em bloco (`_rl_decidir` provou, pela consulta em lote, o mesmo caminho da linha a
                # linha: um só registro com a chave, criado pela migração, só esta versão registrada, sem histórico)
                self._rl_rid = None
                self._ultima_vence_lote(dt, rl, v, adotar, fixas, ultima)
                return rl, True
            cab = (getattr(self, "_ad_cabeca", None) or {}).get(dt)
            if getattr(self, "_adiando", False) and dt in (getattr(self, "_ad_chaves", None) or {}):
                # V1-a: linha adiada só quando `_ad_livre` provou que nenhuma linha do destino casa: cria, sem SELECT
                k = _chave_adocao([v[a] for a in adotar])
                if cab is not None and k in cab:  # M2: o cabeçalho desta execução, mescla nula provada (`_ad_livre`)
                    return cab[k], True
                if k is None or k in self._ad_chaves[dt] or None in self._ad_chaves[dt]:
                    raise ErroCarga("adoção em bloco com chave já presente em %s" % dt)
                return self._inserir(dt, v), False
            # G1: coluna de `adotar_nulo:` compara com `<=>` (NULA casa com NULA, como a chave única que a trata)
            ids = self._todas("SELECT id FROM `%s` WHERE %s LIMIT %d" % (dt, " AND ".join(
                "`%s`%s%%s" % (a, "<=>" if a in nulo else "=") for a in adotar), 50 if ultima is not None else 2),
                tuple(v.get(a) for a in adotar))
            if ultima is not None and ids:
                # revisão CPE-E3 (J-20): o registro gravado por linha barrada (componente NULL por pendência) nunca é
                # adotado, em qualquer ordem de leitura (simétrico de `_adocao_barrada`)
                ids = self._sem_barradas(dt, ids)
            if cab is not None and len(ids) <= 1:
                # M2: o cabeçalho resolvido por esta linha (adotado o único, ou criado sem outro com a chave), valendo
                # para as outras linhas do grupo só com a linha gravada (`_cab_novo`, aplicado como o `_cab`)
                k = _chave_adocao([v[a] for a in adotar])
                if k is not None:
                    self.__dict__.setdefault("_cab_novo", []).append((dt, k, ids[0][0] if ids else None))
            if len(ids) == 1 and ultima is not None and sincronizar_mod.criado_pelo_conector(self, dt, ids[0][0]):
                self._ultima_vence(dt, ids[0][0], v, adotar, fixas, ultima, ordem_col=ordem_col)
                return ids[0][0], True
            if len(ids) == 1:
                maiores = [m for m in maior if v.get(m) is not None]
                if maiores:  # rodada 6: `adotar_maior:` o contador adotado fica com o MAIOR (nunca recua)
                    with self._c() as c:
                        c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join(
                            "`%s`=GREATEST(COALESCE(`%s`, %%s), %%s)" % (m, m) for m in maiores)),
                            [x for m in maiores for x in (v[m], v[m])] + [ids[0][0]])
                self._mesclar(dt, ids[0][0], {k: x for k, x in v.items() if k not in maiores and (dt, k) not in fixas})
                return ids[0][0], True
        if implicito and all(v.get(a) is not None for a in implicito):
            rid = self._adotar_implicita(dt, v, implicito)
            if rid is not None:
                return rid, True
        rid = self._inserir(dt, v)
        if ultima is not None:  # J-14: a versão que cria o registro é a vigente até chegar outra mais recente
            self._ultima_vence(dt, rid, v, adotar, fixas, ultima, criada=True)
        novo = self.__dict__.get("_cab_novo")
        if novo and novo[-1][0] == dt and novo[-1][2] is None:
            novo[-1] = (dt, novo[-1][1], rid)
        return rid, False

    def _adotar_implicita(self, dt, v, chaves):
        """CPE-C6 (`adotar_implicito:<c1>,<c2>`): a linha do destino com a mesma chave única que o conector criou como
        IMPLÍCITA (`origem` = 'migracao' e nenhuma chave desta tabela da origem ligada a ela no controle; ex.: a sala do
        ato ausente do cadastro, inativa e com descrição presumida) é adotada pelo cadastro, que a SUBSTITUI: as colunas
        da linha recebem as do cadastro e as que o cadastro não traz voltam ao padrão da coluna (a situação `inativa` e
        a descrição presumida saem). Sem ela (nenhuma, várias, do produto ou já do cadastro): None (insere, como antes)."""
        ids = self._todas("SELECT id FROM `%s` WHERE %s LIMIT 2" % (dt, " AND ".join("`%s`=%%s" % a for a in chaves)),
                          tuple(v[a] for a in chaves))
        if len(ids) != 1 or not sincronizar_mod.criado_pelo_conector(self, dt, ids[0][0]):
            return None
        rid = ids[0][0]
        t = (self._linha or ("", ""))[0]
        if self._todas("SELECT 1 FROM %s.conector_origem WHERE entidade_destino=%%s AND id_destino=%%s"
                       " AND tabela_origem=%%s LIMIT 1" % self.ctl, (dt, rid, t)):
            return None  # a linha já é do próprio cadastro: a chave repetida segue o caminho de antes
        info = self._info(dt)
        sistema = {"id", "origem", "criado_em", "criado_por", "alterado_em", "alterado_por", "versao", "excluido_em",
                   "excluido_por"}
        cols = [k for k in v if k not in ("id", "origem")]
        # padrão da coluna: a que tem DEFAULT (`info[c][3]`) ou aceita nulo (`info[c][0]`)
        padrao = [k for k in info if k not in sistema and k not in v and (info[k][0] or info[k][3])]
        self.__dict__.get("_lido_cab", {}).pop((dt, rid), None)
        with self._c() as c:
            c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join(
                ["`%s`=%%s" % k for k in cols] + ["`%s`=DEFAULT(`%s`)" % (k, k) for k in padrao])),
                [v[k] for k in cols] + [rid])
        self.cont["implicitas_adotadas"] = self.cont.get("implicitas_adotadas", 0) + 1
        return rid

    _BARRADA = "~barrada"  # revisão CPE-E3: marca em versao_mescla_migracao.ordem do registro de linha barrada

    def _marcar_barrada(self, dt, rid):
        """J-20 (revisão CPE-E3): o registro gravado pela linha barrada (`_adocao_barrada`) fica marcado: nenhuma outra
        linha o adota depois (a linha barrada nunca vai ao bloco)."""
        if rid is None:
            return
        t, chave = self._linha or ("", "")
        self._garantir("versao_mescla_migracao", continuidade.DDL_VERSAO_MESCLA)
        with self._c() as c:
            c.execute("INSERT INTO versao_mescla_migracao (tabela_destino, registro_id, tabela_origem, chave_origem,"
                      " ordem, preenchidas, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,NULL,%s)" % AGORA,
                      (dt, rid, t, str(chave), self._BARRADA))

    def _sem_barradas(self, dt, ids):
        """Os ids casados pela adoção, sem os registros de linha barrada (`_marcar_barrada`)."""
        self._garantir("versao_mescla_migracao", continuidade.DDL_VERSAO_MESCLA)
        ids = [r for r in ids]
        marc = {x for (x,) in self._todas(
            "SELECT registro_id FROM versao_mescla_migracao WHERE tabela_destino=%%s AND ordem=%%s AND registro_id IN"
            " (%s)" % ",".join(["%s"] * len(ids)), tuple([dt, self._BARRADA] + [r[0] for r in ids]))}
        return [r for r in ids if r[0] not in marc]

    def _versoes_legado(self, dt, rid, t, chave, cols, ordem_col):
        """J-16: as versões de um registro anterior à J-14 (as outras chaves de `t` gravadas nele, pelo controle), com a
        ordem pela data da origem; a mais nova leva as colunas preenchidas do registro (o vigente), as outras NULL
        (colunas desconhecidas). Gravadas em `versao_mescla_migracao` (a próxima vez já não é legado)."""
        if not ordem_col:
            return []
        ks = sorted({str(k) for (k,) in self._todas(
            "SELECT chave_original FROM %s.conector_origem WHERE entidade_destino=%%s AND id_destino=%%s"
            " AND tabela_origem=%%s AND excluido_em IS NULL" % self.ctl, (dt, rid, t))} - {chave}, key=_ord_chave)
        # revisão CPE-E3: sem a chave excluída da origem (exclusão lógica do Sincronizar), também no caminho pela chave
        if not ks:
            return []
        if list((getattr(self, "chaves", None) or {}).get(t) or ()) == [ordem_col]:
            # CPE-E2: ordem pela própria chave (`ultima_vence:ID`): sem ler a coluna da tabela inteira na origem (6,28 M
            # linhas no horário de administração); a chave numérica ordena como o valor lido da linha
            datas = {k: int(k) if k.isdigit() else k for k in ks}
        else:
            datas = self._coluna_pai(t, ordem_col)
        vers = [[t, k, _ordem_versao(datas[k], k), None] for k in ks if k in datas]  # sem a linha na origem: fora
        if not vers:
            return []
        atual = self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (", ".join("`%s`" % k for k in cols), dt), (rid,)) \
            if cols else [()]
        max(vers, key=lambda x: x[2])[3] = [k for k, x in zip(cols, atual[0] if atual else ())
                                            if x is not None and not (isinstance(x, str) and not x.strip())]
        with self._c() as c:
            for a, b, o, pr in vers:
                c.execute("INSERT INTO versao_mescla_migracao (tabela_destino, registro_id, tabela_origem, chave_origem,"
                          " ordem, preenchidas, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%s)" % AGORA,
                          (dt, rid, a, b, o, None if pr is None else ",".join(pr)))
        return [tuple(x) for x in vers]

    # ----- rodada 5: continuidade (ADR 0006 e 0007) -----
    def _garantir(self, nome, ddl):
        if nome not in self._criadas:
            with self._c() as c:
                c.execute(ddl)
            self._criadas.add(nome)

    def _ultima_vence(self, dt, rid, v, adotar, fixas, ordem, criada=False, ordem_col=None):
        """J-14 (decisão 128, `ultima_vence:`): o registro adotado por várias versões da origem fica com a MAIS RECENTE
        (`ordem`, `_ordem_versao`), inteira, inclusive as colunas vazias dela; nenhuma versão anterior completa coluna.
        As versões substituídas ficam em `historico_mescla_migracao`: invariante (independente da ordem de leitura e da
        divisão em faixas) = toda coluna preenchida de uma versão não vigente que difere da vigente tem a sua linha no
        histórico, e só essas. `versao_mescla_migracao` guarda a ordem e as colunas preenchidas de cada versão (sem
        valores). Pendência `mescla_conflito_origem_guardada` na versão que passa a ter valor guardado.
        J-16: o histórico legado (de antes das versões registradas) nunca é apagado: só o das versões registradas é
        refeito. Registro anterior à J-14 (nenhuma versão registrada) tocado pela primeira vez (diferencial/Sincronizar
        que relê uma versão só): as outras versões do registro (`conector_origem`) são registradas com a ordem da
        origem (`ordem_col`), e a relida só vence se for mais nova que a mais nova delas; a mais nova fica com as colunas
        que o registro tem preenchidas (o vigente, guardado no histórico se a relida vencer), as demais com as colunas
        desconhecidas (NULL: nada delas é refeito)."""
        self.__dict__.get("_lido_cab", {}).pop((dt, rid), None)
        t, chave = self._linha or ("", "")
        chave = str(chave)
        cols = sorted(k for k in v if k not in ("id", "origem") and k not in (adotar or ()) and (dt, k) not in fixas)
        cheias = [k for k in cols if v[k] is not None and not (isinstance(v[k], str) and not v[k].strip())]
        self._garantir("versao_mescla_migracao", continuidade.DDL_VERSAO_MESCLA)
        self._garantir("historico_mescla_migracao", continuidade.DDL_MESCLA)
        regs = self._todas("SELECT tabela_origem, chave_origem, ordem, preenchidas FROM versao_mescla_migracao"
                           " WHERE tabela_destino=%s AND registro_id=%s", (dt, rid))
        legado = not criada and not regs  # J-16: registro anterior à J-14, tocado pela primeira vez
        outras = [(a, str(b), o, None if pr is None else [x for x in pr.split(",") if x]) for a, b, o, pr in regs
                  if (a, str(b)) != (t, chave)]
        if legado:
            outras = self._versoes_legado(dt, rid, t, chave, cols, ordem_col)
        hist = {}
        for a, b, col, val in self._todas("SELECT tabela_origem, chave_origem, coluna, valor_origem"
                                          " FROM historico_mescla_migracao WHERE tabela_destino=%s AND registro_id=%s",
                                          (dt, rid)):
            hist[(a, str(b), col)] = val
        with self._c() as c:
            c.execute("DELETE FROM versao_mescla_migracao WHERE tabela_destino=%s AND registro_id=%s"
                      " AND tabela_origem=%s AND chave_origem=%s", (dt, rid, t, chave))
            c.execute("INSERT INTO versao_mescla_migracao (tabela_destino, registro_id, tabela_origem, chave_origem,"
                      " ordem, preenchidas, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%s)" % AGORA,
                      (dt, rid, t, chave, ordem, ",".join(cheias)))
        if not cols:
            return
        atual = dict(zip(cols, self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (
            ", ".join("`%s`" % k for k in cols), dt), (rid,))[0]))
        leg = lambda x: None if x is None or (isinstance(x, str) and not x.strip()) else _valor_legivel(x)  # noqa
        novas = {}  # (tabela, chave, coluna) -> valor legível: o histórico desejado das versões refeitas aqui
        if criada or not outras or ordem > max(o for _a, _b, o, _p in outras):
            # esta versão vence: grava inteira; cada outra versão é refeita contra ela (o histórico de versão sem
            # registro, legado da regra anterior, é refeito quando ela passar de novo)
            if not criada:
                with self._c() as c:
                    c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join("`%s`=%%s" % k for k in cols)),
                              [v[k] for k in cols] + [rid])
                if outras:
                    self.cont["ultima_vence_substituidas"] = self.cont.get("ultima_vence_substituidas", 0) + 1
            for a, b, _o, pr in outras:
                for k in pr or ():
                    if k in atual:
                        x = hist.get((a, b, k), leg(atual[k]))  # sem linha no histórico: igual à vigente anterior
                        if x is not None and x != leg(v[k]):
                            novas[(a, b, k)] = x
            refeitas = {(a, b) for a, b, _o, pr in outras if pr is not None} | {(t, chave)}
            escopo = [] if legado else [h for h in hist if h[:2] in refeitas]  # J-16: o legado nunca é apagado
        else:
            # versão anterior à vigente: o registro fica como está; guarda o que esta versão traz de diferente
            for k in cheias:
                if leg(v[k]) != leg(atual[k]):
                    novas[(t, chave, k)] = leg(v[k])
            escopo = [] if legado else [h for h in hist if h[:2] == (t, chave)]
        apagar = [h for h in escopo if novas.get(h) != hist[h]]
        gravar = [(h, x) for h, x in novas.items() if h not in hist or h in apagar]
        with self._c() as c:
            for a, b, k in apagar:
                c.execute("DELETE FROM historico_mescla_migracao WHERE tabela_destino=%s AND registro_id=%s"
                          " AND coluna=%s AND tabela_origem=%s AND chave_origem=%s", (dt, rid, k, a, b))
            for (a, b, k), x in gravar:
                c.execute("INSERT INTO historico_mescla_migracao (tabela_destino, registro_id, coluna, valor_origem,"
                          " tabela_origem, chave_origem, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%s)" % AGORA,
                          (dt, rid, k, x, a, b))
        if gravar:
            self.cont["mescla_conflitos"] = self.cont.get("mescla_conflitos", 0) + len(gravar)
        antes = {h[:2] for h in hist}
        for a, b in dict.fromkeys(h[:2] for h in novas):
            if (a, b) == (t, chave) or (a, b) not in antes:  # a linha em gravação sempre; outra, só ao ganhar histórico
                self._pendencia(a, b, "mescla_conflito_origem_guardada", "baixa")

    def _ultima_vence_lote(self, dt, rid, v, adotar, fixas, ordem):
        """ESC-C: o efeito de `_ultima_vence` no registro com só esta versão registrada e sem histórico (`outras` vazia,
        não legado): a versão é regravada (DELETE + INSERT em `versao_mescla_migracao`) e vence inteira (UPDATE das
        mesmas colunas, sem `versao`/`alterado_em`, como na linha a linha); nada vai ao histórico. As gravações vão
        ao bloco (`_gravar_recs`), em lote."""
        self.__dict__.get("_lido_cab", {}).pop((dt, rid), None)
        t, chave = self._linha or ("", "")
        chave = str(chave)
        cols = sorted(k for k in v if k not in ("id", "origem") and k not in (adotar or ()) and (dt, k) not in fixas)
        cheias = [k for k in cols if v[k] is not None and not (isinstance(v[k], str) and not v[k].strip())]
        up = self._fila[-1].setdefault("upd", [])
        up.append(("vm", dt, rid, t, chave, ordem, ",".join(cheias)))
        if cols:
            up.append(("up", dt, tuple(cols), tuple(v[k] for k in cols), rid))

    # ----- ESC-C: regravação em bloco quando o mapa muda (horário de administração, 6,28 M a ~350/s na exec 80) -----
    _RL_TIPOS = (int, decimal.Decimal, datetime.datetime, datetime.date)
    _RL_VALORES = (type(None), int, bool, decimal.Decimal, str, datetime.datetime, datetime.date, datetime.time,
                   datetime.timedelta)
    _RL_OPCOES = frozenset(("adotar", "adotar_nulo", "ultima_vence"))
    _RL_OPCOES_SEC = frozenset(("opcional", "se", "exige"))
    RL_LOTE_SQL = 200

    def _rl_preparar(self, p, regravar, em_lote=True):
        """ESC-C: a tabela cuja linha alterada (regravação pelo mapa ou Sincronizar) pode ir ao bloco: um destino só,
        adoção com `ultima_vence:` e nenhuma outra opção, nenhuma coluna `@id`/`#item@`, sem gêmeas nem ligação ao
        espelho e com a coluna `origem`. `CONECTOR_SEM_LOTE=1` ou `CONECTOR_REGRAVAR_LINHA=1`: linha a linha."""
        self._rl, self._rl_rid, self._rl_cache = None, None, {}
        self._rl_lote, self._rl_pos = [], {}
        if not regravar or os.environ.get("CONECTOR_SEM_LOTE") == "1" \
                or os.environ.get("CONECTOR_REGRAVAR_LINHA") == "1":
            return
        dts, ops = p["destinos"], p.get("opcoes") or {}
        if p.get("gemeas") or p.get("ligacoes") or p["tabela"] in PROVISORIO or (p.get("ordem_gravacao") or [0])[0]:
            return
        dt, op = dts[0], ops.get(dts[0]) or {}
        if not (op.get("adotar") and op.get("ultima_vence")) or {k for k, x in op.items() if x} - self._RL_OPCOES:
            return
        if any(c["coluna"].startswith(("@id", "#item@")) for c in p["colunas"][dt]) or self._desdobrado(p, dt):
            return
        for d in dts[1:]:  # secundário (evento do horário): reaplicado no mesmo id, `@id` = o principal
            if {k for k, x in (ops.get(d) or {}).items() if x} - self._RL_OPCOES_SEC or any(
                    c["coluna"] != "@id" and c["coluna"].startswith(("@", "#item@")) for c in p["colunas"][d]):
                return
        if "origem" not in self._info(dt):
            return
        self._rl = (p["tabela"], dt, tuple(op["adotar"]), frozenset(op.get("adotar_nulo") or ()), tuple(p["chave"] or ()),
                    tuple(dts[1:]), em_lote)

    def _rl_prefetch(self, chaves):
        """ESC-C: o que a linha a linha consultaria a cada linha alterada, em 4 consultas por lote de chaves: o
        registro (chave de adoção e `origem`), quantos OUTROS registros têm a mesma chave (comparação coluna a coluna
        no próprio banco, `<=>` nas de `adotar_nulo:`), as versões registradas e se há histórico."""
        t, dt, ad, nul = self._rl[:4]
        ex = self.existente.get(t) or {}
        rids = sorted({a[0] for a in (ex.get(k) for k in chaves) if a and a[0] is not None} - set(self._rl_cache))
        self._garantir("versao_mescla_migracao", continuidade.DDL_VERSAO_MESCLA)
        self._garantir("historico_mescla_migracao", continuidade.DDL_MESCLA)
        for i in range(0, len(rids), 1000):
            ids = rids[i:i + 1000]
            em = ",".join(["%s"] * len(ids))
            regs, hist, outros = {}, set(), {}
            for r, a, b, o in self._todas("SELECT registro_id, tabela_origem, chave_origem, ordem FROM"
                                          " versao_mescla_migracao WHERE tabela_destino=%%s AND registro_id IN (%s)"
                                          % em, tuple([dt] + ids)):
                regs.setdefault(r, []).append((a, str(b), o))
            for (r,) in self._todas("SELECT DISTINCT registro_id FROM historico_mescla_migracao WHERE"
                                    " tabela_destino=%%s AND registro_id IN (%s)" % em, tuple([dt] + ids)):
                hist.add(r)
            for r, n in self._todas("SELECT a.id, COUNT(b.id) FROM `%s` a JOIN `%s` b ON b.id<>a.id AND %s WHERE a.id"
                                    " IN (%s) GROUP BY a.id" % (dt, dt, " AND ".join(
                                        "b.`%s`%sa.`%s`" % (c, "<=>" if c in nul else "=", c) for c in ad), em),
                                    tuple(ids)):
                outros[r] = n
            for x in self._todas("SELECT id, origem, %s FROM `%s` WHERE id IN (%s)" % (
                    ", ".join("`%s`" % c for c in ad), dt, em), tuple(ids)):
                self._rl_cache[x[0]] = (tuple(x[2:]), x[1], outros.get(x[0], 0), regs.get(x[0], []), x[0] in hist)

    def _rl_secundarios(self, t, chave, vals, campos):
        """ESC-C: cada secundário da linha (no máximo um item, sem sufixo) já registrado e reaplicável no mesmo id sem
        conversa com o banco: não compartilhado, sem edição no destino (`_estado`, o conflito) e sem padrão do destino;
        o secundário sem item na linha fica como na linha a linha (nada é gravado nele)."""
        for d in self._rl[5]:
            its = vals.get(d) or []
            if not its:
                continue
            if len(its) != 1 or its[0][0] or any(isinstance(x, _PADRAO) for _, cs in campos[d] for x in cs):
                return False
            if any(type(x) not in self._RL_VALORES for x in its[0][1].values()):
                return False
            kx = "%s/%s" % (chave, d)
            e = (self.existente.get(t) or {}).get(kx)
            if e is None or e[0] is None or self._compartilhado(t, d, e[0]) > 1 \
                    or (self.__dict__.get("_estado") or {}).get((d, kx)) is not None:
                return False
        return True

    def _rl_decidir(self, t, chave, ant, v, pnul):
        """ESC-C: id do registro quando a linha alterada tem, com certeza, o caminho da linha a linha que só regrava
        (`_gravar_ou_adotar` -> `_ultima_vence` com `outras` vazia); None: linha a linha, como antes. Decide: a chave
        de adoção nova é a do próprio registro (mesmo tipo e valor: inteiro, decimal, data), nenhum outro registro a
        tem, o registro foi criado pela migração, a única versão registrada é esta linha (não barrada) e não há
        histórico. Valores de tipo fora dos conhecidos (ex.: ponto flutuante, bytes): linha a linha."""
        _t, dt, ad, nul = self._rl[:4]
        rid = ant[0] if ant is not None else None
        if rid is None or _adocao_barrada({"ultima_vence": True, "adotar_nulo": nul}, dt, pnul):
            return None
        if any(type(x) not in self._RL_VALORES for x in v.values()):
            return None
        if rid not in self._rl_cache:  # esvaziado por uma linha a linha: relê em lote o resto do bloco (achado 1)
            n = (getattr(self, "_rl_pos", None) or {}).get(chave)
            self._rl_prefetch(self._rl_lote[n:n + 1000] if n is not None else [chave])
        e = self._rl_cache.pop(rid, None)
        if e is None:
            return None
        chv, origem, outros, regs, hist = e
        if origem != "migracao" or outros or hist or len(regs) != 1 or regs[0][:2] != (t, str(chave)) \
                or regs[0][2] == self._BARRADA:
            return None
        for a, x in zip(ad, chv):
            y = v.get(a)
            if y is None and x is None and a in nul:
                continue
            if y is None or x is None or type(y) is not type(x) or type(y) not in self._RL_TIPOS or y != x:
                return None
        return rid

    def _rl_executar(self, c, recs, lote):
        """ESC-C: as gravações da regravação em bloco (`upd`): no lote, UPDATE ... CASE id por grupo de colunas e
        DELETE/INSERT de `versao_mescla_migracao` em várias linhas; fora do lote (uma linha, sob o SAVEPOINT dela),
        as mesmas instruções da linha a linha. Aviso no lote: refeito em pedaços (`_AvisoNoLote`)."""
        ups, vms = {}, []
        for rec in recs:
            for op in rec.get("upd") or ():
                if op[0] in ("up", "us"):  # "us": secundário reaplicado (`sincronizar.atualizar`), com versão e data
                    ups.setdefault((op[1], op[2], op[5] if op[0] == "us" else ""), []).append((op[4], op[3]))
                else:
                    vms.append(op[1:])
        if not lote:
            for dt, rid, t, chave, ordem, cheias in vms:
                c.execute("DELETE FROM versao_mescla_migracao WHERE tabela_destino=%s AND registro_id=%s"
                          " AND tabela_origem=%s AND chave_origem=%s", (dt, rid, t, chave))
                c.execute("INSERT INTO versao_mescla_migracao (tabela_destino, registro_id, tabela_origem,"
                          " chave_origem, ordem, preenchidas, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%s)" % AGORA,
                          (dt, rid, t, chave, ordem, cheias))
            for (dt, cols, extra), xs in ups.items():
                for rid, vals in xs:
                    c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join(
                        ["`%s`=%%s" % k for k in cols] + ([extra] if extra else []))), list(vals) + [rid])
            return
        n = self.RL_LOTE_SQL
        for (dt, cols, extra), xs in ups.items():
            for i in range(0, len(xs), n):
                pd = xs[i:i + n]
                quando = " ".join(["WHEN %s THEN %s"] * len(pd))
                c.execute("UPDATE `%s` SET %s WHERE id IN (%s)" % (dt, ", ".join(
                    ["`%s`=CASE id %s END" % (k, quando) for k in cols] + ([extra] if extra else [])),
                    ",".join(["%s"] * len(pd))),
                    [y for j in range(len(cols)) for rid, vals in pd for y in (rid, vals[j])] + [r for r, _ in pd])
                if len(pd) > 1 and getattr(getattr(c, "_result", None), "warning_count", 0):
                    raise _AvisoNoLote()
        for i in range(0, len(vms), n):
            pd = vms[i:i + n]
            c.execute("DELETE FROM versao_mescla_migracao WHERE %s" % " OR ".join(
                ["(tabela_destino=%s AND registro_id=%s AND tabela_origem=%s AND chave_origem=%s)"] * len(pd)),
                [y for x in pd for y in x[:4]])
            c.execute("INSERT INTO versao_mescla_migracao (tabela_destino, registro_id, tabela_origem, chave_origem,"
                      " ordem, preenchidas, criado_em) VALUES " + ",".join(
                          ["(%%s,%%s,%%s,%%s,%%s,%%s,%s)" % AGORA] * len(pd)), [y for x in pd for y in x])

    def _rl_reler(self, c, recs):
        """ESC-C: o resumo do destino da linha regravada em bloco é o RELIDO depois do UPDATE (como na linha a linha,
        `cs` relido do registro adotado): relido em lote e posto no controle (`reg`), no de-para e no resumo."""
        grupos = {}
        for rec in recs:
            for x in rec.get("reler") or ():
                grupos.setdefault((x[0], x[2]), []).append((rec, x))
        for (dt, nomes), xs in grupos.items():
            lido = {}
            for i in range(0, len(xs), 1000):
                ids = sorted({x[1] for _, x in xs[i:i + 1000]})
                c.execute("SELECT id, %s FROM `%s` WHERE id IN (%s)" % (
                    ", ".join("`%s`" % k for k in nomes), dt, ",".join(["%s"] * len(ids))), ids)
                lido.update((r[0], r[1:]) for r in c.fetchall())
            # S9-M (baixa da RQX): o resumo da ORIGEM é o de `ents[i]` (como `hds`), não a entidade do de-para
            # (`dts[i]` no destino secundário): antes, o secundário relido ficava com o resumo de espera na origem.
            for rec, (_dt, rid, _n, t, k, _ent_reg, ent, ko, j) in xs:
                hd = hashlib.sha256("|".join(canon(x) for x in lido[rid]).encode()).digest()
                r = rec["reg"][j]
                rec["reg"][j] = r[:5] + (hd,) + r[6:]
                e = (self.existente.get(t) or {}).get(k)
                if e is not None and e[0] == rid:
                    self.existente[t][k] = e[:2] + (hd,) + e[3:]
                o = self.origem.get(ent)
                if o is None:
                    continue
                # S8-QX (a exec 90 caiu aqui com TypeError aos 2,03 M de 6,28 M linhas da PRCHKGERAL): `ent` é a da
                # tabela em curso; na tabela grande, depois da poda X-1, `origem[ent]` é `CompactoPartes`, sem `in`. A
                # chave do lote está em `atual` (`tem`: a releitura é do lote ainda não gravado) e a escrita vale
                # sobre as partes no `abrir`. `Compacto` inteiro só existe com a tabela terminada (fora deste caminho).
                if isinstance(o, paralelo.CompactoPartes):
                    if o.tem(ko):
                        o[ko] = hd.hex()
                elif isinstance(o, paralelo.Compacto):
                    # S9-M (baixa da RQX): `Compacto` inteiro é a tabela terminada; a releitura é do lote em curso. Pular
                    # deixaria o resumo de espera na origem (diferencial errado no Sincronizar seguinte): a carga para.
                    raise ErroCarga("releitura do lote com o estado da origem já fechado (%s, %s)" % (ent, t))
                elif ko in o:
                    o[ko] = hd.hex()

    def _local_migracao(self, p):
        """S15-M: a tabela que presume o local de estoque de migração (`=~migracao` com `cod:local_estoque.codigo`)
        encontra o local criado. O motor o cria antes da carga (publicar_modelos.garantir_local_migracao), mas na carga
        do zero os estabelecimentos ainda não existem nessa hora (0 locais criados no ensaio_pc15, execução 111: as 4
        saídas sem documento da origem recusadas com `codigo_inexistente_destino`, e com elas os 2 lotes da saída e os
        3 complementos). Aqui, já com os estabelecimentos gravados, o local é garantido uma vez por processo."""
        if self.__dict__.get("_local_mig_ok"):
            return
        alvo = ("=" + publicar_modelos.LOCAL_CODIGO, "=~" + publicar_modelos.LOCAL_CODIGO)
        if not any(c.get("coluna") in alvo and tuple(c.get("cod") or ())[:2] == ("local_estoque", "codigo")
                   for dt in p["destinos"] for c in p["colunas"].get(dt, ())):
            return
        with self._c() as c:
            n = publicar_modelos.criar_locais_migracao(c)
        self._local_mig_ok = True
        if n:
            self.cont["locais_migracao_criados"] = self.cont.get("locais_migracao_criados", 0) + n

    def _colunas_do_pai(self, pai, dt):
        """S15-M: as colunas de `dt` que a própria tabela `pai` declara (o valor que o complemento encontra veio dela)."""
        cache = self.__dict__.setdefault("_colunas_pai_c", {})
        if (pai, dt) not in cache:
            cache[(pai, dt)] = frozenset(c["destino"] for p in (self.__dict__.get("plano") or ()) if p["tabela"] == pai
                                         for c in p["colunas"].get(dt, ()))
        return cache[(pai, dt)]

    def _compl_alvos(self, p):
        """S15-M (revisão, achado 3): {tabela dona: [(destino, colunas da dona que o complemento declara)]} da tabela
        em curso, para a leitura do destino em lote por bloco (`_compl_prefetch`). Fora: a soma no complemento
        (`somar_compl`, que regrava o registro antes da decisão) e o complemento sem coluna da dona (não lê nada)."""
        alvo = {}
        for dt in p["destinos"]:
            op = (p.get("opcoes") or {}).get(dt) or {}
            pai = op.get("complementa_pai")
            if not op.get("complementa") or not pai or op.get("somar_compl"):
                continue
            dona = self._colunas_do_pai(pai, dt)
            cols = sorted({c["destino"] for c in p["colunas"].get(dt, ())
                           if c["destino"] in dona and c["destino"] not in ("id", "origem", "criado_em")})
            if cols:
                alvo.setdefault(pai, []).append((dt, cols))
        return alvo

    def _compl_prefetch(self, chaves):
        """S15-M (revisão, achado 3): antes do bloco, o registro da dona que cada linha do complemento vai completar
        (pela chave do pai que a D7 já trouxe ao de-para) é lido numa consulta por lote de 1000, com as marcas de
        `complemento_preenchido`. A linha consome o seu (`_compl_ler`); o que não foi previsto (pai por passos,
        chave composta) segue linha a linha, com a mesma resposta. O cache vale só para o bloco."""
        self._compl_cache, self._compl_marcas = {}, {}
        alvo = self.__dict__.get("_compl_alvo") or {}
        for pai, ks in chaves.items():
            ex = self.existente.get(pai)
            if ex is None or pai not in alvo:
                continue
            rids = set()
            for k in ks:
                try:
                    a = ex.get(k)
                except Exception:  # noqa: BLE001 - previsão: a falha só deixa a linha ler sozinha
                    a = None
                if a and isinstance(a[0], int):
                    rids.add(a[0])
            rids = sorted(rids)
            for dt, cols in alvo[pai]:
                for i in range(0, len(rids), 1000):
                    ids = rids[i:i + 1000]
                    em = ",".join(["%s"] * len(ids))
                    for r in self._todas("SELECT id, %s FROM `%s` WHERE id IN (%s)" % (
                            ", ".join("`%s`" % c for c in cols), dt, em), tuple(ids)):
                        self._compl_cache[(dt, r[0])] = (tuple(cols), dict(zip(cols, r[1:])))
                    self._compl_marca_garantir()
                    for rid in ids:
                        self._compl_marcas[(dt, rid)] = {}
                    q = ("SELECT registro_id, coluna, tabela_origem FROM %s.complemento_preenchido"
                         " WHERE tabela_destino=%%s AND registro_id IN (%s)" % (self.ctl, em))
                    for rid, c, dono in self._todas(q, (dt,) + tuple(ids)):
                        self._compl_marcas[(dt, rid)][c] = dono

    def _compl_marca_garantir(self):
        if not self.__dict__.get("_compl_marca_ok"):
            from .controle import DDL_COMPLEMENTO_PREENCHIDO
            with self._c() as c:
                c.execute(DDL_COMPLEMENTO_PREENCHIDO.format(b=self.ctl))
            self._compl_marca_ok = True

    def _compl_ler(self, dt, rid, cols):
        """O registro (colunas `cols`) lido no lote do bloco, consumido pela linha; senão, lido agora."""
        x = (self.__dict__.get("_compl_cache") or {}).pop((dt, rid), None)
        if x is not None and set(cols) <= set(x[0]):
            return x[1]
        lido = self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (", ".join("`%s`" % c for c in cols), dt), (rid,))
        return dict(zip(cols, lido[0])) if lido else None

    def _compl_marcas_de(self, dt, rid):
        """{coluna: tabela do complemento dona do valor} do registro (lote do bloco ou leitura agora)."""
        x = (self.__dict__.get("_compl_marcas") or {}).pop((dt, rid), None)
        if x is not None:
            return x
        self._compl_marca_garantir()
        return {c: d for c, d in self._todas("SELECT coluna, tabela_origem FROM %s.complemento_preenchido WHERE"
                                             " tabela_destino=%%s AND registro_id=%%s" % self.ctl, (dt, rid))}

    def _complemento_preserva(self, t, chave, dt, op, v):
        """S15-M (decisão N?; revisão S15-RM): só nas colunas que a tabela DONA do registro também declara (as
        outras, só do complemento, seguem a última linha, inclusive o vazio, como antes). Dono do valor do destino:
        - a dona (ou a edição do destino): o vazio do complemento não o apaga (ausência, não valor); dois valores
          válidos em conflito, sem regra declarada no mapa, mantêm o dela, e o do complemento vai ao
          `historico_mescla_migracao` com `mescla_conflito_origem_guardada` (baixa), como a mescla da adoção
          (decisão 128, `_mesclar`);
        - um complemento, que preencheu a coluna que a dona deixou vazia (marca em `complemento_preenchido` do
          controle): o valor novo de qualquer complemento vence (o último, como antes), e o vazio do MESMO complemento
          limpa (a limpeza da origem chega no Sincronizar); o vazio de outro complemento não apaga.
        Caso medido: o item de conta com técnica "videolaparoscópica" na conta e "sem técnica" no procedimento da
        recepção ficava com a técnica NULL. Tira de `v` as colunas mantidas e devolve {coluna: valor do destino}."""
        rid = v.get("id")
        pai = self._colunas_do_pai(op.get("complementa_pai"), dt)
        cols = [c for c in v if c not in ("id", "origem", "criado_em") and c in pai]
        if rid is None or not cols:
            return {}  # coluna só do complemento: nada a decidir, sem leitura do destino
        atual = self._compl_ler(dt, rid, cols)
        if atual is None:
            return {}

        def vazio(x):
            return x is None or (isinstance(x, str) and not x.strip())

        mantidas, conflito, marcar, limpar, marcas = {}, [], [], [], None
        for c in cols:
            a, b = atual[c], v[c]
            if vazio(a):
                if not vazio(b):
                    marcar.append(c)  # o complemento preenche o vazio da dona: o valor passa a ser dele
                continue
            if not vazio(b) and canon(a) == canon(b):
                continue
            if marcas is None:
                marcas = self._compl_marcas_de(dt, rid)
            dono = marcas.get(c)
            if dono is not None:  # valor de um complemento
                if not vazio(b):
                    if dono != t:
                        marcar.append(c)
                    continue  # o último complemento vence
                if dono == t:
                    limpar.append(c)  # a origem do próprio complemento limpou: limpa
                    continue
            mantidas[c] = a
            if not vazio(b):
                conflito.append(c)
        if marcar or limpar:
            self._compl_marca_garantir()
            with self._c() as cur:
                for c in marcar:
                    cur.execute("INSERT INTO %s.complemento_preenchido (tabela_destino, registro_id, coluna,"
                                " tabela_origem, criado_em) VALUES (%%s,%%s,%%s,%%s,%s) ON DUPLICATE KEY UPDATE"
                                " tabela_origem=VALUES(tabela_origem), alterado_em=%s, versao=versao+1"
                                % (self.ctl, AGORA, AGORA), (dt, rid, c, t))
                for c in limpar:
                    cur.execute("DELETE FROM %s.complemento_preenchido WHERE tabela_destino=%%s AND registro_id=%%s"
                                " AND coluna=%%s" % self.ctl, (dt, rid, c))
            self.cont["complemento_preenchido"] = self.cont.get("complemento_preenchido", 0) + len(marcar)
            self.cont["complemento_limpo"] = self.cont.get("complemento_limpo", 0) + len(limpar)
        if conflito:
            self._garantir("historico_mescla_migracao", continuidade.DDL_MESCLA)
            with self._c() as cur:
                for c in conflito:
                    cur.execute("INSERT INTO historico_mescla_migracao (tabela_destino, registro_id, coluna, valor_origem,"
                                " tabela_origem, chave_origem, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%s)"
                                " ON DUPLICATE KEY UPDATE valor_origem=VALUES(valor_origem), alterado_em=%s,"
                                " versao=versao+1" % (AGORA, AGORA), (dt, rid, c, _valor_legivel(v[c]), t, chave))
            self.cont["complemento_conflitos"] = self.cont.get("complemento_conflitos", 0) + len(conflito)
            self._pendencia(t, chave, "mescla_conflito_origem_guardada", "baixa")
        if len(mantidas) > len(conflito):
            self.cont["complemento_vazio_mantido"] = self.cont.get("complemento_vazio_mantido", 0) + \
                len(mantidas) - len(conflito)
        for c in mantidas:
            v.pop(c)
        return mantidas

    @staticmethod
    def _complemento_resumo(nomes, cs, mantidas):
        """S15-M: o resumo da linha do complemento é o que ficou no registro (a coluna mantida, com o valor do destino):
        a conferência relê o destino e compara com ele."""
        for c, x in mantidas.items():
            if c in nomes:
                cs[nomes.index(c)] = x

    def _mesclar(self, dt, rid, v):
        """Mescla NÃO destrutiva (ADR 0007, 20): coluna vazia no destino recebe a da origem; conflito mantém o
        destino e guarda o valor da origem em `historico_mescla_migracao` (pendência baixa, sem valor)."""
        self.__dict__.get("_lido_cab", {}).pop((dt, rid), None)  # V6: o cabeçalho relido não vale mais
        cols = [k for k in v if k not in ("id", "origem") and v[k] is not None]
        if not cols:
            return
        atual = dict(zip(cols, self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (
            ", ".join("`%s`" % k for k in cols), dt), (rid,))[0]))
        vazias = [k for k in cols if atual[k] is None or (isinstance(atual[k], str) and not atual[k].strip())]
        conflito = [k for k in cols if k not in vazias and canon(atual[k]) != canon(v[k])]
        with self._c() as c:
            if vazias:
                c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join("`%s`=%%s" % k for k in vazias)),
                          [v[k] for k in vazias] + [rid])
                self.cont["mescla_preenchidas"] = self.cont.get("mescla_preenchidas", 0) + len(vazias)
        if conflito:
            self._garantir("historico_mescla_migracao", continuidade.DDL_MESCLA)
            t, chave = self._linha or ("", "")
            with self._c() as c:
                for k in conflito:
                    c.execute("INSERT INTO historico_mescla_migracao (tabela_destino, registro_id, coluna, valor_origem,"
                              " tabela_origem, chave_origem, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%s)"
                              " ON DUPLICATE KEY UPDATE valor_origem=VALUES(valor_origem), alterado_em=%s,"
                              " versao=versao+1" % (AGORA, AGORA), (dt, rid, k, _valor_legivel(v[k]), t, chave))
            self.cont["mescla_conflitos"] = self.cont.get("mescla_conflitos", 0) + len(conflito)
            self._pendencia(t, chave, "mescla_conflito_origem_guardada", "baixa")

    def _cofre(self, t, chave, dt, dc, bruto, pend):
        y = sentinela.aplicar("texto", bruto)[0]
        if y is None:
            return None
        env = continuidade.cifrar(self.chave_cofre, str(y)) if self.chave_cofre else None
        if env is None:
            pend.append(("segredo_aguarda_cofre", "media"))
            return None
        self._garantir("segredo_cofre", continuidade.DDL_COFRE)
        ref = continuidade.referencia_cofre(dt, dc, t, chave)
        with self._c() as c:  # já no cofre (reexecução): fica como está
            c.execute("INSERT IGNORE INTO segredo_cofre (referencia, envelope, finalidade, origem, criado_em)"
                      " VALUES (%%s,%%s,%%s,'migracao',%s)" % AGORA, (ref, env, ("%s.%s" % (dt, dc))[:60]))
        self.cont["segredos_no_cofre"] = self.cont.get("segredos_no_cofre", 0) + 1
        return ref

    def _espelho_carregado(self, cat):
        """O espelho padrão do catálogo licenciado existe no cliente (contagem de itens que a migração não criou,
        cache). Só com ele comprovado o código ausente é item do hospital; vazio: `espelho_nao_carregado` (alta)."""
        if cat not in ("brasindice", "simpro"):
            return True
        cache = self.__dict__.setdefault("_esp_carregado", {})
        if cat not in cache:
            cache[cat] = self._todas("SELECT COUNT(*) FROM item_referencia_matmed WHERE fonte_referencia=%s AND"
                                     " origem<>'migracao'", (cat,))[0][0] > 0
        return cache[cat]

    def _secundarias_ligado(self, t, chave, h, p, dts, ents, ligado, vals, campos, so=None):
        """conta-itens-3 (proposta B): a linha LIGADA ao item do espelho grava ou adota os destinos secundários, que são
        do cliente (o item faturável do item de referência): `@id` é o item do espelho, que nunca é tocado. Mesma ordem
        (`antes`), cabeçalho agrupado, adoção e registro (`chave/destino`) da gravação normal; no Sincronizar e na
        ligação desfeita, o secundário registrado é reaplicado no mesmo id (a origem vence). Com `so`, só esses
        destinos (secundário a completar numa linha já carregada; `@id` = o principal gravado)."""
        ops, ex = p.get("opcoes") or {}, self.existente.get(t, {})
        ids = {dts[0]: ligado}
        for dt in dts[1:]:
            if so is not None and dt not in so:
                e = ex.get("%s/%s" % (chave, dt))
                ids[dt] = e[0] if e else None
        desf = getattr(self, "_desfeito", None)
        ordem = [i for i in range(1, len(dts)) if (ops.get(dts[i]) or {}).get("antes")]
        ordem += [i for i in range(1, len(dts)) if i not in ordem]
        for i in ordem:
            dt, op, primeiro = dts[i], ops.get(dts[i]) or {}, None
            if so is not None and dt not in so:
                continue
            for (suf, v), (nomes, cs) in zip(vals[dt], campos[dt]):
                v = dict(v)
                for c in p["colunas"][dt]:
                    if c["coluna"] == "@id":
                        v[c["destino"]] = ligado
                    elif c["coluna"].startswith("@id:") and (c.get("presumida") or c.get("senao")):
                        # recusas-fase3: concorrente (presumido ou `senao`): só sem valor e com o secundário gravado
                        if v.get(c["destino"]) is None and ids.get(c["coluna"][4:]) is not None:
                            v[c["destino"]] = ids[c["coluna"][4:]]
                            if c["destino"] in nomes:  # recusas fase 3: o resumo com o valor gravado
                                cs = list(cs)
                                cs[nomes.index(c["destino"])] = v[c["destino"]]
                    elif c["coluna"].startswith("@id:"):
                        v[c["destino"]] = ids.get(c["coluna"][4:])
                self._linha = (t, chave)
                kx = "%s/%s%s" % (chave, dt, "/" + suf if suf else "")
                releitura = False
                if op.get("agrupar"):  # um por grupo: a primeira linha cria (ou adota), as outras usam
                    rid, _anterior = self._cabecalho(t, dt, chave)
                    adotado, releitura = False, rid is not None
                    if rid is None:
                        rid, adotado = self._gravar_ou_adotar(dt, v, op.get("adotar"), nulo=op.get("adotar_nulo") or ())
                        self._cab[(t, self._grp[0])] = rid
                else:
                    alvo, manter = self._alvo_secundario(t, kx, dt, op, v, desf)
                    if manter:
                        rid, adotado = alvo, True
                        self._pendencia(t, chave, "secundario_compartilhado_mantido", "media")
                    elif alvo:  # a origem vence: UPDATE do mesmo id; edição do destino guardada
                        sincronizar_mod.conflito(self, t, kx, dt, alvo, nomes, v)
                        rid, adotado = sincronizar_mod.atualizar(
                            self, dt, alvo, v, [str(x) for x in cs if isinstance(x, _PADRAO)]), False
                    else:
                        rid, adotado = self._gravar_ou_adotar(dt, v, op.get("adotar"), op.get("complementa"),
                                                              ativo=op.get("adotar_ativo") or (),
                                                              nulo=op.get("adotar_nulo") or (),
                                                              implicito=op.get("adotar_implicito") or ())
                if adotado:
                    self._pendencia(t, chave, "adotado_existente", "baixa")
                    self.cont["adotadas"] = self.cont.get("adotadas", 0) + 1
                cs = [rid if x is _ID_CRIADO else x for x in cs]  # recusas fase 3: a linha criada, com o id gravado
                if nomes and releitura and not adotado and not any(isinstance(x, _PADRAO) for x in cs):
                    cs = self._lido_cabecalho(dt, rid, nomes, ())  # V6B: o cabeçalho relido uma vez
                elif nomes and (adotado or releitura or any(isinstance(x, _PADRAO) for x in cs)):
                    cs = list(self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (
                        ", ".join("`%s`" % c for c in nomes), dt), (rid,))[0])
                hd = hashlib.sha256("|".join(canon(x) for x in cs).encode()).digest()
                self._registrar(t, kx, dt, rid, h, hd)
                tabela(self.origem, ents[i], ResumoOrigem)[chave + ("/" + suf if suf else "")] = hd.hex()
                primeiro = primeiro or rid
            ids[dt] = primeiro
        k = "secundarias_completadas" if so is not None else "secundarias_ligadas_espelho"
        self.cont[k] = self.cont.get(k, 0) + 1

    def _compartilhado(self, t, dt, rid):
        """Quantas linhas da tabela têm o secundário `dt` registrado neste id (índice montado uma vez)."""
        idx = self.__dict__.setdefault("_idx_sec", {})
        if (t, dt) not in idx:
            m, marca = {}, "/" + dt
            for k, e in self.existente.get(t, {}).items():
                if isinstance(k, str) and k.endswith(marca) and e and e[0] is not None:
                    m[e[0]] = m.get(e[0], 0) + 1
            idx[(t, dt)] = m
        return idx[(t, dt)].get(rid, 0)

    def _alvo_secundario(self, t, kx, dt, op, v, desfeito):
        """(id a reaplicar ou None, manter) do destino SECUNDÁRIO no Sincronizar e na ligação ao espelho desfeita
        (conta-itens-3): o registrado `chave/destino` segue no mesmo id (nunca um segundo com a mesma chave única).
        Compartilhado com outra linha (que o adotou): a linha que não é a dona (outro `codigo`) grava ou adota o seu;
        a dona, com a ligação desfeita, mantém o item como está (a outra linha continua usando-o)."""
        if self._atualizar is None and desfeito is None:
            return None, False
        rid = sincronizar_mod.alvo(self, t, kx, dt, op)
        if rid is None:
            return None, False
        if self._compartilhado(t, dt, rid) > 1:
            if v.get("codigo") is not None:
                atual = self._todas("SELECT codigo FROM `%s` WHERE id=%%s" % dt, (rid,))
                if not atual or canon(atual[0][0]) != canon(v["codigo"]):
                    return None, False
            if desfeito is not None:
                return rid, True
        return rid, False

    def _preparar_completar(self, p):
        """Secundários obrigatórios (sem opcional, se, desdobrar, por_pai nem complementa) que nenhuma linha já
        carregada da tabela tem registrado: declarados no mapa depois da carga. Montado uma vez por tabela."""
        t, ops = p["tabela"], p.get("opcoes") or {}
        cache = self.__dict__.setdefault("_sec_novas", {})
        if t in cache:
            return
        ex, novas = self.existente.get(t, {}), []
        # DSO-B2 (exec 86, ensaio_pc14): o alternativo de `senao_destino` nunca é secundário a completar. A linha
        # gravada nele fica registrada pela chave simples (sem `<chave>/<alt>`), então ele parecia "declarado depois" e
        # toda linha igual do principal ganhava um alternativo junto (3.792 materiais e 11.503 características de
        # dieta de item de prescrição de PACIENTE gravados como componente de item de PROTOCOLO, com o id do item do
        # paciente no lugar do item de protocolo; 1.239.374 + 85.542 `secundario_ausente`). Esses impostores ocupavam
        # a sequência e a característica dos componentes verdadeiros: as recusas por 1062. O alternativo só grava pelo
        # gatilho do `_senao_destino`, nunca junto com o principal.
        alts = {(o.get("senao_destino") or {}).get("destino") for o in ops.values() if isinstance(o, dict)}
        if ex and not self._desdobrado(p, p["destinos"][0]):
            for dt in p["destinos"][1:]:
                op = ops.get(dt) or {}
                if dt in alts or any(op.get(x) for x in ("opcional", "se", "desdobrar", "por_pai", "complementa",
                                                         "se_sem_ref", "exige")):
                    continue
                marca = "/" + dt
                if not any(isinstance(k, str) and k.endswith(marca) for k in ex):
                    novas.append(dt)
        cache[t] = novas

    def _secundarias_a_completar(self, p, chave):
        ex = self.existente.get(p["tabela"], {})
        return [dt for dt in self.__dict__.get("_sec_novas", {}).get(p["tabela"], ())
                if "%s/%s" % (chave, dt) not in ex]

    def _completar_secundarias(self, t, chave, h, p, dts, ents, linha, principal, falta):
        """conta-itens-3: linha já carregada sem o secundário declarado depois (item faturável de TBMATMED): grava ou
        adota só os secundários, com `@id` = o principal gravado (o próprio ou o item do espelho, intocado)."""
        vals, campos, _pend, recusa, _adiadas = self._valores(p, linha, chave)
        if recusa:
            self._pendencia(t, chave, "secundario_ausente", "media")
            self.cont["secundarias_ausentes"] = self.cont.get("secundarias_ausentes", 0) + 1
            return
        try:
            self._secundarias_ligado(t, chave, h, p, dts, ents, principal, vals, campos, so=falta)
        except pymysql.err.MySQLError:  # restrição do destino: o principal fica, a falta fica visível
            self._pendencia(t, chave, "secundario_ausente", "media")
            self.cont["secundarias_ausentes"] = self.cont.get("secundarias_ausentes", 0) + 1

    def _desfazer_ligacao(self, t, chave, p, dt, ligado):
        """Sincronizar: a linha estava ligada ao item do espelho e agora não liga mais a ele (código ou marca mudou,
        ambíguo, outro item). O item do espelho nunca é sobrescrito: a linha é tratada como nova (religa ou entra como
        própria) e o conector_origem passa a apontar o novo destino. Devolve True quando desfez."""
        a = self._atualizar
        if (a is None or not p.get("ligacoes") or ligado == a[0]
                or not sincronizar_mod.ligado_ao_espelho(self, t, dt, a[0])):
            return False
        self._pendencia(t, chave, "ligacao_espelho_desfeita", "media")
        self.cont["ligacoes_espelho_desfeitas"] = self.cont.get("ligacoes_espelho_desfeitas", 0) + 1
        self._atualizar, self._desfeito = None, a  # os secundários registrados seguem no mesmo id (_alvo_secundario)
        return True

    def _ligacao_no_sincronizar(self, t, chave, p, dt, ligado, pl):
        """(ligado, pendências) da linha no Sincronizar. A ligada que deixou de ligar ao mesmo item: desfeita
        (`_desfazer_ligacao`). Y3: a que entrou PRÓPRIA e agora acha o item do espelho (ou a TUSS achou outro
        licenciado) não troca o item próprio calado (as personalizações e o que já o cita ficam nele): segue própria,
        reaplicada, com `ligacao_espelho_disponivel` (média, detalhe = o catálogo achado) no lugar das anteriores."""
        if (self._desfazer_ligacao(t, chave, p, dt, ligado) or ligado is None or self._atualizar is None
                or self._atualizar[0] == ligado):
            return ligado, pl
        self.cont["ligacoes_espelho_disponiveis"] = self.cont.get("ligacoes_espelho_disponiveis", 0) + 1
        return None, [("ligacao_espelho_disponivel", "media", self.__dict__.get("_lig_cat"))]

    def _ligar_espelho(self, esp, codigo, linha, pend):
        """Id da linha do espelho (copiada no cliente com os mesmos ids) pelo código e, com edição, pela edição;
        nunca copia conteúdo licenciado. Ausente: NULL com `espelho_codigo_inexistente`/`espelho_edicao_inexistente`."""
        cat = esp["catalogo"]
        ed = esp["edicao"] or (sentinela.aplicar("texto", linha.get(esp["edicao_coluna"]))[0]
                               if esp["edicao_coluna"] else None)
        cod = self._chave(codigo).strip()
        if cat == "cep":
            cod = re.sub(r"\D", "", cod)
        k = (cat, cod, ed)
        if k not in self._esp:
            pre = self._esp_pre(cat, cod, ed) if cat in ("brasindice", "simpro") else None
            if pre is not None:  # V6: espelho pré-carregado (uma consulta por catálogo e uma por edição)
                sql = None
            elif cat in ("brasindice", "simpro"):
                sql = "SELECT i.id FROM item_referencia_matmed i WHERE i.fonte_referencia=%s AND i.codigo_referencia=%s"
                args = [cat, cod]
                if ed:
                    sql += (" AND EXISTS (SELECT 1 FROM preco_referencia_matmed pr JOIN edicao_referencia_matmed e"
                            " ON e.id=pr.edicao_referencia_matmed_id WHERE pr.item_referencia_matmed_id=i.id"
                            " AND e.numero_edicao=%s)")
                    args.append(ed)
            elif cat == "cbhpm":
                sql = ("SELECT it.id FROM tabela_referencia_procedimento_item it JOIN tabela_referencia_procedimento tr"
                       " ON tr.id=it.tabela_referencia_procedimento_id WHERE tr.codigo_tabela='cbhpm'"
                       " AND it.codigo_procedimento=%s")
                args = [cod]
                if ed:
                    sql += " AND tr.edicao=%s"
                    args.append(ed)
                else:  # sem edição: a mais recente
                    sql += " ORDER BY tr.vigencia_inicio DESC, tr.id DESC LIMIT 1"
            else:
                sql, args = "SELECT id FROM logradouro_cep WHERE codigo_cep=%s", [cod]
            ids = pre if sql is None else [r[0] for r in self._todas(sql, tuple(args))]
            if not ids and ed:  # o código existe em outra edição?
                sem = self._ligar_espelho(dict(esp, edicao="", edicao_coluna=""), codigo, linha, [])
                self._esp[k] = ("edicao", None) if sem is not None else (None, None)
            else:
                self._esp[k] = (None, ids[0]) if len(ids) == 1 else ("ambiguo", None) if ids else (None, None)
        motivo, rid = self._esp[k]
        if rid is None:
            pend.append(("espelho_edicao_inexistente" if motivo == "edicao" else
                         "espelho_ambiguo" if motivo == "ambiguo" else "espelho_codigo_inexistente", "media"))
        return rid

    def _tentar_ligacoes(self, p, linha):
        """(ligado, sem_esp, pendências, tuss) das ligações `ligar_espelho:` da linha, NA ORDEM DECLARADA (Y1). A
        primeira de condição verdadeira (e código não nulo) é tentada como antes: espelho vazio recusa
        (`espelho_nao_carregado`), achado liga. Só a que não acha o CÓDIGO (`espelho_codigo_inexistente`) passa à
        próxima de condição verdadeira; ambíguo ou código só em outra edição encerra, como antes. Uma tentativa seguinte
        com o espelho vazio é pulada (o resultado da linha que já não ligava não muda). Nenhuma acha: as pendências da
        primeira (mais `tuss_nao_carregado` quando a TUSS seguinte não está no cliente). `tuss`: o termo TUSS (id,
        código) quando acha; a linha segue própria, com `ligado_tuss` no lugar das pendências anteriores. Sem estado: a
        mesma linha dá o mesmo resultado (cache das consultas).
        Y3: o mesmo catálogo em mais de uma ligação (condições diferentes, ex.: a TUSS pela marca Brasíndice ou Simpro)
        é tentado uma vez só. Achado num catálogo, o código ainda é procurado nas ligações seguintes do OUTRO tipo
        (licenciado x TUSS; a ordem entre os licenciados segue a declarada): achado também lá, nada é escolhido calado:
        a linha segue própria com `ligacao_catalogo_ambiguo` (média, detalhe `<catálogo>+<catálogo>`). O catálogo
        do achado fica em `_lig_cat` (pendência `ligacao_espelho_disponivel` do Sincronizar)."""
        pl, primeira, achado, vistos = [], True, None, set()
        self._lig_cat = None
        for lg in p.get("ligacoes") or ():
            if not (self._cond(linha, lg["cond"], []) and linha.get(lg["coluna"]) is not None):
                continue
            cat, pt, cod = lg["espelho"]["catalogo"], [], linha.get(lg["coluna"])
            if cat in vistos:
                continue
            vistos.add(cat)
            if achado is not None:  # Y3: o código achado ainda acha no catálogo do outro tipo?
                if (cat == "tuss") == (achado[0] == "tuss"):
                    continue
                outro = (self._termo_tuss(cod, pt) if cat == "tuss" else
                         self._ligar_espelho(lg["espelho"], cod, linha, pt) if self._espelho_carregado(cat) else None)
                if outro is not None:
                    self._lig_cat = achado[0] + "+" + cat
                    return None, None, [("ligacao_catalogo_ambiguo", "media", self._lig_cat)], None
                continue
            if cat == "tuss":
                tu = self._termo_tuss(cod, pt)
                if tu is not None:
                    achado = (cat, None, tu)
                    continue
            elif not self._espelho_carregado(cat):
                if primeira:  # espelho do catálogo vazio no cliente: nunca vira cópia "própria" do licenciado
                    return None, ("espelho_nao_carregado", "alta"), [], None
                continue
            else:
                ligado = self._ligar_espelho(lg["espelho"], cod, linha, pt)
                if ligado is not None:
                    achado = (cat, ligado, None)
                    continue
            if primeira:
                pl = pt
            elif pt == [("tuss_nao_carregado", "media")]:
                pl = pl + pt  # código com a forma TUSS e a TUSS fora do cliente: a causa fica visível também
            primeira = False
            if pt != [("espelho_codigo_inexistente", "media")]:
                break  # ambíguo, outra edição ou TUSS sem catálogo: encerra (só o código inexistente segue)
        if achado is None:
            return None, None, pl, None
        self._lig_cat = achado[0]
        if achado[0] == "tuss":
            return None, None, [("ligado_tuss", "baixa")], achado[2]
        return achado[1], None, [], None

    def _termo_tuss(self, codigo, pend):
        """Y1: (id, código) do termo da TUSS de materiais (TISS 19) ou medicamentos (20) no cliente pelo código; nunca
        cria item. Código que não é TUSS (8 a 10 dígitos) ou ausente: None com `espelho_codigo_inexistente`; repetido:
        `tuss_ambiguo`; TUSS não carregada no cliente: `tuss_nao_carregado`. Uma consulta por código (cache)."""
        cache = self.__dict__.setdefault("_tuss", {})
        cod = self._chave(codigo).strip()
        if not _TUSS_COD.fullmatch(cod):  # sem ida ao banco: o código nem tem a forma do código TUSS
            pend.append(("espelho_codigo_inexistente", "media"))
            return None
        if "#carregada" not in cache:
            cache["#carregada"] = bool(self._todas(
                "SELECT 1 FROM termo_terminologia t JOIN terminologia g ON g.id=t.terminologia_id"
                " WHERE g.numero_tabela_tiss IN ('19','20') LIMIT 1"))
        if not cache["#carregada"]:
            pend.append(("tuss_nao_carregado", "media"))
            return None
        if cod not in cache:
            # Y3: só o termo oficial utilizável: terminologia ativa, termo ativo e no prazo, da edição vigente
            ids = self._todas("SELECT t.id FROM termo_terminologia t JOIN terminologia g ON g.id=t.terminologia_id"
                              " WHERE g.numero_tabela_tiss IN ('19','20') AND t.codigo_termo=%s" + _TUSS_UTIL
                              + " LIMIT 2", (cod,))
            cache[cod] = (ids[0][0], cod) if len(ids) == 1 else ("ambiguo" if ids else None)
        r = cache[cod]
        if r is None or r == "ambiguo":
            pend.append(("tuss_ambiguo" if r else "espelho_codigo_inexistente", "media"))
            return None
        return r

    def _esp_pre(self, cat, cod, ed):
        """carga-velocidade V6: ids do item do espelho (brasindice/simpro) pelo código, e pela edição, sem uma ida ao
        banco por linha: (código -> ids) numa consulta por catálogo e (ids com preço na edição) numa por edição. Mesmo
        resultado da consulta por código: só vale com código e coluna `_ci` e só com caracteres ASCII alfanuméricos
        (nos dois lados), em que a igualdade do banco é a do `lower()`; senão None (a consulta por linha, como antes).
        Inserção no espelho invalida o pré-carregado (`_esp_inval`); `CONECTOR_SEM_LOTE=1` desliga (caminho antigo)."""
        if os.environ.get("CONECTOR_SEM_LOTE") == "1" or not _COD_ESPELHO.fullmatch(cod):
            return None
        pre = self.__dict__.setdefault("_esp_cod", {})
        if cat not in pre:
            col = self._todas("SELECT COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()"
                              " AND TABLE_NAME='item_referencia_matmed' AND COLUMN_NAME='codigo_referencia'")
            mapa_cod = {} if col and (col[0][0] or "").endswith("_ci") else False
            if mapa_cod is not False:
                for rid, c in self._todas("SELECT id, codigo_referencia FROM item_referencia_matmed"
                                          " WHERE fonte_referencia=%s", (cat,)):
                    if c is None:
                        continue
                    if not isinstance(c, str) or not _COD_ESPELHO.fullmatch(c):
                        mapa_cod = False  # código que a igualdade do banco compara de outro jeito: sem atalho
                        break
                    mapa_cod.setdefault(c.lower(), []).append(rid)
            pre[cat] = mapa_cod
        if pre[cat] is False:
            return None
        ids = pre[cat].get(cod.lower(), [])
        if ed and ids:
            eds = self.__dict__.setdefault("_esp_ed", {})
            if ed not in eds:
                eds[ed] = {r[0] for r in self._todas(
                    "SELECT DISTINCT pr.item_referencia_matmed_id FROM preco_referencia_matmed pr JOIN"
                    " edicao_referencia_matmed e ON e.id=pr.edicao_referencia_matmed_id WHERE e.numero_edicao=%s",
                    (ed,))}
            ids = [i for i in ids if i in eds[ed]]
        return list(ids)

    def _esp_inval(self, tabela, valores):
        """V6: a inserção que muda o que a consulta por código acharia descarta o pré-carregado (refeito na próxima)."""
        if tabela == "item_referencia_matmed" and self.__dict__.get("_esp_cod"):
            fonte = valores.get("fonte_referencia")
            for cat in list(self._esp_cod):
                if not isinstance(fonte, str) or fonte.strip().lower() == cat:
                    del self._esp_cod[cat]
        elif tabela == "preco_referencia_matmed" and self.__dict__.get("_esp_ed"):
            self._esp_ed.clear()

    def _evidencia(self, tab, cols):
        """({chave: data mais antiga da linha}, data mais antiga da tabela) nas colunas de evidência (cache)."""
        k = (tab, tuple(cols))
        if k not in self._vig:
            por, menor = {}, None
            if cols:
                ch = self.chaves.get(tab) or []
                nomes, it = self.lt.ler_tudo(tab, colunas=list(dict.fromkeys(ch + list(cols))))
                for x in it:
                    d = dict(zip(nomes, x))
                    ds = [y for y in (continuidade.data_valida(d[c]) for c in cols) if y]
                    if ds:
                        m = min(ds)
                        por["|".join(self._chave(d[c]) for c in ch)] = m
                        menor = m if menor is None or m < menor else menor
            self._vig[k] = (por, menor)
        return self._vig[k]

    def _vigencia_origem(self):
        """Data do registro mais antigo da origem: pelas colunas de `evidencia_origem` (mapa) presentes; sem nenhuma
        presente (imagem parcial), pelas colunas de evidência de todas as tabelas da imagem e, por fim, por qualquer
        coluna de data delas."""
        if self._vig_origem is False:
            menor, presentes = None, sorted(self.lt.tabelas())

            def ver(tab, cols):
                nonlocal menor
                if cols and self.chaves.get(tab) is not None:
                    _, m = self._evidencia(tab, cols)
                    menor = m if m and (menor is None or m < menor) else menor
            for e in self.mapa_exec.get("evidencia_origem") or []:
                if e["tabela"] in presentes and e["coluna"] in {c["nome"] for c in self.lt.colunas(e["tabela"])}:
                    ver(e["tabela"], [e["coluna"]])
            for todas in (False, True):
                if menor is not None:
                    break
                for tab in presentes:
                    cs = [(c["nome"], c.get("codigo_tipo")) for c in self.lt.colunas(tab)]
                    ver(tab, [n for n, tp in cs if tp in continuidade.TIPOS_DATA] if todas
                        else continuidade.colunas_de_evidencia(cs))
            if menor is None:  # último recurso, nunca a data da carga: a criação do arquivo da origem
                try:
                    r = self.lt.consultar("SELECT MON$CREATION_DATE FROM MON$DATABASE")
                    menor = continuidade.data_valida(r[0][0]) if r else None
                except Exception:  # noqa: BLE001 (leitor sem a tabela de monitoramento)
                    menor = None
            self._vig_origem = menor
        return self._vig_origem

    def _vigencia(self, p, linha, chave, cols, pend):
        """Vigência sem data própria (ADR 0007, 16): a data mais antiga com evidência na LINHA (colunas declaradas em
        `#vigencia:A,B`, ou as de criação/início/primeiro uso do dicionário vivo); senão a do registro mais antigo da
        TABELA (pendência baixa); senão a do registro mais antigo da ORIGEM (baixa); nunca a data da carga. Sem
        nenhuma evidência: NULL com `vigencia_sem_evidencia`."""
        t = p["tabela"]
        if cols is None:
            cols = continuidade.colunas_de_evidencia(
                [(c["nome"], c.get("codigo_tipo")) for c in self.lt.colunas(t)])
        por, menor = self._evidencia(t, cols)
        if chave in por:
            return por[chave]
        if menor is not None:  # estimada sem fonte própria na linha (baixa, visível)
            pend.append(("vigencia_sem_fonte", "baixa"))
            return menor
        o = self._vigencia_origem()
        if o is not None:
            pend.append(("vigencia_sem_fonte", "baixa"))
            return o
        pend.append(("vigencia_sem_evidencia", "media"))
        return None

    def _conferir_filho_pai(self):
        """Código derivado sem perder ligação (ADR 0007, 19): cada filha gravada aponta, no destino relido, para a
        linha do pai que a origem indicava (pelo conector_origem). Só contagens."""
        res, contas = {}, self.__dict__.get("_filho_pai_contas") or {}
        chaves = set(self._filho_pai) | {k[:3] for k in contas}
        for (dt, dc, pai) in sorted(chaves):
            ver, div = self._filho_pai_divergentes(dt, dc, self._filho_pai.get((dt, dc, pai)) or [])
            ver += contas.get((dt, dc, pai, "v"), 0)  # X-2: os já conferidos durante a tabela grande
            div += contas.get((dt, dc, pai, "d"), 0)
            res["%s.%s" % (dt, dc)] = {"pai": pai, "verificados": ver, "divergentes": div,
                                       "conferido": div == 0}
            if div:
                self._pendencia(pai, "*", "filho_pai_divergente", "alta")
        return res

    def _provas(self, presentes):
        """Prova de "não copiar" (ADR 0006, 1) das tabelas declaradas em `declarado/provas.tsv` presentes na origem:
        as linhas da origem (chave e valores pela regra) contra as recalculadas no destino pelo SQL da prova
        (`declarado/provas.d/<TABELA>.sql`, `{ctl}` = base de controle). Derivado: igual linha a linha; mecanismo:
        o estado carregado vale pelo menos o da origem (ex. próximo número >= último + 1); cobertura (x-provas, 17/12):
        toda linha da origem está no destino com os mesmos valores, e o que sobra no destino (de outros consumidores,
        ex. o índice de pessoas da TBPESSOA contra todas as pessoas carregadas) só é informado, sem reprovar."""
        res = {}
        for pv in self.mapa_exec.get("provas") or []:
            t = pv["tabela"]
            if t not in presentes or t not in set(self.lt.tabelas()):
                continue
            ch, vs = pv["chave"], pv["valores"]
            nomes, it = self.lt.ler_tudo(t, colunas=list(dict.fromkeys(ch + [v[0] for v in vs])))
            ger = {g["coluna"]: g.get("regra") for g in self.mapa_exec.get("colunas", []) if g["tabela"] == t}
            origem = {}
            for x in it:
                d = dict(zip(nomes, x))
                k = "|".join(self._chave(d[c]).strip() for c in ch)
                origem[k] = [sentinela.aplicar(r or ger.get(col) or "texto", d[col])[0] for col, r in vs]
            destino = {}
            for r in self._todas(pv["sql"].replace("{ctl}", self.ctl)):
                destino["|".join(self._chave(x).strip() for x in r[:len(ch)])] = list(r[len(ch):])
            if pv["tipo"] == "mecanismo":  # estado: o destino vale pelo menos a origem (numérico) ou igual
                for k, ov in origem.items():
                    dv = destino.get(k)
                    if dv is not None and all(_ao_menos(a, b) for a, b in zip(dv, ov)):
                        destino[k] = ov
            o = {k: "|".join(canon(x) for x in v) for k, v in origem.items()}
            d = {k: "|".join(canon(x) for x in v) for k, v in destino.items()}
            r = continuidade.comparar(o, d)
            if pv["tipo"] == "cobertura":  # o destino contém a origem: falta e divergência reprovam; a sobra é informada
                r["conferido"] = r["divergentes"] == 0 and r["faltando_no_destino"] == 0
            r["tipo"] = pv["tipo"]
            res[t] = r
            if not r["conferido"]:
                self._pendencia(t, "*", "prova_nao_conferida", "alta")
        return res

    def _nomes_do_controle(self):
        """J-18 (conciliação da execução 52 do ensaio_pc14: trilha_auditoria 10.681 x 0): o nome da entidade do destino
        principal (`dt` ou `dt#N`, dado pela ordem do plano) é gravado no conector_origem só na inserção da linha (o
        ON DUPLICATE KEY não troca `entidade_destino`); quando a ordem muda entre execuções (J-15b: opção `principal` e
        nova ordem da SIASSLAUDO_IMPRESSAO), o controle guarda `trilha_auditoria#6` e a conciliação lia o destino por
        `trilha_auditoria`. O nome que o controle já guarda para a tabela é reservado antes dos nomes pela ordem (só o
        principal: o secundário e o alternativo são registrados pelo nome da tabela de destino, sem sufixo)."""
        for p in self.plano:
            t, dts = p["tabela"], p["destinos"]
            if not dts or (t, dts[0]) in self.ent:
                continue
            dt = dts[0]
            fam = dt.replace("\\", "\\\\").replace("_", "\\_").replace("%", "\\%") + "#%"
            r = self._todas("SELECT entidade_destino FROM %s.conector_origem WHERE tabela_origem=%%s AND"
                            " (entidade_destino=%%s OR entidade_destino LIKE %%s) LIMIT 1" % self.ctl, (t, dt, fam))
            nome = r[0][0] if r else None
            if nome and nome not in self.usadas:
                self.usadas.add(nome)
                self.ent[(t, dt)] = nome

    def _nome_ent(self, t, dt):
        k = (t, dt)
        if k not in self.ent:
            nome, i = dt, 2
            while nome in self.usadas:
                nome, i = "%s#%d" % (dt, i), i + 1
            self.usadas.add(nome)
            self.ent[k] = nome
        return self.ent[k]

    # ----- carga de uma tabela -----
    def _regravada_na_faixa(self, tab, chave):
        """S9-C: a linha já foi regravada com esta assinatura antes da queda (faixa guardada): caminho de sempre."""
        de = (self.__dict__.get("_regravar_de") or {}).get(tab)
        if de is None:
            return False
        try:
            if int(chave) > de:
                return False
        except (TypeError, ValueError):
            return False
        self.cont["regravacao_retomada_puladas"] = self.cont.get("regravacao_retomada_puladas", 0) + 1
        return True

    def _situacao(self, tab, chave, h):
        if tab in self.__dict__.get("_regravar", ()) and not self._regravada_na_faixa(tab, chave):  # recusas-fase3 (R2c)
            ant0 = self.existente.get(tab, {}).get(chave)  # linha já carregada regravada no lugar pelo mapa atual
            if ant0 is not None and ant0[0] is not None and ant0[1] != carga.HASH_ZERO \
                    and chave not in self._excluidas.get(tab, ()):
                self.vistas.setdefault(tab, set()).add(chave)
                self._nova_atual, self._vista_atual = carga._marcas_linha(tab, chave, ant0)
                self.cont["remapeadas"] = self.cont.get("remapeadas", 0) + 1
                return "alterada", ant0
        if not self.sinc:
            return super()._situacao(tab, chave, h)
        self.vistas.setdefault(tab, set()).add(chave)
        ant = self.existente.get(tab, {}).get(chave)
        self._nova_atual, self._vista_atual = carga._marcas_linha(tab, chave, ant)  # decisão 65
        if ant is None:
            return "nova", None
        if chave in self._excluidas.get(tab, ()):
            sincronizar_mod.reativar(self, tab, chave)
        if self._retentar(tab, ant, chave):  # CONECTOR_REPROCESSAR_RECUSADAS: a recusada é tentada de novo, como nova
            return "nova", None
        if ant[1] == h:
            ja = None
            if ant[0] is None and ant[3] not in carga.FECHADAS:  # recusas-fase3: fechada (lixo ou redundante)
                ja = ant[3] or "recusa_sem_regra_registrada"
                self._pendencia(tab, chave, ja, ant[4] or "alta", recusa=True)
            self._reemitir_avisos(tab, chave, ja, recusada=ant[0] is None)  # linha igual não é reprocessada
            self.cont["puladas_iguais"] += 1
            return "igual", ant
        if ant[0] is None:  # recusada antes e mudou na origem: tenta de novo, como linha nova
            self.cont["recusadas_retentadas"] = self.cont.get("recusadas_retentadas", 0) + 1
            return "nova", None
        return "alterada", ant

    def _contar_seq(self, seqs, cont_seq, linha):
        """`#seq:<COLUNA>`: posição da linha (1..n) entre as linhas lidas com o mesmo valor da coluna, na ordem da
        leitura (a chave da origem); conta só as linhas do mesmo valor (J-5: nada fora do grupo muda o número)."""
        for col in seqs:
            k = (col, self._chave(linha[col]))
            cont_seq[k] = cont_seq.get(k, 0) + 1
            self.seq[col] = cont_seq[k]

    _MAX_INTEIRO = {"tinyint": 127, "smallint": 32767, "mediumint": 8388607, "int": 2147483647,
                    "bigint": 9223372036854775807}

    def _seq_temporaria(self, p, dts, ents):
        """I-3 (b), primeira das duas etapas da renumeração no lugar: antes de regravar a tabela, a coluna de destino de
        `#seq:<COLUNA>` que está numa chave única recebe, em toda linha já carregada por esta tabela (de-para do
        controle), um número temporário fora da faixa final (do máximo do tipo para baixo, 1 a 1 dentro do grupo da
        chave única, na ordem do id). A segunda etapa é a própria regravação linha a linha, que grava o 1..n final:
        nenhum par (grupo, número) colide no meio do caminho. Mesmo id, nada apagado. A linha que a regravação não
        alcançar (sumiu da origem, recusada agora) fica com o temporário: contada em `seq_temporaria_restante`."""
        t = p["tabela"]
        for dt, ent in zip(dts, ents):
            cols = [c["destino"] for c in p["colunas"][dt] if c["coluna"].startswith("#seq:")]
            for col in cols:
                uqs = {}
                for nome, coluna in self._todas(
                        "SELECT INDEX_NAME, COLUMN_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE()"
                        " AND TABLE_NAME=%s AND NON_UNIQUE=0 AND INDEX_NAME<>'PRIMARY' ORDER BY INDEX_NAME, SEQ_IN_INDEX",
                        (dt,)):
                    uqs.setdefault(nome, []).append(coluna)
                grupos = [[x for x in cs if x != col] for cs in uqs.values() if col in cs]
                if not grupos:
                    continue
                tipo = self._um("SELECT COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()"
                                " AND TABLE_NAME=%s AND COLUMN_NAME=%s", (dt, col)) or ""
                base = str(tipo).split("(")[0].split()[0].lower()
                teto = self._MAX_INTEIRO.get(base)
                if teto is None:
                    raise ErroCarga("I-3: %s.%s (#seq) não é inteiro: sem numeração temporária" % (dt, col))
                teto = teto * 2 + 1 if "unsigned" in str(tipo).lower() else teto
                ligadas = ("FROM `{dt}` x JOIN {ctl}.conector_origem o ON o.id_destino=x.id AND o.tabela_origem=%s"
                           " AND o.entidade_destino=%s").format(dt=dt, ctl=self.ctl)
                grp = ", ".join("x.`%s`" % g for g in grupos[0]) or "NULL"
                n_max = self._todas("SELECT MAX(n) FROM (SELECT COUNT(*) n %s GROUP BY %s) g" % (ligadas, grp),
                                    (t, ent))[0][0]
                if not n_max:
                    continue
                piso = teto - int(n_max) + 1  # faixa temporária [piso, teto]
                if int(n_max) * 2 >= teto:
                    raise ErroCarga("I-3: %s.%s sem faixa temporária livre (grupo de %d linhas, tipo %s)"
                                    % (dt, col, n_max, tipo))
                # J-12: retomável e idempotente. O temporário de cada linha é o teto menos a posição do id entre TODAS as
                # linhas ligadas do grupo: a execução pausada no meio da regravação (parte no temporário, parte já no
                # 1..n final) recebe na continuação o mesmo valor que a primeira passada deu; só muda quem não está nele.
                alvo = ("(SELECT x.id, x.`{col}` v, %s - ROW_NUMBER() OVER (PARTITION BY {grp} ORDER BY x.id) + 1 a"
                        " {lig})").format(col=col, grp=grp, lig=ligadas)
                fora = int(self._um("SELECT COUNT(*) FROM %s r WHERE r.v >= %%s AND r.v <> r.a" % alvo,
                                    (teto, t, ent, piso)) or 0)
                with self._c() as c:
                    if fora:  # temporário anterior fora da posição (o grupo mudou): passa antes por uma faixa livre
                        meio = piso - int(n_max)  # [meio, piso - 1]
                        if self._um("SELECT COUNT(*) FROM `%s` WHERE `%s` BETWEEN %%s AND %%s" % (dt, col),
                                    (meio, piso - 1)):
                            raise ErroCarga("I-3: %s.%s sem faixa temporária livre (%d temporários de execução anterior"
                                            " fora da posição, tipo %s)" % (dt, col, fora, tipo))
                        c.execute("UPDATE `{dt}` d JOIN {alvo} r ON r.id=d.id SET d.`{col}` = r.a - %s"
                                  " WHERE r.v >= %s AND r.v <> r.a".format(dt=dt, alvo=alvo, col=col),
                                  (teto, t, ent, int(n_max), piso))
                    c.execute("UPDATE `{dt}` d JOIN {alvo} r ON r.id=d.id SET d.`{col}` = r.a"
                              " WHERE NOT (r.v <=> r.a)".format(dt=dt, alvo=alvo, col=col), (teto, t, ent))
                    self.cont["seq_temporaria"] = self.cont.get("seq_temporaria", 0) + c.rowcount
                self._commit()
                self.__dict__.setdefault("_seq_temp_fim", []).append((t, dt, col, ligadas, ent, piso))

    def _seq_temporaria_restante(self):
        """I-3 (b): linhas que ficaram com o número temporário depois da regravação (visível, nunca silencioso)."""
        for t, dt, col, ligadas, ent, piso in self.__dict__.pop("_seq_temp_fim", None) or ():
            n = int(self._um("SELECT COUNT(*) %s WHERE x.`%s` >= %%s" % (ligadas, col), (t, ent, piso)) or 0)
            if n:
                self.cont["seq_temporaria_restante"] = self.cont.get("seq_temporaria_restante", 0) + n
                self._pendencia(t, "*", "sequencia_temporaria_restante", "media", "%s.%s: %d" % (dt, col, n))

    def _mover_provisorio(self, t, chave):
        """J-9: o provisório de outra entidade sob a chave da linha passa para `<chave>/<entidade>` no controle (registro e
        pendências abertas) e na memória; a chave da linha fica livre para a linha real."""
        k = self._chave_provisorio(t, chave)
        if k == chave:
            return
        with self._c() as c:
            c.execute("UPDATE %s.conector_origem SET chave_original=%%s WHERE tabela_origem=%%s AND chave_original=%%s"
                      " AND hash_linha=%%s" % self.ctl, (k, t, chave, carga.HASH_ZERO))
            c.execute("UPDATE %s.pendencia SET chave_original=%%s WHERE tabela_origem=%%s AND chave_original=%%s"
                      " AND regra='cadastro_provisorio_a_completar'" % self.ctl, (k, t, chave))
        ex = self.existente[t]
        ex[k] = ex[chave]
        del ex[chave]
        self.cont["provisorios_movidos"] = self.cont.get("provisorios_movidos", 0) + 1

    def _tabela(self, p):
        t, dts = p["tabela"], p["destinos"]
        self._lido_cab = {}  # V6: cabeçalho relido só dentro da tabela
        self._ad_lote, self._ad_chaves, self._ad_grupo, self._ad_cabeca = {}, {}, set(), {}  # revisão W1: nada da tabela anterior
        self._tab_atual = t  # batimento com as linhas processadas da tabela (carga.Batimento)
        ents = [self._nome_ent(t, dt) for dt in dts]
        self._rotulo_tab = (t, dts[0] if dts else "a tabela em carga")  # etapa "lendo as pendências anteriores"
        if t not in self.existente:  # de-para sob demanda (liberado depois da última onda que o usa)
            self._carregar_existente(t)
        self._reparo_no_inicio(p, ents[0] if ents else None)  # CPE-A
        self._local_migracao(p)  # S15-M: o local presumido existe antes da linha que o presume
        self._compl_alvo, self._compl_cache, self._compl_marcas = self._compl_alvos(p), {}, {}  # S15-M
        self._preparar(p)
        colide = self._colisoes(p)
        self._colide_maiusculo = self._colisoes_maiusculo(p)
        self._montar_grupos(p)
        self._montar_leituras(p)
        self._preparar_completar(p)
        # I-4: a mesma `#seq:<COLUNA>` em dois destinos (PRITENSGERAL: material da prescrição e componente do item de
        # protocolo; GEITEMKITRAS: item e lote do kit) conta UMA vez por linha; contada por destino, o 1..n saía 2, 4..
        seqs = list(dict.fromkeys(c["coluna"][5:] for dt in dts for c in p["colunas"][dt]
                                  if c["coluna"].startswith("#seq:")))
        self._seq_livre = self._preparar_seq_livre(p)
        self._fim_proxima = self._preparar_fim_pela_proxima(p)
        cont_seq = {}
        inicio, n = time.monotonic(), 0
        remap = t in self.__dict__.get("_regravar", ())  # recusas-fase3 (R2c): regravar no lugar, pelo caminho do Sincronizar
        suporta = (self.sinc or remap) and sincronizar_mod.suporta(self, p)
        if suporta:
            # PAR-E: o resumo atual do destino (edição desde a última execução) é lido ANTES da numeração temporária
            # desta execução; lido depois, toda linha renumerada parecia editada no destino (exec 84: 51.302 conflitos
            # falsos de GECTRVMM em `sequencia`, todos com o temporário 65535, 65534...)
            sincronizar_mod.estado_destino(self, p, ents)
        if remap:  # I-3 (b): a numeração `#seq:` regravada no lugar não colide na chave única com a numeração antiga
            self._seq_temporaria(p, dts, ents)
        blocos = {}
        # ESC-D2 (3): o principal que soma vai ao bloco também no Sincronizar (sinal de uma chamada só, sem mudar a
        # assinatura que os falsos de teste e a divisão por faixa usam)
        self.__dict__["_adiavel_somar"] = True
        try:  # PAR-A (4): o sinal nunca sobra para a próxima tabela, mesmo com exceção no `_adiavel`
            adiavel = self._adiavel(p, adotar=not suporta)
        finally:
            self.__dict__.pop("_adiavel_somar", None)
        self._rl_preparar(p, suporta and (self.sinc or remap), remap)  # ESC-C
        self._ad_chaves = {}
        if adiavel and self._ad_lote:
            self._ad_carregar()
        nulas = self._nulas_duas_fases(p)
        self._salto = self._salto_armado = self._preparar_salto(p, ents, blocos, seqs, nulas)
        self._d7_refs = self._refs_bloco(p)
        # revisão R-W (2): o filtro que compara com o pai (`comparar_pai`) também fica fora do corte do prefetch
        self._d7_filtros = [f for f in p.get("filtros") or []
                            if not f.get("passos") and not f.get("cod") and not f.get("comparar_pai")
                            and not f.get("ou") and not f.get("todas")]
        self._regravacao_parcial_inicio(p, nulas)  # S9-C
        self._gemeas_adiadas = []  # S14-R: linhas sem a gêmea lida antes (2ª fase no fim da tabela)
        for linha, ch_sem, adiada in self._linhas_com_gemeas(p):
            if adiada is not None:  # S14-R: 2ª fase da gêmea gravada depois: o estado guardado da 1ª passada
                chave, h, sit, ant, (self._nova_atual, self._vista_atual) = adiada
                prov = completar = None
                self._grp = self._grupo_linha(linha, chave)
                self._atualizar = self._desfeito = None
            else:
                if n and n % LOTE_COMMIT == 0:
                    self._regravacao_parcial_marcar()  # S9-C: a faixa já regravada, no mesmo commit das linhas
                    # commit do lote ENTRE linhas, no começo da seguinte: vale também para a linha que sai pelo
                    # `continue` (igual, alterada, filtrada). Antes só a linha gravada chegava ao commit do fim do laço,
                    # e a tabela toda "igual" (execução 25: 6,2 milhões de linhas) segurava a transação, o buffer das
                    # pendências reemitidas e a janela das reemitidas até o fim, sem batimento nem pausa
                    self._commit()
                n += 1
                chave = ch_sem or "|".join(self._chave(linha[c]) for c in p["chave"])
                self._regravacao_parcial_vista(chave)
                self._contar_seq(seqs, cont_seq, linha)
                h = self.__dict__.get("_h_salto") or self._hash_dependente(
                    chave, bytes.fromhex(hash_linha([linha[c] for c in p["lidas"]])))
                if self._bloco is not None:
                    hb = blocos.get(self._bloco)
                    if hb is None:
                        hb = blocos[self._bloco] = sincronizar_mod.HashBloco()
                    if isinstance(hb, list):  # bloco que o salto já guardou como lista (não acontece; por segurança)
                        hb.append(h)
                    else:
                        hb.add(h)
                self._grp = self._grupo_linha(linha, chave)
                prov = self.existente.get(t, {}).get(chave)
                completar = None
                if prov and prov[0] is not None and prov[1] == carga.HASH_ZERO and PROVISORIO.get(t) == dts[0]:
                    # cadastro provisório (criado pelo L3 para um atendimento antes desta tabela): a linha real o
                    # COMPLETA (UPDATE do principal, mesmo id), em vez de ficar como alteração à espera do Sincronizar
                    completar = prov[0]
                    del self.existente[t][chave]
                elif prov and prov[0] is not None and prov[1] == carga.HASH_ZERO and t in PROVISORIO:
                    # J-9: provisório de OUTRA entidade (TBCBOPRO: profissional; o principal é a inscrição) guardado sob
                    # a chave da linha por carga anterior: vai para a chave própria `<chave>/<entidade>` (mesmo id, o
                    # atendimento continua ligado a ele) e a linha real entra como nova no principal
                    self._mover_provisorio(t, chave)
                sit, ant = self._situacao(t, chave, h)
                if p.get("gemeas") and ant is not None and ant[0] is not None:  # correção R2b: gêmea já gravada
                    self._marcar_gemeas(p, linha)
                self._atualizar = self._desfeito = None
            if sit == "alterada" and (self.sinc or remap):
                if suporta:
                    self._atualizar = ant
                else:  # estrutura que o Sincronizar ainda não reaplica (cabeçalho agrupado): visível, nunca silenciosa
                    self.cont["alteradas_aguardam"] += 1
                    self._pendencia(t, chave, "alteracao_aguarda_sincronizar", "baixa")
            if sit != "nova" and self._atualizar is None:
                if ant[0] is not None:
                    falta = self._secundarias_a_completar(p, chave) if sit != "alterada" else ()
                    if falta:  # conta-itens-3: secundário declarado depois da carga: nasce agora, principal intocado
                        self._completar_secundarias(t, chave, h, p, dts, ents, linha, ant[0], falta)
                    self._secundarias_ja_carregadas(p, ents, chave, sit, ant)
                    if nulas and sit == "igual":
                        self._readiar(p, linha, chave, ant, nulas)
                    if sit == "igual":
                        self._readiar_anulaveis(p, linha, chave, ant)
                elif ant[3]:
                    self._prop_recusa(t, chave, ant[3], ant[4] or "alta")
                continue
            if chave in colide:
                vals, campos, pend, recusa, adiadas = None, None, [], ("codigo_colisao_caixa", "media"), []
            else:
                # conta-itens-2: item de tabela licenciada liga ao espelho; Y1: na ordem declarada, com a TUSS
                ligado, sem_esp, pl, _tu = self._tentar_ligacoes(p, linha)
                ligado, pl = self._ligacao_no_sincronizar(t, chave, p, dts[0], ligado, pl)
                if ligado is not None and (self._atualizar is None or self._atualizar[0] == ligado):
                    _v, cl, _p, rv, _a = self._valores(p, linha, chave)
                    if rv:  # linha inválida: segue o caminho normal (recusada pela regra dela), nunca ligada
                        ligado = None
                if ligado is not None and (self._atualizar is None or self._atualizar[0] == ligado):
                    # o resumo é o relido do item do espelho (como na adoção): a conciliação confere a ligação
                    nomes = cl[dts[0]][0][0]
                    # V6B: o item do espelho já está no banco e o bloco só tem INSERT de linhas novas: lido sem esvaziar
                    cs = list(self._sem_esvaziar("SELECT %s FROM `%s` WHERE id=%%s" % (
                        ", ".join("`%s`" % c for c in nomes), dts[0]), (ligado,))[0])
                    hd = hashlib.sha256("|".join(canon(x) for x in cs).encode()).digest()

                    difs = personalizacao_perdida(nomes, cl[dts[0]][0][1], cs)
                    for col in difs:  # o que o hospital personalizou e o item do espelho não guarda (sem destino)
                        k = "personalizacao_sem_destino_" + col
                        self.cont[k] = self.cont.get(k, 0) + 1

                    def ligar(ligado=ligado, hd=hd, difs=difs, vs=_v, cl=cl, pl=_p):
                        self._pendencia(t, chave, "ligado_espelho", "baixa")
                        if difs:
                            self._pendencia(t, chave, "personalizacao_hospital_sem_destino", "media")
                        self._registrar(t, chave, ents[0], ligado, h, hd)
                        if len(dts) > 1:  # conta-itens-3: os secundários são do cliente (item faturável do item)
                            for x in pl:
                                self._pendencia(t, chave, *_pa(x))
                            self._secundarias_ligado(t, chave, h, p, dts, ents, ligado, vs, cl)
                    self.cont["ligadas_espelho"] = self.cont.get("ligadas_espelho", 0) + 1
                    if os.environ.get("CONECTOR_SEM_LOTE") == "1" or len(dts) > 1 and not (
                            adiavel and sit == "nova" and completar is None
                            and self._ligado_adiavel(t, p, dts, ligado, _v, cl)):
                        ligar()
                    else:
                        self._linha_adiada(t, chave, ents[0], h, ligar)
                    tabela(self.origem, ents[0], ResumoOrigem)[chave] = hd.hex()
                    if self._fila and self._fila[-1]["linha"][:2] == (t, chave):
                        self._fila[-1]["origem"] = [(ents[0], chave)] + [
                            (ents[i], chave + ("/" + suf if suf else "")) for i in range(1, len(dts))
                            for suf, _ in _v.get(dts[i]) or ()]
                    continue
                pf = []  # pai do filtro inexistente/ambíguo: recusada pela regra do pai (média), nunca gravada
                fora = next((f for f in p.get("filtros") or [] if not self._cond(linha, f, pf)), None)
                if sem_esp is not None:
                    vals, campos, pend, recusa, adiadas = None, None, [], sem_esp, []
                elif fora is not None:  # so_se: fora do filtro da carga, nunca gravada (pendência baixa, visível)
                    recusa = pf[0] if pf else (fora["regra"] or FILTRO_PADRAO, "baixa")
                    if not pf and recusa[0] == "licenca_nao_comprovada":
                        recusa = self._licenca_espelho(t, chave, recusa)
                    vals, campos, pend, adiadas = None, None, [], []
                else:
                    self._col_atual = None
                    self.__dict__["_gemea_falta"] = None
                    vals, campos, pend, recusa, adiadas = self._valores(p, linha, chave)
                    if adiada is None and self.__dict__.get("_gemea_falta") == (t, chave) \
                            and self._gemea_adiavel(p, seqs, sit, completar):
                        # S14-R: a prova `redundante_gemea:` faltou só porque a gêmea vem DEPOIS na leitura; a linha
                        # volta na 2ª fase (fim da tabela), sem nada gravado nem pendência emitida nesta passada
                        marcas = (self.__dict__.get("_nova_atual"), self.__dict__.get("_vista_atual"))  # decisão 65
                        self._gemeas_adiadas.append((linha, (chave, h, sit, ant, marcas)))
                        continue
                    if recusa is not None and self.__dict__.get("_col_atual") is not None:
                        rc = [recusa]  # W1: recusa de coluna (ex.: `exige_dominio`) com o detalhe da coluna
                        _detalhar(rc, 0, self._col_atual)
                        recusa, self._col_atual = rc[0], None
                    pend = list(pend) + pl  # licenciado sem item no espelho: entra como próprio, com a pendência
                    pend += [x for x in dict.fromkeys(pf) if x not in pend]  # recusas-fase3: `?pai_ausente=dentro`
                    if not recusa:
                        recusa = self._adocao_presumida(p, vals, campos, pend)
                if not recusa and self._desdobrado(p, dts[0]) and not vals[dts[0]]:
                    recusa = ("sem_item_a_gravar", "baixa")  # nada a gravar: visível, conta como recusada
            aplicar = []  # recusas-fase3 (R2b): `aplicar_em` (ids das linhas do principal que a linha atualiza)
            if not recusa and chave not in colide and vals is not None:
                aplicar, ra = self._alvos_aplicar(p, linha, vals)
                recusa = recusa or ra
            sd = None  # recusas-fase3 (R3a): `senao_destino:<dt>` (a linha sem o destino grava só no alternativo)
            pdv = False  # PAR-C: o pai foi ao alternativo dele (prova de que o principal antigo estava errado)
            if vals is not None and (not recusa or recusa[0] == "aplicar_em_sem_linha"):
                pdv = any(x[0] == "pai_desviado" for x in pend)
                sd = self._senao_destino(p, dts, vals, campos, pend, recusa)
                if sd is not None:
                    recusa, aplicar = None, []
                    if sd[0] == dts[0]:  # J-2: os filhos desta linha não ligam ao id do alternativo
                        self._registrar_desvio(t, chave, sd[1])
            if recusa and self._atualizar is not None:  # a linha antiga fica como estava, à espera da correção
                self._pendencia(t, chave, *_pa(recusa), recusa=True)
                self._pendencia(t, chave, "alteracao_recusada_aguarda_correcao", "media")
                self._secundarias_ja_carregadas(p, ents, chave, "alterada", self._atualizar)
                continue
            if recusa:
                if completar is not None:  # o provisório fica como estava, com a regra da linha real
                    self.existente[t][chave] = prov
                    self._pendencia(t, chave, *_pa(recusa), recusa=True)
                    self.cont["provisorios_nao_completados"] = self.cont.get("provisorios_nao_completados", 0) + 1
                    tabela(self.origem, ents[0], ResumoOrigem)[chave] = (prov[2].hex() if prov[2]
                                                                         else "sem_resumo_gravado")
                    continue
                if os.environ.get("CONECTOR_SEM_LOTE") == "1":
                    self._recusar(t, chave, ents[0], h, *_pa(recusa))
                else:  # o registro da recusa vai no lote do bloco (nenhuma inserção no destino)
                    self._linha_adiada(t, chave, ents[0], h, lambda: self._recusar(t, chave, ents[0], h, *_pa(recusa)))
                self._prop_recusa(t, chave, *recusa)
                continue
            dif = [x for x in pend if getattr(x, "adia", False)]  # recusas fase 3: `pendencia_se_nulo` adiada
            for x in pend:
                if not getattr(x, "adia", False):
                    self._pendencia(t, chave, *_pa(x))
            hds, cabs, desf = [], [], self._desfeito

            # J-20: colunas do destino que ficaram nulas por referência não resolvida (pai pendente, ambíguo ou
            # inexistente) nesta linha: na adoção com `ultima_vence:`, o NULL de `adotar_nulo:` só casa se for da origem
            pnul = _nulos_por_pendencia(pend)

            def gravar(aplicar=aplicar, sd=sd, fixas=frozenset(getattr(self, "_fixas", ())), dif=tuple(dif),
                       pnul=pnul, pdv=pdv):
                ids, adot = {}, {}  # adot: destino adotado nesta linha (R2b, somar_na_adocao)
                reler = self.__dict__.get("_rl_rid")  # ESC-C: a linha regravada em bloco (`_rl_decidir`)
                dif_feitas = set()
                for x in dif:  # destino da coluna sem linha a gravar: a coluna fica nula (pendência como antes)
                    if not vals.get(x.col[0]):
                        dif_feitas.add(id(x))
                        self._pendencia(t, chave, *_pa(x))
                ids_rot = {}        # R4: (destino desdobrado, rótulo) -> id do item gravado ou adotado

                def id_de(ref, suf):
                    return self._id_por_rotulo(p, ids, ids_rot, ref, suf)
                alt_p = sd[1] if sd and sd[0] == dts[0] else None  # R3a: o alternativo faz as vezes do principal
                alts = {(o or {}).get("senao_destino", {}).get("destino") for o in (p.get("opcoes") or {}).values()}
                alts.discard(None)
                # R3a (correção): no Sincronizar, a entidade em que a linha está registrada (principal ou alternativo)
                ent_ant = self._ent_registrada(t, chave) if alts and self._atualizar is not None else None
                # ESC-B2 (caso a): registro duplo de carga anterior à J-2 (principal e `<chave>/<alt>`): a linha
                # desviada hoje segue o id do alternativo que já existe e o principal antigo sai (`_retirar_anterior`)
                dup = sai0 = None
                if alt_p and ent_ant is not None and ent_ant != alt_p and self._atualizar[0] is not None:
                    a = self.existente.get(t, {}).get("%s/%s" % (chave, alt_p))
                    dup = a[0] if a is not None and a[0] is not None and vals.get(alt_p) else None
                    # PAR-C: só o principal (sem `<chave>/<alt>`), gravado antes do desvio do pai: com a prova da
                    # condição (pai desviado ou `destino_se` do alternativo) o alternativo nasce e o principal sai
                    if dup is None and ent_ant == ents[0] and vals.get(alt_p) and (
                            pdv or (p.get("opcoes") or {}).get(alt_p, {}).get("se")):
                        sai0 = self._atualizar
                    elif dup is None:
                        self._pendencia(t, chave, "destino_alternativo_principal_mantido", "media")
                del hds[:], cabs[:]
                ops = p.get("opcoes") or {}
                ordem = p.get("ordem_gravacao")  # recusas-fase2 (M4): `antes` pela dependência de @id:
                if not ordem:
                    ordem = [i for i, dt in enumerate(dts) if (ops.get(dt) or {}).get("antes")]
                    ordem += [i for i in range(len(dts)) if i not in ordem]
                for i in ordem:
                    dt = dts[i]
                    primeiro, itens_principal = None, i == 0 and self._desdobrado(p, dt)
                    for (suf, v), (nomes, cs) in zip(vals[dt], campos[dt]):
                        for c in p["colunas"][dt]:
                            if c["coluna"] == "@id":
                                v[c["destino"]] = ids[dts[0]]
                            elif c["coluna"].startswith("@id:") and (c.get("presumida") or c.get("senao")):
                                # recusas-fase3: concorrente presumido (ou `senao`, sem presunção): só sem valor e
                                # com o secundário gravado/adotado nesta linha
                                if v.get(c["destino"]) is None and id_de(c["coluna"][4:], suf) is not None:
                                    v[c["destino"]] = id_de(c["coluna"][4:], suf)
                                    if c["destino"] in nomes:  # recusas fase 3: o resumo com o valor gravado
                                        cs[nomes.index(c["destino"])] = v[c["destino"]]
                                    if c.get("presumida"):
                                        self._pendencia(t, chave, "valor_presumido", "baixa")
                            elif c["coluna"].startswith("@id:"):
                                v[c["destino"]] = id_de(c["coluna"][4:], suf)
                        op = (p.get("opcoes") or {}).get(dt) or {}
                        agrupado = anterior = parcela = False  # ESC-D2: parcela somada no registro (principal)
                        if i == 0 and completar is not None:
                            rid, adotado = self._gravar_ou_adotar(dt, dict(v, id=completar), None, True)
                            self.cont["provisorios_completados"] = self.cont.get("provisorios_completados", 0) + 1
                        elif i == 0 and aplicar:  # R2b: atualiza as linhas existentes (também no Sincronizar)
                            rid, adotado = self._aplicar_em(t, chave, dt, v, op, aplicar), True
                        elif op.get("agrupar"):  # cabeçalho do grupo: a primeira linha gravada cria, as outras usam
                            rid, anterior = self._cabecalho(t, dt, chave, i == 0)
                            agrupado, adotado = rid is not None, False
                            if not agrupado:
                                if op.get("adotar"):  # rodada 6: contador que já existe é adotado (maior vence)
                                    self._linha = (t, chave)
                                    rid, adotado = self._gravar_ou_adotar(dt, v, op["adotar"], False,
                                                                          op.get("adotar_maior") or (), fixas=fixas,
                                                                          nulo=op.get("adotar_nulo") or ())
                                else:
                                    rid = self._inserir(dt, v)
                                cabs.append(((t, self._grp[0]), rid))
                        else:
                            self._linha = (t, chave)
                            kx = chave if i == 0 and not itens_principal else "%s/%s%s" % (
                                chave, dt, "/" + suf if suf else "")
                            manter = False
                            if op.get("somar_compl") and op.get("complementa") and v.get("id") is not None:
                                self._somar_complemento(t, chave, dt, op, v)  # S8-C2: a soma das parcelas do pai
                            if dt == alt_p:  # R3a (correção): desviada no Sincronizar: o MESMO id do alternativo
                                kx = chave
                                alvo = self._atualizar[0] if self._atualizar is not None and ent_ant == dt else dup
                            elif i == 0:
                                alvo = sincronizar_mod.alvo(self, t, kx, dt, op) if self._atualizar is not None else None
                                if alvo is None and op.get("cria") and v.get("id") is None \
                                        and self._atualizar is not None:
                                    alvo = self._atualizar[0]  # R2a: a linha que a migração CRIOU segue a origem
                                if ent_ant in alts:  # R3a (correção): estava desviada: o principal nasce agora,
                                    alvo = None      # nunca UPDATE do principal com o id do alternativo
                            else:  # secundário: também na ligação desfeita (o mesmo id, nunca um segundo com a chave)
                                alvo, manter = self._alvo_secundario(t, kx, dt, op, v, desf)
                            if manter:  # dono de um secundário que outra linha adotou: fica como está, visível
                                rid, adotado = alvo, True
                                self._pendencia(t, chave, "secundario_compartilhado_mantido", "media")
                            elif alvo:  # Sincronizar: a origem vence (UPDATE do mesmo id); edição do destino guardada
                                if op.get("somar_chave"):  # correção R2b: a soma das variantes, refeita
                                    # (ESC-D: também no principal, cuja chave não leva `/<destino>`)
                                    self._soma_das_variantes(t, chave, dt, op, v, alvo, None if i else dts[1:])
                                sincronizar_mod.conflito(self, t, kx, dt, alvo, nomes, v)
                                rid, adotado = sincronizar_mod.atualizar(
                                    self, dt, alvo, v, [str(x) for x in cs if isinstance(x, _PADRAO)]), False
                                self._ad_chave_nova(dt, v)  # ESC-D2: a chave nova do registro atualizado conta no bloco
                            elif op.get("complementa") and self._atualizar is not None and v.get("id") is not None:
                                # complementa no Sincronizar: a edição do destino nessas colunas vai ao conflito
                                self._complemento_resumo(nomes, cs, self._complemento_preserva(t, chave, dt, op, v))
                                sincronizar_mod.conflito(self, t, kx, dt, v["id"], nomes, v)
                                rid, adotado = sincronizar_mod.atualizar(self, dt, v["id"], v), False
                            else:
                                # R2b: variante de grafia do lote adotado (secundário com o principal adotado); ESC-D:
                                # no PRINCIPAL, a outra linha da origem com a mesma chave única (parcela do mesmo lote)
                                rid = self._somar_na_adocao(t, chave, dt, v, op, None if i else "parcelas_somadas_no_registro") \
                                    if op.get("somar_chave") and (adot.get(dts[0]) if i else True) else None
                                adotado = rid is not None
                                parcela = adotado and not i  # ESC-D2 (6): parcela, nunca `adotado_existente`
                                # J-20 (decisões 141 e 142): o componente que não resolveu (NULL por pendência) nunca
                                # adota a versão de outro componente: grava a própria (a colisão segue visível)
                                ad_ok = not _adocao_barrada(op, dt, pnul)
                                if rid is None and not ad_ok:
                                    rid, adotado = self._gravar_ou_adotar(dt, v, None, False, fixas=fixas)
                                    self._marcar_barrada(dt, rid)  # revisão CPE-E3: nem adota nem é adotado
                                if rid is None and op.get("complementa") and v.get("id") is not None:
                                    self._complemento_resumo(nomes, cs, self._complemento_preserva(t, chave, dt, op, v))
                                if rid is None:
                                    rid, adotado = self._gravar_ou_adotar(
                                        dt, v, op.get("adotar"), op.get("complementa") and v.get("id") is not None,
                                        ativo=op.get("adotar_ativo") or (), fixas=fixas,
                                        nulo=op.get("adotar_nulo") or (),  # R2a: sem id, cria
                                        ultima=_ordem_versao(linha.get(op["ultima_vence"]), chave)
                                        if op.get("ultima_vence") else None, ordem_col=op.get("ultima_vence"),
                                        implicito=op.get("adotar_implicito") or ())
                        for x in dif:  # recusas fase 3: a coluna ficou nula mesmo com o `@id:` (senao): a pendência
                            if x.col[0] == dt and v.get(x.col[1]) is None and id(x) not in dif_feitas:
                                dif_feitas.add(id(x))
                                self._pendencia(t, chave, *_pa(x))
                        if "id" in nomes and cs[nomes.index("id")] is _ID_CRIADO:
                            cs[nomes.index("id")] = rid  # recusas fase 3: a linha criada, com o id gravado
                        adot[dt] = adot.get(dt) or adotado
                        for c in p["colunas"][dt]:  # filho -> pai de código derivado (ADR 0007, 19)
                            if c.get("pai_derivado") and v.get(c["destino"]) is not None and not adotado:
                                self._filho_pai.setdefault((dt, c["destino"], c["pai_derivado"]), []).append(
                                    (rid, v[c["destino"]]))
                        pad = [x for x in cs if isinstance(x, _PADRAO)]
                        if agrupado:  # o resumo é o cabeçalho no destino; anterior com agregado mudado: pendência
                            self.cont["agrupadas"] = self.cont.get("agrupadas", 0) + 1
                            maiores = [m for m in (op.get("adotar_maior") or ()) if v.get(m) is not None]
                            if maiores:  # rodada 6: o contador do cabeçalho já existente também só avança (Sincronizar)
                                with self._c() as c:
                                    c.execute("UPDATE `%s` SET %s WHERE id=%%s" % (dt, ", ".join(
                                        "`%s`=GREATEST(COALESCE(`%s`, %%s), %%s)" % (m, m) for m in maiores)),
                                        [x for m in maiores for x in (v[m], v[m])] + [rid])
                            lido = self._lido_cabecalho(dt, rid, nomes, maiores)
                            if anterior and any(not isinstance(a, _PADRAO) and n not in maiores and canon(a) != canon(b)
                                                for n, a, b in zip(nomes, cs, lido)):
                                if self.sinc:  # a origem vence: agregados recalculados de todas as linhas lidas do grupo
                                    self._lido_cab.pop((dt, rid), None)
                                    sincronizar_mod.atualizar(self, dt, rid, {
                                        n: x for n, x in v.items() if n not in maiores and n != "id"},
                                        [str(x) for x in cs if isinstance(x, _PADRAO)])
                                    self.sinc_res["cabecalhos_recalculados"] = self.sinc_res.get(
                                        "cabecalhos_recalculados", 0) + 1
                                    lido = list(self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (
                                        ", ".join("`%s`" % c for c in nomes), dt), (rid,))[0])
                                else:
                                    self._pendencia(t, chave, "grupo_divergente_aguarda_sincronizar", "media")
                            cs = lido
                        elif adotado:  # nada é sobrescrito: o resumo é o que está no destino
                            if not parcela:  # ESC-D2 (6): a parcela somada já tem `parcelas_somadas_no_registro`
                                self._pendencia(t, chave, "adotado_existente", "baixa")
                                self.cont["adotadas"] = self.cont.get("adotadas", 0) + 1
                            if nomes and self._adiando and dt in (getattr(self, "_ad_cabeca", None) or {}):
                                cs = self._lido_cabecalho(dt, rid, nomes, ())  # M2: o cabeçalho, sem esvaziar
                            elif nomes and reler == rid:  # ESC-C: relido no bloco, depois do UPDATE em lote
                                cs = None
                            elif nomes:
                                cs = list(self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (
                                    ", ".join("`%s`" % c for c in nomes), dt), (rid,))[0])
                        elif pad:
                            self.cont["padrao_do_destino"] = self.cont.get("padrao_do_destino", 0) + len(pad)
                            lido = dict(zip(pad, self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (
                                ", ".join("`%s`" % c for c in pad), dt), (rid,))[0]))
                            cs = [lido[x] if isinstance(x, _PADRAO) else x for x in cs]
                        hd = _HD_RELER if cs is None else hashlib.sha256("|".join(canon(x) for x in cs).encode()).digest()
                        k = chave if (i == 0 and not itens_principal) or dt == alt_p else "%s/%s%s" % (
                            chave, dt, "/" + suf if suf else "")
                        self._registrar(t, k, dts[i] if i else ents[0], rid, h, hd)  # R3a: alt_p, chave da linha
                        if cs is None:
                            self._fila[-1].setdefault("reler", []).append((
                                dt, rid, tuple(nomes), t, k, dts[i] if i else ents[0], ents[i],
                                chave + ("/" + suf if suf else ""), len(self._fila[-1]["reg"]) - 1))
                        hds.append((ents[i], chave + ("/" + suf if suf else ""), hd))
                        primeiro = primeiro or rid
                        if suf:
                            ids_rot[(dt, suf)] = rid
                    if itens_principal and not alt_p:  # a linha: id do primeiro item, resumo dos itens (fora da soma)
                        self._registrar(t, chave, ents[0], primeiro, h, hashlib.sha256(
                            b"".join(x[2] for x in hds if x[0] == ents[0])).digest())
                    ids[dt] = primeiro
                if dup is not None and ids.get(alt_p) is not None:  # ESC-B2 (caso a): o principal antigo sai
                    self._retirar_anterior(t, chave, alt_p, dts[0], self._atualizar[0], ents[0])
                elif sai0 is not None and ids.get(alt_p) is not None:  # PAR-C: idem, sem o registro do alternativo
                    self._retirar_anterior(t, chave, alt_p, dts[0], sai0[0], ents[0], h_sai=sai0[1])
                return [ids.get(dt) for dt in dts]
            self._adiar_linha = (adiavel and sit == "nova" and self._atualizar is None and completar is None
                                 # revisão CPE-E3: a linha barrada (J-20) marca o registro dela: linha a linha
                                 and not any(_adocao_barrada((p.get("opcoes") or {}).get(d) or {}, d, pnul) for d in dts)
                                 and not any(isinstance(x, _PADRAO) for dt in dts for _, cs in campos[dt] for x in cs)
                                 and not dif  # recusas fase 3: a adiada se registra pelo resultado da linha
                                 and (not self._ad_lote or self._ad_livre(vals))  # V1-a: adoção só linha a linha
                                 and self._grupo_pronto(t)  # V6B: o cabeçalho do grupo é criado linha a linha
                                 and self._cabe_no_bloco(p, dts, vals))  # V6B: a recusa de campo, linha a linha
            self._rl_rid = None
            if (self._rl is not None and not self._adiar_linha and self._atualizar is not None and completar is None
                    and not aplicar and sd is None and not dif and chave not in colide and len(vals[dts[0]]) == 1
                    # S9-C: o padrão do destino no PRINCIPAL não tira a linha do bloco. Com `ultima_vence:` o principal
                    # vai sempre por `_gravar_ou_adotar` -> `_ultima_vence` (sincronizar.alvo = None), que só grava as
                    # colunas de `v` (a de padrão nunca está em `v`) e relê o resumo do registro adotado: o mesmo efeito
                    # da linha a linha. Antes, `lancamento_retroativo` sem justificativa (6.278.543 de 6.279.243 horários)
                    # mandava toda linha da PRCHKGERAL à linha a linha (~10 idas ao banco, ~350 linhas/s na exec 91).
                    # O secundário com padrão segue fora do bloco (`_rl_secundarios`: o UPDATE dele usaria DEFAULT)
                    and self._rl_secundarios(t, chave, vals, campos)):
                self._rl_rid = self._rl_decidir(t, chave, self._atualizar, vals[dts[0]][0][1], pnul)  # ESC-C
                self._adiar_linha = self._rl_rid is not None
            rl_linha = self._rl_bloco = self._rl_rid is not None
            self._cab_novo = []  # M2: cabeçalho adotado resolvido pela linha (vale só com a linha gravada)
            try:
                ids = self._linha_nova(t, chave, ents[0], h, gravar)
                if not ids:  # recusas fase 3: linha recusada (restrição): a `pendencia_se_nulo` adiada fica, como antes
                    for x in dif:
                        self._pendencia(t, chave, *_pa(x))
            finally:
                self._adiar_linha = self._rl_bloco = False
            if rl_linha:
                if self._rl_rid is not None:  # a linha decidida não passou pela regravação em bloco: erro do motor
                    raise ErroCarga("regravação em bloco não aplicada em %s %s" % (t, chave))
                self.cont["regravadas_em_bloco"] = self.cont.get("regravadas_em_bloco", 0) + 1  # S9-C: a prova no resumo
                a_rl = self._atualizar

                def ao_falhar(t=t, chave=chave, a=a_rl):  # como a linha a linha: a linha antiga fica, à espera
                    self._registrar(t, chave, self._ent_do_id_antigo(p, t, chave, a[0], ents[0]), a[0], a[1], a[2])
                    self._secundarias_ja_carregadas(p, ents, chave, "alterada", a)
                if self._fila and self._fila[-1]["linha"][:2] == (t, chave):
                    self._fila[-1]["ao_falhar"] = ao_falhar
            elif self._rl is not None:  # gravação linha a linha nesta tabela: o lido em lote pode ter mudado
                self._rl_cache.clear()
            if ids:
                if p.get("gemeas") and ids[0] is not None:
                    self._marcar_gemeas(p, linha)
                self._cab.update(cabs)
                for dt, k, rid in self._cab_novo:  # M2
                    if rid is not None and dt in (getattr(self, "_ad_cabeca", None) or {}):
                        self._ad_cabeca[dt][k] = rid
                if self._atualizar is not None and ids[0] is not None:  # ESC-B2 (caso b): o alternativo antigo sai
                    alt0 = (((p.get("opcoes") or {}).get(dts[0]) or {}).get("senao_destino") or {}).get("destino")
                    a = self.existente.get(t, {}).get("%s/%s" % (chave, alt0)) if alt0 in dts else None
                    if a is not None and a[0] is not None and vals is not None and not vals.get(alt0):
                        self._retirar_anterior(t, chave, alt0, alt0, a[0], ents[dts.index(alt0)])
                for ent, k, hd in hds:
                    tabela(self.origem, ent, ResumoOrigem)[k] = hd.hex()
                a0 = len(self.adiadas)
                for dt, dc, ref, cpai in adiadas:
                    if ids[dts.index(dt)] is not None:
                        self.adiadas.append((dt, dc, ids[dts.index(dt)], ref, cpai, t, chave))
                if self._fila and self._fila[-1]["linha"][:2] == (t, chave) and "fim" in self._fila[-1]:
                    self._fila[-1]["origem"] = [(ent, k) for ent, k, _ in hds]
                    self._fila[-1]["adiadas"] = (a0, len(self.adiadas))
            elif self._atualizar is not None:  # restrição ao reaplicar: a linha antiga fica, à espera da correção
                a = self._atualizar
                self._registrar(t, chave, self._ent_do_id_antigo(p, t, chave, a[0], ents[0]), a[0], a[1], a[2])
                self._secundarias_ja_carregadas(p, ents, chave, "alterada", a)
            elif completar is not None:  # restrição do destino ao completar: o provisório fica como estava
                self._registrar(t, chave, ents[0], prov[0], prov[1], prov[2])
                self.cont["provisorios_nao_completados"] = self.cont.get("provisorios_nao_completados", 0) + 1
                tabela(self.origem, ents[0], ResumoOrigem)[chave] = prov[2].hex() if prov[2] else "sem_resumo_gravado"
            else:
                self.prop.registrar(t, chave, self.existente[t][chave][3] or "recusada", "critica")
        self._atualizar = None
        self._rg_parc = None  # S9-C: a faixa não passa para a próxima tabela
        self._rl, self._rl_rid, self._rl_cache = None, None, {}
        self._rl_lote, self._rl_pos = [], {}
        self._ad_chaves, self._ad_lote = {}, {}
        self.__dict__.pop("_compl_vistos", None)  # S8-CC (2): os vistos da tabela saem ao fim dela
        if self._salto is not None:
            n += self._salto["linhas"]
        self._salto = self._h_salto = self._salto_armado = None
        self._d7_refs = self._d7_filtros = None
        if blocos:
            sincronizar_mod.blocos(self, t, blocos)
        self._seq_temporaria_restante()  # I-3 (b): o temporário que a regravação não alcançou fica visível
        self._commit()
        if self._faixa_lim is None:  # tabela inteira: os avisos anteriores dela não servem mais (relidos se voltar)
            self._avisos_ant.pop(t, None)
        seg = time.monotonic() - inicio
        ant = self.por_tabela.get(t) if self._faixa_lim is not None else None
        if ant:  # outra faixa da mesma tabela neste gravador: soma
            n, seg = n + ant["linhas"], seg + ant["segundos"]
        self.por_tabela[t] = {"linhas": n, "segundos": round(seg, 3),
                              "linhas_por_segundo": round(n / seg, 1) if seg > 0 else None}

    # ----- salto de blocos iguais (diferencial) -----
    def _preparar_salto(self, p, ents, blocos, seqs, nulas):
        """Contexto do salto de blocos da tabela, ou None (caminho linha a linha de sempre). Só no diferencial
        (há estado guardado da tabela e resumo de bloco guardado), chave inteira única lida em ordem de id, e nada
        que dependa de ver cada linha nesta execução: contador por sequência (`#seq:`), cabeçalho agrupado (agregados
        recalculados de todas as linhas lidas) e coluna em duas fases (referência adiada refeita da linha)."""
        t = p["tabela"]
        if t in self.__dict__.get("_regravar", ()):  # recusas-fase3 (R2c): a tabela regravada passa linha a linha
            return None
        if not salto_ligado() or not self.existente.get(t) or seqs or self._grupos or nulas or len(p["chave"]) != 1:
            return None
        guardados = {int(b): (bytes(h), int(n)) for b, h, n in self._todas(
            "SELECT bloco, hash_bloco, linhas FROM %s.conector_bloco WHERE tabela_origem=%%s" % self.ctl, (t,))}
        if not guardados:
            return None
        # chaves com pendência aberta grave (recusa) na tabela: o bloco que tem uma é reprocessado linha a linha. O
        # mesmo conjunto que a reemissão dos avisos carrega uma vez por tabela (agrupado pela chave, índice da
        # pendência por tabela e situação)
        self._reemitir_avisos(t, "\x00")  # carrega self._avisos_ant[t] (nenhuma chave real é "\x00")
        graves = {k for k, rs in self._avisos_ant.get(t, {}).items() if any(g in ("critica", "alta") for _, g in rs)}
        return {"tabela": t, "ents": ents, "blocos": blocos, "guardados": guardados, "graves": graves, "linhas": 0}

    def _saltar_bloco(self, p, ini, ls, hs):
        """Bloco `ini` (10 mil ids) inteiro igual ao da execução anterior: pulado sem passar linha a linha, com o MESMO
        efeito da linha "igual" (chave vista, soma da origem pelo que foi gravado, avisos reemitidos, puladas_iguais).
        Exige, nesta ordem: resumo do bloco guardado igual ao calculado agora e mesma contagem de linhas (nenhuma
        linha nova nem apagada no bloco); e cada linha já carregada (com destino), com o mesmo hash, sem exclusão
        lógica, sem recusa aberta grave e sem secundário a completar. Qualquer dúvida: False (linha a linha)."""
        sx = self._salto
        t = sx["tabela"]
        g = sx["guardados"].get(int(ini))
        if g is None or g[1] != len(hs) or not hs:
            return False
        if bytes.fromhex(hash_bloco([h.hex() for h in hs])) != g[0]:
            return False
        ex, exc, graves = self.existente.get(t, {}), self._excluidas.get(t, ()), sx["graves"]
        ch = p["chave"][0]
        chaves = [self._chave(d[ch]) for d in ls]
        for chave, h in zip(chaves, hs):
            ant = ex.get(chave)
            if (ant is None or ant[0] is None or ant[1] != h or ant[1] == carga.HASH_ZERO or chave in exc
                    or chave in graves or self._secundarias_a_completar(p, chave)):
                return False
        vistas = self.vistas.setdefault(t, set())
        for d in ls if p.get("gemeas") else ():  # S14-R: a linha do bloco pulado também é gêmea gravada
            self._marcar_gemeas(p, d)
        for chave in chaves:
            ant = ex[chave]
            vistas.add(chave)
            self._reemitir_avisos(t, chave, None)
            self._secundarias_ja_carregadas(p, sx["ents"], chave, "igual", ant)
        self.cont["puladas_iguais"] += len(hs)
        self.cont["blocos_saltados"] = self.cont.get("blocos_saltados", 0) + 1
        self.cont["linhas_saltadas"] = self.cont.get("linhas_saltadas", 0) + len(hs)
        sx["blocos"][int(ini)] = hs  # o resumo segue guardado (igual: nada a regravar; nunca "sumiu")
        sx["linhas"] += len(hs)
        self._commit()  # ponto seguro a cada bloco pulado: placar, batimento e pausa como no laço da tabela
        return True

    @classmethod
    def _id_por_rotulo(cls, p, ids, ids_rot, ref, suf):
        """recusas-fase3 (R4): `@id:<ref>` no item `suf` do principal desdobrado: com o secundário `ref` também
        desdobrado, o id do item dele com o MESMO rótulo (sem item desse rótulo: None, nunca o do outro lado); senão,
        o id do secundário (o primeiro item, como antes)."""
        if suf and cls._desdobrado(p, ref):
            return ids_rot.get((ref, suf))
        return ids.get(ref)

    @staticmethod
    def _desdobrado(p, dt):
        op = (p.get("opcoes") or {}).get(dt) or {}
        return bool(op.get("desdobrar") or op.get("por_pai"))

    def _secundarias_ja_carregadas(self, p, ents, chave, sit, ant):
        """Linha já carregada: principal e secundárias entram na soma da origem pelo que foi gravado. Opcional sem
        linha não entra; desdobrada (também no principal) entra um item por rótulo gravado."""
        t, ex = p["tabela"], self.existente.get(p["tabela"], {})
        alt0 = (((p.get("opcoes") or {}).get(p["destinos"][0]) or {}).get("senao_destino") or {}).get("destino") \
            if p["destinos"] else None
        # X-conc (exec 75): o alternativo de `senao_destino` só tem a linha que foi gravada nele (PRCARACTLAN: 11.545 de
        # 85.663 no item de protocolo); como o opcional, sem linha gravada não entra. Antes, a linha igual entrava no
        # alternativo pelo resumo do principal e a conciliação dele divergia (85.646 x 11.545)
        alts = {(o or {}).get("senao_destino", {}).get("destino") for o in (p.get("opcoes") or {}).values()}
        for i, (ent, dt) in enumerate(zip(ents, p["destinos"])):
            if i == 0 and not self._desdobrado(p, dt):
                self._ja_carregada(ent, chave, sit, ant)
                continue
            base, op = "%s/%s" % (chave, dt), (p.get("opcoes") or {}).get(dt) or {}
            if op.get("desdobrar"):
                for _, rot in op["desdobrar"]:
                    if base + "/" + rot in ex:
                        self._ja_carregada(ent, chave + "/" + rot, sit, ex[base + "/" + rot])
            elif op.get("por_pai"):  # rótulos = chaves dos pais gravadas (índice montado uma vez por tabela)
                for rot in self._itens_por_pai(t, dt).get(chave, ()):
                    self._ja_carregada(ent, chave + "/" + rot, sit, ex[base + "/" + rot])
                if base in ex:  # S15-C2: o item de rótulo vazio (`<chave>/<dt>`) entra pela chave da linha
                    self._ja_carregada(ent, chave, sit, ex[base])
            elif op.get("opcional") or op.get("se") or op.get("se_sem_ref") or op.get("exige") or dt in alts:
                # o `<chave>/<alt>` vivo (registro duplo anterior à J-2) segue na soma até a regravação o retirar (o
                # reparo no início o leva à regravação; a retirada tira o registro do de-para); a desviada entra pela
                # chave sem sufixo (J-8)
                if base in ex:
                    self._ja_carregada(ent, chave, sit, ex[base])
            else:
                self._ja_carregada(ent, chave, sit, ex.get(base) or ant)

    def _itens_por_pai(self, t, dt):
        """{chave da linha: [chave do pai]} dos itens `por_pai` já gravados (`<chave>/<dt>/<chave do pai>`)."""
        k = (t, dt)
        idx = self.__dict__.setdefault("_idx_por_pai", {})
        if k not in idx:
            m, marca = {}, "/" + dt + "/"
            for ch in self.existente.get(t, {}):
                j = ch.rfind(marca)
                if j >= 0:
                    m.setdefault(ch[:j], []).append(ch[j + len(marca):])
            idx[k] = m
        return idx[k]

    def _nulas_duas_fases(self, p):
        """{destino: {coluna: ids com a coluna NULL}} das colunas em duas fases da tabela (continuar.duas_fases). A
        referência adiada vive só na memória até o `_fase2`: a importação que caiu antes dele deixou a coluna NULL nas
        linhas que gravou, e na próxima essas linhas são "iguais" (nunca regravadas). Lido uma vez por tabela."""
        if not continuar.duas_fases(p):
            return {}
        out = {}
        for dt in p["destinos"]:
            if self._desdobrado(p, dt):
                continue
            for c in p["colunas"][dt]:
                if (c.get("referencia") in p["duas_fases"] and not c.get("passos")) or _passos_em_duas_fases(c, p):
                    dc = c["destino"]
                    if dc in out.get(dt, {}):
                        continue
                    ids = {int(r[0]) for r in self._todas("SELECT id FROM `%s` WHERE `%s` IS NULL" % (dt, dc))}
                    if ids:
                        out.setdefault(dt, {})[dc] = ids
        return out

    def _readiar(self, p, linha, chave, ant, nulas):
        """Linha "igual" com coluna em duas fases NULL no destino: a referência adiada é refeita da linha lida (só
        as colunas em duas fases, pelo mesmo `_converter`) e entra no `_fase2` com `AND coluna IS NULL`."""
        t, ex = p["tabela"], self.existente.get(p["tabela"], {})
        for i, dt in enumerate(p["destinos"]):
            if dt not in nulas:
                continue
            rid = ant[0] if i == 0 else (ex.get("%s/%s" % (chave, dt)) or (None,))[0]
            if rid is None:
                continue
            for c in p["colunas"][dt]:
                dc = c["destino"]
                if rid not in nulas[dt].get(dc, ()):
                    continue
                if c.get("se") and not self._cond(linha, c["se"], []):
                    continue
                _x, recusa, adiada = self._converter(t, chave, p, linha, c, linha.get(c["coluna"]), [],
                                                     pode_adiar=True)
                if recusa or adiada is None:
                    continue
                if isinstance(adiada, tuple):
                    self.adiadas.append((dt, dc, rid, adiada[0], adiada[1], t, chave, True))
                elif adiada:
                    self.adiadas.append((dt, dc, rid, c["referencia"], adiada, t, chave, True))

    def _readiar_anulaveis(self, p, linha, chave, ant):
        """R9/M15 (corretor do C1): linha "igual" gravada com coluna ANULÁVEL por referência deixada NULL por
        `pai_pendente` (aviso aberto de execução anterior). A referência é refeita pelo mesmo `_converter`: o pai que já
        carregou (recarregado e corrigido) entra no `_fase2` com o id pronto e `AND coluna IS NULL`, e a pendência
        reemitida sai; o que segue pendente volta a ter `pai_pendente`. As colunas em duas fases são do `_readiar`."""
        t = p["tabela"]
        av = (self.__dict__.get("_avisos_ant") or {}).get(t, {}).get(str(chave)[:500], ())
        if not any(r == "pai_pendente" for r, _ in av):
            return
        ex, refeitas, segue = self.existente.get(t, {}), False, None
        for i, dt in enumerate(p["destinos"]):
            if self._desdobrado(p, dt):
                continue
            rid = ant[0] if i == 0 else (ex.get("%s/%s" % (chave, dt)) or (None,))[0]
            if rid is None:
                continue
            info, feitas = self.info.get(dt) or {}, set()
            for c in p["colunas"][dt]:
                dc = c["destino"]
                ref = c.get("passos") or (c.get("referencia") and sentinela.regra_efetiva(
                    c.get("regra") or "texto", self.subtipo.get(c["coluna"], 0)) == "chave_origem")
                if not ref or dc in feitas or not (info.get(dc) or (False,))[0] or c["coluna"] not in linha:
                    continue
                if (c.get("referencia") in p["duas_fases"] and not c.get("passos")) or _passos_em_duas_fases(c, p):
                    continue
                if c.get("se") and not self._cond(linha, c["se"], []):
                    continue
                pend = []
                x, recusa, _a = self._converter(t, chave, p, linha, c, linha.get(c["coluna"]), pend, anulavel=True)
                pp = [g for r, g, *_ in pend if r == "pai_pendente"]
                if pp:
                    segue = pp[0] if segue is None or GRAVIDADES.index(pp[0]) > GRAVIDADES.index(segue) else segue
                    feitas.add(dc)
                    continue
                if recusa or x is None:
                    continue
                feitas.add(dc)
                refeitas = True
                self.adiadas.append((dt, dc, rid, None, x, t, chave, True))
        if not refeitas and segue is None:
            return
        k = (t, str(chave)[:500], "pai_pendente")
        for lst in (self._buf, self.pend):  # a reemitida (aviso anterior) sai; a que segue é recalculada abaixo
            for j in range(len(lst) - 1, -1, -1):
                if tuple(lst[j][:3]) == k:
                    del lst[j]
                    break
        self._reemitidas.pop(k, None)
        (self.__dict__.get("_reemitidas_fim") or {}).pop(k, None)
        if segue is not None:
            self._pendencia(t, chave, "pai_pendente", segue)

    def _fase2(self):
        """Referências adiadas (autorreferência e ciclo declarado em duas fases): gravadas por UPDATE no fim."""
        feitas = set()  # colunas concorrentes adiadas: vale a primeira resolvida, na ordem declarada
        ad = self.adiadas if isinstance(self.adiadas, list) else list(self.adiadas)
        for j, x in enumerate(ad):
            if j % depara_bloco.LOTE == 0 and getattr(self.existente, "depara_bloco", False):
                ks = {}  # D10: as chaves dos pais por bloco deste lote de adiadas, numa consulta por lote
                for y in ad[j:j + depara_bloco.LOTE]:
                    if y[3] is not None and isinstance(y[4], str):
                        ks.setdefault(y[3], []).extend([y[4], y[4].split("/", 1)[0]] if "/" in y[4] else [y[4]])
                depara_bloco.ROTULO[0] = "fase2"
                for r in sorted(ks):
                    if dict.get(self.existente, r) is None:  # entra agora, como entraria na 1ª adiada que o cita
                        if r in self.existente:
                            self.existente.get(r)
                        else:
                            self._carregar_existente(r)
                    self.prefetch_depara(r, ks[r])
            dt, dc, rid, ref, cpai, t, chave = x[:7]
            so_nulo = len(x) > 7  # refeita de linha "igual" (_readiar): só preenche a coluna que ficou NULL
            if (dt, dc, rid) in feitas:
                continue
            if ref is None:  # _readiar_anulaveis: id do pai já resolvido
                ant = (cpai,)
            else:
                if ref not in self.existente:
                    self._carregar_existente(ref)
                ant = self.existente[ref].get(cpai)
            if ant is None or ant[0] is None:
                self.cont["fase2_pendentes"] += 1
                self._pendencia(t, chave, "pai_pendente" if ant else "pai_inexistente", "media")
                continue
            with self._c() as c:
                c.execute("UPDATE `%s` SET `%s`=%%s WHERE id=%%s%s" % (dt, dc, " AND `%s` IS NULL" % dc if so_nulo
                                                                       else ""), (ant[0], rid))
                mudou = c.rowcount
            feitas.add((dt, dc, rid))
            if so_nulo and not mudou:
                continue
            self.cont["fase2_gravadas"] += 1
            if so_nulo:
                self.cont["fase2_refeitas"] = self.cont.get("fase2_refeitas", 0) + 1
        self._commit()

    def _licenca_espelho(self, t, chave, recusa):
        """recusas-fase3 (R2c): linha pulada por `!licenca_nao_comprovada`: o preço dela gravado pela semente do espelho
        do cliente fecha como coberto_pelo_espelho (baixa, agregada, descarte provado); a que a semente recusou fica
        aberta com a regra da semente (média); fora da semente, a regra do filtro. K3: a coberta que a semente gravou com
        valor presumido (G3: descrição presumida ou sem preço informado) fecha como coberta e deixa a pendência de aviso
        `semente_valor_presumido` (média, a gravidade da semente: o rebaixamento a baixa não tem decisão), nunca recusa."""
        if chave in self.__dict__.get("_cobertos_espelho", {}).get(t, ()):
            if chave in self.__dict__.get("_presumidos_espelho", {}).get(t, ()):  # K3: coberta, com o aviso (G3)
                self._pendencia(t, chave, "semente_valor_presumido", "media")
            return (carga.COBERTO_PELO_ESPELHO, "baixa")
        r = self.__dict__.get("_recusas_semente", {}).get(t, {}).get(chave)
        return (r, "media") if r else recusa

    def _tabelas_a_regravar(self):
        """recusas-fase3 (R2c): (tabelas a regravar no lugar, {tabela: assinatura a guardar no fim}). Numa passada com
        reprocessar_recusadas, regrava a tabela listada em `declarado/remapear.tsv` e a tabela cuja assinatura do mapa
        (mapa.assinatura_tabela) mudou desde a guardada. Sem reprocessar, a mudança fica visível (pendência baixa
        mapa_alterado_aguarda_reprocessar, por tabela) e a assinatura antiga fica. A primeira vez só guarda."""
        from . import controle
        ctl = self.ctl if str(self.ctl).startswith("`") else "`%s`" % self.ctl  # self.ctl já vem entre crases
        ddl = next(st for st in controle.DDL.format(b=ctl).split(";\n")
                   if "conector_mapa_assinatura (" in st)
        self._garantir("conector_mapa_assinatura", ddl)
        ant = {r[0]: r[1] for r in self._todas(
            "SELECT tabela_origem, assinatura FROM %s.conector_mapa_assinatura" % self.ctl)}
        remap = {}
        for r in (self.mapa_exec or {}).get("remapear") or ():
            remap.setdefault(r.get("tabela"), []).append(r)
        refaz = carga.refazer()
        parc = self._regravacao_parcial_guardada()
        regravar, gravar, iguais, self._regravar_de = set(), {}, set(), {}
        for p in self.plano:
            t = p["tabela"]
            if t in self.pular:
                continue
            a = mapa.assinatura_declarada(self.mapa_exec, t)  # J-21: a mesma do Retomar (motor, continuar)
            mudou = t in ant and ant[t] != a
            # J-21 (CPE-E): a linha de remapear.tsv entra na assinatura guardada: a tabela é regravada UMA vez por
            # entrada (e de novo só se a entrada ou o mapa dela mudar), nunca em todo Sincronizar (SITABELE: 407
            # analitos, GECADTRA: 26.767 e CCTPURGENCIA: 3 regravados com hash da origem igual nas execuções 58 e 59)
            if self.reprocessar and ((t in remap and t not in ant) or mudou or t in refaz):  # I-3: REFAZER sempre
                regravar.add(t)
                # S9-C: a regravação pelo mapa que caiu no meio (mesma assinatura guardada na faixa) retoma depois da
                # faixa já regravada; REFAZER e a 1ª entrada do remapear regravam inteiras (pedido explícito)
                if mudou and t not in refaz and t in parc and parc[t][0] == a and self._regravacao_parcial_cabe(p):
                    self._regravar_de[t] = parc[t][1]
            if t not in ant or t in regravar:
                gravar[t] = a
            elif not mudou:
                iguais.add(t)  # S9-B: a lista de colunas do resumo de hoje é a da assinatura guardada
            elif mudou:
                self._pendencia(t, "*", "mapa_alterado_aguarda_reprocessar", "baixa")
        self.cont["tabelas_regravadas_pelo_mapa"] = len(regravar)
        # S9-B: assinatura igual e a lista do resumo ainda não guardada (controle anterior): guarda a de hoje no fim
        guardadas = {r[0] for r in self._todas("SELECT DISTINCT tabela_origem FROM %s.conector_resumo_colunas"
                                                % self.ctl)} if iguais and self._garantir_resumo_colunas() is None else set()
        self._resumo_completar = iguais - guardadas
        if self._regravar_de:
            self.cont["regravacao_retomada_tabelas"] = len(self._regravar_de)
        return regravar, gravar

    def _garantir_resumo_colunas(self):
        sincronizar_mod.garantir_tabela(self)

    # ----- S9-C: assinatura parcial (progresso da regravação pelo mapa por faixa de chave) -----
    # A assinatura do mapa só é guardada no fim da passada (`_gravar_assinaturas`): uma queda no meio da regravação de
    # uma tabela grande (PRCHKGERAL, 6,28 M) obrigava o Sincronizar seguinte a regravar tudo de novo. Agora, a cada
    # commit do laço (LOTE_COMMIT), a maior chave já regravada vai a `conector_mapa_assinatura_parcial` NA MESMA
    # transação das linhas (nunca à frente do que está no banco), com a assinatura nova. O Sincronizar seguinte com a
    # MESMA assinatura trata as linhas até essa chave pelo caminho de sempre (hash igual: "igual", nada regravado) e
    # regrava só o resto. Só no Sincronizar (Iniciar = completa, relê e regrava tudo), chave inteira única lida em ordem
    # crescente (fora de ordem: nenhuma faixa é marcada), sem `#seq:` (numeração temporária da tabela toda, I-3) e sem
    # coluna em duas fases nem referência adiada (a fase 2 refaz depois do laço: a faixa só vale com ela feita).

    def _regravacao_parcial_guardada(self):
        if not getattr(self, "sinc", False):
            return {}
        from . import controle
        ctl = self.ctl if str(self.ctl).startswith("`") else "`%s`" % self.ctl
        ddl = next(st for st in controle.DDL.format(b=ctl).split(";\n")
                   if "conector_mapa_assinatura_parcial (" in st)
        self._garantir("conector_mapa_assinatura_parcial", ddl)
        return {r[0]: (r[1], int(r[2])) for r in self._todas(
            "SELECT tabela_origem, assinatura, ate_chave FROM %s.conector_mapa_assinatura_parcial" % self.ctl)}

    def _regravacao_parcial_cabe(self, p):
        """Só a leitura por faixa de PK inteira (`ler_faixa`, ORDER BY numérico no `_linhas_mapa`). A chave inteira que
        não é a PK inteira da origem é lida em ordem de TEXTO ("10000".."49999" antes de "5000"): a faixa até a maior
        chave vista não provaria que as menores já passaram (revisão S9-RC, 1)."""
        ch = p.get("chave") or ()
        lt = getattr(self, "lt", None)
        if not getattr(self, "sinc", False) or len(ch) != 1 or lt is None:
            return False
        if any(c["coluna"].startswith("#seq:") for dt in p["destinos"] for c in p["colunas"][dt]):
            return False
        try:
            if list(lt.chave_primaria(p["tabela"]) or ()) != list(ch):
                return False
            col = next((c for c in lt.colunas(p["tabela"]) if c["nome"] == ch[0]), None)
        except Exception:  # noqa: BLE001 - tabela ausente na base de outra versão: regrava inteira, como antes
            return False
        return col is not None and col.get("codigo_tipo") in TIPOS_INT

    def _regravacao_parcial_inicio(self, p, nulas):
        """Estado da marcação da faixa da tabela em curso: [tabela, assinatura, última chave, em ordem, adiadas]."""
        t = p["tabela"]
        a = (self.__dict__.get("_assin") or {}).get(t)
        ok = (t in self.__dict__.get("_regravar", ()) and a is not None and not nulas
              and self._regravacao_parcial_cabe(p) and t not in carga.refazer())
        self._rg_parc = [t, a, None, True, len(getattr(self, "adiadas", ()))] if ok else None

    def _regravacao_parcial_vista(self, chave):
        rp = self.__dict__.get("_rg_parc")
        if rp is None or not rp[3]:
            return
        try:
            k = int(chave)
        except (TypeError, ValueError):
            k = None
        if k is None or (rp[2] is not None and k <= rp[2]):
            # fora de ordem (ou chave não inteira; não acontece na leitura por faixa da PK, a única que `_cabe` aceita):
            # nenhuma faixa desta passada é marcada e a já marcada SAI, para o Sincronizar seguinte regravar inteiro
            # (revisão S9-RC, 1: a faixa até a maior chave vista não provaria que as menores passaram)
            rp[3] = False
            self._regravacao_parcial_apagar([rp[0]])
            self._commit()
            return
        rp[2] = k

    def _regravacao_parcial_marcar(self):
        """Antes do commit do lote: a faixa até a última chave processada, na mesma transação das linhas."""
        rp = self.__dict__.get("_rg_parc")
        if rp is None or not rp[3] or rp[2] is None:
            return
        if len(getattr(self, "adiadas", ())) != rp[4]:  # referência adiada à fase 2: a faixa só valeria depois dela
            rp[3] = False
            return
        with self._c() as c:  # `_c` grava antes o bloco adiado (ESC-C): a faixa nunca fica à frente do banco
            c.execute("INSERT INTO %s.conector_mapa_assinatura_parcial (tabela_origem, assinatura, ate_chave,"
                      " execucao_id, criado_em) VALUES (%%s,%%s,%%s,%%s,UTC_TIMESTAMP(3)) ON DUPLICATE KEY UPDATE"
                      " assinatura=VALUES(assinatura), ate_chave=VALUES(ate_chave), execucao_id=VALUES(execucao_id),"
                      " alterado_em=UTC_TIMESTAMP(3), versao=versao+1" % self.ctl, (rp[0], rp[1], rp[2], self.eid))

    def _gravar_assinaturas(self):
        """recusas-fase3 (R2c): guarda a assinatura do mapa das tabelas carregadas nesta passada (depois da carga).
        S9-B: e, com ela, a lista de colunas do resumo do destino (a da assinatura igual que faltava também)."""
        sincronizar_mod.gravar_resumo_colunas(
            self, set(self.__dict__.get("_assin") or ()) | set(self.__dict__.get("_resumo_completar") or ()))
        if not self.__dict__.get("_assin"):
            self._commit()
            return
        with self._c() as c:
            for t, a in sorted(self._assin.items()):
                c.execute("INSERT INTO %s.conector_mapa_assinatura (tabela_origem, assinatura, execucao_id, criado_em)"
                          " VALUES (%%s,%%s,%%s,UTC_TIMESTAMP(3)) ON DUPLICATE KEY UPDATE assinatura=VALUES(assinatura),"
                          " execucao_id=VALUES(execucao_id), alterado_em=UTC_TIMESTAMP(3), versao=versao+1" % self.ctl,
                          (t, a, self.eid))
        # S9-C: tabela inteira com a assinatura nova: a faixa da queda deixa de valer, também depois de um Iniciar
        # (revisão S9-RC, 2: Sincronizar com M2 cai -> Iniciar com M3 -> mapa de volta a M2 -> a faixa velha de M2
        # faria as linhas dela, já com o dado de M3, passarem como "iguais"). Mesmo commit da assinatura.
        self._regravacao_parcial_apagar(sorted(self._assin))
        self._commit()

    def _regravacao_parcial_apagar(self, tabelas):
        """Tira a faixa guardada das tabelas (na transação corrente). Garante a tabela antes, também no Iniciar."""
        if not tabelas:
            return
        from . import controle
        ctl = self.ctl if str(self.ctl).startswith("`") else "`%s`" % self.ctl
        ddl = next(st for st in controle.DDL.format(b=ctl).split(";\n")
                   if "conector_mapa_assinatura_parcial (" in st)
        self._garantir("conector_mapa_assinatura_parcial", ddl)
        with self._c() as c:
            c.execute("DELETE FROM %s.conector_mapa_assinatura_parcial WHERE tabela_origem IN (%s)" % (
                self.ctl, ",".join(["%s"] * len(tabelas))), list(tabelas))

    def _itens_hospital_catalogo(self):
        """S8-E2 (ADR 0006, 4; regra 7): antes da fila, os códigos próprios do hospital que a edição oficial não tem
        entram ATIVOS e marcados (`item_hospital`) no catálogo oficial que um consumidor do plano liga pelo código
        (`itens_hospital.FONTES`); o oficial nunca é tocado. Só contagens."""
        from . import itens_hospital
        fontes = itens_hospital.usadas(self.plano, self.pular)
        if fontes:
            itens_hospital.gravar(self, fontes)

    def _semear_espelho_cliente(self):
        """M13 (ADR 0011): antes da primeira tabela que liga ao espelho de mat/med (`ligar_espelho:` ou `espelho:`),
        semeia o espelho do CLIENTE pela origem (uma vez por edição; `CONECTOR_RESSEMEAR` = lista separada por vírgula
        de `catalogo` ou `catalogo:edicao` a semear de novo). Só contagens no resumo; o cache do espelho é refeito."""
        cats = set()
        for p in self.plano:
            if p["tabela"] in self.pular:
                continue
            cats |= {lg["espelho"]["catalogo"] for lg in p.get("ligacoes") or ()}
            cats |= {c["espelho"]["catalogo"] for cs in (p.get("colunas") or {}).values() for c in cs
                     if c.get("espelho")}
        if not cats & {"brasindice", "simpro"}:
            return
        from . import semente_espelho
        ress = [x.strip() for x in (os.environ.get("CONECTOR_RESSEMEAR") or "").split(",") if x.strip()]
        banco_cliente = self._um("SELECT DATABASE()")
        res = dict(semente_espelho.semear_no_cliente(self.lt, banco_cliente, usuario=self.cr.user,
                                                     senha=self.cr.password, ressemear=ress) or {})
        # recusas-fase3 (R2c): chaves da origem cujo preço está no espelho (coberto_pelo_espelho) e regra da semente
        # por linha (a que ela não gravou fica aberta com essa regra); só em memória, nunca no resumo
        self._cobertos_espelho = {tb: set(ks) for tb, ks in (res.pop("_cobertos", None) or {}).items()}
        self._recusas_semente = res.pop("_recusas_linhas", None) or {}
        self._presumidos_espelho = {tb: set(ks) for tb, ks in (res.pop("_presumidos", None) or {}).items()}
        self._semente_rodou = True  # corretor do R2c: a cobertura vale só como a semente desta execução a calculou
        for cat, x in sorted((res or {}).items()):  # corretor do R2c: a vigência presumida fica visível (baixa)
            for ed, e in sorted(x.items()) if isinstance(x, dict) and "situacao" not in x else ():
                if isinstance(e, dict) and e.get("vigencia_presumida"):
                    self.cont["espelho_cliente_vigencia_presumida"] = \
                        self.cont.get("espelho_cliente_vigencia_presumida", 0) + 1
                    for tb in e.get("tabelas_origem") or ("-",):
                        self._pendencia(tb, "*", "vigencia_edicao_presumida", "baixa", "%s:%s" % (cat, ed))
        for x in (res or {}).values():
            for sit in ([x.get("situacao")] if "situacao" in x else
                        [e.get("situacao") for e in x.values() if isinstance(e, dict)]):
                if sit:
                    k = "espelho_cliente_" + str(sit)
                    self.cont[k] = self.cont.get(k, 0) + 1
        self.__dict__.pop("_esp_carregado", None)

    def _tempo_preparo(self, etapa, t0):
        """K3: linha de tempo do preparo antes da fila, no log da execução (o mesmo de "tabela inicio"): uma linha por
        etapa com a duração (`t0` None: só o marco, sem duração). O log é o do painel do motor (Placar.ao_evento -> Painel.log); sem painel, nada. Devolve o
        relógio para a próxima etapa. Só nomes de etapa e segundos."""
        agora = time.monotonic()
        lg = getattr(getattr(getattr(self, "placar", None), "ao_evento", None), "__self__", None)
        lg = getattr(lg, "log", None)
        if lg is not None and hasattr(lg, "linha"):
            try:
                lg.linha("preparo do mapa: %s%s" % (etapa, "" if t0 is None else " %.1f s" % (agora - t0)))
            except Exception:  # noqa: BLE001 - o log nunca derruba a carga
                pass
        return agora

    # ----- execução -----
    def executar(self, presentes, contagens):
        t0 = time.monotonic()
        # S1.2: sem DDL no container, as FKs do banco de destino (information_schema) para a trava da referência
        # gerada com regra explícita (regra_desliga_referencia) recusar também no motor
        preparar_fks(self.mapa_exec, getattr(self, "cr", None))
        self.plano = planejar(self.mapa_exec, presentes)
        self.tabelas = [p["tabela"] for p in self.plano]
        self._adiar_dependentes(presentes, contagens)
        t0 = self._tempo_preparo("plano (planejar e adiar dependentes)", t0)
        if not self.plano:  # tudo adiado (M1) ou nada a carregar: as pendências gravadas e o resumo completo
            self._commit()
            return {"versao_mapa": VERSAO, "entidades": {},
                    "pendencias": carga.resumo_pendencias(self.pend, getattr(self, "pend_repetidas", []),
                                                          lambda t: t, self.__dict__.get("pend_dobradas")),
                    "carga": dict(self.cont, por_tabela={}), "sincronizar": sincronizar_mod.resumo(self),
                    "provas": {}}
        self._nomes_do_controle()  # J-18: o nome que o controle já guarda vale antes da ordem do plano
        for p in self.plano:  # nome da entidade na ordem do plano (como na carga em ordem): a continuação pula
            for dt in p["destinos"]:  # tabelas e o destino comum (`complementa`) não pode trocar de nome
                self._nome_ent(p["tabela"], dt)
        # o de-para de cada tabela é carregado sob demanda (_tabela, referências, fase 2, conciliação) e o grande é
        # liberado depois da última onda que o usa (paralelo._fim_onda): carregar todos no início era o pico de memória
        if self.sinc:
            sincronizar_mod.carregar_excluidas(self)
        # tabelas de continuidade garantidas ANTES da primeira linha: CREATE TABLE faz commit implícito e, no meio de
        # uma linha, apagaria o SAVEPOINT dela (rodada 6: recusa de restrição virava "SAVEPOINT does not exist")
        self._garantir("historico_mescla_migracao", continuidade.DDL_MESCLA)
        self._garantir("segredo_cofre", continuidade.DDL_COFRE)
        t0 = self._tempo_preparo("nomes, de-para das excluídas e tabelas de continuidade", t0)
        self._regravar, self._assin = self._tabelas_a_regravar()
        self.cr.commit()
        t0 = self._tempo_preparo("regravar (assinaturas do mapa)", t0)
        self._herdadas = None
        if self.pular:  # continuação: as concluídas pela interrompida ficam marcadas também nesta
            pul = [t for t in self.tabelas if t in self.pular]
            # pendências herdadas: nada é copiado (ficam na execução em que nasceram e todo leitor segue a cadeia;
            # a marca `continuada` não as leva); só a CONTAGEM para o resumo, em segundo plano até a conciliação
            # (rodada retomada-rapida: a agregação das 41 M herdadas da execução 24 segurava a carga 17 min)
            self._herdadas = continuar.PendenciasHerdadas(self, {t: self.pular_de[t] for t in pul},
                                                          tabelas=[p["tabela"] for p in self.plano]).iniciar()
            continuar.marcar(self, pul, None, "continuada")
            # de-para oficial usado pelas puladas: carregado como na leitura delas (a pendência global de catálogo
            # ausente, tabela '-', sai uma vez por execução, também quando só uma tabela pulada o usa)
            for p in self.plano:
                if p["tabela"] in self.pular:
                    for cs in p["colunas"].values():
                        for c in cs:
                            if c.get("depara") and depara.conhecido(c["depara"]):
                                self._depara(c["depara"])
        t0 = self._tempo_preparo("continuação (herdadas e de-para das puladas)", t0)
        self._semear_espelho_cliente()
        t0 = self._tempo_preparo("semente do espelho", t0)
        self._itens_hospital_catalogo()
        t0 = self._tempo_preparo("itens do hospital nos catálogos oficiais", t0)
        try:
            self._tempo_preparo("fila começa (matriz, fks_banco e ondas: até a primeira tabela inicio)", None)
            paralelo.carregar(self, contagens)  # um leitor e N gravadores (CONECTOR_GRAVADORES; 1 = ordem do plano)
            self._fase2()
            self._commit()
            self._gravar_assinaturas()
            self.cont["pendencias_agregadas_juntadas"] = self.consolidar_agregadas()  # decisão 65
            with self._c() as c:  # M14 (R18): o titular (L5) entra na cobertura do atendimento na mesma execução
                self.cont["cobertura_atendimento_titular_ligado"] = carga.ligar_titular_cobertura(c)
            if self.sinc:
                sincronizar_mod.excluir_apagadas(self)
            sincronizar_mod.sequencias(self)
            res = self.conciliar(contagens)
        except BaseException:  # pausa ou falha: a contagem em segundo plano para (nada dela foi gravado)
            if self._herdadas is not None:
                self._herdadas.cancelar()
            raise
        res["carga"]["memoria"] = self.memoria
        if getattr(self, "divisao", None):  # V2-a: decisão da divisão por tabela grande (dividida s/n e o motivo)
            res["carga"]["divisao"] = dict(self.divisao)
        res["sincronizar"] = sincronizar_mod.resumo(self)
        res["filho_pai"] = self._conferir_filho_pai()
        res["provas"] = self._provas(presentes)
        self._gravar_provas(res)
        self._commit()
        return res

    def _abrir_estado(self, p, abrir=True, reconstruir=True, carregar=True):
        """Conciliação: estado da tabela descompactado (paralelo.Compacto), refeito do controle (tabela pulada na
        continuação) e de-para carregado sob demanda."""
        t = p["tabela"]
        if t in self.pular:
            if reconstruir:
                continuar.reconstruir(self, p)
        elif t not in self.existente and carregar:  # X-3: a conciliação em fluxo lê o de-para do banco, em fluxo
            self._carregar_existente(t)
        if not abrir:  # X-3: a conciliação em fluxo lê o estado parte a parte, sem abrir
            return
        for nome, k in [("vistas", t)] + [(n, self._nome_ent(t, dt)) for dt in p["destinos"]
                                          for n in ("origem", "aguardam")]:
            d = getattr(self, nome)
            if isinstance(d.get(k), paralelo.Compacto):
                d[k] = d[k].abrir()

    def _fechar_estado(self, p):
        """Tabela conciliada: nada mais usa o estado GRANDE dela (o pequeno fica, como sempre)."""
        t, lim = p["tabela"], paralelo.estado_min()
        if len(self.vistas.get(t) or ()) >= lim or t in self.pular:
            self.vistas.pop(t, None)
            self.existente.pop(t, None)
            for dt in p["destinos"]:
                e = self._nome_ent(t, dt)
                self.origem.pop(e, None)
                self.aguardam.pop(e, None)

    def _gravar_provas(self, res):
        """Prova e filho -> pai entram na conciliação (entidade `prova:<TABELA>` e `filho_pai:<destino.coluna>`)."""
        linhas = [("prova:" + t, r["linhas_origem"], r["linhas_destino"],
                   r["divergentes"] + r["faltando_no_destino"] + r["sobrando_no_destino"], r["conferido"])
                  for t, r in res["provas"].items()]
        linhas += [("filho_pai:" + k, r["verificados"], r["verificados"] - r["divergentes"], r["divergentes"],
                    r["conferido"]) for k, r in res["filho_pai"].items()]
        with self._c() as c:
            for ent, ro, rd, pe, ok in linhas:
                c.execute("INSERT INTO %s.conciliacao (execucao_id, entidade, registros_origem, registros_destino,"
                          " pendencias, soma_controle, conferido, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%%s,%s)"
                          " ON DUPLICATE KEY UPDATE registros_origem=VALUES(registros_origem),"
                          " registros_destino=VALUES(registros_destino), pendencias=VALUES(pendencias),"
                          " conferido=VALUES(conferido), versao=versao+1" % (self.ctl, AGORA),
                          (self.eid, ent[:64], ro, rd, pe, "", ok))

    # ----- conciliação (destino relido do banco) -----
    _PAGINA_DESTINO = 50000

    def _cols_resumo(self, p, dt):
        """As colunas declaradas de `dt` que entram no resumo canônico do destino (`hash_destino`), na ordem do resumo."""
        info = self._info(dt)
        cols, vistos = [], set()
        # recusas fase 3 (motor da suíte): coluna só da criação fora do resumo (como no _valores)
        so_cri = {c["destino"] for c in p["colunas"][dt] if c.get("so_criacao")} - {
            c["destino"] for c in p["colunas"][dt] if not c.get("so_criacao")}
        for c in p["colunas"][dt]:
            if c["coluna"].startswith("@id") or c["coluna"].startswith("#item@") or c["destino"] in vistos or \
                    c["destino"] in so_cri or (
                    _passos_em_duas_fases(c, p) and (info.get(c["destino"]) or (True,))[0]) or (
                    not _especial(c["coluna"]) and (c["regra"] == "chave_origem" and c["referencia"] in p["duas_fases"]
                                                    and not c.get("passos") and not depara.conhecido(c["depara"]))):
                continue
            vistos.add(c["destino"])  # coluna concorrente (várias declarações): uma vez, como no resumo da origem
            cols.append(c)
        return cols

    def _destino_linhas(self, p, dt, ent, principal, fluxo=False, paginado=False, marcar=False, alt=None):
        """Linhas do destino da tabela, com o resumo canônico. `fluxo`: cursor sem buffer (nada mais pode falar com o
        banco pela mesma conexão até o fim). `paginado` (X-mem 2, 07/12/2026): páginas de `_PAGINA_DESTINO` linhas em
        ordem de `chave_original` pelo índice único (tabela_origem, chave_original); entre uma página e outra quem lê
        pode consultar o banco (o de-para em bloco lê por demanda). Sem nenhum dos dois, a tabela inteira de uma vez:
        no Sincronizar do ensaio_pc14 isso levou o processo de 1,2 a 32 GiB em dois minutos (consumo por centro de custo,
        2,97 M linhas) antes da primeira linha comparada.

        CPE-B3 (08/12/2026): o paginado escolhe o índice pelo `_indice_destino`. Destino com menos linhas da entidade que
        da tabela (ex.: FCLANEXT -> glosa_item, secundário vazio, página de 50 mil: 39,7 s pela chave x 0,07 s pela
        entidade) lê pelo ix_conector_origem_destino em `(id_destino, id)`. Desempate independente da ordem: quando `X`
        e `X/<dt>` caem na mesma chave depois do corte do sufixo, vale a com sufixo. Pela chave isso já é a ordem
        (`X` < `X/<dt>`, a última vale); pela entidade o secundário sai em duas passadas, sem o sufixo primeiro e com o
        sufixo por último, e quem guarda por chave (`_destino`, fase A da conciliação em fluxo, Sincronizar) chega ao
        mesmo resultado. `marcar`: acrescenta à linha se a chave tinha o `/<dt>` (para o desempate explícito)."""
        info = self._info(dt)
        cols = self._cols_resumo(p, dt)
        ed = "(d.versao > 1 OR d.alterado_em IS NOT NULL)" if {"versao", "alterado_em"} <= set(info) else "0"
        # S9-B: `alt` (nomes de colunas do destino): o resumo também por essa lista (a do mapa da gravação anterior),
        # na mesma consulta, como último item da linha
        alt = list(alt or ())
        sel = ", ".join(["co.chave_original"] + ["d.`%s`" % c["destino"] for c in cols] + [ed]
                        + ["d.`%s`" % c for c in alt])
        n = len(cols)
        # paginado: o índice único (tabela_origem, chave_original) FORÇADO; sem ele a primeira página escolhia o índice
        # do destino e ordenava a tabela inteira num temporário a cada página (51 GB em /tmp, 0 linhas em 44 min)
        # CPE-B (08/12/2026): e STRAIGHT_JOIN (o controle sempre lidera); sem ele, com o destino vazio ou pequeno, o
        # otimizador lia o índice do destino primeiro e ordenava num temporário (298 de 1.739 pares no ensaio_pc14)
        dica = " FORCE INDEX (uq_conector_origem_chave)" if paginado else ""
        sql = ("SELECT %s%s FROM %s.conector_origem co%s JOIN `%s` d ON d.id=co.id_destino WHERE"
               " co.tabela_origem=%%s AND co.entidade_destino=%%s"
               % ("STRAIGHT_JOIN " if paginado else "", sel, self.ctl, dica, dt))
        args = (p["tabela"], ent if principal else dt)
        marca = "/" + dt
        desd = principal and self._desdobrado(p, dt)
        if paginado and self._indice_destino(args[0], args[1]) == "entidade":
            sql_e = ("SELECT STRAIGHT_JOIN co.id_destino, co.id, %s FROM %s.conector_origem co"
                     " FORCE INDEX (ix_conector_origem_destino) JOIN `%s` d ON d.id=co.id_destino WHERE"
                     " co.tabela_origem=%%s AND co.entidade_destino=%%s" % (sel, self.ctl, dt))
            if principal:
                fonte = self._paginas_destino_entidade(sql_e, args)
            else:  # sem o sufixo primeiro, com o sufixo por último: a última da mesma chave vale, como pela chave
                fim = " AND BINARY RIGHT(co.chave_original, %d) %s %%s"
                fonte = itertools.chain(
                    self._paginas_destino_entidade(sql_e + fim % (len(marca), "<>"), tuple(args) + (marca,)),
                    self._paginas_destino_entidade(sql_e + fim % (len(marca), "="), tuple(args) + (marca,)))
        elif paginado:
            fonte = self._paginas_destino(sql, args)
        else:
            fonte = self._linhas_fluxo(sql, args) if fluxo else self._todas(sql, args)
        for r in fonte:
            k = base = r[0]
            item = suf = False
            if not principal or desd:
                if not principal and k.endswith(marca):
                    k = base = k[:-len(marca)]
                    suf = True
                elif k.rfind(marca + "/") >= 0:  # item de destino desdobrado: <chave>/<dt>/<rótulo>
                    j = k.rfind(marca + "/")
                    base, k, item = k[:j], k[:j] + k[j + len(marca):], True
                    suf = True
                elif desd and k.endswith(marca):
                    # S15-C2 (exec 111, PRRESPOSTA, 88): item de rótulo vazio do principal `por_pai` (a declaração
                    # seguinte da coluna decidiu sem pai: um item só, `<chave>/<dt>`, com a chave da linha na soma da
                    # origem). Antes era lido como LINHA de base `<chave>/<dt>`, fora das vistas: "apagada na origem"
                    base = k = k[:-len(marca)]
                    item = suf = True
            # principal desdobrado: a linha (sem rótulo) só conta as linhas; os itens entram na soma
            lin = (k if item or not desd else (k, "linha"), "|".join(canon(x) for x in r[1:n + 1]), bool(r[n + 1]), base)
            lin = lin + (suf,) if marcar else lin
            yield lin + ("|".join(canon(x) for x in r[n + 2:]),) if alt else lin

    _LIMITE_INDICE = 100000

    def _indice_destino(self, tabela, ent):
        """CPE-B3: "entidade" quando a entidade do destino tem menos linhas no controle que a tabela da origem (as duas
        contadas até `_LIMITE_INDICE`, pelo índice de cada uma), senão "chave"."""
        lim = self._LIMITE_INDICE
        ne = self._todas("SELECT COUNT(*) FROM (SELECT 1 FROM %s.conector_origem FORCE INDEX (ix_conector_origem_destino)"
                         " WHERE entidade_destino=%%s LIMIT %d) x" % (self.ctl, lim), (ent,))[0][0]
        nt = self._todas("SELECT COUNT(*) FROM (SELECT 1 FROM %s.conector_origem FORCE INDEX (uq_conector_origem_chave)"
                         " WHERE tabela_origem=%%s LIMIT %d) x" % (self.ctl, lim), (tabela,))[0][0]
        return "entidade" if ne < nt else "chave"

    def _paginas_destino_entidade(self, sql, args):
        """As linhas de `sql` (começa por `co.id_destino, co.id`) em páginas por (id_destino, id) crescente, a ordem do
        ix_conector_origem_destino (entidade_destino, id_destino; o id vem no índice); devolve a linha sem os dois."""
        ult, n = None, self._PAGINA_DESTINO
        while True:
            if ult is None:
                rs = self._todas(sql + " ORDER BY co.id_destino, co.id LIMIT %d" % n, args)
            else:
                rs = self._todas(sql + " AND (co.id_destino > %%s OR co.id_destino = %%s AND co.id > %%s)"
                                 " ORDER BY co.id_destino, co.id LIMIT %d" % n,
                                 tuple(args) + (ult[0], ult[0], ult[1]))
            for r in rs:
                yield r[2:]
            if len(rs) < n:
                return
            ult = rs[-1]

    def _paginas_destino(self, sql, args):
        """As linhas de `sql` (filtro por tabela_origem já no WHERE) em páginas por `chave_original` crescente."""
        ult, n = None, self._PAGINA_DESTINO
        while True:
            if ult is None:
                rs = self._todas(sql + " ORDER BY co.chave_original LIMIT %d" % n, args)
            else:
                rs = self._todas(sql + " AND co.chave_original > %%s ORDER BY co.chave_original LIMIT %d" % n,
                                 tuple(args) + (ult,))
            yield from rs
            if len(rs) < n:
                return
            ult = rs[-1][0]

    def _destino(self, p, dt, ent, principal):
        # CPE-B3: `X` e `X/<dt>` na mesma chave depois do corte: vale a com sufixo, em qualquer ordem de leitura
        d, fortes = {}, set()
        for k, txt, ed, base, suf in self._destino_linhas(p, dt, ent, principal, marcar=True):
            if suf:
                fortes.add(k)
            elif k in fortes:
                continue
            d[k] = (txt, ed, base)
        return d

    def _linhas_fluxo(self, sql, args):
        """X-3: o destino em lotes por cursor sem buffer (nada mais fala com o banco enquanto ele é lido)."""
        with self._c_fluxo() as c:
            c.execute(sql, args)
            lote = getattr(c, "fetchmany", None)
            while True:
                rs = lote(20000) if lote else c.fetchall()
                if not rs:
                    break
                yield from rs
                if not lote:
                    break

    def _adotadas_conc(self, p, dt, ent, principal):
        """J-10 (conciliação da execução 48): (chave, id) das linhas da entidade que dividem o MESMO registro de destino
        com outra linha da mesma entidade (adoção `adotar:`: várias linhas da origem, um registro). A linha que adota
        guarda como resumo o registro relido depois da sua mescla; a que veio antes guardou o resumo de antes, e a
        mescla seguinte (coluna vazia preenchida, ADR 0007) o deixa velho sem nenhuma perda. Execução 48: alta_medica
        165.097 registros com 736.467 linhas (2.474 registros com resumos diferentes entre as suas linhas),
        titular_cobertura 23.290/116.242 (1.444), solicitante_externo 847/2.282 (581), guia_fonte_pagadora 2.214/4.433
        (51) e #2 589/2.087 (166). Chave na forma do `_destino_linhas` (sem `/<destino>` no secundário); o principal
        desdobrado fica de fora (linhas e itens têm conta própria)."""
        if principal and self._desdobrado(p, dt):
            return
        marca = "/" + dt
        e, ix = ent if principal else dt, "%s.conector_origem FORCE INDEX (ix_conector_origem_destino)" % self.ctl
        for k, rid in self._adotadas_linhas(p["tabela"], e, ix):
            if not principal and k.endswith(marca):
                k = k[:-len(marca)]
            yield k, rid

    def _adotadas_linhas(self, t, e, ix):
        """S15-P: (chave, id_destino) das linhas de `t` na entidade `e` cujo registro tem 2 ou mais linhas de `t`.
        Antes,
        uma autojunção GROUP BY sobre o conector_origem ia à linha (chave primária, fora de ordem) duas vezes por
        entrada da entidade, para filtrar a tabela: PREVOLPAC x modelo_campo_opcao (28,7 M entradas na entidade,
        execução 111) passou de 35 min. Agora: (1) os registros repetidos na entidade, qualquer tabela, só pelo índice
        (cobre: `Using index`, 25 s na mesma entidade; 5.441 registros, 14,26 M linhas); (2) os ids das linhas deles
        pelo mesmo índice, em páginas de até `_ADOTADAS_PAGINA` (o registro gigante por chave de página no id); (3) a
        linha pela chave primária, em ordem, em lotes de `_ADOTADAS_LOTE_ID`, só as de `t`. Memória: os registros
        repetidos em dois vetores de 8 bytes e uma página por vez. A linha de `t` só sai quando o registro tem a segunda
        linha de `t`. S15-PC: a tabela com menos linhas que os registros repetidos da entidade (até `_ADOTADAS_FILTRO_MAX`)
        não passa pelos passos 2 e 3: os ids dela pelo índice uq e a ida à linha só deles, na entidade."""
        rids, ns = array.array("q"), array.array("q")
        for rid, n in self._linhas_fluxo(
                "SELECT id_destino, COUNT(*) FROM %s WHERE entidade_destino=%%s AND id_destino IS NOT NULL GROUP BY"
                " id_destino HAVING COUNT(*) > 1" % ix, (e,)):
            rids.append(int(rid))
            ns.append(int(n))
        if not rids:
            return
        sel = ("SELECT id_destino, chave_original FROM %s.conector_origem WHERE tabela_origem=%%s AND id IN (%%s)"
               % self.ctl)
        uq = "%s.conector_origem FORCE INDEX (uq_conector_origem_chave)" % self.ctl
        n_t = self._todas("SELECT COUNT(*) FROM (SELECT id FROM %s WHERE tabela_origem=%%s LIMIT %d) x"
                          % (uq, _ADOTADAS_FILTRO_MAX + 1), (t,))[0][0]
        if n_t == 0:
            return
        if n_t <= _ADOTADAS_FILTRO_MAX and n_t < sum(ns):
            # S15-PC: a tabela é menor que os registros repetidos da entidade (destino secundário, entidade dividida
            # com uma tabela grande): as linhas de `t` pelo índice uq (só ids, em ordem) e a linha pela chave primária
            # só delas, na entidade; o registro tem de estar entre os repetidos. Nada das linhas das outras tabelas.
            ids_t = array.array("q", (int(x[0]) for x in self._linhas_fluxo(
                "SELECT id FROM %s WHERE tabela_origem=%%s ORDER BY id" % uq, (t,))))
            sel_e = ("SELECT id_destino, chave_original FROM %s.conector_origem WHERE tabela_origem=%%s AND"
                     " entidade_destino=%%s AND id IN (%%s)" % self.ctl)
            estado, rep = {}, array.array("q", sorted(rids))
            for a in range(0, len(ids_t), _ADOTADAS_LOTE_ID):
                pedaco = list(ids_t[a:a + _ADOTADAS_LOTE_ID])
                for rid, k in self._todas(sel_e % ("%s", "%s", ",".join(["%s"] * len(pedaco))), [t, e] + pedaco):
                    if rid is None:
                        continue
                    j = bisect.bisect_left(rep, rid)
                    if j == len(rep) or rep[j] != rid:
                        continue
                    primeira = estado.get(rid)
                    if primeira is None:
                        estado[rid] = k
                        continue
                    if primeira is not True:
                        estado[rid] = True
                        yield primeira, rid
                    yield k, rid
            return

        def linhas(ids, estado):
            ids = sorted(ids)
            for a in range(0, len(ids), _ADOTADAS_LOTE_ID):
                pedaco = ids[a:a + _ADOTADAS_LOTE_ID]
                for rid, k in self._todas(sel % ("%s", ",".join(["%s"] * len(pedaco))), [t] + pedaco):
                    primeira = estado.get(rid)
                    if primeira is None:
                        estado[rid] = k  # a primeira linha de `t` do registro espera a segunda
                        continue
                    if primeira is not True:
                        estado[rid] = True
                        yield primeira, rid
                    yield k, rid

        lote, soma_n = [], 0
        for rid, n in zip(rids, ns):
            if n > _ADOTADAS_PAGINA:  # registro gigante: os ids por página, na ordem do índice
                estado, ult = {}, 0
                while True:
                    ids = [x[0] for x in self._todas(
                        "SELECT id FROM %s WHERE entidade_destino=%%s AND id_destino=%%s AND id > %%s ORDER BY id"
                        " LIMIT %d" % (ix, _ADOTADAS_PAGINA), (e, rid, ult))]
                    if not ids:
                        break
                    ult = ids[-1]
                    yield from linhas(ids, estado)
                continue
            lote.append(rid)
            soma_n += n
            if soma_n >= _ADOTADAS_PAGINA:
                yield from self._adotadas_lote(e, ix, lote, linhas)
                lote, soma_n = [], 0
        if lote:
            yield from self._adotadas_lote(e, ix, lote, linhas)

    def _adotadas_lote(self, e, ix, lote, linhas):
        ids = [x[0] for x in self._todas("SELECT id FROM %s WHERE entidade_destino=%%s AND id_destino IN (%s)"
                                         % (ix, ",".join(["%s"] * len(lote))), [e] + lote)]
        yield from linhas(ids, {})

    @staticmethod
    def _grupo_coerente(membros):
        """J-10: membros [(chave, resumo da origem, resumo do destino)] de um registro adotado. Coerente quando o
        registro de destino é o que alguma das linhas guardou (a última que escreveu relê o registro depois da sua
        mescla): então as linhas anteriores só ficaram com o resumo de antes de uma mescla não destrutiva, e todas
        entram na soma com o resumo do registro. Registro mudado depois da última linha (edição fora da carga, perda)
        não é o resumo de nenhuma delas: fica divergente como antes."""
        ds = {d for _, _, d in membros}
        return len(ds) == 1 and next(iter(ds)) in {o for _, o, _ in membros}

    # S15-C1: teto de combinações por linha na prova da mescla (acima dele a linha fica divergente, nunca aceita) e
    # teto de linhas divergentes guardadas para a prova (acima dele, divergentes sem prova: memória limitada)
    _MESCLA_TETO = 4096
    _MESCLA_MAX = 200000

    @staticmethod
    def _canon_hist(h):
        """S15-C1: as formas canônicas possíveis do valor legível guardado no histórico da mescla (`_valor_legivel`:
        texto, número canônico, data ISO). Mais de uma forma é inofensivo: a prova é o resumo inteiro da linha bater
        exatamente com o guardado. O resumo de bytes (`sha256:`) não volta ao valor: nenhuma forma."""
        if h is None or h.startswith("sha256:"):
            return []
        fs = [canon(h)]
        for conv in (decimal.Decimal, datetime.datetime.fromisoformat, datetime.date.fromisoformat,
                     datetime.time.fromisoformat):
            try:
                x = canon(conv(h))
            except (ValueError, TypeError, ArithmeticError):
                continue
            if x not in fs:
                fs.append(x)
        return fs

    def _mesclados_conc(self, p, dt, ent, principal, cands):
        """S15-C1 (execução 111 do ensaio do zero: pessoa_juridica 1, guia_fonte_pagadora 7.905 e
        conta_hospitalar_item 3 linhas divergentes só pelo resumo): a S14-F2 do paciente
        (`Carga._mesclados`) generalizada e declarada pelo
        próprio mapa. `cands` {chave: (resumo guardado, resumo do destino)}: só as linhas que divergem, sem rastro de
        edição. Devolve {chave: resumo do destino} das linhas com prova linha a linha de que não houve perda:
        (1) OUTRA tabela da origem tem no controle o mesmo registro (`conector_origem`, mesmo `id_destino`, entidade do
        mesmo destino: `dt` ou `dt#n`);
        (2) o resumo guardado é EXATAMENTE o do registro de hoje com (a) algumas colunas que essas outras tabelas
        escrevem pelo mapa vazias (vazio preenchido pela complementação/adoção) e/ou (b) algumas colunas com o valor
        que o `historico_mescla_migracao` guarda DESTA linha (tabela e chave) para o registro e a coluna ("última
        vence", decisão 128: a versão substituída está guardada).
        Valor apagado sem histórico (ex.: a técnica hoje vazia com as duas origens preenchidas) não passa: fica
        divergente. O principal desdobrado não entra (linhas e itens têm conta própria)."""
        if not cands or (principal and self._desdobrado(p, dt)):
            return {}
        t, marca = p["tabela"], "/" + dt
        nomes = [c["destino"] for c in self._cols_resumo(p, dt)]
        e = ent if principal else dt
        ks = sorted(cands)
        linhas = {}  # chave -> (id do registro, valores do resumo relidos)
        sel = "".join(", d.`%s`" % c for c in nomes)
        for i in range(0, len(ks), 500):
            lote = ks[i:i + 500]
            chs = lote if principal else lote + [k + marca for k in lote]
            for r in self._todas("SELECT STRAIGHT_JOIN co.chave_original, co.id_destino%s FROM %s.conector_origem co"
                                 " FORCE INDEX (uq_conector_origem_chave) JOIN `%s` d ON d.id=co.id_destino"
                                 " WHERE co.tabela_origem=%%s AND co.entidade_destino=%%s"
                                 " AND co.chave_original IN (%s)"
                                 % (sel, self.ctl, dt, ",".join(["%s"] * len(chs))), tuple([t, e] + chs)):
                suf = not principal and r[0].endswith(marca)
                k = r[0][:-len(marca)] if suf else r[0]
                if k in cands and (suf or k not in linhas):  # CPE-B3: com o sufixo vale
                    linhas[k] = (r[1], list(r[2:]))
        # o registro relido tem de ser o que a conferência viu
        linhas = {k: v for k, v in linhas.items()
                  if hashlib.sha256("|".join(canon(x) for x in v[1]).encode()).hexdigest() == cands[k][1]}
        if not linhas:
            return {}
        rids = sorted({v[0] for v in linhas.values()})
        ents = [dt] + [r[0] for r in self._todas(
            "SELECT DISTINCT entidade_destino FROM %s.conector_origem WHERE entidade_destino LIKE %%s" % self.ctl,
            (dt.replace("\\", "\\\\").replace("_", "\\_").replace("%", "\\%") + "#%",))]
        adot, hist = {}, {}
        for i in range(0, len(rids), 1000):
            lote = rids[i:i + 1000]
            for rid, ta in self._todas(
                    "SELECT DISTINCT id_destino, tabela_origem FROM %s.conector_origem WHERE entidade_destino IN (%s)"
                    " AND id_destino IN (%s) AND tabela_origem<>%%s" % (self.ctl, ",".join(["%s"] * len(ents)),
                                                                     ",".join(["%s"] * len(lote))),
                    tuple(ents + lote + [t])):
                adot.setdefault(rid, set()).add(ta)
        if not adot:
            return {}
        self._garantir("historico_mescla_migracao", continuidade.DDL_MESCLA)
        rids = sorted(adot)
        for i in range(0, len(rids), 1000):
            lote = rids[i:i + 1000]
            for rid, col, ch, val in self._todas(
                    "SELECT registro_id, coluna, chave_origem, valor_origem FROM historico_mescla_migracao WHERE"
                    " tabela_destino=%%s AND tabela_origem=%%s AND registro_id IN (%s)" % ",".join(["%s"] * len(lote)),
                    tuple([dt, t] + lote)):
                hist.setdefault((rid, col, str(ch)), []).append(val)
        escreve = {}  # tabela -> colunas de `dt` que ela escreve pelo mapa
        for p2 in self.plano:
            if p2["tabela"] != t and dt in (p2.get("colunas") or {}):
                escreve.setdefault(p2["tabela"], set()).update(
                    c["destino"] for c in p2["colunas"][dt] if not c["coluna"].startswith(("@id", "#item@")))
        vazio, ajuste = canon(None), {}
        for k, (rid, vals) in linhas.items():
            if rid not in adot:
                continue
            m = set().union(*(escreve.get(x, ()) for x in adot[rid]))
            opcoes, n = [], 1
            for nome, v in zip(nomes, vals):
                op = [canon(v)]
                if v is not None and nome in m:
                    op.append(vazio)
                for h in hist.get((rid, nome, k), ()):
                    op.extend(x for x in self._canon_hist(h) if x not in op)
                opcoes.append(op)
                n *= len(op)
            if n == 1 or n > self._MESCLA_TETO:
                continue
            alvo = cands[k][0]
            if any(hashlib.sha256("|".join(c).encode()).hexdigest() == alvo for c in itertools.product(*opcoes)):
                ajuste[k] = cands[k][1]
        return ajuste
    def _omitiveis_conc(self, p, dt):
        """S15-C2: posições do resumo de `dt` que o complemento (`complementa`, sem `cria`) deixa FORA do UPDATE e do
        resumo guardado quando o `se:` da coluna não vale (R2a, `fora_se`). Vazio: a prova não se aplica."""
        op = (p.get("opcoes") or {}).get(dt) or {}
        if not op.get("complementa") or op.get("cria"):
            return []
        com_se = {c["destino"] for c in p["colunas"][dt] if c.get("se")}
        return [j for j, c in enumerate(self._cols_resumo(p, dt)) if c["destino"] in com_se]

    def _prova_omitidas(self, p, dt, ent, principal, cands):
        """S15-C2 (exec 111, GESALDOKITRAS -> kit_rastreavel_item#2, 14.700 = os itens com lote): a linha que complementa
        com a condição da coluna fora não grava a coluna, e o resumo guardado é o das OUTRAS colunas. {chave: resumo do
        destino} das `cands` ({chave: resumo guardado}, só as divergentes) cujo resumo guardado é EXATAMENTE o resumo do
        registro de hoje sem as colunas cujo `se:` é FALSO na origem (S15-C2C: relido da origem só para as candidatas,
        como as parcelas da soma). Posição omitível só quando TODAS as colunas do mapa para aquele destino têm `se:` e
        nenhum vale na linha (subconjunto exato do `fora_se` do UPDATE). `se:` verdadeiro e coluna fora do resumo (o
        motor deixou de gravar o que devia), linha não achada na origem, condição que não se avalia, ou coluna que a
        linha gravou e mudou depois: sem prova, continua divergente."""
        pos = self._omitiveis_conc(p, dt)
        if not pos or not cands or (principal and self._desdobrado(p, dt)):
            return {}
        cols = self._cols_resumo(p, dt)
        conds = {}
        for j in pos:
            dc = cols[j]["destino"]
            fontes = [c for c in p["colunas"][dt] if c["destino"] == dc]
            if fontes and all(c.get("se") for c in fontes):
                conds[j] = [c["se"] for c in fontes]
        if not conds:
            return {}
        orig = []
        for cs in conds.values():
            for cd in cs:
                _ler_cond(cd, lambda x: x and x not in orig and orig.append(x))
        sel = ", ".join("d.`%s`" % c["destino"] for c in cols)
        ks, out = sorted(cands), {}
        suf = "" if principal else "/" + dt
        for i in range(0, len(ks), 1000):
            lote = ks[i:i + 1000]
            linhas = self._parcelas_origem(p["tabela"], sorted(orig), lote)
            for r in self._todas(
                    "SELECT co.chave_original, %s FROM %s.conector_origem co JOIN `%s` d ON d.id=co.id_destino WHERE"
                    " co.tabela_origem=%%s AND co.entidade_destino=%%s AND co.chave_original IN (%s)"
                    % (sel, self.ctl, dt, ",".join(["%s"] * len(lote))),
                    (p["tabela"], ent if principal else dt) + tuple(k + suf for k in lote)):
                k = r[0][:-len(suf)] if suf and r[0].endswith(suf) else r[0]
                linha = linhas.get(k)
                if k not in cands or linha is None:
                    continue
                try:
                    fora = {j for j, cs in conds.items() if not any(self._cond(linha, cd, []) for cd in cs)}
                except Exception:  # noqa: BLE001 - condição que não se avalia fora da carga: sem prova (diverge)
                    continue
                if not fora:
                    continue
                vals = [canon(x) for x in r[1:]]
                if hashlib.sha256("|".join(x for j, x in enumerate(vals) if j not in fora).encode()) \
                        .hexdigest() == cands[k]:
                    out[k] = hashlib.sha256("|".join(vals).encode()).hexdigest()
        return out

    def _prova_soma(self, p, dt, ent, principal, rid, membros):
        """S15-C2 (exec 111, GEQTDELOTEVALLOTEDOCSAIDA -> movimento_lote#5, 5 registros de 2 parcelas): no
        `somar_no_complemento` cada linha guarda o resumo com a PRÓPRIA parcela, e o registro tem a soma (S8-C2). O
        registro adotado incoerente (J-10) só se confere pela soma: prova (1) cada linha do grupo guardou exatamente o
        resumo do registro de hoje com as colunas somadas trocadas pela sua parcela relida da origem; (2) a soma das
        parcelas de todas as linhas do grupo é o valor do registro em cada coluna somada. Então todas usam o resumo do
        registro (nenhuma fica com o resumo da parcela). Parcela faltando, valor fora da soma ou outra coluna mudada:
        False (continua divergente). `membros`: [(chave, resumo guardado, resumo do destino)]."""
        op = (p.get("opcoes") or {}).get(dt) or {}
        fonte = op.get("somar_fonte") or {}
        somar = [x for x in op.get("somar") or () if x in fonte]
        if not (op.get("somar_compl") and op.get("complementa") and somar) or (principal and self._desdobrado(p, dt)):
            return False
        cols = self._cols_resumo(p, dt)
        nomes = [c["destino"] for c in cols]
        if not set(somar) & set(nomes):
            return False
        r = self._todas("SELECT %s FROM `%s` WHERE id=%%s" % (", ".join("`%s`" % x for x in nomes), dt), (rid,))
        if not r:
            return False
        vals = [canon(x) for x in r[0]]
        if any(hashlib.sha256("|".join(vals).encode()).hexdigest() != hd for _, _, hd in membros):
            return False
        ks = sorted(k for k, _, _ in membros)
        lidas = self._parcelas_origem(p["tabela"], sorted({fonte[x][0] for x in somar}), ks)
        tot = {x: (decimal.Decimal(0), False) for x in somar}
        for k, ho, _ in membros:
            d = lidas.get(k)
            if d is None:
                return False
            meus = list(vals)
            for x in somar:
                col, regra = fonte[x]
                y = sentinela.aplicar(regra, d.get(col))[0]
                if y is not None:
                    tot[x] = (tot[x][0] + decimal.Decimal(str(y)), True)
                if x in nomes:
                    meus[nomes.index(x)] = canon(y if y is None else decimal.Decimal(str(y)))
            if hashlib.sha256("|".join(meus).encode()).hexdigest() != ho:
                return False
        return all(canon(t if algum else None) == vals[nomes.index(x)] for x, (t, algum) in tot.items() if x in nomes)

    def _desviadas_conc(self, p):
        """J-8 (conciliação da execução 48): linhas do principal gravadas só no destino alternativo (`senao_destino` do
        principal, R3a/J-2): (alternativo, chaves pelo controle). Ficam registradas na entidade do alternativo com a chave
        da linha (sem `/<destino>`), nunca no principal. A conciliação as conta no principal como `desviados` (lidas =
        gravadas + recusadas + descartadas + desviadas) e no alternativo confere a presença delas no destino; a soma de
        controle dos dois lados fica sem elas (o resumo da linha pulada vai ao principal). Antes: RECONTAS 5.443 e
        GEUSERS 11 desviadas faziam o principal e o alternativo divergirem (conta_hospitalar_etapa/trilha_auditoria#38,
        local_estoque_usuario/trilha_auditoria#12)."""
        dts = p["destinos"]
        alt = (((p.get("opcoes") or {}).get(dts[0]) or {}).get("senao_destino") or {}).get("destino")
        if not alt or alt not in dts[1:]:
            return None, frozenset()
        # I-2: só a gravada (id_destino); a recusada/descartada registrada na entidade do alternativo não é desviada
        r = self._todas("SELECT chave_original FROM %s.conector_origem WHERE tabela_origem=%%s AND entidade_destino=%%s"
                        " AND id_destino IS NOT NULL" % self.ctl, (p["tabela"], alt))
        return alt, frozenset(x[0] for x in r if "/" not in x[0])

    def _conciliar_tabela(self, p, contagens, res):
        """Caminho antigo (tabela pequena): o estado da tabela aberto inteiro e o destino inteiro na memória."""
        t = p["tabela"]
        self._abrir_estado(p, reconstruir=False)  # a pulada já refeita no `conciliar`
        vistas = self.vistas.get(t, set())
        alt, desv = self._desviadas_conc(p)  # J-8
        ndesv = sum(1 for k in desv if k in vistas)
        ents0 = self._nome_ent(t, p["destinos"][0])
        for i, dt in enumerate(p["destinos"]):
            ent = self._nome_ent(t, dt)
            bruto = self._destino(p, dt, ent, i == 0)
            desd = i == 0 and self._desdobrado(p, dt)
            destino, apagadas, linhas = {}, 0, 0
            for k, (txt, ed, base) in bruto.items():
                if desd and isinstance(k, tuple):  # linha do principal desdobrado
                    if base in vistas:
                        linhas += 1
                    else:
                        apagadas += 1
                        if base not in self._excluidas.get(t, ()):
                            self._pendencia(t, base, "apagada_aguarda_sincronizar", "media")
                    continue
                if base not in vistas:
                    if i == 0 and not desd:
                        apagadas += 1
                        if k not in self._excluidas.get(t, ()):
                            self._pendencia(t, k, "apagada_aguarda_sincronizar", "media")
                    continue
                destino[k] = (hashlib.sha256(txt.encode()).hexdigest(), ed)
            aguardam = self.aguardam.get(ent, set())
            ajuste, n_ad = {}, 0  # J-10: registro adotado por várias linhas, coerente: o resumo do registro nos dois lados
            org, grupos, n_pv = self.origem.get(ent, {}), {}, 0
            if self._omitiveis_conc(p, dt):  # S15-C2: complemento com a coluna fora do `se:` (só as divergentes)
                ajuste = self._prova_omitidas(p, dt, ent, i == 0, {
                    k: org[k] for k in destino if org.get(k) is not None and org[k] != destino[k][0]
                    and k not in aguardam and k not in desv})
                n_pv = len(ajuste)
                org = dict(org, **ajuste) if ajuste else org
            for k, rid in self._adotadas_conc(p, dt, ent, i == 0):
                if k in destino and org.get(k) is not None and k not in aguardam and k not in desv:
                    grupos.setdefault(rid, []).append((k, org.get(k), destino[k][0]))
            for rid, ms in grupos.items():
                if len(ms) > 1 and self._grupo_coerente(ms):
                    ajuste.update((k, d) for k, _, d in ms)
                    n_ad += len(ms)
                elif len(ms) > 1 and self._prova_soma(p, dt, ent, i == 0, rid, ms):  # S15-C2: parcelas somadas
                    ajuste.update((k, d) for k, _, d in ms)
                    n_pv += len(ms)
            # S15-C1: só a linha que diverge sem rastro de edição vai à prova da mescla por outra tabela
            cands = {}
            for k, (hx, ed) in destino.items():
                ho = org.get(k)
                if not ed and ho is not None and ho != hx and k not in ajuste and k not in aguardam and k not in desv \
                        and len(cands) < self._MESCLA_MAX:
                    cands[k] = (ho, hx)
            mescl = self._mesclados_conc(p, dt, ent, i == 0, cands)
            ajuste.update(mescl)
            so, sd, editados = self._conferir(ent, t, destino, vistas, set(aguardam) | desv if desv else aguardam,
                                              ajuste=ajuste)
            dv = ndesv if i == 0 else sum(1 for k in desv if k in destino) if dt == alt else 0
            # I-2 (J-8): a desviada fica fora das somas, mas no alternativo o conteúdo é conferido: o resumo dela (no
            # principal, onde a pulada o deixa; senão no alternativo) contra o resumo do destino do alternativo
            ddiv = 0
            if dt == alt:  # S8-FC: a desviada com rastro de edição no alternativo é conferida (edição real visível)
                agp = self.aguardam.get(ents0, set())
                for k in desv:
                    if k in destino and (self.origem.get(ents0, {}).get(k) or org.get(k)) != destino[k][0]:
                        if destino[k][1] and k not in aguardam and k not in agp:
                            self._pendencia(t, k, "edicao_no_destino", "media")
                            editados += 1
                        else:
                            ddiv += 1
            recusadas, descartadas, filtradas_ = carga.contar_recusadas(self.existente.get(t, {}), vistas, True)
            lidos = int(contagens.get(t, 0))
            if desd:
                ok = lidos == len(vistas) == linhas + recusadas + descartadas and so == sd and \
                    set(self.origem.get(ent, {})) | set(aguardam) == set(destino)
            elif i == 0:
                ok = lidos == len(vistas) == len(destino) + recusadas + descartadas + dv and so == sd
            elif dt == alt:  # J-8: as desviadas (vistas) estão todas no destino do alternativo; o resto como antes
                ok = (set(self.origem.get(ent, {})) | set(aguardam)) - desv == set(destino) - desv and dv == ndesv \
                    and so == sd and ddiv == 0
            else:
                ok = set(self.origem.get(ent, {})) | set(aguardam) == set(destino) and so == sd
            res[ent] = {"desviados": dv, "principal": i == 0, "tabela_origem": t, "registros_origem": lidos if i == 0 else len(self.origem.get(ent, {})),
                        "registros_destino": len(destino), "recusados": recusadas if i == 0 else 0,
                        "descartados_provados": descartadas if i == 0 else 0,
                        "filtrados": filtradas_ if i == 0 else 0,
                        "aguardam_sincronizar": len(aguardam), "editados_no_destino": editados,
                        "apagados_na_origem": apagadas, "soma_origem": so, "soma_destino": sd, "conferido": ok,
                        "adotadas_coerentes": n_ad, "mesclados_por_adocao": len(mescl), "provadas_complemento": n_pv}

    def _conciliar_em_fluxo(self, p):
        """X-3: tabela grande (vistas >= paralelo.estado_min()) concilia em fluxo (conciliar_fluxo); a pequena, pelo
        caminho antigo (a soma de controle dela não muda). CONECTOR_X3=0 volta tudo ao antigo."""
        return conciliar_fluxo.ligado() and len(self.vistas.get(p["tabela"]) or ()) >= paralelo.estado_min()

    def _conciliar_tabela_fluxo(self, p, contagens, res):
        """X-3: a mesma conferência do `_conciliar_tabela`, balde a balde (conciliar_fluxo.Baldes): memória do coordenador
        limitada pelo balde, não pela tabela. Fase A (pela chave de base): vistas x destino -> linhas do principal
        desdobrado, apagadas na origem (com a pendência) e recusadas; fase B (pela chave da linha): origem, aguardam e
        destino -> editados (com a pendência), registros e igualdade dos conjuntos. Conjuntos e dicionários exatos por
        balde: os mesmos `conferido`, contagens e pendências. Só a soma de controle (`soma_origem`/`soma_destino`, gravada
        em `soma_controle`) passa a ser a soma em fluxo, independente da ordem (conciliar_fluxo.elemento), nos dois lados."""
        cf = conciliar_fluxo
        t = p["tabela"]
        dts = p["destinos"]
        ents = [self._nome_ent(t, dt) for dt in dts]
        desds = [i == 0 and self._desdobrado(p, dt) for i, dt in enumerate(dts)]
        vv = self.vistas.get(t)
        ba, bb, bc = cf.Baldes(len(vv or ())), cf.Baldes(len(vv or ())), cf.Baldes(len(vv or ()))
        nad = [0] * len(dts)  # J-10: linhas de registro adotado coerente (resumo do registro nos dois lados)
        # S15-C1: linhas que divergem sem rastro de edição, guardadas (até `_MESCLA_MAX`) para a prova da mescla
        cands, nmes = [{} for _ in dts], [0] * len(dts)
        npv = [0] * len(dts)  # S15-C2: linhas com a prova do complemento (coluna fora do `se:`, parcelas somadas)
        omit = [bool(self._omitiveis_conc(p, dt)) for dt in dts]
        apagadas, linhas = [0] * len(dts), [0] * len(dts)
        nd, no, na, editados, so, sd = ([0] * len(dts) for _ in range(6))
        igual = [True] * len(dts)
        nvistas = recusadas = descartadas = filtradas_ = 0
        alt, desv = self._desviadas_conc(p)  # J-8
        ndesv, dalt, ddiv = 0, [0] * len(dts), [0] * len(dts)
        ext, exc = self.existente.get(t, {}), self._excluidas.get(t, ())
        try:
            for op, k, _ in cf.eventos(vv):
                ba.por(k, (0, op, k))
            for i, dt in enumerate(dts):
                # CPE-B (08/12/2026): em páginas pela chave e pelo índice (tabela_origem, chave_original), como no
                # Sincronizar; o cursor em fluxo sem a dica varria o conector_origem inteiro (EXPLAIN no ensaio_pc14:
                # TBCABTRILHA type ALL em 210,5 M linhas; 95 pares lendo o índice do destino primeiro). Mesmo conjunto
                # de linhas; na chave repetida depois do corte do `/<destino>` (balde: a última vale) a ordem agora é a
                # da chave, a mesma do Sincronizar.
                for k, txt, ed, base, suf in self._destino_linhas(p, dt, ents[i], i == 0, paginado=True, marcar=True):
                    ba.por(base, (1, i, k, hashlib.sha256(txt.encode()).hexdigest(), ed, base, suf))
                for op, k, x in cf.eventos(self.origem.get(ents[i])):
                    bb.por(k, (2, i, op, k, x))
                for op, k, _ in cf.eventos(self.aguardam.get(ents[i])):
                    bb.por(k, (3, i, op, k))
                for k, rid in self._adotadas_conc(p, dt, ents[i], i == 0):  # J-10
                    bb.por(k, (4, i, k, rid))
            # o de-para ainda não lido no coordenador (o `_carregar_existente` o leria inteiro) ou podado pela X-1
            # (DeParaBloco sem a leitura inteira: o `get` chave a chave do contar_recusadas encheria o LRU, até 256 MB)
            # vai em fluxo do banco aos baldes, com o que o get veria (`_loc` por cima e
            # `_apag` fora). O de-para em memória (dict) é consultado direto, balde a balde.
            podado = t not in self.existente or isinstance(ext, depara_bloco.DeParaBloco) and ext._cheio is None
            if podado:
                for k, nulo, r, g in self._linhas_fluxo(
                        "SELECT chave_original, id_destino IS NULL, regra_recusa, gravidade_recusa FROM %s.conector_origem"
                        " FORCE INDEX (uq_conector_origem_chave)"  # CPE-B: sem a dica, TBCABTRILHA era type ALL (210,5 M)
                        " WHERE tabela_origem=%%s" % self.ctl, (t,)):
                    ba.por(k, (2, k, (None if nulo else 1, None, None, r, g)))
                for k, v in (DePara._itens(ext._loc) if t in self.existente else ()):
                    ba.por(k, (2, k, v))
                for k in (ext._apag if t in self.existente else ()):
                    ba.por(k, (3, k))
            # fase A: pertença às vistas (pela chave de base)
            for j in range(ba.n):
                vs, ds, ex, apag = set(), {}, {}, set()
                for it in ba.balde(j):
                    if it[0] == 0:
                        cf.aplicar(vs, it[1], it[2], None)
                    elif it[0] == 1:
                        # a última linha da mesma chave vale (como no dicionário do antigo), salvo a sem sufixo depois da
                        # com sufixo (CPE-B3: `X` e `X/<dt>` na mesma chave: vale a com sufixo, em qualquer ordem)
                        ant = ds.get((it[1], it[2]))
                        if ant is None or it[6] or not ant[6]:
                            ds[(it[1], it[2])] = it
                    elif it[0] == 2:
                        ex[it[1]] = it[2]
                    else:
                        apag.add(it[1])
                for k in apag:
                    ex.pop(k, None)
                nvistas += len(vs)
                if desv:
                    ndesv += len(desv.intersection(vs))
                r = carga.contar_recusadas(ex if podado else ext, vs, True)
                recusadas, descartadas, filtradas_ = recusadas + r[0], descartadas + r[1], filtradas_ + r[2]
                for _, i, k, hx, ed, base, _suf in ds.values():
                    if desds[i] and isinstance(k, tuple):  # linha do principal desdobrado
                        if base in vs:
                            linhas[i] += 1
                        else:
                            apagadas[i] += 1
                            if base not in exc:
                                self._pendencia(t, base, "apagada_aguarda_sincronizar", "media")
                        continue
                    if base not in vs:
                        if i == 0 and not desds[i]:
                            apagadas[i] += 1
                            if k not in exc:
                                self._pendencia(t, k, "apagada_aguarda_sincronizar", "media")
                        continue
                    bb.por(k, (1, i, k, hx, ed))
                del vs, ds, ex
                if j % 16 == 15:
                    memoria.liberar()
            # fase B: origem x destino (pela chave da linha)
            for j in range(bb.n):
                por = [({}, set(), {}) for _ in dts]
                grp = [{} for _ in dts]
                for it in bb.balde(j):
                    if it[0] == 4:
                        grp[it[1]][it[2]] = it[3]
                        continue
                    o, a, d = por[it[1]]
                    if it[0] == 1:
                        d[it[2]] = (it[3], it[4])
                    elif it[0] == 2:
                        cf.aplicar(o, it[2], it[3], it[4])
                    else:
                        cf.aplicar(a, it[2], it[3], None)
                for i, (o, a, d) in enumerate(por):
                    fora = set(a)
                    if desv:  # J-8: desviadas fora da soma dos dois lados; no alternativo, contadas no destino
                        fora.update(k for k in d if k in desv)
                        fora.update(k for k in o if k in desv)
                        if dts[i] == alt:
                            dalt[i] += sum(1 for k in d if k in desv)
                            # I-2: o conteúdo da desviada no alternativo contra o resumo dela (principal, senão o dele)
                            # S8-FC: a desviada com rastro de edição (e não alterada na origem) é a edição real no
                            # destino: pendência, como no `_conferir` (fora de `fora`, que só tira das somas)
                            for k in d:
                                if k in desv and (por[0][0].get(k) or o.get(k)) != d[k][0]:
                                    if d[k][1] and k not in a and k not in por[0][1]:
                                        self._pendencia(t, k, "edicao_no_destino", "media")
                                        editados[i] += 1
                                    else:
                                        ddiv[i] += 1
                    # DSO-C (1): a linha de registro adotado por várias linhas (J-10) é decidida por registro, ANTES da
                    # edição, como no caminho antigo (`_conferir` com o `ajuste`): no registro coerente, a linha anterior
                    # só guardou o resumo de antes da última escrita (parcelas somadas de GECTRVMM: 31 registros com
                    # `edicao_no_destino` a cada execução nas exec 84 e 85); o registro incoerente com rastro de edição
                    # continua `edicao_no_destino` (fase J-10 abaixo)
                    if omit[i]:  # S15-C2: a prova da coluna fora do `se:`, só nas divergentes do balde
                        pv = self._prova_omitidas(p, dts[i], ents[i], i == 0, {
                            k: o[k] for k in d if k not in fora and o.get(k) is not None and o[k] != d[k][0]})
                        o.update(pv)
                        npv[i] += len(pv)
                    for k, rid in grp[i].items():
                        if k not in fora and k in o and k in d:
                            bc.por(rid, (i, rid, k, o[k], d[k][0], d[k][1]))
                            fora.add(k)
                    for k, (hx, ed) in d.items():  # o `_conferir`, balde a balde
                        if k not in fora and ed and o.get(k) != hx:
                            self._pendencia(t, k, "edicao_no_destino", "media")
                            editados[i] += 1
                            fora.add(k)
                        elif k not in fora and not ed and not desds[i] and k in o and o[k] != hx \
                                and len(cands[i]) < self._MESCLA_MAX:
                            cands[i][k] = (o[k], hx)  # S15-C1: decidida depois, na prova da mescla
                            fora.add(k)
                    so[i] += sum(cf.elemento(k, v) for k, v in o.items() if k not in fora)
                    sd[i] += sum(cf.elemento(k, v[0]) for k, v in d.items() if k not in fora)
                    nd[i], no[i], na[i] = nd[i] + len(d), no[i] + len(o), na[i] + len(a)
                    if igual[i] and ((set(o) | a) - desv if desv else set(o) | a) != (set(d) - desv if desv else set(d)):
                        igual[i] = False
                del por, grp
            # J-10: registro de destino adotado por várias linhas (pelo id)
            for j in range(bc.n):
                gs = {}
                for i, rid, k, ho, hd, ed in bc.balde(j):
                    gs.setdefault((i, rid), []).append((k, ho, hd, ed))
                for (i, rid), ms in gs.items():
                    if len(ms) > 1 and self._grupo_coerente([m[:3] for m in ms]):
                        nad[i] += len(ms)
                        ms = [(k, hd, hd) for k, _, hd, _ in ms]
                    elif len(ms) > 1 and self._prova_soma(p, dts[i], ents[i], i == 0, rid, [m[:3] for m in ms]):
                        npv[i] += len(ms)  # S15-C2: parcelas somadas, provadas pela soma
                        ms = [(k, hd, hd) for k, _, hd, _ in ms]
                    else:  # o `_conferir` do caminho antigo: diferente com rastro de edição, pendência e fora da soma
                        for k, ho, hd, ed in ms:
                            if ed and ho != hd:
                                self._pendencia(t, k, "edicao_no_destino", "media")
                                editados[i] += 1
                        ms2 = []
                        for k, ho, hd, ed in ms:
                            if ed and ho != hd:
                                continue
                            if ho != hd and not desds[i] and len(cands[i]) < self._MESCLA_MAX:
                                cands[i][k] = (ho, hd)  # S15-C1: como a linha comum, à prova da mescla
                            else:
                                ms2.append((k, ho, hd))
                        ms = ms2
                    so[i] += sum(cf.elemento(k, ho) for k, ho, _ in ms)
                    sd[i] += sum(cf.elemento(k, hd) for k, _, hd in ms)
                del gs
            for i, dt in enumerate(dts):  # S15-C1: a prova da mescla, só sobre as linhas divergentes
                aj = self._mesclados_conc(p, dt, ents[i], i == 0, cands[i])
                nmes[i] = len(aj)
                so[i] += sum(cf.elemento(k, hd if k in aj else ho) for k, (ho, hd) in cands[i].items())
                sd[i] += sum(cf.elemento(k, hd) for k, (_ho, hd) in cands[i].items())
            del cands
        finally:
            ba.fechar()
            bb.fechar()
            bc.fechar()
            memoria.liberar()  # o que os baldes soltaram volta ao sistema (malloc_trim)
        lidos = int(contagens.get(t, 0))
        for i, ent in enumerate(ents):
            s_o, s_d = cf.hexa(so[i]), cf.hexa(sd[i])
            if desds[i]:
                ok = lidos == nvistas == linhas[i] + recusadas + descartadas and s_o == s_d and igual[i]
            elif i == 0:
                ok = lidos == nvistas == nd[i] + recusadas + descartadas + ndesv and s_o == s_d
            elif dts[i] == alt:  # J-8: as desviadas vistas estão todas no destino do alternativo
                ok = igual[i] and dalt[i] == ndesv and s_o == s_d and ddiv[i] == 0
            else:
                ok = igual[i] and s_o == s_d
            res[ent] = {"desviados": ndesv if i == 0 else dalt[i], "principal": i == 0,"tabela_origem": t, "registros_origem": lidos if i == 0 else no[i],
                        "registros_destino": nd[i], "recusados": recusadas if i == 0 else 0,
                        "descartados_provados": descartadas if i == 0 else 0,
                        "filtrados": filtradas_ if i == 0 else 0,
                        "aguardam_sincronizar": na[i], "editados_no_destino": editados[i],
                        "apagados_na_origem": apagadas[i], "soma_origem": s_o, "soma_destino": s_d, "conferido": ok,
                        "adotadas_coerentes": nad[i], "mesclados_por_adocao": nmes[i], "provadas_complemento": npv[i]}

    def _ids_repetidos(self, p, ent=None):
        """CPE-A: {entidade principal: ids} com duas ou mais chaves no MESMO id. Só nas tabelas com destino alternativo
        (`senao_destino`, onde o desvio nasce) e principal sem registro compartilhado declarado (adoção, cabeçalho,
        complemento, item desdobrado, ligação ao espelho). A entidade principal é própria da tabela (`_nome_ent`): a
        consulta lê só o índice (entidade_destino, id_destino)."""
        t, dts = p["tabela"], p.get("destinos") or ()
        op0 = ((p.get("opcoes") or {}).get(dts[0]) or {}) if dts else {}
        if not dts or not _alternativos(p) or p.get("ligacoes") or self._desdobrado(p, dts[0]) or any(
                op0.get(o) for o in _OPCOES_ID_COMPARTILHADO):
            return {}
        ent = ent or self._nome_ent(t, dts[0])  # CPE-F: o reparo no início já sabe a entidade
        r = self._todas("SELECT COUNT(*) FROM (SELECT id_destino FROM %s.conector_origem WHERE entidade_destino=%%s"
                        " AND id_destino IS NOT NULL GROUP BY id_destino HAVING COUNT(*)>1) x" % self.ctl, (ent,))
        n = int(r[0][0]) if r else 0
        return {ent: n} if n else {}

    def conciliar(self, contagens):
        res = {}
        # X-3 (ensaio pc17, exec 116: 5 h de conferência sem nenhuma linha no log): uma linha de andamento a cada
        # CONCILIACAO_LOG_S (só nomes, contagens e segundos) e toda tabela que levou mais que isso
        ini = ult = time.monotonic()
        for n_t, p in enumerate(self.plano, 1):
            t_tab = time.monotonic()
            self._abrir_estado(p, abrir=False, carregar=False)  # tabela pulada refeita do controle
            if self._conciliar_em_fluxo(p):
                self._conciliar_tabela_fluxo(p, contagens, res)
            else:
                self._conciliar_tabela(p, contagens, res)
            self._fechar_estado(p)
            for ent, n in self._ids_repetidos(p).items():  # CPE-A: a trava da conciliação
                r = res.get(ent)
                if r is not None:
                    r["ids_repetidos"], r["conferido"] = n, False
                self._pendencia(p["tabela"], "*", "id_destino_repetido", "alta", "%s: %d ids" % (ent, n))
            agora = time.monotonic()
            if agora - ult >= CONCILIACAO_LOG_S or agora - t_tab >= CONCILIACAO_LOG_S:
                ult = agora
                paralelo._linha_log(self, "conferência: %d de %d tabelas, %d entidades, %.0f s; última %s (%.0f s)"
                                    % (n_t, len(self.plano), len(res), agora - ini, p["tabela"], agora - t_tab))
        paralelo._linha_log(self, "conferência das tabelas: %d tabelas, %d entidades, %.0f s"
                            % (len(self.plano), len(res), time.monotonic() - ini))
        carga.aplicar_limite_recusa(res)
        principal = {p["tabela"]: self._nome_ent(p["tabela"], p["destinos"][0]) for p in self.plano}
        h, self._herdadas = getattr(self, "_herdadas", None), None
        if h is not None:  # contagem das pendências herdadas (segundo plano desde o início da carga)
            self.cont["pendencias_repetidas"] = h.esperar(lambda f, n: self.progresso(
                1.0, "conciliação: pendências herdadas das tabelas já concluídas (%d de %d tabelas)" % (f, n)))
        if (h is None or not h.origem) and (self.pular or getattr(self, "continuar_de", None)):
            # decisão 65: agregáveis das anteriores da cadeia (com puladas, já contados em segundo plano pela `h`)
            ag = continuar.agregadas_da_cadeia(self, [p["tabela"] for p in self.plano])
            self.pend_repetidas.extend(ag)
            self.cont["pendencias_repetidas"] = self.cont.get("pendencias_repetidas", 0) + sum(x[4] for x in ag)
        paralelo._linha_log(self, "conferência: pendências herdadas e agregadas, %.0f s" % (time.monotonic() - ini))
        pend = carga.resumo_pendencias(self.pend, self.pend_repetidas, lambda t: principal.get(t, "outra"),
                                       self.__dict__.get("pend_dobradas"))
        paralelo._linha_log(self, "conferência: resumo das pendências, %.0f s" % (time.monotonic() - ini))
        with self._c() as c:
            for ent, r in res.items():
                c.execute("INSERT INTO %s.conciliacao (execucao_id, entidade, registros_origem, registros_destino,"
                          " pendencias, soma_controle, conferido, criado_em) VALUES (%%s,%%s,%%s,%%s,%%s,%%s,%%s,%s)"
                          " ON DUPLICATE KEY UPDATE registros_origem=VALUES(registros_origem),"
                          " registros_destino=VALUES(registros_destino), pendencias=VALUES(pendencias),"
                          " soma_controle=VALUES(soma_controle), conferido=VALUES(conferido), versao=versao+1"
                          % (self.ctl, AGORA),
                          (self.eid, ent, r["registros_origem"], r["registros_destino"], pendencias_coluna(r),
                           r["soma_destino"], r["conferido"]))
        return {"versao_mapa": VERSAO, "entidades": res, "pendencias": pend,
            "carga": dict(self.cont, por_tabela=self.por_tabela)}
