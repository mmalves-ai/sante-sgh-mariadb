# Consumo de tokens por orquestração

Registro exigido pelo protocolo de tokens (regra 14). Os números vêm do relatório de uso de cada workflow.

| Data | Tarefa | Agentes | Tokens de subagentes | Duração | Por agente | Protocolo |
|---|---|---:|---:|---:|---:|---|
| 2026-11-20 | Avaliação do `new-sgh` para o banco próprio | 6 | 408 mil | 4 min | 68 mil | Antes do protocolo |
| 2026-11-20 | Revisão adversarial do ADR 0001 (3 lentes) | 3 | 147 mil | 2,5 min | 49 mil | Antes do protocolo |
| 2026-11-20 | Análise cruzada, rodada 1 (8 grupos e crítico) | 9 | 2,26 milhões | 29 min | 251 mil | Antes do protocolo: cada agente varreu o TSV do MV e o código do `new-sgh` por conta própria |
| 2026-11-20 | Análise cruzada, rodada 2 (rastreio tabela a tabela) | 75 | 10,13 milhões | 52 min | 135 mil | Regras 1 a 8: fatias por script, brief em arquivo, catálogo compacto, cobertura por script. **Custo por agente 46% menor que na rodada 1, com cerca de 20 vezes mais trabalho.** A conferência do orquestrador foi feita por script, fora dos agentes |
| 2026-11-20 | F1.3 DDL das 3.500 tabelas (87 lotes, validação, reparo) | 94 | 12,57 milhões | 45 min | 134 mil | Fatias por lote com as colunas das origens já recortadas (até 62 KB), brief em arquivo, catálogo por grep, lista de hubs, esforço baixo na validação, amostra conferida no início |

**Meta:** na rodada 2, o custo por agente deve ficar bem abaixo das 251 mil da rodada 1. O volume total de
trabalho (8.867 + 1.503 tabelas, tabela a tabela) é cerca de 20 vezes maior que o da rodada 1.

**Lições da rodada 2:** cada um dos 45 agentes de mapeamento leu o catálogo compacto inteiro (regra 9 nova).
Na próxima rodada, a pré-classificação por módulo deve cortar mais. A conferência por script pegou o que os 9
verificadores adversariais não pegaram: as 150 tabelas fora da paridade estrutural.

**2026-11-20, sessão nova (regras 15 a 19 aplicadas):** carregador do SIGTAP e F2.1 (núcleo), em 2 trilhas,
cada uma com construir, revisão adversarial e correção.
- **Execução:** 6 agentes, 657 mil tokens de subagentes, 21,7 minutos.
- **Custo médio:** 110 mil tokens por agente, contra 134 mil no DDL.
- **Qualidade:**
  - **SIGTAP:** 5 achados médios, todos corrigidos.
  - **Núcleo:** 0 altos e 4 médios, corrigidos.
  - **Conferência final independente:** 72 testes e banco com 0 erros.

**2026-11-20, F2-L (login), 6 lotes em sequência, cada um com construir, revisão adversarial e correção:**
- 18 agentes, 2,51 milhões de tokens (139 mil por agente), 124 minutos.
- **Qualidade:** 4 achados altos e 23 médios, todos corrigidos. Conferência final independente verde.
- **Custo maior que no núcleo:** cada lote precisava medir o fecho de imports de uma API de cerca de 700
  arquivos.

## 2026-11-21: análise do dono, "consumo elevadíssimo" (pausa)

| Trabalho | Agentes | Custo equivalente |
|---|---|---|
| SIGTAP, núcleo, login, conector L1 a L4 | 36 | 52 M |
| F2.2 ondas 1 a 4 | 98 | 363 M |
| F2.2 ondas finais | 158 | 284 M |
| Conector L5 a L8, rodada 1 | 175 | 135 M |
| Conector rodadas 2 e 3 (retrabalho) | 318 | 512 M |
| Orquestrador | — | 48 M |
| **Total** | **cerca de 790** | **cerca de 1,4 bilhão** |

**Evitável: cerca de 600 a 700 M.** Causas:

