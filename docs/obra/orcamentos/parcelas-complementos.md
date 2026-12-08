# Orçamento: parcelas-complementos (08/12 ~16h10)

estimativa_M: 12.5
teto_M: 16

Rodada seguinte à conciliacao-escritores (main 3f8ea6554; Sincronizar 83 concluído sem divergência). Fecha o que ficou.
Cálculo (seção 6 do plano): construtores A 1,5 + B 2,5 + C 1,5 + D 1,2 = 6,7; 4 revisores só do diff 2,0; até 2
corretores 1,6; integração pelo orquestrador = 10,3 × 1,2 = 12,4 ≈ 12,5 M; teto +30% = 16 M.
Lição da rodada anterior: 3 autores pararam no G6 (60 ferramentas). Meta 35, e a fatia já traz o medido.

## Frentes (um agente cada, worktree próprio a partir de 3f8ea6554)
- **A (par-a): parcelas de movimento_lote (GECTRVMM).** O worktree par-a JÁ tem a ESC-D integrada (merge 76a5f5d23 da
  branch esc-d dcefb92f1; 25 testes de test_esc_d_parcelas_lote + test_escc_regravacao_lote OK). A 1ª revisão foi
  resolvida; falta corrigir os 4 achados da 2ª revisão:
  1. sincronizar.py:~227-238: reativação sem parcela restante não refaz a soma (`_refazer_soma` só com `if restantes:`)
     -> `if restantes or not excluir:` com `restantes + [chave]`; teste A,B apagadas e A volta = quantidade de A.
  2. carga_mapa.py `_parcelas_origem` (~2938-2961): cada falta (parcela reativada, grupo formado na própria execução)
     relê a GECTRVMM inteira (2,08 M) -> ler só as chaves com `self.lt.ler_por_valores` (leitor.py:205) ou incluir a
     chave e recalcular o `rep` na falta.
  3. carga_mapa.py ~2898-2901 e ~6320: no Sincronizar, toda linha atualizada de tabela com `somar_chave` no principal
     consulta o controle (`_parcelas_outras`) e esvazia a fila do bloco (`_todas` -> `_c` -> `_esvaziar`) -> só consultar
     quando a chave estiver no conjunto de chaves com parcela (`rep`, um GROUP BY por tabela).
  4. carga_mapa.py ~6062-6064 / ~6372: sinal `__dict__["_adiavel_somar"]` sem try/finally -> try/finally.
  Medido: 31 recusas 1062 (25 mesmo lote/documento/insumo em datas diferentes, 4 grafias do lote na mesma data, 2
  mistas); soma das parcelas = saída GELANSAI em 30 de 31. Sincronizar: GECTRVMM.
- **B (par-b): 13 declarações `complementa` com coluna que outra tabela também grava** (o padrão que apagava a observação
  da conta). Lista (achada pela ESC-A): RETITFIC/REMODFIC (título); PRPRESCPROCED/PRPRESCDIETA/PRPRESCMED (`tipo_item`,
  `descricao` do item de protocolo); PRASS_DOC_PREXAMEASS/PREXAMEASSINATURA; GEINFVENEXT/GECADTRA; RPLANEVE_TBCBOPRO/
  RPLANEVE; REPROEXT e RIPROEXT/FCLANEXT (`tecnica_termo_terminologia_id`); MFADIFOR_TBCBOPRO/MFADIFOR. Para cada uma:
  medir por agregado se o destino diverge do que o dono gravaria (linhas em que o complemento apagou ou trocou valor);
  corrigir pela regra da decisão 134 (um dono por coluna; o complemento só grava o que é dele, nulo não apaga); depois
  uma trava no `verificar_mapa` que recuse coluna com dois escritores sem dono declarado. Sincronizar: as tabelas cuja
  correção muda dado (com reprocessar).
- **C (par-c): 485 características de dieta de item de protocolo no principal de PRCARACTLAN**
  (prescricao_item_dieta_caracteristica): o reparo ESC-B2 só alcança registro duplo; estas têm só o principal (+4
  recusadas, 13 desviadas). Medir pela origem (pai PRPRESCDIETA de item de protocolo) e levar ao destino certo pela
  condição (o alternativo do componente) com exclusão lógica do principal errado, pelo mesmo caminho da ESC-B2
  (`_excluir_logico`, pendência `destino_retirado_pela_condicao`). Sincronizar: PRCARACTLAN.
- **D (par-d): 5 contas de FCCTAEXT com `conflito_origem_venceu` em `valor_total`** (exec 81; versão 2; sem segundo
  escritor). O mapa (L8-05) diz "o produto recalcula pelos itens". Provar a causa (quem gravou o valor no destino: o
  recálculo do produto pela API, a carga de itens, ou conversão `flutuante` x DECIMAL no resumo) e corrigir só se for
  defeito; e o código A de `conta_hospitalar.situacao` (`valor_fora_do_dominio FECHADA>...:cod=A`, valores.d/L8-05.tsv só
  mapeia S e N): decidir o significado pelo uso na origem (contagem) e mapear. Sincronizar: FCCTAEXT se mudar.

