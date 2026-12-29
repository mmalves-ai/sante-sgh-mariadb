# Protocolo de otimização de tokens na orquestração de agentes

> Versão 20 · 29/12/2026 · cópia canônica: `~/.claude/protocolos/otimizacao-tokens.md` (máquina do dono).
> Cada projeto guarda uma cópia idêntica em `docs/orquestracao/otimizacao-tokens.md`, apontada pelo `AGENTS.md`, para
> que outras IAs a leiam. Peculiaridades do projeto (regras de git, linha de base) ficam no `AGENTS.md` e em
> `docs/orquestracao/base-do-projeto.json`, nunca aqui.

Este protocolo vale para qualquer tarefa em que um orquestrador distribui trabalho entre subagentes ou workflows, em
qualquer projeto. A medição de referência ficou entre 0,5 e 1,3 M de tokens equivalentes por agente, contra cerca de
9,5 M por agente sem o protocolo. Esses números são gerais: em cada projeto a economia é medida contra a linha de
base dele (§9).

## Regra-mãe: qualidade nunca é trocada por economia

- A economia vem da estrutura (prompt, fatias, conferência por script), nunca de cortar qualidade.
- Revisão adversarial, verificação por script e conferência final independente se mantêm sempre.
- O modelo e o esforço são os da sessão. Nunca troque por um modelo mais leve nem baixe o esforço para economizar.
- Na dúvida entre economizar e acertar, acerte. Uma economia pontual que custe um erro sai mais cara: o retrabalho
  consome mais que a economia.
- Se uma regra de economia derrubou a qualidade, ela é desfeita e o caso vai para o registro de aprendizados (§10).

---

## 1. Ao ativar: cabeçalho e cópia no projeto

O protocolo está **rodando** desde o orçamento da rodada (§2) até o registro de fechamento (§10).

- **Cabeçalho:** enquanto ele roda, **toda resposta do orquestrador** no chat começa com esta linha. Subagentes e
  passos de workflow nunca levam o cabeçalho, porque o retorno deles é dado, não mensagem ao dono:

  ```
  > **Protocolo de otimização de tokens: ATIVO** · rodada <nome> · <n> agentes em curso · paralelo <p> · previsão de entrega: DD/MM ~HH:MM
  ```

  A **previsão de entrega** é a da rodada inteira (ondas que faltam, revisões, correções, conferência e publicação),
  e não a da onda em curso. Ela vai desde o primeiro cabeçalho, marcada "(estimativa inicial)" até a primeira onda
  fechar; é refeita ao fim de cada onda e em cada relatório. Se mudar, a resposta diz o motivo em uma linha.

  Ao fechar, depois do aprendizado (§10), a resposta final abre com
  `> **Protocolo de otimização de tokens: rodada <nome> encerrada**` e traz o relatório final (§11).
- **Cópia no projeto:** um gancho de início de sessão (SessionStart, em `~/.claude/settings.json`) roda o instalador
  em todo repositório git aberto, antes de qualquer rodada, e faz commit (nunca push) só do que gravou, para a cópia
  seguir o projeto para outras máquinas no próximo push; fora do git ele não faz nada. Na ativação, confira de novo
  com `node ~/.claude/protocolos/bin/instalarNoProjeto.mjs`. Ele confere se a
  raiz do projeto tem um `AGENTS.md` (o padrão aberto lido por outras IAs) com a seção do protocolo e uma cópia
  idêntica deste arquivo em `docs/orquestracao/`. Se faltar, ele cria: o `AGENTS.md` se não existir, a seção (entre
  marcadores, regravada quando muda) e a cópia se faltar ou estiver desatualizada. Se a cópia do projeto tiver mudança
  que o canônico não tem, ele para: incorpore no canônico primeiro. Os arquivos entram no git pela regra de commit do
  projeto. Os demais projetos se sincronizam na próxima ativação neles.

## 2. Orçamento antes de lançar

- Toda rodada tem um arquivo de orçamento em `docs/orquestracao/rodadas/` antes do primeiro agente, com:
  - **objetivo** em 3 a 5 linhas;
  - `estimativa_M`: número de agentes × custo médio por agente medido nas rodadas anteriores, por papel;
  - `teto_M`: a estimativa mais 30%;
  - a **capacidade medida** e o paralelismo escolhido (§4);
  - os **aprendizados aplicados**: as entradas do registro (§10) que valem para esta rodada;
  - o **BRIEF da rodada**: as regras de domínio de que todo agente precisa.
- O orçamento é do orquestrador. Não se pede aprovação ao dono.
- Ao passar do teto, o orquestrador para de lançar, analisa a causa, otimiza e só então segue. Parar um agente no
  meio desperdiça o que ele já gastou: se faltar pouco, deixe-o terminar e registre o estouro.

