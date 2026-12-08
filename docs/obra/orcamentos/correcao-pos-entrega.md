# Orçamento: correcao-pos-entrega (08/12 02h10)

estimativa_M: 31
teto_M: 36

Rodada de correção depois da entrega do ensaio_pc14 (Sincronizar final, exec 58-78; 10.518 recusas abertas).
Cálculo (tabela da seção 6 do plano): 5 construtores de fatia do conector (A 2,5; B 1,5; C 2,5; D 2,5; E 2,5 = 11,5)
+ 5 revisores só do diff (2,5) + até 3 corretores (2,4) + 1 integrador (3) = 19,4 × 1,2 = 23 M; teto +30% = 30 M.

## Achado que abre a rodada (orquestrador, 08/12, só contagens)
- PRLANGERAL → prescricao_item: 1.734.469 linhas no controle com id, mas só 1.725.973 ids distintos; 8.496 pares de
  linhas da origem com o MESMO id_destino (16.992 chaves).
- Em cada par: um item de prescrição real (ID_PRPRESC preenchido) e um item de PROTOCOLO (ID_PRPRESC nulo, ID_PRPLANPRESC
  nulo, ID_PRPROTGERAL preenchido). Na origem há exatamente 8.496 itens com ID_PRPRESC e ID_PRPLANPRESC nulos.
- No destino: prescricao_item tem 1.725.973 linhas (ids 1..1.725.973), prescricao_id NOT NULL, nenhuma de protocolo.
  Os 8.496 itens de protocolo NÃO existem no destino, mas o controle diz que sim (id de outro item; ex.: chaves 84 e 294
  → id 1, desde 03/12 11h56, regravadas pelo Sincronizar em 07/12). A conciliação não viu.
- Origem: PRPRESCPROCED tem 807.817 linhas e 807.817 ID_PRLANGERAL distintos (nenhum item com dois procedimentos).
  As recusas 1062 dos filhos (2.993 procedimento, 840 medicamento, 828 material, 824 horário, ~70 outros) vêm dos
  filhos de item de protocolo resolvidos para o item real.
- Na tabela `pendencia` as 1062 do PRPRESCPROCED aparecem "resolvida" (exec 51→53 e 60→61), mas o controle
  (`conector_origem`: id_destino nulo, regra_recusa) as mantém recusadas: o painel conta pelo controle.

## Frentes (um agente cada, worktree próprio a partir de e40d75fe0)
- A `corr-a` (protocolo): mecanismo do id emprestado, destino certo do item de protocolo e dos filhos, trava no motor e
  na conciliação (dois registros da origem com o mesmo id na mesma entidade = divergência). Ligar à "numeração acumulada"
  da carga de 03/12.
- B `corr-b` (conferência e esteira): consulta do destino da conciliação em fluxo sem varrer conector_origem inteiro
  (201 M); teste `packages/dominio-integracao/src/sem-canal-proprio.spec.ts` lento com a máquina carregada (sem afrouxar
  limite).
- C `corr-c` (campo obrigatório vazio, 1048 e 1366): 2.164 equivalencia_sigtap_item e os grupos pequenos.
- D `corr-d` (cadeias e órfãos): pai_inexistente 778, pai_pendente ~1.450 (exceto os filhos de item de protocolo, que são
  da A), preço divergente 49, 4025 35, movimento_lote repetido 39.
- E `corr-e` (pendências antigas): J-20 (56 colisões sem par de componente no horário de administração), J-21 (407
  analitos de SITABELE regravados a cada Sincronizar), "achado 148" e "14 prescrições divididas".

## BRIEF (lido pelos agentes; não é colado no prompt)
- Worktree: SÓ o seu, `/home/mmalves/workspace/redesante/sante-sgh-wt/corr-<letra>` (branch `corr-<letra>`). NUNCA toque em
  `sante-sgh-wt/rodada-x` (montado no serviço do conector), em outros worktrees, na árvore principal `sante-sgh`, no
  serviço do conector nem no MariaDB fora de SELECT. Nunca leia o `.env`. Nunca altere o Firebird.
- Commit só `git commit --only -m "<RÓTULO>: ..." -- <arquivos>`, mensagem terminando em
  "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; arquivo novo: `git add` só dele. Nunca push/stash/reset/checkout/merge.
- Testes: SÓ no host, sem banco: `cd <worktree>/conector && PYTHONPATH=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/stub timeout 300 python3 -m unittest testes.<modulo> 2>&1 | tail -15`
  e `python3 -I conector/verificar_mapa.py` quando tocar o mapa. TypeScript: `npx vitest run <arquivo>` no pacote.
  Teste com banco: escreva, NÃO rode. Nada de ci-sim, suíte inteira, carga, `conector.sh`, docker run ou pesado.lock.
