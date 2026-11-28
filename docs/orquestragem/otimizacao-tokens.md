# Receita de economia de tokens na orquestração de agentes

Esta receita serve para tarefas longas em que um orquestrador distribui o trabalho entre subagentes. É genérica e vale para
qualquer projeto. O resultado medido é de **0,5 a 1,3 M de tokens equivalentes por agente**, contra uma linha de base de cerca
de 9,5 M por agente sem a receita, ou seja, **de 87% a 96% a menos**, sem perda de qualidade.

**A regra-mãe: a economia vem da estrutura, nunca de baixar a qualidade.** Revisão adversarial, verificação por script e
conferência final independente se mantêm sempre. Se a qualidade cair, a regra de economia que causou a queda é desfeita.

---

## 1. Orçamento antes de lançar

- Toda rodada tem um arquivo de orçamento antes do primeiro agente, com:
  - **objetivo** em 3 a 5 linhas;
  - `estimativa_M`, calculada como número de agentes × custo médio por agente medido na rodada anterior;
  - `teto_M`, que é a estimativa mais 30%;
  - o **BRIEF da rodada**: as regras de domínio que todo agente precisa.
- O orçamento é do orquestrador. Não se pede aprovação ao dono.
- Ao passar do teto, o orquestrador para, analisa a causa, otimiza e só então segue. Parar um agente no meio desperdiça o
  que ele já gastou: se faltar pouco, deixe terminar e registre o estouro.
- Ao fechar a rodada, registre num arquivo de consumo o que foi estimado, o teto, o que foi gasto, os agentes e o que entregou.
  A estimativa seguinte usa a média medida: quando sobram as tarefas difíceis, o custo por agente sobe.

## 2. Prompt: prefixo idêntico e parte variável no fim

O cache de prompt só funciona com um prefixo **idêntico byte a byte**. Todos os agentes da rodada recebem o mesmo
`PREFIXO`, e a única coisa que muda é a linha final `TAREFA: ...`.

O prefixo tem quatro blocos curtos:

1. **Ambiente e git:**
   - a pasta de trabalho e a branch;
   - "commit só dos seus arquivos" (`git commit --only -- <arquivos>`);
   - nunca push, stash nem reset de arquivo alheio;
   - a regra para arquivo compartilhado: commit só dos próprios trechos, montando o índice temporário a partir do HEAD.
2. **BRIEF:** "leia `<caminho do orçamento>`". O brief é citado, nunca colado: um arquivo, lido uma vez pelo agente.
3. **ECONOMIA:**
   - meta de ~30 turnos;
   - aos ~55 usos de ferramenta, commit do que está pronto e devolve;
   - leitura por trecho, comandos agrupados numa chamada, saída filtrada (`| tail -5`, `| grep -E '...'`) e nada de reler;
   - provas só dos arquivos tocados (testes de unidade, lint, formatador);
   - o teste de ponta a ponta roda **uma vez**, com commit antes.
4. **DEVOLVA (até 6 linhas):** tarefa, pronta sim/não, o que fez, provas, commits e o que falta.

A parte variável aponta **onde está a causa**: arquivo e linha, o erro citado e a linha da ficha de requisitos. O
agente não procura; ele vai direto.

## 3. Fatias e paralelismo

- **Um agente por tarefa**, com uma fatia pequena e autossuficiente. A fatia já traz o que o agente precisaria buscar,
  extraído por script (contratos, campos, trechos).
- **No máximo 4 agentes ao mesmo tempo** na mesma árvore, controlados por um semáforo no script. Mais que isso causa
  conflito de arquivo e disputa de CPU e memória.
- **A mudança compartilhada vem primeiro**, num agente só. Se 13 tarefas dependem de um componente comum, um agente
  constrói o componente, e as 13 só começam quando ele termina, aguardando a promise dele.
- Agentes do mesmo papel são lançados juntos, porque o cache dura poucos minutos.
- `LIMITE_AGENTES` = total planejado + 1. O invólucro `chamar()` conta os agentes e recusa quando passa do limite.
- **Modelo e esforço:** todos herdam os da sessão. Não troque por modelo mais leve para economizar, porque a economia vem
  da estrutura.

## 4. Contra a releitura

- O orquestrador **nunca** carrega arquivo grande, log inteiro nem resultado bruto. Lê só a saída compacta de um script:
  contagens, `grep | head`, as últimas linhas.
- O retorno de cada agente chega truncado em 400 a 500 caracteres. Quando precisar do detalhe, filtre o diário da
  rodada por script, buscando só a linha daquele agente.
- Saídas longas vão para arquivo; só o resumo volta.
- O status sai só no relatório periódico, sem mensagens intermediárias.
- A referência comum fica num arquivo de versão compacta, citado pelo prefixo.

## 5. Conferência determinística, sem agente

Depois de cada rodada, o próprio orquestrador roda a conferência por scripts, sem gastar outro agente:

- build dos pacotes e checagem de tipos, **um de cada vez** e com o limite de memória declarado (checagens em paralelo
  derrubam máquina e runner);
- formatador em modo de checagem nos arquivos mudados;
- geradores de artefatos derivados (privilégios de banco, anexos de implantação, listas) com conferência do que foi
  **recusado**, e não só do que foi gravado;
- validação do modelo de dados num banco descartável (pega chave estrangeira inválida, tabela fora do catálogo, coluna de
  auditoria faltando);
- aplicação das migrações novas no banco de desenvolvimento;
- recontagem dos indicadores de completude;
- a esteira completa local, igual à da CI, **com a máquina parada**, antes de qualquer push.

O erro que um agente deixou é corrigido direto na consolidação. Não se lança outro agente para isso.

## 6. Execução pesada uma de cada vez