## 3. Prompt: prefixo idêntico e parte variável no fim

O cache de prompt só funciona com um prefixo **idêntico byte a byte**. Todos os agentes da rodada recebem o mesmo
`PREFIXO`, e só a linha final `TAREFA: ...` muda.

O prefixo tem quatro blocos curtos:

1. **Ambiente e git:** a pasta de trabalho e a regra de git do projeto (está no `AGENTS.md` dele); "commit só dos seus
   arquivos" (`git commit --only -- <arquivos>`); nunca push, stash nem reset de arquivo alheio. Num arquivo
   compartilhado, o commit leva só os próprios trechos, com um índice temporário montado a partir do HEAD.
2. **BRIEF:** "leia `<caminho do orçamento>`". O brief é citado, nunca colado: fica num arquivo que o agente lê uma vez.
3. **ECONOMIA:**
   - meta de ~30 turnos;
   - aos ~55 usos de ferramenta, commit do que está pronto e devolução (a trava do §8 é só a rede de segurança);
   - leitura por trecho, comandos agrupados numa chamada, saída filtrada (`| tail -5`, `| grep -E '...'`), sem reler;
   - provas só dos arquivos tocados (testes de unidade, lint, formatador);
   - o teste de ponta a ponta roda **uma vez**, depois de um commit;
   - antes do trabalho pesado, `flock` (§7).
4. **DEVOLVA (até 6 linhas):** tarefa, se ficou pronta (sim/não), o que fez, provas, commits e o que falta.

A parte variável aponta **onde está a causa**: arquivo e linha, o erro citado e a linha da ficha de requisitos. O
agente não precisa procurar: vai direto ao ponto.

## 4. Paralelismo pela capacidade medida (não por número fixo)

Não existe teto fixo de agentes. O paralelismo sai **da medição da máquina**, refeita antes de cada onda, e é
dividido com as outras sessões do Claude que estejam usando a mesma máquina.

- **Medir:** `node ~/.claude/protocolos/bin/capacidade.mjs status`. O script lê:
  - a memória disponível (`MemAvailable`) e o uso de swap;
  - a carga da CPU (load de 1 min contra o número de núcleos);
  - o espaço livre no disco da pasta de trabalho e no `/tmp`;
  - as reservas ativas das outras sessões.

  A saída traz o **paralelo recomendado** e o motivo do limite (memória, CPU, disco ou reservas).
- **Perfil do agente:** `--perfil leve` (lê, edita, roda teste de unidade; ~0,6 GB e 0,3 CPU por agente) ou
  `--perfil pesado` (build, ponta a ponta, carga; ~2 GB e 1,5 CPU). Na dúvida, use pesado. Os custos são ajustáveis
  por `--ram-gb` e `--cpu` e corrigidos pelo registro de aprendizados quando a medição mostrar outro valor.
- **Folga do sistema:** fica sempre livre o maior entre 4 GB e 15% da RAM, a CPU ociosa fica em pelo menos 15% e o
  disco tem de ter o maior entre 20 GB e 10% livres. Com swap acima de 25%, memória abaixo da folga ou disco abaixo do
  mínimo, o script recomenda **0** (não lançar) até a situação se normalizar. Antes de culpar o código,
  olhe o ambiente (§7).
- **Reservar:** antes da onda, `capacidade.mjs reservar --sessao <rodada> --agentes <p> --perfil <perfil>`. A reserva
  é atômica entre sessões e recusa o que passa da capacidade. Ela vale 30 min (`--ttl-min` para mais) e é **renovada a
  cada ~20 min enquanto houver agente em curso**, junto do agendamento do relatório. Ao fechar a rodada,
  `capacidade.mjs liberar --sessao <rodada>`.
- **Reservar vem antes, em chamada separada:** só lance a onda depois de ler a resposta da reserva. Reserva e
  lançamento na mesma chamada deixam a onda começar mesmo com a reserva recusada.
- **Navegador é perfil pesado:** agente que fotografa ou opera telas usa ~1,5 CPU. Dê ao robô de telas um limite global
  (dois ao mesmo tempo) e prioridade baixa (`nice`).
- **Desconto das reservas alheias:** nos primeiros 10 min depois de reservada, a reserva alheia é descontada inteira,
  porque os agentes dela ainda não aparecem na medição. Depois, só metade, porque parte já está na memória e na carga
  medidas e o resto é folga para picos. Se a capacidade acabar só por causa delas, o paralelo é 0 e o motivo é
  "negociar". A máquina sã, sem reservas alheias, nunca fica abaixo de 1.