1. **Conector sem meta de completude desde o início.** A rodada 1 chegou a só 34% e exigiu duas rodadas de
   retrabalho. A rodada 3 refez fatias que dependiam de mudanças compartilhadas ainda não aplicadas
   (regras 23 e 24).
2. **Lotes de 20 a 40 arquivos sem roteiro de turnos** nas ondas 1 e 2 da F2.2: 256 turnos e 9,5 M por
   construtor (regras 20 a 22).
3. **Três agentes por lote, sempre:** o corretor custa quase tanto quanto o construtor.
4. **Workflows lançados sem orçamento aprovado.** Daqui em diante, acima de 50 M, só com aprovação do dono.

## 22/11, 13h a 16h30: verificação pedida pelo dono ("gasto expressivo na última hora")

- **Controles técnicos:** funcionaram. A G6 contou todos os subagentes, abaixo de 60 ferramentas; o LIMITE_AGENTES
  segurou; não houve agente em laço.
- **Medido por hora, custo aproximado pela tabela do Opus 5.5:**

  | Hora | Orquestrador: tokens lidos | Orquestrador | Subagentes |
  |---|---|---|---|
  | 13h | 11,0 M | US$ 4,6 | US$ 1,4 |
  | 14h | 10,5 M | US$ 2,9 | US$ 12,0 |
  | 15h | 12,8 M | US$ 3,3 | US$ 4,9 |
  | 16h, parcial | 7,3 M | US$ 1,7 | US$ 4,4 |

- **Causas, todas de orquestração:**
  1. Sessão do orquestrador com 1.449 turnos, contra a regra de cerca de 150. Cada turno relê cerca de 250 mil tokens
     de contexto.
  2. Três agentes perdidos na queda das 15h, cerca de 5,6 M equivalentes. A queda veio de três medições pesadas
     rodando juntas.
  3. Rodada parada e retomada às 16h15, com um corretor descartado (cerca de 1 M equivalente).
- **Correções:**
  - passagem e sessão nova ao fechar a rodada `liberacao-prontocardio`;
  - mínimo de turnos até lá;
  - trava de execução pesada (`flock`);
  - não parar rodada no meio para reorganizar.

## Noite de 22 para 23/11/2026: rodadas da cadeia da conta (estimado x gasto, medido com medir_consumo.py)

| Rodada | Estimativa | Teto | Gasto | Agentes |
|---|---|---|---|---|
| plano-conta | 4 M | 5,2 M | cerca de 2 M | 1 corretor |
| conta-itens | 10 M | 13 M | 7,0 M | 3 corretores (1,66 M cada), conferidor 1,49 M, 2 revisores (0,27 M cada) |
| conta-itens-2 | 9 M | 12 M | 7,3 M | compartilhado 1,66 M, item 2,69 M, conferidor 1,93 M, 2 revisores (0,51 M cada) |
| deadlock-paralelo | 4 M | 5,2 M | cerca de 1,5 M | 1 corretor em worktree isolado, 1 revisor |
| conta-itens-3 | 6 M | 8 M | 4,8 M | construtor 3,02 M (68% abaixo da base de 9,51 M), revisor 0,73 M, conferidor 1,08 M |
| **Total** | **33 M** | **43,4 M** | **cerca de 22,6 M** | 16 agentes |

- Nenhuma rodada passou do teto; todas abaixo da estimativa.
- **Desperdício da noite:** o ORQUESTRADOR. A sessão passou de 1.950 turnos e 76 M equivalentes, muito acima da regra de
  sessão curta (cerca de 150 turnos). O custo por turno cresce com o contexto. Causa: acompanhar a carga real ao vivo
  na mesma sessão.
- **Aprendido:**
  - verificação por script (diag-cadeia com DIAG_SO_L3=1 em 3 min) pegou 2 defeitos que a suíte sintética não pegava;
  - revisores lendo só o diff custaram 0,27 a 0,73 M e acharam defeitos reais em todas as rodadas;
  - conferidor que espera uma prova de 50 minutos estoura o G6: a prova longa fica com o orquestrador, em segundo
    plano.

## Sessão de 23/11 (34c8458c): incidente do MariaDB, esteira do GitHub, SBIS e NIR