## BRIEF (lido pelos agentes; não é colado no prompt)
- Worktree: SÓ o seu, `/home/mmalves/workspace/redesante/sante-sgh-wt/par-<letra>` (branch `par-<letra>`). NUNCA toque em
  `sante-sgh-wt/rodada-x` (montado no serviço do conector), em outros worktrees, na árvore principal `sante-sgh`, no
  serviço do conector nem no MariaDB fora de SELECT. Nunca leia o `.env`. Nunca altere o Firebird.
- Commit só `git commit --only -m "<RÓTULO>: ..." -- <arquivos>`, mensagem terminando em
  "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; arquivo novo: `git add` só dele. Nunca push/stash/reset/checkout/merge.
- Testes: SÓ no host, sem banco: `cd <worktree>/conector && PYTHONPATH=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/stub timeout 300 python3 -m unittest testes.<modulo> 2>&1 | tail -15`
  e `python3 -I conector/verificar_mapa.py` quando tocar o mapa. Teste com banco: escreva, NÃO rode. Nada de ci-sim,
  suíte inteira, carga, `conector.sh`, docker run ou pesado.lock. Falso de teste sem controle (ex.: `_Grava`) precisa
  dos stubs das travas (`_ids_repetidos`, `_reparar_registro_duplo`), como em test_recusas_f3_r3a.
- Consultas (só agregados; nada de valores de linha no chat, commit ou arquivo versionado):
  - controle: `docker exec sante-sgh-mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N conector_ctl_ensaio_pc14 -e "<SELECT>"'`
    (a tabela `pendencia` é enorme: filtre por `tabela_origem` ou por `execucao_id`; `conector_origem` tem índices
    uq(tabela_origem, chave_original) e ix_conector_origem_destino(entidade_destino, id_destino); junção grande sem
    índice passa de minutos: filtre antes); destino: o mesmo com o banco `cliente_ensaio_pc14`. Nunca imprima a senha.
    Consulta sua que passar de 2 min: `KILL QUERY` só na sua.
  - origem (cópia, só leitura, READ ONLY): `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/fbq.sh <<'EOF' ... EOF` (isql; SELECT de contagem/GROUP BY;
    listas de chaves só em arquivo no scratchpad, nunca no chat).
  - logs: `sante-sgh-dados/conector-logs/ensaio_pc14/execucao-NN.log`; contadores em `plataforma.conector_execucao.contadores`.
- Regras de produto: AGENTS.md (nomes de negócio, nenhum gatilho com regra, nada do SPDATA no modelo; importação é
  continuidade; recusa só sai com prova; trava nunca afrouxada para passar; exclusão só lógica). Decisão nova: melhor
  prática, uma linha no fim de `docs/obra/decisoes-tomadas.md` do SEU worktree ("N?"). Teste de COMPORTAMENTO pelo motor.
- Economia: o medido acima não se remede. Meta 35 ferramentas; aos 50, commit do pronto e devolva o que falta (o G6 corta
  em 60). Leitura por trecho, saída filtrada. Nada em segundo plano. Devolva até 10 linhas: "item: medida -> correção ->
  arquivo -> prova"; commits (sha curto); decisões novas; o que ficou; e quais tabelas o Sincronizar precisa refazer.

## Adiamento da frente B (08/12, 17h)

A PAR-B (011c1b417) e a volta PAR-B2 (31e23a8bb, branch par-b) ficam fora da integração 69a47f02c. A revisão da B2 bloqueou, e o plano permite uma só volta de correção por frente. Para a próxima rodada:
1. GECADTRA DOC → documento_estoque.documento_referencia está com `dono:GEINFVENEXT`. São linhas disjuntas (transferência × saída), então o certo é `dono:GECADTRA+GEINFVENEXT`, nas duas declarações (L7-05.tsv:82, L7-08.tsv).
2. RETITFIC/REMODFIC, RPLANEVE_TBCBOPRO, MFADIFOR_TBCBOPRO e PRASS_DOC_PREXAMEASS: o dono é o principal, que lê o complemento por ref. Com `nao_dono` sempre fora do UPDATE, e o hash do principal cobrindo só as próprias colunas, uma mudança só no complemento não chega ao destino. Ou o dono passa a ser o complemento (com o principal só no INSERT), ou a trava aceita escritores concordantes. Fazer com teste do motor.
3. O que a B2 acertou e fica aproveitável: o dono da técnica do item da conta (`dono:REPROEXT+RIPROEXT`, FCLANEXT só no INSERT), a trava no mapa inteiro, a coluna de outro dono fora do resumo dos dois lados, e os donos de L6-12 (protocolo) e de MFADIFOR (casos disjuntos).
4. Continua em aberto: o significado das letras da TECNICA da FCLANEXT (1,79 M `catalogo_codigo_inexistente`).

## Frentes abertas depois do Sincronizar (exec 84, 08/12 18h)

Base de ambas: main 69a47f02c. Worktrees `par-c2` e `par-e`. Mesmo BRIEF, meta 35 ferramentas.