- **Negociar:** se as reservas alheias deixarem o paralelo em 1 e a rodada for grande, liste as sessões
  (`ListAgents`) e mande mensagem (`SendMessage`) para a dona da reserva propondo a divisão: quantos agentes cada uma
  mantém, quem usa o lock pesado e quando. Combine, registre no orçamento e reserve o combinado. Não invada a reserva
  alheia sem acordo. **Sem resposta em 10 min** (a outra sessão pode estar parada ou não receber mensagem): espere a
  reserva dela expirar (até 30 min, medindo de novo) ou siga com o que a medição der, em ondas menores. Registre a
  escolha no orçamento.
- **No workflow:** o script não lê disco nem mede a máquina. O orquestrador passa o paralelo medido em
  `args.paralelo`, e o semáforo do script o usa (§13). Com 0, o script não lança nada. Rodada longa é quebrada em
  ondas, e **cada onda é um workflow separado**: o orquestrador mede, reserva, roda a onda e confere, e então mede de
  novo para a próxima.
- **A mudança compartilhada vem primeiro**, num agente só: se 13 tarefas dependem de um componente comum, um agente o
  constrói, e as 13 aguardam a promise dele.
- **Um agente por tarefa**, com uma fatia pequena e autossuficiente. A fatia já traz, extraído por script, o que o
  agente precisaria buscar: contratos, campos e trechos.
- Agentes do mesmo papel são lançados juntos, porque o cache dura poucos minutos.
- `LIMITE_AGENTES` = total planejado + 1. O invólucro `chamar()` conta os agentes e recusa quando passa do limite.
- Agentes que editam a mesma árvore ao mesmo tempo disputam arquivo: separe as fatias por arquivo. Se duas tarefas
  precisarem do mesmo arquivo, ponha-as em sequência, não em paralelo.
- **Recurso com estado é isolado por agente** (banco de teste, porta, pasta temporária): cada agente recebe o
  seu no prefixo ou na tarefa. Arquivos que todos precisam tocar (catálogos de tradução, constantes) não impedem o
  paralelo: o agente edita só o próprio trecho com edição pontual, não faz commit, e o orquestrador faz o commit
  da onda depois da conferência.
- **Entre ondas, passe contratos, não código:** cada agente que cria API grava um resumo (rotas, campos, estados)
  num arquivo da rodada; a onda seguinte lê o contrato em vez de reler o código.

## 5. Contra a releitura

- O orquestrador **nunca** carrega arquivo grande, log inteiro nem resultado bruto. Lê só a saída compacta de um
  script: contagens, `grep | head`, as últimas linhas.
- O retorno de cada agente chega truncado em 400 a 500 caracteres. Para ver o detalhe, filtre o diário da rodada por
  script, buscando só a linha daquele agente.
- Saídas longas vão para arquivo; só o resumo volta.
- O status sai só no relatório (§11), sem mensagens intermediárias.
- A referência comum fica num arquivo de versão compacta, citado pelo prefixo.

## 6. Conferência determinística, sem agente

Depois de cada onda, o próprio orquestrador roda a conferência por scripts, sem gastar outro agente:

- build dos pacotes e checagem de tipos, **um de cada vez** e com o limite de memória declarado;
- formatador em modo de checagem nos arquivos mudados;
- geradores de artefatos derivados, conferindo o que foi **recusado**, e não só o que foi gravado;
- validação do modelo de dados num banco descartável;
- aplicação das migrações novas no banco de desenvolvimento;
- recontagem dos indicadores de completude;
- a esteira completa local, igual à da CI, sob o lock pesado, antes de qualquer push. Antes da primeira volta, rode
  em separado os passos que ela só alcança no fim (segurança, fronteiras) e todos os verificadores próprios do
  projeto: a esteira para no primeiro passo vermelho e esconde os seguintes.

Falha de ponta a ponta é repetida **isolada** por script antes de virar tarefa de agente: na bateria grande, a maioria é
interferência entre testes. Teste novo só conta depois de conferido que a suíte o executa.

O erro que um agente deixou é corrigido direto na consolidação. Não se lança outro agente para isso. A conferência é
a parte que **não** se economiza: é ela que garante a regra-mãe.

## 7. Execução pesada sob lock

- Tudo o que é pesado (esteira, cargas, baterias grandes de teste, contagens grandes) passa por um **lock de
  arquivo**: `flock ~/.claude/coordenacao/pesado.lock <comando>`. O lock é da máquina, não do projeto: as sessões se
  revezam por ele e combinam por mensagem quem usa.
- **Trava ocupada por muito tempo:** não a fure nem espere parado. Se o projeto tem CI, mande o código para um ramo
  temporário, rode ali a esteira sem publicar e teste localmente o pacote que ela gerou.