| Rodada | Estimado | Teto | Gasto (medido) | Por papel |
|---|---|---|---|---|
| sbis-16-26 | 10 M | 13 M | 6,1 M | 2 construtores (1,37 M cada, 86% abaixo da base), 2 revisores (0,40 M cada), conferidor 2,52 M |
| nir-cancelamento | 4 M | 5,2 M | 4,95 M | construtor 2,21 M (77% abaixo da base), revisor 0,72 M, conferidor 2,02 M |
| Orquestrador | - | - | 9,2 M | 421 turnos |

- Nenhuma rodada passou do teto. A nir-cancelamento ficou 24% acima da estimativa: a fatia (domínio, contrato, DDL,
  privilégios, tela e e2e) era maior que "construtor de lote de 15 arquivos"; próxima vez, estimar construtor de
  mudança ponta a ponta como agente de mudança compartilhada (2,5 a 4,5 M).
- **Qualidade:** os revisores acharam defeitos reais nas duas (5 e 6 achados; na NIR, CHECK que não enxergava o
  estado e linhas antigas sem tratamento); o verificar:tudo pegou 4 vermelhos que os agentes deixaram.
- **Desperdício:** (1) os dois conferidores fecharam pelo G6 com o verificar:tudo pela metade (o de 10 min deve ficar
  com o orquestrador, em segundo plano, como a diag-cadeia); (2) agentes usando npx deixam log em ~/.npm/_logs e o
  verificar:tudo fica vermelho (o PREFIXO agora proíbe); (3) o orquestrador passou de 150 turnos de novo.

### F3.2-4 corretor (02-AGE 48 e 49), 2026-11-24

- **História:** o commit `bdd412b8` ("02-AGE 48") levou junto código da 02-AGE 42 (operação `agenda.agendarSemProntuario`,
  `preCadastro` em `marcarNoHorario`, textos `marcar.semProntuario*`), que importa arquivos só entrados em `31d4e8eb`: esse
  commit isolado não compila. Causa: `git commit --only` de arquivo compartilhado leva o arquivo inteiro. Não reescrito
  (sem autorização); a correção fez o commit de `porta-propria.ts` e `i18n.ts` só com os próprios trechos (índice
  temporário sobre o HEAD).
- **Provas não rodadas:** testes de unidade, `.int.spec` e tsc derrubados pela espera de memória (livre de 5 GB).

## 26/11, 10h30 a 15h: integrar-4 (E2E das 133 funções Parciais; medido com relatorio-50.py)

| Rodada | Estimativa | Teto | Gasto | Agentes |
|---|---|---|---|---|
| integrar-4 (lotes por script + correção) | 17 M | 22 M | cerca de 24 M | 15 corretores (~1,6 M cada, 83% abaixo da base de 9,51 M) + 1 de fichas |

- **Passou do teto em cerca de 10%.** Causa: grupos de até 6 arquivos com 2 provas de E2E cada; 4 agentes chegaram ao
  teto de ferramentas (45 a 60), e a 1ª prova de vários rodou sem a correção (o commit-e2e monta do HEAD e o commit ainda
  não tinha sido feito). Otimização para as próximas: no máximo 3 arquivos por agente, commit antes da prova, uma prova
  só; a confirmação final fica por script.
- Resultado: lote 1 (1b196ec7) 38 de 109 arquivos verdes; confirmação (c1eec038) 38 de 71 corrigidos verdes; 76 de 109 no
  total. Os 33 vermelhos restantes vão às pendências sem 3ª tentativa (regra 5 do plano de redução).

| Rodada (26/11, tarde e noite) | Estimativa | Teto | Gasto | Agentes |
|---|---|---|---|---|
| completar-5 | 7 M | 9 M | cerca de 2,6 M | 6 (5 funções e 1 de decisões; ~0,45 M cada) |
| completar-6 | 2,5 M | 3,5 M | cerca de 1,5 M | 2 (~0,75 M cada); a prova do C2-024 rodou por script |

- As duas abaixo da estimativa: commit antes da prova, uma prova só, uma função por agente.

