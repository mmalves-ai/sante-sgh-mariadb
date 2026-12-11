# Orçamento: s9-clinico (10/12/2026)

estimativa_M: 15
teto_M: 19.5

Base: tabela da seção 6 do plano e o medido na sobras-876 (~0,93 M por agente). 7 frentes de construção (~1,3 M cada = 9,1),
3 revisões adversariais dos diffs de motor A, B e C (~0,6 M = 1,8), no máximo uma volta de correção por frente revisada
(~2 M) e o diagnóstico do Sincronizar (~1,5 M): ≈ 14,4, arredondado para 15 M. Teto 30% acima. Ponto de partida: o fechamento da
`sobras-876.md` (seções "Sincronizar sinc10" e "Fechamento") e o painel com 135 recusas em 49 grupos
(`$S/painel5/recusas.csv`, S = scratchpad do orquestrador). Base de todas as frentes: 0b24dd516 (= origin/main).

Objetivo da rodada: deixar o injetor em condição de passar no **ensaio do zero** (Iniciar Carga de 0 a 100% numa execução,
sem queda e sem perda), que é a rodada seguinte. Ou seja: dado clínico certo, nenhum ruído que esconda conflito real,
velocidade e retomada da tabela grande, e a cauda de recusas fechada.

## Frentes (um agente cada; worktree `sante-sgh-wt/s9-<letra>`, branch `s9-<letra>`, base 0b24dd516)

- **A: dado clínico da prescrição entrando nulo (S9-A).**
  - `prescricao_item_solucao_etapa.quantidade` nula em ~145 mil linhas (PRITENSESQ QTDE, mapa L6-13.tsv:68,
    `decimal_positivo`: "zero vira NULL com pendência") e volume/velocidade da infusão nulos em ~21 mil (PRVELOCINFUSAO).
    Os avisos dessas linhas foram baixados na exec 60 sem que a causa fosse corrigida.
  - Meça no destino (contagem de nulos por coluna) e na origem (QTDE = 0, nula, negativa? a quantidade vem em outra coluna
    ou na tabela pai, como a dose ou o volume total da solução? o item é diluente/"qsp"?). Siga a prática de mercado
    (prescrição de solução: componente com quantidade e unidade; diluente "q.s.p."; infusão com volume, tempo e
    velocidade, sendo a velocidade calculável de volume/tempo).
  - Correção pela melhor prática: se a informação existe na origem em outro lugar, o mapa a traz (ou o motor calcula,
    como velocidade = volume/tempo, com a fórmula documentada); se é dado ausente provado, precedente da decisão 72
    (nulo só no migrado, com a coluna marcada), e o aviso fica ABERTO e verdadeiro (não baixado). Nunca inventar dose.
  - Confira também por que a exec 60 baixou os avisos (qual regra ou reparo os fechou) e se isso fecha avisos de outras
    tabelas sem a causa; corrija o que fechou indevidamente.
- **B: conflito falso `conflito_origem_venceu` (S9-B, motor).**
  - Na exec 95 (Sincronizar com `CONECTOR_REPROCESSAR_RECUSADAS=1` e o mapa do item da conta mudado: coluna nova
    `percentual_reducao_acrescimo` e `percentual_cobranca` = 100), FCLANEXT gerou ~1 pendência `conflito_origem_venceu`
    por linha (~4,32 M). O dado gravado está certo (a origem vence), mas a pendência é ruído e esconderia um conflito real.
  - Ache no motor (sincronizar/conciliação: como o resumo ou o hash do destino é comparado com o gravado da execução
    anterior) por que mudar o mapa ou a coluna de destino conta como "editado no destino". O certo: quando a mudança vem
    da assinatura do mapa ou da migração (o próprio conector mudou o que grava), não é conflito; conflito só quando o
    destino foi editado por fora desde a última gravação do conector. Teste de COMPORTAMENTO pelo motor (com mapa mudado
    entre duas execuções: 0 conflitos; com edição externa no destino: 1 conflito).
  - Entregue também um script de reparo idempotente (SQL gerado por script, como `reparo_s8.py`) que marca como
    resolvidas, com motivo próprio ("conflito falso por mudança do mapa", decisão numerada), as pendências desse tipo
    das execuções afetadas cuja linha não foi editada por fora. NÃO execute: o orquestrador aplica.