- Uma carga longa de dados é o único trabalho pesado enquanto roda; a análise paralela a ela fica no perfil leve.
- Antes de culpar o código por teste intermitente, olhe o ambiente: contêiner reiniciando em laço, rede mudando,
  memória em swap. Um pré-teste que recusa a rodada e nomeia o culpado vale mais que um tempo-limite estourado.

## 8. Travas contra desvio

- Teto de ferramentas por agente: o prefixo manda devolver aos ~55 usos; quando houver gancho, ele avisa em 55
  ("feche e devolva") e, a partir de 70, só deixa passar a devolução.
- Quando houver gancho que recuse chamada fora do plano (workflow sem o marcador de orçamento, agente sem o prefixo,
  script sem `LIMITE_AGENTES`), contorná-lo é proibido, e só o dono muda o gancho.

## 9. Medição

- `node ~/.claude/protocolos/bin/medirConsumo.mjs <pasta-dos-transcritos> --analise` soma o consumo **por fase e por
  agente** (tokens equivalentes, turnos, ferramentas) e compara com a linha de base do projeto
  (`docs/orquestracao/base-do-projeto.json` na pasta atual, ou `--base <M>`).
- Com `--analise`, ele aponta os agentes **fora da curva**: acima de 1,5 vez a mediana da própria fase (o mesmo papel), acima de 55 ferramentas ou
  com sinais de desperdício (o mesmo arquivo lido várias vezes, o mesmo comando repetido). Essa lista alimenta o
  aprendizado (§10).
- Projeto sem linha de base: antes de tudo, meça as rodadas anteriores do projeto que estejam nos transcritos
  (`~/.claude/projects/<projeto>/*/subagents/workflows/wf_*`) e use a média delas, por papel, como base; sem
  histórico, compare com a referência geral (~9,5 M/agente sem o protocolo). A rodada medida passa a ser a base,
  registrada no `base-do-projeto.json` com a data e a fonte.
- **O relatório sempre mostra a economia comparativa** (% contra a base do projeto e contra a referência geral),
  nunca só o gasto bruto: "sem base" não é motivo para omitir o comparativo.
- O orquestrador também é medido; o normal é que ele gaste pouco quando só espera.

## 10. Aprendizado a cada rodada (obrigatório)

Ao fechar a rodada, antes do relatório final:

1. **Medir** com `--analise` (§9).
2. **Achar a causa** de cada consumo acima do esperado: estouro do teto, agente fora da curva, retrabalho. As causas
   típicas são releitura, busca sem ponteiro, fatia mal recortada, teste repetido, conflito de arquivo, espera de
   lock, brief incompleto e máquina sobrecarregada. Leia só o trecho do transcrito daquele agente, filtrado por
   script.
3. **Conferir o que deu certo:** cada aprendizado aplicado nesta rodada (listado no orçamento) ajudou, não fez
   diferença ou atrapalhou?
4. **Atualizar este protocolo**, na cópia canônica global, e depois sincronizar com o projeto
   (`instalarNoProjeto.mjs`):
   - o que funcionou e é geral vira regra no corpo, ou reforça a regra existente;
   - o que não funcionou é ajustado ou **removido** do corpo, e a remoção fica no registro, com o motivo;
   - toda mudança entra no registro abaixo com data, rodada, evidência (números medidos) e como desfazer;
   - a versão no topo sobe 1;
   - **nenhum aprendizado pode baixar a qualidade** (regra-mãe). "Pular a revisão economizou" nunca vira regra.
5. **Atualizar a média por papel** na linha de base do projeto, para a próxima estimativa.
6. Aprendizado que só vale para um projeto vai para o `AGENTS.md` dele, não para o protocolo.

Se a rodada não teve nada fora do esperado, o registro ganha uma linha só: "rodada X: dentro do orçamento, nada a
mudar".

## 11. Relatórios

- **Rodada que passa de 50 minutos:** um relatório a cada ~50 min. Ao abrir a rodada, agende o primeiro para daqui a
  50 min (agendamento de disparo único, com o minuto fora de :00 e :30); a cada relatório, agende o próximo antes de
  escrevê-lo.
- **Rodada que termina antes de 50 minutos:** não há relatório intermediário. Cancele o agendado e entregue **um
  relatório final**, no mesmo formato.