- Consultas (só agregados; nada de valores de linha no chat, commit ou arquivo versionado):
  - controle: `docker exec sante-sgh-mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N conector_ctl_ensaio_pc14 -e "<SELECT>"'`
    (a tabela `pendencia` é enorme: filtre por `tabela_origem` (índice ix_pendencia_mesma) ou por `execucao_id`);
    destino: o mesmo com o banco `cliente_ensaio_pc14`. Nunca imprima a senha.
  - origem (cópia, só leitura, READ ONLY): `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/fbq.sh <<'EOF' ... EOF` (isql; SELECT de contagem/GROUP BY;
    listas de chaves só em arquivo no scratchpad, nunca no chat).
  - logs: `sante-sgh-dados/conector-logs/ensaio_pc14/execucao-NN.log` (grep e contagens).
- Regras de produto: AGENTS.md (nomes de negócio, nenhum gatilho com regra, nada do SPDATA no modelo; importação é
  continuidade; recusa só sai com prova — redundante ou lixo provado — nunca por julgamento). Decisão nova: escolha a
  melhor prática, registre uma linha no fim de `docs/obra/decisoes-tomadas.md` do SEU worktree (número provisório "N?").
  Teste de COMPORTAMENTO pelo motor (CargaMapa/conversor sobre linha sintética), nunca só o texto do mapa.
- Economia: meta 40 ferramentas; aos 55, commit do pronto e devolva o que falta. Leitura por trecho, saída filtrada.
  Nada em segundo plano. Devolva até 10 linhas: "item: medida -> correção -> arquivo -> prova"; commits (sha curto);
  decisões novas; o que ficou; e se a correção pede Sincronizar de quais tabelas da origem.

## Volta 2 (08/12 ~03h): revisão adversarial das 5 frentes + 3 corretores
- Revisores (só o diff e40d75fe0..HEAD do worktree; NÃO editam; devolvem até 8 achados "arquivo:linha — defeito — cenário").
- Corretores: E2 (J-20 em bloco, corr-e), C2 (12 grupos pequenos de 1048/1366, corr-c), D2 (pai ambíguo em leque e sobras, corr-d).
- Achado da A corrige o do orquestrador: os 8.496 itens de protocolo ESTÃO em protocolo_prescricao_item (8.496, ids 1..8.496);
  só o controle (entidade_destino) estava errado.

## Análise de desvio (08/12 ~02h40; regra 1 do plano)
- Medido (medir_consumo, fórmula do plano, 20 agentes desde 01h40): 25,9 M contra estimativa 23 e teto 30.
- Causa: as recusas pequenas eram ~35 grupos de causa distinta, cada um com contagem própria na origem; 9 agentes
  pararam no G6 (60 ferramentas) e pediram continuação; as revisões acharam 5 defeitos que pediram volta.
- Otimização: as continuações saem com o diagnóstico pronto (sem remedir); um revisor só para C3+C4+D4+D5; o integrador
  reúne as 5 branches. Falta: C5 (testes da C4 + 2 achados), D5 (em curso), 1 revisor, 1 integrador ≈ 5 M.
- Nova estimativa 31 M, teto 36 M (+30% sobre o restante). Qualidade mantida: revisão adversarial em todo diff de motor.

## Volta 3 (08/12 10h25): ids repetidos em prescricao_item_material
- Medido: o Sincronizar do lote 2 (exec 80) parou na trava CPE-A: 24 ids de destino (1..24) com 2 chaves de PRITENSGERAL
  cada (48 chaves, hashes distintos); o destino tem 1.239.350 linhas para 1.239.374 chaves vivas -> 24 itens sem linha
  própria desde a carga de 03/12 21h42; 46 horários (horario_administracao.prescricao_item_material_id) nos ids 1..24.
- Corretor F (corr-f, ~2 M) + revisor do diff (~0,6 M): previsão 35,2 M, dentro do teto de 36 M.

## Fechamento (08/12 ~13h)
- Gasto medido: 35,8 M (32,6 M até a volta 2 + 3,16 M da volta 3: corretor F 2,51 M, revisor 0,65 M), contra estimativa 31 e teto 36.
- Main b11d4b6d8 (esteira VERDE). Sincronizar 79 a 82: recusas abertas 10.518 -> 1.739 (-83%); no destino +7.927 linhas.
- Ids repetidos de prescricao_item_material reparados pelo motor (0 repetidos; 24 chaves de volta ao componente de protocolo).
- Fica para a próxima rodada (conferência, não dados): conta_hospitalar#2 (8.597 contas com dois escritores na mesma
  linha: FCCTAEXT e FCDIAINT) e protocolo_prescricao_item_componente (24 desviadas do reparo comparadas pelo formato do
  material); regravação em bloco quando o mapa muda (horários levaram 5 h); movimento_lote 1062 (39).