- **C: velocidade e retomada da tabela grande (S9-C, motor).**
  - A regravação da PRCHKGERAL (6,28 M) anda a ~340 linhas/s, e a assinatura do mapa só é registrada no fim da tabela.
    Por isso uma queda no meio obriga a regravar tudo de novo (a lote 3 da sinc10 levou cerca de 5 h).
  - Meça onde vai o tempo por linha no caminho de regravação (perfil com cProfile num falso pelo motor, ou contagem de
    consultas por linha; sem rodar carga). Corrija a causa (consulta por linha, sem lote, índice faltando, releitura).
  - Assinatura parcial: registre o progresso da regravação por faixa de chave, de modo que o Sincronizar seguinte, depois
    de uma queda, retome da faixa e não releia o que já foi regravado com o mapa novo. Respeite a memória do X-1
    (CompactoPartes) e a regra "Iniciar = completa".
  - Baixas das revisões anteriores (grep "BAIXAS" em `sobras-876.md`): RQX (pulo silencioso do Compacto inteiro vira
    ErroCarga; teste pelo motor com poda X-1 real; ent da releitura no destino secundário) e RQY (falso do teste com
    tipos reais; coluna ausente em base de outra versão vira pendência alta em vez de KeyError).
- **D: cauda de recusas 1: suprimentos, cirurgia e faturamento (S9-D).** Grupos (painel, linhas): pedido_compra_item
  pai_ambiguo 16; equivalencia_sigtap_item 1048 13; conta_hospitalar_segurado pai_inexistente 11 e 1062 3; ato_cirurgico
  1048 9 (sala nula, CCCADCIR) e ato_cirurgico_procedimento pai_pendente 9 (CCLANCIR, cascata); movimento_lote pai_pendente
  6, 1062 6 e 1048 1 (GERASVALSAIDLOTE/GEQTDELOTEVALLOTEDOCSAIDA: o `somar_na_adocao` da S8-C2 não fechou, medir por
  quê); rateio_lancamento 4025 6; agendamento_cirurgico 4025 4; conta_hospitalar_item 4025 2 e 1048 1 (FCLANEXT);
  lote_tiss_conta pai_pendente 1; modelo_orcamento 1048 1; modelo_orcamento_item 4025 1; orcamento_particular 1062 1 e
  orcamento_particular_item pai_pendente 1; equivalencia_matmed_tuss 1062 1; regra_repasse 4025 1; GECTRVMM 1048 1.
  Primeiro: um script que mede todos os grupos em lote (uma consulta por grupo, saída em arquivo no scratchpad do
  worktree); depois corrija por classe.
- **E: cauda de recusas 2: atendimento, agenda, pessoal, financeiro e beneficiários (S9-E).** Grupos: marcacao_horario 1048
  4; ocupacao_leito 4025 4 e 1048 2; relatorio_tela_parametro 1048 3; modelo_receita 4025 2; beneficiario_plano
  pai_pendente 2 e 1062 1; unidade_prescricao codigo_colisao_caixa 2; bloqueio_agenda 4025 1; codigo_esocial 1048 1;
  lotacao_tributaria 1048 1; cadastro_empregador 1048 1 (+ historico_entidade:cadastro_empregador 1); via_de_uso 1048 1;
  titulo_pagar 4025 1; titulo_receber 1048 1; movimento_bancario 1048 1; compensacao_adiantamento pai_pendente 1 e 1048
  1; parametro 1062 1; tipo_ajuste_titulo 1048 1; situacao_checagem valor_fora_do_dominio 1; movimento_cadastral_beneficiario
  pai_pendente 1; proposta_adesao 1048 1; agenda_escala 1048 1; paciente endereco_sem_cep_ou_municipio 1;
  regra_documento_internacao 1048 1; dado_fiscal_titulo_pagar pai_pendente 1; bolsa_hemocomponente 1048 1. Mesmo método da
  D (medição em lote por script primeiro).
- **F: API das tabelas novas do protocolo de prescrição (S9-F, produto).** A migração `06_PEP/99zz_s8b` criou as tabelas
  do detalhe de item de PROTOCOLO (protocolo_prescricao_item_componente e irmãs). Regra de continuidade: o que entra tem
  de ser utilizável. Faça `tabelas.gerado.ts`/contratos/leitura da API no padrão das irmãs da prescrição do paciente
  (prescricao_item_velocidade etc.), com teste (vitest) e a lista do que falta na tela, se houver. Testes da API: só os do
  módulo tocado (`./pnpm --filter @sante/api exec vitest run <arquivos>`), mais `./pnpm -r typecheck` filtrado.