- Formato:

  ```
  > **Protocolo de otimização de tokens: ATIVO** · rodada <nome> · <n> agentes em curso · paralelo <p> · previsão de entrega: DD/MM ~HH:MM
  ## Relatório de DD/MM HH:MM · próximo: DD/MM HH:MM

  (no relatório final, a primeira linha é "> **Protocolo de otimização de tokens: rodada <nome> encerrada**" e a
  segunda é "## Relatório final de DD/MM HH:MM")

  **Completude: NN% (x de y)** · **Incidentes: ...** · **Previsão de entrega: ...**
  ```

  - A hora vem do relógio da máquina (`date`). O "próximo" é o horário devolvido pelo agendador.
  - Depois do cabeçalho vêm quatro tabelas: **Feito** (recurso, início, término), **Em execução** (recurso, início,
    término previsto, completude em %), **Por fazer** (recurso, início previsto, tamanho em % do total) e
    **Completude total** com o término previsto.
  - Depois, quatro grupos de tópicos: **Economia** (gasto contra orçamento, por papel, e % contra a linha de base),
    **Achados** (reparos e funções da onda), **Para testar** (onde e como) e **Comentários** (inclusive decisões
    pendentes do dono). No relatório final entra também **Aprendizados**: o que foi registrado no protocolo (§10).
  - Termos técnicos do domínio são explicados no primeiro uso.

## 12. Decisões

- O orquestrador decide pela melhor prática sem parar o trabalho; se a decisão for crítica, decide e informa logo.
- Toda decisão vai para um arquivo numerado, com o que, o porquê e como desfazer.
- Duas sessões que gravam no mesmo arquivo de decisões combinam a numeração no rebase: a decisão já publicada mantém
  o número.

## 13. Esqueleto de workflow

```js
export const meta = { name: '<rodada>', description: '<uma linha>', phases: [{ title: 'Base' }, { title: 'Tarefas' }] }
// ORCAMENTO: <rodada>
// args = { paralelo: <medido por capacidade.mjs>, ... }
const LIMITE_AGENTES = 9
const PARALELO = Number(args?.paralelo)
if (!(PARALELO >= 1)) return { erro: 'capacidade: não lançar (paralelo medido = ' + args?.paralelo + ')' }
let agentes = 0
async function chamar(prompt, opts) {
  if (++agentes > LIMITE_AGENTES) throw new Error('LIMITE_AGENTES atingido: parar e reportar')
  return agent(prompt, opts)
}
let livres = PARALELO
const fila = []
const entrar = () => (livres > 0 ? (livres--, Promise.resolve()) : new Promise((r) => fila.push(r)))
const sair = () => (fila.length ? fila.shift()() : livres++)

const PREFIXO = `TRABALHE NA PASTA <pasta> ... COMMIT SÓ com git commit --only ...
BRIEF: <caminho do orçamento> ...
ECONOMIA (meta 30 turnos; aos 55 ferramentas, commit e devolva; leitura por trecho; saídas filtradas; não releia; pesado sob flock) ...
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

## 14. Lista de conferência rápida

- [ ] Cabeçalho "ATIVO", com a previsão de entrega, em toda resposta do orquestrador; `AGENTS.md` e cópia conferidos (`instalarNoProjeto.mjs`).
- [ ] Orçamento com estimativa, teto, capacidade medida, aprendizados aplicados e brief, antes do primeiro agente.
- [ ] Paralelo pela medição (`capacidade.mjs`), reservado e renovado a cada ~20 min; uma onda por workflow, medida de
      novo entre ondas; negociado se houver disputa (10 min sem resposta: esperar a expiração ou ondas menores).
- [ ] Prefixo idêntico; parte variável só no fim, apontando a causa.
- [ ] Mudança compartilhada primeiro; retorno de até 6 linhas; nada de log inteiro no contexto.
- [ ] Conferência determinística por script; esteira local verde sob o lock pesado antes do push.
- [ ] Qualidade intacta: revisão e conferência final feitas, modelo e esforço da sessão.
- [ ] Consumo medido com `--analise`; aprendizado registrado e protocolo sincronizado; média por papel atualizada.
- [ ] Relatório a cada ~50 min se a rodada passar disso; senão, um relatório final. Reserva liberada.

---

## Registro de aprendizados

Cada entrada traz data, rodada, o que mudou, a evidência e como desfazer. A mais recente fica no topo.

- **29/12/2026 · versão 20.** Rodada revisao-telas (sante-sgh): cerca de 150 M em agentes contra 99,5 M estimados, em
  três ondas; duas passaram do teto (3% e 7%).
  - **Causa do estouro:** construtor de testes de tela a 4 a 5,5 M na onda 2, por reler falhas da bateria inteira. Na
    onda 3, com as falhas isoladas por script, caiu para cerca de 2 M.
  - **Aprendido:** 21 falhas da bateria final, repetidas isoladas, deram só 2 defeitos reais. A esteira escondeu a falha de
    segurança atrás da primeira; rodar os passos finais à parte poupou uma volta de 35 min. 35 arquivos de teste novos não
    estavam na lista que a suíte executa.
  - **Funcionou:** varrer as leituras da API atrás de "hora no futuro" achou erro de fuso sem agente nenhum.
  - Para desfazer: remova esta entrada e os dois acréscimos do §6.