- **C2 (volta de correção da C).**
  - Na exec 84, PRCARACTLAN ficou com 121 `restricao_destino_1062` em `uq_protocolo_prescricao_item_componente_caracteristica` (antes eram 4). Na contagem da entidade prescricao_item_dieta_caracteristica, 117 estão em `aguardam_sincronizar`: continuam no principal, com id e sem exclusão lógica, penduradas numa dieta que a C já retirou (359 dietas retiradas).
  - Medir se cada uma das 117 já tem o par (componente, característica) no destino vindo de outra linha da origem, o que a torna redundante e com prova. Se for redundante: retirar do principal com a pendência certa, sem perder informação. Se não for: entender a colisão e corrigir.
  - Também: as 828 PRITENSGERAL continuam com 1062 em `uq_protocolo_prescricao_item_componente_sequencia`. Medir se é o mesmo caso; corrigir só se couber.
  - Sincronizar: PRCARACTLAN (e PRITENSGERAL, se mudar), com reprocessar.
- **E (conflito falso da numeração temporária).**
  - Na exec 84, GECTRVMM teve 51.302 `conflito_origem_venceu`, todos em `["sequencia"]`. O `edicao_destino` traz 65535, 65534… (o temporário de `_seq_temporaria`, I-3), e o valor final é 1..n.
  - Causa provável: `sincronizar.conflito` relê a linha depois da numeração temporária da mesma execução.
  - Corrigir: a coluna `#seq` renumerada nesta execução (ou um valor na faixa temporária) não conta como edição do destino. Mas a edição real de outra coluna da mesma linha continua indo ao conflito.
  - Teste do motor. Sincronizar de GECTRVMM, que deve dar 0 conflito.
- **E aprovada (16c3255e1).** Ressalva média para a próxima rodada: numa execução que regrava no lugar, a edição feita pelo usuário só na `#seq` é sobrescrita sem registro no conflito. A correção barata: `estado_destino` guarda o valor de `#seq` de antes das linhas editadas, e `conflito` compara com esse valor. Falta também um teste ponta a ponta (resumo real + temporário = 0 conflito). A prova é o Sincronizar de GECTRVMM.
- **C2 adiada (2833576e8, branch par-c2).** A revisão bloqueou: as 121 linhas do componente que colidem (1062) não são da mesma origem. São linhas de OUTRA chave da origem, gravadas na exec 75 com o id de `prescricao_item_dieta` usado como item de protocolo, e retiradas de propósito na exec 83 (`destino_retirado_pela_condicao`, caso (b) de `_retirar_anterior`, sem registro no controle). Reativá-las ressuscitaria um dado alheio. Próxima rodada: a chave única do componente deve contar só as linhas ativas (coluna gerada nula com `excluido_em`), ou o caso (b) passa a registrar `<chave>/<alt>` com `excluido_em`. Medir também as 3.792 da PRITENSGERAL e as 828 com 1062 na sequência. Hoje as 117 características continuam no principal, debaixo de dietas de protocolo já retiradas (pendência visível).

## Fechamento (08/12, 20h)

- **Gasto:** 10,72 M medidos (medir_consumo, 14 agentes) contra a estimativa de 12,5 M e o teto de 16 M.
- **Integradas:**
  - A (parcelas de lote): 69a47f02c.
  - C (itens de protocolo pelo pai desviado): 69a47f02c.
  - D (decimal na escala da coluna e situação A = fechada): 69a47f02c.
  - E (conflito falso da numeração temporária): 16c3255e1.
  - Decisões 137 a 140.
- **Adiadas, com os achados acima:** B (dono por coluna) e C2 (chave única do componente contando linhas excluídas).
- **Ensaio, exec 84 (7 tabelas):**
  - 203.739 contas fechadas: 191.648 com A e 12.091 com S.
  - 0 contas editadas no destino. Os 47 conflitos foram a última passada do resumo antigo.
  - Retiradas das prescrições de paciente: 359 dietas, 2.468 medicamentos, 1.423 procedimentos e 368 características de dieta, todos de item de protocolo pela origem.
- **Ensaio, exec 85 (GECTRVMM):**
  - 0 conflitos (eram 51.302) e nenhuma sequência repetida.
  - movimento_lote com 1062 caiu de 39 para 8.
- **Painel:** recusas que pedem ação caíram de 1.739 para 1.708, e o destino subiu 29 linhas. Republicados os datasets áreas, motivos, recusas e não carregadas (v3). O dataset de Sincronizar não foi refeito: ficou com a exec 83.
- **Sobras para a próxima rodada:**
  - B e C2.
  - A ressalva da E.
  - Os 31 registros com parcelas somadas, que contam `edicao_no_destino` a cada execução sem conflito. Sobe de 31 para 62 pendências: o resumo guardado não acompanha a soma.
  - As 117 características de dieta debaixo de dietas de protocolo retiradas.
  - As 828 PRITENSGERAL com 1062 na sequência do componente.
  - A TECNICA da FCLANEXT em letras.