- **G: recontagem do produto, SÓ LEITURA (S9-G).** Meça hoje, por script e sem agente auxiliar, o que falta no produto:
  métodos da API ainda pendentes (o inventário que deu 337 em 23/11 e ~44 depois; procure o script/inventário em
  `tools/obra/` e `docs/obra/`), funções "Parciais" e "Faltam" das fichas da F3 (o script do relatório de completude) e
  respostas 501 `pendente-modelo-proprio`. Grave o resultado em
  `sante-sgh-wt/s9-g/docs/obra/recontagem-produto-10-12.md` (só contagens, por módulo, com o comando que gerou cada
  número) e faça commit só dele. Não corrija nada.

## BRIEF (lido pelos agentes; não é colado no prompt)
- Worktree: SÓ o seu, `/home/mmalves/workspace/redesante/sante-sgh-wt/s9-<letra>` (branch `s9-<letra>`). NUNCA toque em
  `sante-sgh-wt/rodada-x` (montado no serviço do conector), em outros worktrees, na árvore principal `sante-sgh` (ela tem
  alterações de outra sessão), no serviço do conector nem no MariaDB fora de SELECT. Nunca leia o `.env`. Nunca altere o
  Firebird.
- Commit só `git commit --only -m "<RÓTULO>: ..." -- <arquivos>`, mensagem terminando em
  "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; arquivo novo: `git add` só dele. Nunca push/stash/reset/checkout/merge.
  O link `node_modules` do worktree não entra em commit.
- Testes: SÓ no host, sem banco: `cd <worktree>/conector && PYTHONPATH=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/stub timeout 300 python3 -m unittest testes.<modulo> 2>&1 | tail -15`
  e `python3 -I conector/verificar_mapa.py` quando tocar o mapa. Teste com banco: escreva, NÃO rode. Nada de ci-sim,
  suíte inteira, carga, `conector.sh`, docker run ou pesado.lock. Falso de teste sem controle (ex.: `_Grava`) precisa
  dos stubs das travas (`_ids_repetidos`, `_reparar_registro_duplo`), como em test_recusas_f3_r3a. Migração nova:
  idempotente em `db/migracoes/`, rode `./pnpm implantacao:listas -- --conferir` (o orquestrador a aplica no ensaio).
- Consultas (só agregados; nada de valores de linha no chat, commit ou arquivo versionado):
  - controle: `docker exec sante-sgh-mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N conector_ctl_ensaio_pc14 -e "<SELECT>"'`
    (a tabela `pendencia` é enorme: filtre SEMPRE por `tabela_origem` e, se puder, por `execucao_id`; contagem por
    execução inteira passa de minutos. `conector_origem` tem índices uq(tabela_origem, chave_original) e
    ix_conector_origem_destino(entidade_destino, id_destino); junção grande sem índice passa de minutos: filtre antes);
    destino: o mesmo com o banco `cliente_ensaio_pc14`. Nunca imprima a senha. Consulta sua que passar de 2 min:
    `KILL QUERY` só na sua.
  - origem (cópia, só leitura, READ ONLY): `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/fbq.sh <<'EOF' ... EOF` (isql; SELECT de contagem/GROUP BY;
    listas de chaves só em arquivo no scratchpad, nunca no chat).
  - logs: `sante-sgh-dados/conector-logs/ensaio_pc14/execucao-NN.log` (execs 88 a 95 = Sincronizar sinc10; última: 95);
    contadores em `plataforma.conector_execucao.contadores`.
- Regras de produto: AGENTS.md (nomes de negócio, nenhum gatilho com regra, nada do SPDATA no modelo; importação é
  continuidade; recusa só sai com prova; trava nunca afrouxada para passar; exclusão só lógica; nunca descartar registro
  assistencial real; aviso só se fecha com a causa resolvida). Dado ausente provado na origem: precedente da decisão 72
  (nulo só no migrado, com a coluna marcada). Decisão nova: melhor prática, uma linha no fim de
  `docs/obra/decisoes-tomadas.md` do SEU worktree ("N?": o orquestrador numera). Teste de COMPORTAMENTO pelo motor.