- **29/12/2026 · versão 19.** Rodada prestador-2912 (keyonduty-app): 2 revisores só leitura, 0,41 M contra 1,0 M
  estimados; dentro do orçamento.
  - **Funcionou:** trava pesada ocupada por outros projetos, suíte completa na CI em ramo temporário (§7), enquanto a
    tela era conferida no navegador.
  - Para desfazer: remova esta entrada.
- **28/12/2026 · versão 18.** Rodada sugestoes-mezzomo-2312 (Equitas): 41 agentes, 64,1 M, teto revisto 42 → 67 M (com um
  acréscimo do dono). Média de 1,56 M por agente, 54% acima da base do projeto.
  - **Causa do estouro:** fatias de ponta a ponta com IA, banco e tela (2,46 M por agente no último item) e três ondas de
    revisão, das quais só a primeira estava na estimativa. **Aprendido:** estime 2,5 M para fatia de servidor com banco, IA e
    isolamento, ou de tela com navegador; e conte pelo menos duas ondas de revisão (confirma a versão 14).
  - **Funcionou:** contrato gravado antes, com servidor e telas em paralelo, sem conflito; revisão começando quando o
    servidor fechou, sem esperar as telas (0,51 M e quatro defeitos médios que os testes verdes não mostravam); correção
    pequena feita pelo orquestrador; bateria em três filas independentes na trava pesada.
  - **Aprendido:** teste novo de trava ou de corrida tem de falhar sem a trava. Aqui, um pedido recusado logo na leitura
    provou a espera; o caminho feliz esperaria de qualquer jeito, por outra chave do banco.
  - Para desfazer: remova esta entrada.
- **28/12/2026 · versão 17.** Rodada links-2812 (keyonduty-app): 2 revisores só leitura, 0,63 M contra 1,2 M estimados.
  Dentro do orçamento, nada a mudar no corpo. **Confirmado:** com a trava pesada ocupada, a bateria e o pacote saíram pela
  CI num ramo temporário e o navegador testou esse mesmo pacote. **Aprendido:** antes de repetir uma mudança em dezenas de
  telas, procure o ponto único por onde todas passam (aqui, o histórico do roteador): a obra coube no orquestrador, sem
  onda de implementação. Para desfazer: remova esta entrada.
- **28/12/2026 · rodada escala-2812 (keyonduty-app), versão 16.** 26 agentes, 35,2 M (estimativa 19, teto revisto 34).
  - **Causa do estouro:** agente que refaz um módulo de tela inteiro e olha fotos custou 2,18 M, e não 1,0; a estimativa
    por papel não tinha esse caso. Revisão executando custou 1,11 M e a segunda onda 0,89 M.
  - **Entrou (§4 e §7):** reserva em chamada separada do lançamento; navegador conta como perfil pesado, com limite
    global (a carga foi a 34 em 16 núcleos); saída pela CI quando a trava pesada não vem.
  - **Funcionou:** base e servidor antes das telas, com contrato escrito (nenhum conflito em 8 telas paralelas); banco de
    teste em memória e bateria em 12 partes, 3 por vez (de ~5 min para ~2 min); robô com conta de 10.000 chamados pronto
    antes das telas; segunda revisão por agentes novos, que achou defeito criado pela primeira (imóvel errado quando a
    mesma rua existe em duas cidades).
  - **Para desfazer:** remova os três tópicos novos e esta entrada.

- **28/12/2026 · pedido do dono (versão 15).** O cabeçalho "ATIVO" passa a trazer a previsão de entrega da rodada (§1,
  §11 e §14). Antes ela só aparecia no relatório de 50 min, e na rodada escala-2812 (keyonduty-app) o dono ficou sem
  ela nas primeiras respostas; o relatório também não tinha sido agendado na abertura, como o §11 já manda. Para
  desfazer: tire o campo do cabeçalho nos três trechos.

- **28/12/2026 · versão 14.** Rodadas etapa-a-2812 e etapa-b-2812 (keyonduty-app): 11 revisores só leitura em 5 ondas,
  2,75 M, ~0,25 M por agente. A etapa B estourou (1,46 M contra teto de 0,34 M): a estimativa previa uma onda e foram
  três, porque cada correção reescreveu a regra. **Aprendido:** (1) estime pelo menos 2 ondas de revisão quando houver
  correções a fazer; (2) se a segunda onda ainda acha caso grave na mesma regra, simplifique a regra em vez de
  remendá-la; (3) simulação com o modelo real nas duas pontas achou um defeito que testes e revisores não viram; (4)
  enquanto revisores trabalham, o orquestrador não edita os arquivos deles nem usa os bancos deles. Para desfazer:
  remova esta entrada.
