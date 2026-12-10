# Recontagem do produto (front, back e API) em 10/12/2026 (S9-G, só leitura)

Medido por script na base `0b24dd516` (= origin/main de 10/12), worktree `sante-sgh-wt/s9-g`. Só contagens; nada foi
corrigido. Os scripts de medição estão no fim deste arquivo (blocos A e B), para refazer a conta.

## Resumo

| Medida | 23-24/11 | 10/12 | Como |
|---|---:|---:|---|
| Métodos da API sem adaptador no banco próprio, recusa incondicional (501 `pendente-modelo-proprio` / `modelo-pendente`) | 337 → ~44 | **15** | bloco B + leitura de cada ponto (tabela 1) |
| Pontos de recusa condicional (só sem armazenamento, sem núcleo, sem vínculo, ou falta pontual de dado) | — | **12** | tabela 2 |
| Funções das fichas F3 (lista mínima): cobertas / parciais / faltam | 192 / 30 / 25 (de 247) | **252 / 3 / 0** (de 255) | bloco A |
| Funções das fichas F7/F8 (F78-01 a 08): cobertas / parciais / faltam | — | **193 / 2 / 0** (de 195) | bloco A |
| Dívida F2.4 (`tools/obra/divida_f24.py`): arquivos | — | **20** (modelo-pendente 17, vocab-antigo 3) | `python3 -I tools/obra/divida_f24.py` |

Observação: o número 337/44 de 23-24/11 não tem script no repositório (só a passagem `a29f375f3`); a contagem de hoje
usa outro critério (ponto de recusa de método no código de produção, sem as portas de memória nem os testes) e não é
comparável linha a linha.

## 1. Métodos com recusa incondicional no banco próprio (15)

| Módulo | Métodos | Qtde | Arquivo:linha |
|---|---|---:|---|
| pessoas (folha) | obrigações da folha: obrigacoesEmVigorComTrava, obrigacaoComTrava, incluirObrigacao, substituirObrigacao, registrarEntregaObrigacao, cancelarObrigacao (`sem(...)`) | 6 | `apps/api/src/modulos/pessoas/folha/folha-executor-proprio.ts:611-616` |
| pessoas (eSocial) | gravarFicha (ficha do eSocial do vínculo) | 1 | `pessoas/esocial/porta-esocial-propria.ts:688` |
| sadt | sadt.lancarExame, sadt.criarOrcamento, sadt.registrarVisualizacaoPortal, sadt.abrirRequisicao (`OPERACOES_SADT_PENDENTES`) | 4 | `sadt/operacoes.ts:45-50` |
| pep | prescrição: ficha de antimicrobiano (registrarFicha) e regra de alerta (gravarRegra) | 2 | `pep/prescricao-propria-gravacao.ts:1352,1357` |
| qualidade | historicoRiscos (leitura) | 1 | `qualidade/porta-propria-complemento-c.ts:277` |
| operadora | responderInteracaoPrestador (resposta do prestador pelo portal, anexos) | 1 | `operadora/atendimento-porta-propria.ts:953` |
| **Total** | | **15** | |

Conferido e fora da conta (zerado): qualidade, porta de gestão base: 34 leituras e 23 gravações com `pendente(...)`,
todas sobrescritas pela `PortaGestaoPropriaCompleta` (a que o `qualidade/modulo.ts:95` monta); resultado do script
inline: "base com pendente: 34, ainda pendentes: 0" e "gravador base pendentes 23, sem substituto 0".

## 2. Recusas condicionais (12; não são método inteiro pendente)

| Módulo | Condição | Qtde | Onde |
|---|---|---:|---|
| enfermagem | 501 só quando a porta não é a própria (montagem de memória) | 5 | controllers protocolo-criterios, fechamento-checagem, central-comando, sinais-detalhe, auditoria-checagem |
| operadora | sem armazenamento de arquivos (anexo da resposta; arquivo do envio à ANS) e bases da ANS ausentes | 3 | `operadora/atendimento-porta-propria.ts:520`, `operadora/ans-porta-propria.ts:339,501` |
| qualidade | sem armazenamento de arquivos (arquivo do envio) | 1 (2 pontos) | `qualidade/gestao-porta-propria-completa.ts:411,439` |
| cadastro | login sem vínculo com profissional | 1 | `cadastro/porta-propria.ts:1199` |
| tiss | falta pontual de dado na operação | 1 | `tiss/porta-propria.ts:327` |
| pep | `executar` dos documentos: operação não registrada em `outras` (falha fechada, genérico) | 1 | `pep/documentos-propria-painel.ts:1147` |