- Lição da sobras-876: passo novo do motor que lê a origem tem de ser provado contra os TIPOS REAIS da origem (consulte
  os tipos e uma contagem na cópia) antes de entregar; diga na devolução como provou.
- Economia: meta 35 ferramentas; aos 50, commit do pronto e devolva o que falta (o G6 corta em 60). Leitura por trecho,
  saída filtrada. Nada em segundo plano. Devolva até 10 linhas: "item: medida -> classe -> correção -> arquivo -> prova";
  commits (sha curto); decisões novas; o que ficou; e quais tabelas o Sincronizar precisa refazer.

## Revisão adversarial (revisor lê só o diff da frente; devolve achados por gravidade, até 10 linhas; NÃO corrige)
- Revisores das frentes A, B e C (diff de motor ou de dado clínico). Ataque: comportamento errado em dado real
  (tipos da origem, nulos, zero, volume), desempenho e memória nas tabelas de milhões, trava afrouxada, aviso fechado sem
  causa, teste que não prova o comportamento, idempotência do reparo. Gravidade ALTA/MÉDIA/BAIXA com arquivo:linha.
- Correção: uma volta só, pelo construtor da frente (mesmo worktree), só sobre ALTA e MÉDIA.

## Andamento (10/12)
- 10h35 Worktrees s9-a..s9-g na base 0b24dd516 (node_modules por link). Workflow wf_a08d4e9a-4a2 lançado: 7 construtores (semáforo de 4: A, B, C, D primeiro), revisão adversarial de A, B e C, uma volta de correção.
- 10h56 Primeira volta fechada (13 agentes, **12,09 M** medido). Commits: A b291a5788 + AC 109656d1d; B 9adbc279d, 756f9daed +
  BC b13a38f70; C c05271942 + CC 09fbb0e8a; D a2c88c636; E bfa790f5e; F 7208cd7fd; G b91cdbe5f. Revisões A, B e C: sem ALTA,
  MÉDIAs corrigidas na volta única. Produto (G): 15 métodos com recusa incondicional; F3 252 cobertas, 3 parciais.

## Segunda volta (mesmo worktree e branch da frente; leia o `git log 0b24dd516..s9-<l>` e as medições da 1ª volta)
- **A2 (rótulo S9-A2, worktree s9-a):**
  1. Velocidade 0 pode ser PAUSA real da infusão: meça na origem (agregado) quantos zeros vêm depois de velocidade > 0 do
     mesmo item e etapa (mudança de velocidade = titulação) e quantos são o único registro ou o primeiro. Pausa real fica
     como fato (0 gravado, sem aviso); só o zero sem velocidade anterior vira "não informada". Teste pelo motor.
  2. VOLUME negativo não pode gerar também `volume_nao_informado_na_origem` (a origem informou): use condição só da
     pendência ou afirme no teste.
  3. ~97 mil avisos médios novos por linha (velocidade/volume): se não há ação possível por linha, aviso agregado baixo
     (decisão 65), com a contagem. Decida pela melhor prática e registre.
  4. Protocolo: `protocolo_prescricao_item.volume_total` nulo em todas as 8.496 linhas, mas a unidade preenchida em 399:
     o mapa não traz o volume total da solução do protocolo. Meça e corrija. `arredondar` falso em todas as 856
     velocidades do protocolo: confira na origem.
  5. ITEM_PRINCIPAL com valores 2 a 11 em 13.460 componentes (`valor_fora_do_dominio` em `componente_principal`): meça o
     que significa (ordem? número do componente principal?) e corrija pela melhor prática.
- **M (rótulo S9-M, worktree s9-c, motor):**
  1. movimento_lote 1062 (GERASVALSAIDLOTE 6) + pai_pendente (GEQTDELOTEVALLOTEDOCSAIDA 6): no Sincronizar (execs 81 e 93),
     a linha com recusa aberta é inserida de novo e colide consigo mesma (já tem `conector_origem` próprio desde a exec
     48); a pendência fica aberta com o dado gravado. Corrija o motor: quando a linha que colide é dona da mesma chave,
     atualizar (ou casar) e fechar a recusa; teste pelo motor. Veja se outras recusas abertas têm o mesmo padrão
     (consulta agregada: recusa 1062 aberta cuja chave já tem `id_destino` no conector_origem).
  2. Baixas RQX (pulo silencioso do Compacto inteiro vira ErroCarga; ent da releitura no destino secundário) e RQY
     (coluna ausente em base de outra versão vira pendência alta em vez de KeyError), com teste pelo motor.