- **27/12/2026 · versão 13.** Rodada voz-live-2712 (keyonduty-app): 6 revisores só leitura, ~0,2 M por agente (mediana
  0,19; estimativa 0,3). Dentro do orçamento, nada a mudar no corpo. **Confirmado:** a segunda onda, com revisores que
  não viram a primeira, achou 16 defeitos deixados ou criados pelas correções dos 30 da primeira; dar a eles o arquivo
  de provas da primeira onda poupou montar o ambiente de teste. Para desfazer: remova esta entrada.
- **26/12/2026 · versão 12.** Rodada viabilidade-eua-2612 (equitas-us-app, 8 agentes de pesquisa e leitura): 1,76 M
  contra 4,0 M estimados. Dentro do orçamento, nada a mudar.
- **26/12/2026 · versão 11.** Rodada revisao-geral-2612 (keyonduty-app): 14 agentes, 14,49 M (estimativa 9,7, teto
  revisto 16). **Funcionou:** robô de telas pronto antes da onda, com fotos e medidas por largura; segunda onda com
  agentes que não viram a primeira. **Ajustado:** revisão que executa cada ação custa ~1,2 M por agente, e não 0,6;
  estime por ação executada. **Ferramenta de tela:** clique pelo texto, nunca pela posição; semeie só valores que a API
  grava; tire as rotas do roteador, não de uma lista à mão (os três geraram falso achado).
- **26/12/2026 · versão 10.** Rodada checkout-2612 (keyonduty-app, 2 revisores só leitura): 0,41 M contra 1,1 M
  estimados, 6 defeitos reais achados. Dentro do orçamento, nada a mudar.
- **23/12/2026 · rodada logotipo-2312 (vinci-intelligence-website, versão 9).** Dentro do orçamento (0,97 M em 7 agentes,
  estimativa 2,4), nada a mudar no corpo. Em rodada visual, entregar a ferramenta de renderização pronta antes da onda
  deixou cada designer em 9 turnos em média. Para desfazer: remova esta entrada.
- **23/12/2026 · rodada reuniao-mezzomo-2112 (versão 8).**
  - **Entrou:** (1) depois das correções da revisão, rodar **uma vez a suíte E2E inteira** antes da esteira final:
    cada leva roda só as próprias specs, e as interações entre specs (limite de envios por hora, dois botões com o
    mesmo nome, regra nova que muda texto de spec antiga) só aparecem na suíte inteira; (2) dar **5 rodadas de E2E**
    ao agente que tem E2E, não 3; (3) depois de cada leva, conferir por script os arquivos **não rastreados** (um
    arquivo novo sem commit quebra o HEAD); (4) rodar a **verificação de segurança no início da fase final**: avisos
    novos de dependência saem todo dia e bloqueiam o push; (5) o orquestrador **não segura o lock pesado com bateria
    longa** enquanto há agente de correção esperando por ele.
  - **Ajustado:** estimar ~1,8 M por construtor de módulo inteiro (banco + API + tela) no projeto que mede assim; o
    número fica na base do projeto, não aqui.
  - **Evidência:** 85,2 M em 61 agentes, estouro de 9% sobre o teto; a correção 1 (E2E sem rodadas) custou 5,7 M e a
    correção 3 (10 falhas da suíte inteira) 2,5 M; as levas estreitas com a causa apontada ficaram em 0,45 a 0,82 M
    por agente.
  - **Para desfazer:** volte ao texto da versão 7 no git dos projetos.

- **22/12/2026 · rodada obra-2212, ferramenta.** O instalador gravava o bloco do `AGENTS.md` sem linha em branco
  depois do marcador de início, e o prettier do projeto derrubou a CI. O modelo do bloco passou a ter a linha em
  branco (idempotente: a segunda execução não muda nada). Desfazer: tirar a linha em branco em `instalarNoProjeto.mjs`.
- **22/12/2026 · pedido do dono (versão 7).** O relatório da rodada obra-2212 omitiu a economia comparativa porque
  o projeto não tinha `base-do-projeto.json`. Regra nova (§9): sem base, medir o histórico do projeto nos
  transcritos ou usar a referência geral; o comparativo nunca é omitido. Desfazer: remover os dois tópicos do §9.