- Tudo o que é pesado (esteira, cargas, baterias grandes de teste, contagens grandes) passa por um **lock de arquivo**
  (`flock <arquivo.lock> <comando>`). Duas sessões que dividem a máquina se revezam por ele e combinam por mensagem quem usa.
- Uma carga longa de dados é o único trabalho pesado enquanto roda. A análise em paralelo fica só no leve, com poucos
  agentes e sem bateria grande.
- Antes de culpar o código por teste intermitente, olhe o ambiente: contêiner em laço de reinício, rede mudando, memória
  em troca com o disco. Um pré-teste que recusa a rodada e nomeia o culpado vale mais que um tempo-limite estourado.

## 7. Travas contra desvio

- Um gancho que recusa a chamada fora do plano:
  - workflow sem o marcador de orçamento;
  - agente sem o prefixo comum;
  - script sem `LIMITE_AGENTES`;
  - subagente avulso sem orçamento.
- **Teto de ferramentas por agente:** aviso em ~60 usos ("feche e devolva") e, a partir de ~80, só a devolução passa.
- Mudar as travas só com pedido explícito do dono. Contornar a trava é proibido.

## 8. Medição

- Um script lê os transcritos da sessão e soma o consumo **por papel ou rótulo** de agente: tokens equivalentes por agente
  e turnos por agente, com a porcentagem contra a linha de base.
- A conta da rodada é a soma de agentes × M por agente, comparada com a estimativa e com o teto.
- O orquestrador também é medido; o normal é que ele gaste pouco por relatório quando só espera.

## 9. Relatório periódico (a cada ~50 minutos)

Agende o próximo primeiro, com um cron de disparo único e o minuto fora de :00 e :30. Formato:

```
## Rodando sob o protocolo de otimização de tokens e reports periódicos
## Orquestrando com otimização do uso de tokens
## Relatório de DD/MM HH:MM · próximo: DD/MM HH:MM

**Completude: NN% (x de y)** · **Incidentes: ...** · **Previsão de entrega: ...**
```

- A hora vem do relógio da máquina (`date`). O "próximo" é o horário que o agendador devolveu.
- Depois do cabeçalho vêm quatro tabelas:
  1. **Feito**: recurso, início e término;
  2. **Em execução**: recurso, início, término previsto e completude em %;
  3. **Por fazer**: recurso, início previsto e tamanho em % do total;
  4. **Completude total** e término previsto.
- E quatro grupos de tópicos:
  - **Economia:** gasto contra o orçamento, por papel, e % contra a linha de base;
  - **Achados:** reparos e funções feitas na onda;
  - **Para testar no browser:** URL e caminho do menu;
  - **Comentários:** inclusive as decisões pendentes do dono.
- Termos técnicos do domínio são explicados no primeiro uso.

## 10. Decisões

- O orquestrador decide pela melhor prática sem parar o trabalho. Se a decisão for crítica, decide primeiro e informa depois.
- Toda decisão vai para um arquivo numerado, com o que, o porquê e como desfazer.
- Duas sessões que gravam no mesmo arquivo de decisões combinam a numeração no rebase: a decisão já publicada mantém o
  número.

## 11. Esqueleto de workflow

```js
export const meta = { name: '<rodada>', description: '<uma linha>', phases: [{ title: 'Base' }, { title: 'Tarefas' }] }
// ORCAMENTO: <rodada>
const LIMITE_AGENTES = 9
let agentes = 0
async function chamar(prompt, opts) {
  if (++agentes > LIMITE_AGENTES) throw new Error('LIMITE_AGENTES atingido: parar e reportar')
  return agent(prompt, opts)
}
let livres = 4
const fila = []
const entrar = () => (livres > 0 ? (livres--, Promise.resolve()) : new Promise((r) => fila.push(r)))
const sair = () => (fila.length ? fila.shift()() : livres++)

const PREFIXO = `TRABALHE NA PASTA <pasta> ... COMMIT SÓ com git commit --only ...
BRIEF: <caminho do orçamento> ...
ECONOMIA (meta 30 turnos; aos 55 ferramentas, commit e devolva; leitura por trecho; saídas filtradas; não releia) ...
DEVOLVA (até 6 linhas): tarefa, pronta s/n, o que fez, provas, commits, o que falta.
`
const rodar = async (txt, label, phase) => {
  await entrar()
  try { return await chamar(PREFIXO + ' ' + txt, { label, phase }) } finally { sair() }
}

phase('Base')
const pBase = rodar('TAREFA DE BASE: <mudança compartilhada>', 'base', 'Base')
const jobs = []
for (const t of INDEPENDENTES) jobs.push(rodar(`TAREFA: ${t.texto}`, t.id, 'Tarefas'))
await pBase // as dependentes só começam depois da base
for (const t of DEPENDENTES) jobs.push(rodar(`TAREFA: ${t.texto}`, t.id, 'Tarefas'))
const r = await Promise.all(jobs.map((p) => p.catch((e) => 'ERRO ' + e)))
return { resultados: r.map((s) => String(s).slice(0, 400)), agentes }
```

## 12. Lista de conferência rápida

- [ ] Orçamento com estimativa, teto e brief, antes do primeiro agente.
- [ ] Prefixo idêntico; parte variável só no fim, apontando a causa.
- [ ] Mudança compartilhada primeiro; no máximo 4 em paralelo.
- [ ] Retorno de até 6 linhas; nada de log inteiro no contexto do orquestrador.
- [ ] Conferência determinística por script; esteira local verde com a máquina parada antes do push.
- [ ] Pesado sob lock, um de cada vez.
- [ ] Consumo medido e registrado; a próxima estimativa usa a média medida.
- [ ] Relatório periódico no formato, com o próximo já agendado.