| Rodada (26/11 22h a 27/11 03h) | Estimativa | Teto | Gasto | Agentes |
|---|---|---|---|---|
| completar-7 (F7) | 24 M | 31 M | cerca de 19 M | 24 (~0,8 M cada); travamento da VM no meio, retomada do cache |
| esteira-github | 1,5 M | 2 M | cerca de 0,1 M | 1 (dois testes dependentes de tempo; ci-sim com 4 CPUs) |
| completar-8 (F3/F8) | 42 M | 55 M | cerca de 38,6 M | 50 (~0,77 M cada); 30 cobertas |

| completar-10 (revisão do dono) | 30 M | 39 M | cerca de 38 M | 36 (~1,05 M cada); 13 cobertas, central de integrações (API), e2e --banco |
| por-que-parciais (01/12) | 8 M | 10,5 M | 0,64 M | 10 (6 investigadores, 1 dos achados altos, 3 verificadores); 35 funções classificadas, 0 discordâncias |
| completar-12 e 12b (01/12, trabalho leve durante o ensaio da carga) | 40 M | 52 M | cerca de 3,6 M | 33 (~0,11 M cada); 21 parciais com código, 4 de 7 achados altos; E2E e esteira depois da prova |
| corrigir-c12 (04/12, testes pós-ensaio da completar-12 com teto de 12G) | 12 M | 15,6 M | cerca de 1,9 M | 20 (11 corretores, 6 da volta, 3 revisores; ~0,1 M cada); 22 falhas reais corrigidas com prova verde, 8 defeitos de produto; esteira com 20G depois da carga |
| construir-parciais (05/12, 10 funções parciais, restos e C2-035 parte 2; testes pesados em janelas cedidas) | 12 M | 15,6 M | cerca de 5,5 M | 53 (~0,1 M cada: 24 construtores, 18 corretores, 9 revisores ou conferentes, 2 integradores); 459 de 467 fichas no main b1092b411; 6 defeitos de produto achados só pelo banco ou pela revisão (XSS do arquivo do prestador, natureza do credenciamento, rotas do limite não registradas) |
| vip-c2-011 (05/12 e 06/12, paciente VIP nas 378 rotas por id genérico, C1-099 e telas de domínio por grupo) | 16 M | 21 M | cerca de 2,4 M | 24 (~0,1 M cada: 10 construtores, 9 corretores de teste ou de achado, 4 revisores ou conferentes, 1 busca na web); main af0140612; achados graves corrigidos antes do push: impasse do pool na retenção, paciente da URL passando por cima do registro, XSS do vue-i18n (dependência), telas de grupo de domínios vazias para todos |
- Todas abaixo da estimativa. Consolidações (tipos, prettier, anexos) feitas pelo orquestrador sem agente.
| correcao-pos-entrega (08/12, recusas, conciliação, J-20/J-21, achado 148 e ids repetidos; 3 voltas) | 31 M (início 23) | 36 M | cerca de 35,8 M | 27 (5 construtores, revisores, corretores e 1 integrador; ~1,3 M cada); recusas abertas 10.518 -> 1.739; main b11d4b6d8; acima da estimativa pela volta 3 (ids repetidos achados pela trava nova) e por 9 agentes que pararam no G6 |
| conciliacao-escritores (08/12, conta com vários escritores, ligações cruzadas de protocolo, regravação em bloco) | 15 M | 19,5 M | cerca de 15,4 M | 12 (4 construtores, 6 revisores, 2 corretores; ~1,3 M cada); Sincronizar 83 concluído sem divergência; 20.094 linhas de destino errado retiradas por exclusão lógica; frente D adiada pelo limite de uma volta de correção |
| parcelas-complementos (08/12, parcelas de lote, item de protocolo pelo pai desviado, contas: decimal e situação A, conflito falso da numeração) | 12,5 M | 16 M | cerca de 10,7 M | 14 (6 construtores/corretores, 7 revisores, 1 corretor; ~0,77 M cada); A, C, D e E integradas (69a47f02c, 16c3255e1); B e C2 barradas na revisão e adiadas; exec 84 e 85 sem conflito falso |
| donos-sobras (09/12, chave só de ativos e impostores do protocolo, técnica do item da conta, fidelidade do Sincronizar, dono por coluna) | 12,5 M | 16 M | cerca de 9,6 M | 13 (4 construtores, 3 corretores, 6 revisores; ~0,74 M cada); B, B2, C e D integradas (93b2ef736, 8d7dee32f); A e C2 barradas na revisão e adiadas; recusas do painel de 1.708 para 876 |
| sobras-876 (09-10/12, cauda das 876 recusas, itens da conta: percentual, pacote e glosa, baixa sem a causa e eco, soma de parcelas; 2 quedas corrigidas no Sincronizar) | 16 M | 20,8 M | cerca de 19,5 M | 21 (6 construtores, 5 segundas voltas/correções, 7 revisores, 1 integrador de testes, 2 revisores de queda; ~0,93 M cada); recusas do painel 876 -> 135; cobrança zerada 3,09 M -> 0; glosa sem motivo 405 mil -> 0; acima da estimativa pela cauda de baixo rendimento |
| s9-clinico (10/12, prescrição clínica, conflito falso, velocidade e retomada, cauda, API do protocolo, recontagem do produto) | 15 M | 19,5 M | cerca de 21,2 M (teto passado em 9%) | 21 (12 construtores e segundas voltas, 5 revisores, 4 corretores; ~1,0 M cada); conflitos falsos 4,32 M -> 0; avisos sem causa 5,16 M fechados com prova; checagem 340 -> ~2.025 linhas/s; cauda fechou só ~30 de 135 recusas (causa do excesso) |
| s10-fecho (10/12, infusão: 827 velocidades antigas; cauda de recusas 96 -> 72; tela do protocolo; 13 de 15 métodos do produto) | 15 M | 19,5 M | cerca de 14,8 M (13,29 M em agentes + ~1,5 M do orquestrador) | 13 (7 construtores, 3 revisores, 3 corretores) | dentro do orçamento; medição pronta na fatia e segunda volta fora |
| s11-cauda (11/12, cauda de recusas 72 -> 51; SIGTAP do hospital; 15 métodos do produto; testes com banco da s10) | 13 M | 16,9 M | cerca de 12,4 M (10,94 M em agentes + ~1,5 M do orquestrador) | 11 (5 construtores, 3 revisores, 3 corretores) | dentro do orçamento; esteira refeita por formatação |
| s12-cauda (11/12, cauda de recusas 51 -> 37; 564 testes com banco rodados pela 1ª vez, 549 inteiros; pontas do produto) | 15 M | 19,5 M | cerca de 15,1 M (13,63 M em agentes + ~1,5 M do orquestrador) | 16 (7 construtores, 1 continuação, 6 revisores, 2 corretores) | dentro do teto; a frente B gastou ~2,5 M sem commit (defeito só visível com banco) |
| s13-cauda (11/12, cauda de recusas 37 -> 16; causa da marcação de horário: texto em bytes; 8 testes com banco corrigidos, 4 defeitos reais) | 14 M | 18,2 M | cerca de 9,8 M (8,47 M em agentes + ~1,3 M do orquestrador) | 11 (5 construtores, 4 revisores, 2 corretores) | abaixo da estimativa; esteira repetida uma vez por log do npm de outro projeto |
| s14-cauda (12/12, cauda de recusas 16 -> 0; 2 quedas do motor achadas no Sincronizar e corrigidas; 15 testes com banco passam; criar_cliente em banco novo corrigido) | 16 M | 20,8 M | cerca de 29 M (26,93 M em agentes + ~2 M do orquestrador; +40% sobre o teto: quedas do motor F e F2 e testes com banco lentos) | 28 |
| revisao-telas (28/12, revisão geral de todas as telas em três ondas) | 99,5 M (30 + 48 + 21,5; a terceira foi refeita para 37 antes do lançamento) | 39 / 62 / 48 M | cerca de 150 M em agentes (onda 1 cerca de 40 M; onda 2 66,4 M; onda 3 44,2 M) | construtor de E2E 4 a 5,5 M na onda 2 contra cerca de 2 M na onda 3, com falhas isoladas por script; tetos das ondas 1 e 2 passados em 3% e 7%; quase todos os construtores pararam no aviso do G6 e foram cobertos por segundas passadas |