Também condicionais, fora da conta: rede/serviços (só sem núcleo, `rede/servicos/porta-propria.ts:179`), efeitos do
autoatendimento (só quando `efeitosAutoatendimentoProprios` não é montado, `pessoas/modulo.ts:253`).

## 3. Fichas da F3 e da F7/F8 (situação por linha)

Comando: bloco A (lê a coluna "Situação" das tabelas de funções; ignora as tabelas de "Melhoria").

| Ficha | Cobertas | Parciais | Faltam |
|---|---:|---:|---:|
| F3.1 Cadastros | 21 | 0 | 0 |
| F3.2 Recepção e agenda | 15 | 0 | 0 |
| F3.3 Prontuário | 35 | 0 | 0 |
| F3.4 Internação e CC | 22 | 0 | 0 |
| F3.5 SADT | 17 | 0 | 0 |
| F3.6 Suprimentos | 19 | 0 | 0 |
| F3.7 Faturamento | 40 | 0 | 0 |
| F3.8 Financeiro | 19 | 0 | 0 |
| F3.9 Apoio | 64 | 3 | 0 |
| **F3 total** | **252** | **3** | **0** |
| F78-01 Administração | 9 | 1 | 0 |
| F78-02 Cadastro, recepção e agenda | 18 | 1 | 0 |
| F78-03 Prontuário | 23 | 0 | 0 |
| F78-04 Internação, CC e hotelaria | 33 | 0 | 0 |
| F78-05 Diagnóstico e suprimentos | 19 | 0 | 0 |
| F78-06 Faturamento | 24 | 0 | 0 |
| F78-07 Financeiro e pessoas | 42 | 0 | 0 |
| F78-08 Operadora e integrações | 25 | 0 | 0 |
| **F78 total** | **193** | **2** | **0** |

Parciais (5): F3.9 `publicarDocumento`, `registrarCiencia`, `registrarAuditoria` (qualidade; linhas 149, 151, 153 da
ficha); F78-01 01-ADM L61 (login único pelo diretório do hospital: LDAP fora por decisão 53); F78-02 02-CAD linha 29
(conferência e exportação com o CNES).
Nota: F3.9 tem 1 linha (64) com `|` dentro da célula; o script a conta como "outro" e a leitura manual dá Coberta
(conta acima já corrigida). Divergência com o `docs/fases/fichas/README.md`: o README dá F3 254 funções e 2 parciais no
total, e F3.4 com 21; a ficha F3.4 tem 22 linhas e a F3.9 tem 3 parciais (o total do README está desatualizado).
Para as 3 parciais da qualidade, o código de hoje tem gravação própria (gravador da `PortaGestaoPropriaCompleta`, seção
1); a ficha não foi reconferida (fora do escopo só leitura).

## 4. Dívida F2.4 (`divida_f24.py`)

Comando: `python3 -I tools/obra/divida_f24.py --tsv <saida>` e soma por módulo/tipo com awk.

| Módulo | Tipo | Arquivos | Ocorrências |
|---|---|---:|---:|
| api/qualidade | modelo-pendente | 9 | 21 |
| api/pessoas | modelo-pendente | 4 | 7 |
| api/operadora | modelo-pendente | 1 | 2 |
| api/especialidades | modelo-pendente | 1 | 1 |
| api/sadt | modelo-pendente | 1 | 1 |
| api/suprimentos | modelo-pendente | 1 | 1 |
| api/pep | vocab-antigo | 2 | 3 |
| api/suprimentos | vocab-antigo | 1 | 1 |
| **Total** | | **20** | **37** |

O verificador conta a palavra `modelo-pendente` no arquivo (inclui comentários e os pontos já sobrescritos), por isso
é maior que a tabela 1.

## Bloco A: fichas (`python3 -I fichas.py <worktree>`)