- **D2 (rótulo S9-D2, worktree s9-d):** corrija os medidos da D (item 3 em diante do relatório da D: equivalencia_sigtap 13,
  conta_hospitalar_item 1048/4025, pedido_compra_item pai_ambiguo 16, agendamento_cirurgico T/F, regra_repasse, lote_tiss_conta)
  e meça/corrija os não medidos (equivalencia_matmed_tuss, orcamento_particular e item, modelo_orcamento e item,
  conta_hospitalar_segurado 1062 3 e pai_inexistente 11, rateio_lancamento 6, GECTRVMM 1). ALTER em tabela grande
  (conta_hospitalar_item 4,3 M) é permitido como migração idempotente: o orquestrador mede o tempo ao aplicar.
- **E2 (rótulo S9-E2, worktree s9-e):** corrija os medidos da E (REPACAGD 4, RICTRLOC 4+2, AGDIASINDISP 1, PRPADRECEITA 2,
  GETABVIA 1, SHBOLSA 1 — registro assistencial, nunca descartar) e meça/corrija os não medidos da lista da E. Medição em
  lote por script reaproveitando `med.tsv` e `gera_origem*.py` da pasta s9e do scratchpad do orquestrador.
- **P (rótulo S9-P, worktree s9-f, produto):** o protocolo fica utilizável na tela: (1) PadroesPrescricaoTela.vue mostra
  e edita componentes da solução, velocidades, escala de glicemia, condições "se necessário", tipo de infusão, kit e volume
  total; (2) o salvar grava as três tabelas novas e as colunas novas (gravação pela porta própria, com contrato de efeito
  e teste); (3) aplicar o protocolo à prescrição (`itensDoProtocolo`) leva solução, velocidade, glicemia e "se
  necessário". Testes: vitest dos módulos tocados, typecheck filtrado, eslint. Se não couber, faça na ordem 2, 3, 1 e
  devolva o que faltou.
- 11h20 Segunda volta fechada (8 agentes, **9,15 M** medido; ~1,14 M por agente). Commits: A2 03a639432 + A2C caf572ab1;
  M 87de2e852, 21326f5e3 (revisão RM sem ALTA/MÉDIA); D2 0868eabae; E2 8812a9819; P 3c9c712f7.
- **TETO PASSADO: 21,24 M contra o teto de 19,5 M (+9%) e a estimativa de 15 M (+42%).** Parei de lançar agentes; o
  resto da rodada (integração, esteira, migrações, reparos, Sincronizar, medição) é do orquestrador, sem agente.
  Causa, medida: (1) a cauda de recusas (D, D2, E, E2: 4 agentes, ~4,5 M) fechou só ~30 das 135 linhas do painel; cada
  grupo de 1 a 4 linhas pede medição própria na origem e o agente gasta a meta de ferramentas medindo; (2) a segunda volta
  inteira não estava na estimativa (planejei 7 construtores + 3 revisões + correções; vieram 21 agentes); (3) os agentes da
  2ª volta custaram mais (~1,14 M) por relerem o relato da 1ª e o diff acumulado. Otimização para a próxima: a cauda
  de recusas sai das rodadas de agentes e vira (a) uma decisão por classe, aplicada por script do orquestrador
  (sala/data/código sentinela -> decisão 72; período invertido -> regra do motor única), e (b) um agente só para
  as regras de motor que faltarem; segunda volta só entra no orçamento com estimativa própria antes de lançar.