- **22/12/2026 · rodada obra-2212 (keyonduty-app), versão 6.** 36 agentes, 33,1 M eq. (estimativa 36, teto 47).
  - **Funcionou e virou regra (§4):** banco de teste próprio por agente permitiu 6–7 agentes de ponta a ponta em
    paralelo sem colisão; catálogos compartilhados editados por trecho, com commit só do orquestrador por onda (zero
    conflito em 5 ondas); contratos entre ondas (nenhum agente da onda seguinte releu o código da anterior).
  - **Fatias extraídas por script** (auditoria com arquivo:linha, catálogo de tradução em 5 partes JSON): tradução
    custou 0,19 M/agente em 9 turnos.
  - **Fora da curva, causa:** agentes de implementação de ponta a ponta (migração + serviço + rota + UI + testes)
    ficaram em 1,2–1,5 M e 67–83 turnos, passando do aviso de 55 ferramentas sem desperdício relevante (só repetição
    de comando de teste). A tarefa fatiada em backend e UI (B1 + C1) custou 1,0 M cada. Ajuste: tarefa de ponta a
    ponta grande é fatiada em backend e UI em ondas seguidas quando o contrato puder ser escrito antes.
  - **Retrabalho evitável:** um teste de catálogo (rótulos de auditoria) falhou em três ondas pelo mesmo motivo; a
    regra foi para o AGENTS.md do projeto (regra de projeto, não do protocolo).
  - **Revisão adversarial + reverificação independente:** a revisão achou 32 defeitos (2 críticos) depois de testes
    verdes; a reverificação achou mais 3 que a correção deixou. Fica: as duas etapas são obrigatórias.
  - Desfazer: remover os dois tópicos novos do §4 e esta entrada.
- **22/12/2026 · decisão do dono (versão 5).** O gancho passa a fazer commit do que gravou, para a cópia seguir o
  projeto no próximo push. O commit leva só os arquivos do protocolo e nunca acontece com HEAD solto, com operação git
  em curso ou com arquivo ignorado. Os ganchos de commit do projeto são respeitados. Push automático, nunca: publicar
  é decisão do dono.
- **22/12/2026 · decisão do dono (versão 4).** A cópia no projeto não depende mais da ativação: o gancho de início de
  sessão instala em todo repositório git aberto nesta máquina (modo `--gancho`: calado quando está em dia, sempre sai
  com 0, nunca age fora do git). Para desfazer, remova a entrada SessionStart do `~/.claude/settings.json`.
- **22/12/2026 · revisão adversarial da versão 2 (versão 3).** Dois revisores rodaram os scripts em cenários reais e
  acharam 20 defeitos. Correções:
  - reserva atômica entre sessões: 6 sessões simultâneas reservavam 48 agentes numa capacidade de 14;
  - entrada inválida (custo, TTL, reserva malformada) virava NaN e liberava qualquer reserva; agora é recusada;
  - o mínimo de 1 não fura mais a capacidade tomada pelas reservas de outras sessões (dá 0, "negociar");
  - a reserva alheia não é mais contada duas vezes: inteira só nos 10 min de partida, depois metade;
  - o instalador não apaga mais edição feita no projeto (versão igual com conteúdo diferente: para);
  - a seção do `AGENTS.md` fica entre marcadores e é regravada quando muda;
  - "parar" agora é 0 de verdade, e o esqueleto não lança nada com 0;
  - o cabeçalho "ATIVO" vale só para o orquestrador;
  - a negociação tem saída quando não há resposta;
  - a reserva é renovada durante ondas longas;
  - cada onda é um workflow separado;
  - os tetos de ferramenta foram unificados em 55 e 70.
  - **Evidência:** a rodada custou 2 revisores e 0,45 M equivalentes (estimativa 0,40, teto 0,52) e evitou levar ao uso um protocolo
    com a trava de capacidade furável. **Fica:** revisão adversarial com execução real dos scripts antes de adotar
    qualquer mudança no protocolo.
- **22/12/2026 · decisão do dono (versão 2).**
  - **Removido:** o teto fixo de 4 agentes em paralelo. Ele existia por causa de sobrecargas ocasionais da máquina,
    mas subutilizava a máquina folgada e não protegia a máquina cheia.
  - **Entrou no lugar:** o paralelo pela capacidade medida (§4), com reserva e negociação entre sessões e o lock
    pesado da máquina (§7).
  - **Também entraram:** o aprendizado obrigatório (§10), a regra-mãe explícita sobre qualidade, o cabeçalho
    "ATIVO" com a cópia no `AGENTS.md` (§1) e o relatório só depois de 50 min, com um relatório final nos outros
    casos (§11).
  - **Para desfazer:** volte ao texto da versão 1, guardado no git dos projetos que já tinham a cópia.
- **02/12/2026 · versão 1.** Receita inicial: orçamento, prefixo idêntico, teto fixo de 4 em paralelo, retorno curto,
  conferência por script, lock, medição e relatório periódico.