```python
import re,sys,glob,os,collections
os.chdir(sys.argv[1])
tot=collections.Counter()
L={}
def next_l(f,n):
    if f not in L: L[f]=open(f,encoding='utf8').read().split('\n')
    return L[f][n] if n<len(L[f]) else ''
for f in sorted(glob.glob('docs/fases/fichas/F3*.md')+glob.glob('docs/fases/fichas/F78-0[1-8]*.md')):
    c=collections.Counter(); outros=[]
    idx=None
    for n,l in enumerate(open(f,encoding='utf8'),1):
        if not l.startswith('|'): idx=None; continue
        cel=[x.strip() for x in l.strip().strip('|').split('|')]
        hs=[i for i,x in enumerate(cel) if x.startswith('Situação')]
        if hs and set(''.join(next_l(f,n)))<=set('-:| \n'):
            idx=None if cel[0] in ('Melhoria','#') else hs[0]
            if idx is not None: fim=len(cel)-1-idx
            continue
        if idx is None or set(''.join(cel))<=set('-: '): continue
        s=cel[len(cel)-1-fim]
        s=s.lstrip('*`').lower()
        m=re.match(r'(coberta|parcial|falta|desligad|nada)',s)
        k=m.group(1) if m else 'outro'
        if k=='nada': k='falta'
        c[k]+=1
        if k=='outro': outros.append(n)
    tot+=c
    print(os.path.basename(f),dict(c),('outro nas linhas %s'%outros) if outros else '')
print('TOTAL',dict(tot))
```

## Bloco B: pontos de recusa pendente por módulo (`python3 -I pendentes.py <worktree>`)

Saída de hoje: 13 helpers de recusa; 22 chamadas importadas/definidas e 22 ocorrências do código (enfermagem 5, pep 5,
pessoas 4, qualidade 3, especialidades/operadora/rede/sadt/suprimentos 1 cada); cada ponto foi lido e classificado nas
tabelas 1 e 2 (os `this.pendente`/`pendente(...)` locais da qualidade e o `sem(...)` da folha, por grep).

```python
# Conta pontos de recusa "pendente" (501 pendente-modelo-proprio e 'modelo-pendente') no código de produção da API, por módulo.
import re,sys,os,collections
raiz=os.path.join(sys.argv[1],'apps/api/src'); prod=[]
for d,_,fs in os.walk(raiz):
    for f in fs:
        p=os.path.join(d,f)
        if f.endswith('.ts') and not re.search(r'\.spec\.|spec-util|memoria|/testes?/',p): prod.append(p)
CODIGO=re.compile(r"'(pendente-modelo-proprio|modelo-pendente)'")
txt={p:open(p,encoding='utf8').read() for p in prod}
helpers=set(); donos={}
for p,t in txt.items():
    for m in CODIGO.finditer(t):
        ini=t.rfind('\n',0,max(0,m.start()-600))
        cab=re.findall(r"(?:function\s+|const\s+)(\w+)\s*(?:=\s*\(|\(|=\s*\w*\s*\()",t[ini:m.start()])
        if cab: helpers.add(cab[-1]); donos.setdefault(cab[-1],set()).add(p)
helpers-= {'isModeloPendente','podeGravar'}
mod=lambda p: os.path.relpath(p,raiz).split('/')[1] if '/modulos/' in p else os.path.relpath(p,raiz).split('/')[0]
porm=collections.Counter(); diretos=collections.Counter(); nomes=collections.defaultdict(set)
H=re.compile(r"\b(%s)\(\s*(?:'([^']+)'|`([^`]+)`)?"%'|'.join(map(re.escape,sorted(helpers))))
for p,t in txt.items():
    sem_coment='\n'.join(l for l in t.split('\n') if not l.lstrip().startswith(('//','*','/*')))
    for m in H.finditer(sem_coment):
        antes=sem_coment[max(0,m.start()-30):m.start()]
        if re.search(r'(function|const)\s+$',antes): continue
        h=m.group(1)
        if p not in donos.get(h,()) and not re.search(r'import\s*(?:type\s*)?\{[^}]*\b%s\b[^}]*\}'%h,t): continue
        porm[mod(p)]+=1; nomes[mod(p)].add(m.group(2) or m.group(3) or '<dinâmico>')
    for l in sem_coment.split('\n'):
        if CODIGO.search(l) and not re.search(r'codigo\s*===|!==',l): diretos[mod(p)]+=1
print('helpers:',len(helpers),sorted(helpers))
print('modulo\tchamadas_helper\tmetodos_literais_distintos\tdinamicos\tocorrencias_codigo')
for m in sorted(set(porm)|set(diretos)):
    lit=[n for n in nomes[m] if n!='<dinâmico>']
    print(f"{m}\t{porm[m]}\t{len(lit)}\t{int('<dinâmico>' in nomes[m])}\t{diretos[m]}")
print('TOTAL\t%d\t%d\t-\t%d'%(sum(porm.values()),sum(len([n for n in s if n!='<dinâmico>']) for s in nomes.values()),sum(diretos.values())))
```