- 12h45 Esteira VERDE e push de 9cef3c063 (2ª tentativa; 1ª falhou nos privilégios gerados da S9-P). sinc11 lançado (encadear.sh: rodada-x em 1f9da2df2, migrações S9-D/S9-D2, privilégios, reparos S9-B e S9-A, 4 lotes: prescrição; cirurgia/agenda/relatório/receita/lote; FCLANEXT; PRCHKGERAL com REFAZER para medir a velocidade).
- 13h17 Reparo S9-B: 3.423.628 resolvidas com as 2 colunas da S8-E; sobraram 898.873 com colunas também mudadas pelo mapa da S8 (situacao, motivo_glosa_id, pertence_pacote, tipo_valorizacao, tecnica_termo_terminologia_id; agrupamento por colunas, nenhuma outra coluna); 2ª aplicação com --colunas ampliado: **4.322.501 de 4.322.501 resolvidas**. Migração S9-D2 (MODIFY de 4,3 M linhas): 439 s. Lote 1 = exec 96.
- 13h33 Lote 1 (exec 96) concluído em 26 min: PRITENSESQ e PRVELOCINFUSAO regravadas inteiras, 0 recusas; PRITENSGERAL toda
  igual. Medido no destino: componente principal = veículo em 121.700 etapas; quantidade nula 131.417 (dado ausente
  provado, aviso agregado só em linha nova); velocidade: 27 zeros de pausa real (etapa anterior > 0) **e 827 zeros sem
  velocidade anterior que deviam ser nulos** (achado para a próxima: o `#grupo_pausa` não cobre esses 827); nulas 103.502.
  Achado: 1.235.582 `secundario_ausente` da PRITENSGERAL abertos desde a exec 60 e reemitidos em toda leitura (sem causa:
  principal e unidade gravados em 100%) -> reparo SQL com a prova no UPDATE (decisão 171).
- 14h45 Lote 2 (exec 97) 18 min; lote 3 (exec 98, FCLANEXT 4.322.504) 53 min: 3 gravadas (as recusadas), 0 recusas, **0 conflitos** (exec 95: 4,32 M falsos). Reparo da decisão 171: PRITENSGERAL 4.942.328 (execs 60-96) + PRCARACTLAN 221.749 (execs 84-87) secundario_ausente fechados com prova; nenhum aberto no ensaio. Lote 4 = exec 99 (PRCHKGERAL com REFAZER).
- 16h01 Lote 4 (exec 99, PRCHKGERAL com REFAZER) concluído: 6.284.430 lidas, 6.280.067 gravadas, **6.278.923 em bloco**
  (4.569 blocos), 0 recusas, 320 avisos; gravação de 17h49 a 18h46 UTC (~57 min). Velocidade medida entre os batimentos:
  5.344.000 linhas em 44 min = **~2.025 linhas/s** (antes ~340: ~6 vezes). Retomada por faixa: só provada em teste (sem queda).

## Fechamento (10/12 16h40)
- Gasto: 21 agentes, **21,24 M** (medido) contra estimativa 15 M (+42%) e teto 19,5 M (+9%, passado). Causa e mudança de
  método na nota das 11h20.
- Resultado medido no ensaio:
  - Prescrição: componente principal = veículo (121.700 etapas); 27 pausas reais da infusão gravadas como 0; quantidade
    não informada provada (131.417, dado ausente na origem, aviso agregado em linha nova).
  - Conflito falso: 4.322.501 pendências da exec 95 fechadas com prova (decisão 160); regravação inteira dos itens da
    conta (exec 98) com **0 conflitos**.
  - Avisos sem causa: 5.164.077 `secundario_ausente` (PRITENSGERAL 4.942.328, PRCARACTLAN 221.749) fechados com prova
    (decisão 171); nenhum aberto.
  - Checagem: regravação em bloco, ~2.025 linhas/s (6 vezes), tabela de 6,28 M em ~57 min.
  - Produto: API do protocolo lê e grava os detalhes; aplicar o protocolo leva a solução inteira; 15 métodos com recusa
    incondicional e 3+2 funções parciais nas fichas (recontagem de hoje).
- Próxima rodada (antes do ensaio do zero):
  1. 827 zeros de velocidade sem velocidade anterior que deviam ser nulos (o `#grupo_pausa` não os cobre).
  2. Cauda de ~100 recusas já medidas (D, D2, E, E2): decisões por classe aplicadas por script e um agente só para o motor
     (período invertido da ocupação de leito, agenda sem nome, hora final 00:00, pai ambíguo do pedido de compra).
  3. Tela do protocolo de prescrição (PadroesPrescricaoTela.vue) e os 15 métodos do produto.
  4. Baixas abertas: `#grupo_pausa` duplicado na memória; diferencial da pausa; teste X-1 que já falhava na base.
- 17h00 Painel republicado (versão 6): recusas que pedem ação de **135 para 96** (41 grupos); no destino +34; fora com prova 2.436.513; outras 840.
