# Orçamento: conciliacao-escritores (08/12 13h)

estimativa_M: 15
teto_M: 19.5

Rodada seguinte à correcao-pos-entrega (main 98959af88). Fecha as duas conciliações que pararam o Sincronizar do
ensaio_pc14 (exec 81 e 82), a regravação lenta quando o mapa muda e a sobra de movimento_lote.
Cálculo (seção 6 do plano): construtores A 2,5 + B 1,5 + C 2,5 + D 1,2 = 7,7; 4 revisores só do diff 2,0; até 3
corretores 2,4; integração pelo orquestrador = 12,1 × 1,2 = 14,5 ≈ 15 M; teto +30% = 19,5 M.

## Achados que abrem a rodada (orquestrador, 08/12, só contagens)
- **Exec 81 (lote 3, 39 tabelas)** falhou na conciliação: `conta_hospitalar#2` (FCCTAEXT, destino alternativo/2º
  destino da entidade conta_hospitalar): origem 213.641 = destino 213.641, recusados 0, mas `editados_no_destino` 8.597 e
  `conferido` falso (carga_mapa.py ~7225-7275: `editados` vem de `ed` = `versao>1 OR alterado_em IS NOT NULL` em
  `_destino_linhas` ~6877, com hash da origem ≠ hash do destino; `ok` do índice i≠0 = `igual[i] and s_o == s_d`).
  Escritores da linha de conta_hospitalar no controle: FCCTAEXT 213.641 (`conta_hospitalar#2`), FCDIAINT 13.789 e
  RICONTAS 16.399 (`conta_hospitalar`). A tabela tem 213.642 linhas; todas com versao>1 e alterado_em de hoje (a exec 81
  regravou as 213.641 de FCCTAEXT e depois FCDIAINT regravou 13.789). A exec 48 (carga original) já não conferia.
  Hipótese não confirmada: FCDIAINT/RICONTAS gravam coluna que FCCTAEXT também grava, com valor diferente.
- **Exec 82 (PRITENSGERAL+PRCHKGERAL)** falhou: `protocolo_prescricao_item_componente` origem 8.549, destino 8.573,
  desviados 24, editados 0. As 24 são as chaves que o reparo CPE-F (`_reparar_desviadas`, b11d4b6d8) levou de
  prescricao_item_material para o componente; os dados estão certos nas duas tabelas (ids 1..24 regravados hoje, 0 ids
  repetidos). O `ok` do alternativo é `igual and dalt == ndesv and s_o == s_d and ddiv == 0`; o I-2 (~7225) compara o
  conteúdo da desviada no alternativo com `por[0][0].get(k) or o.get(k)` (resumo do PRINCIPAL primeiro).
  As outras 8.549 chaves de protocolo da mesma tabela não estão no conjunto `desv` e conferem.
- **Lentidão:** horario_administracao (PRCHKGERAL, 6,28 M) foi regravado linha a linha a ~350 linhas/s (5 h) porque a
  assinatura do mapa mudou e cada registro passou pela adoção/atualização uma a uma.
- **movimento_lote (GECTRVMM) restricao_destino_1062: 39** (de 38 medidas antes: ~10 idênticas, ~22 com quantidade
  diferente para a mesma chave de negócio).

## Frentes (um agente cada, worktree próprio a partir de 98959af88)
- **A (esc-a): conta_hospitalar com vários escritores.** Medir qual coluna diverge nas 8.597 (agregado por coluna),
  decidir a melhor prática (dono por coluna no mapa: o 2º escritor só concilia as colunas que ele grava; ou a regra de
  qual origem prevalece), corrigir o motor/mapa e a conciliação. Sincronizar indicado: FCCTAEXT, FCDIAINT, RICONTAS.
- **B (esc-b): desviadas do reparo no alternativo.** Fazer as 24 conferirem pelo resumo do alternativo (ou sair de
  `desv` depois do reparo), sem afrouxar a I-2 das desviadas comuns. Sincronizar indicado: PRITENSGERAL.
- **C (esc-c): regravação em bloco quando o mapa muda.** Quando a assinatura muda e o registro já existe com o mesmo id,
  regravar em lote (UPDATE em bloco / carga em tabela temporária e UPDATE por junção), medindo linhas/s num teste com
  banco escrito e num micro-benchmark sem banco. Meta: ≥ 5.000 linhas/s.
- **D (esc-d): movimento_lote 1062.** Classificar as 39 (idênticas = `descartada_redundante` com prova; quantidade
  diferente: verificar na origem se são movimentos distintos que somam o mesmo lote ou erro de chave) e corrigir no
  mapa/motor; decisão registrada.

## BRIEF (lido pelos agentes; não é colado no prompt)
- Worktree: SÓ o seu, `/home/mmalves/workspace/redesante/sante-sgh-wt/esc-<letra>` (branch `esc-<letra>`). NUNCA toque em
  `sante-sgh-wt/rodada-x` (montado no serviço do conector), em outros worktrees, na árvore principal `sante-sgh`, no
  serviço do conector nem no MariaDB fora de SELECT. Nunca leia o `.env`. Nunca altere o Firebird.
- Commit só `git commit --only -m "<RÓTULO>: ..." -- <arquivos>`, mensagem terminando em
  "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; arquivo novo: `git add` só dele. Nunca push/stash/reset/checkout/merge.
- Testes: SÓ no host, sem banco: `cd <worktree>/conector && PYTHONPATH=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/stub timeout 300 python3 -m unittest testes.<modulo> 2>&1 | tail -15`
  e `python3 -I conector/verificar_mapa.py` quando tocar o mapa. Teste com banco: escreva, NÃO rode. Nada de ci-sim,
  suíte inteira, carga, `conector.sh`, docker run ou pesado.lock. Falso de teste sem controle (ex.: `_Grava`) precisa
  do stub da trava (`self._ids_repetidos = lambda *a: {}`), como em test_recusas_f3_r3a.
- Consultas (só agregados; nada de valores de linha no chat, commit ou arquivo versionado):
  - controle: `docker exec sante-sgh-mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N conector_ctl_ensaio_pc14 -e "<SELECT>"'`
    (a tabela `pendencia` é enorme: filtre por `tabela_origem` ou por `execucao_id`; `conector_origem` tem índices
    uq(tabela_origem, chave_original) e ix_conector_origem_destino(entidade_destino, id_destino));
    destino: o mesmo com o banco `cliente_ensaio_pc14`. Nunca imprima a senha.
  - origem (cópia, só leitura, READ ONLY): `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/fbq.sh <<'EOF' ... EOF` (isql; SELECT de contagem/GROUP BY;
    listas de chaves só em arquivo no scratchpad, nunca no chat).
  - logs: `sante-sgh-dados/conector-logs/ensaio_pc14/execucao-NN.log` (grep e contagens); contadores da execução em
    `plataforma.conector_execucao.contadores` (JSON, por entidade).
- Regras de produto: AGENTS.md (nomes de negócio, nenhum gatilho com regra, nada do SPDATA no modelo; importação é
  continuidade; recusa só sai com prova — redundante ou lixo provado — nunca por julgamento; trava nunca afrouxada
  para passar). Decisão nova: melhor prática, uma linha no fim de `docs/obra/decisoes-tomadas.md` do SEU worktree
  ("N?"). Teste de COMPORTAMENTO pelo motor (CargaMapa/conversor sobre linha sintética), nunca só o texto do mapa.
- Economia: o diagnóstico acima já está medido, não remeça além do necessário. Meta 40 ferramentas; aos 55, commit do
  pronto e devolva o que falta. Leitura por trecho, saída filtrada. Nada em segundo plano. Devolva até 10 linhas:
  "item: medida -> correção -> arquivo -> prova"; commits (sha curto); decisões novas; o que ficou; e quais tabelas da
  origem o Sincronizar precisa refazer.

## Voltas (08/12 13h-14h)
- A: revisão pediu 1 ajuste (complemento só com id no Sincronizar subia versão) -> ESC-A2 5fbf09880. As 5 contas
  restantes não são de dois escritores: conflito só em valor_total (o produto recalcula pelos itens).
- B: 1ª versão (8dc32d721) mascarava dado errado; revisão mediu 4.757 materiais de protocolo ligados a item de paciente no
  principal e 3.792 materiais de paciente ligados a protocolo no componente -> ESC-B2 cddb83a7c (retirada por exclusão
  lógica pela condição, pendência destino_retirado_pela_condicao); PRCARACTLAN com o mesmo registro duplo em 11.545.
- C: aprovada; ajustes de cache (memória e releitura em lote) pelo orquestrador -> ESC-C2 b52cc4880.
- D: 2 revisões bloquearam (1ª: quadrático, poda, bloco, parcela apagada, outro escritor; 2ª: reativação sem parcela
  restante não refaz a soma, leitura inteira da GECTRVMM por evento, consulta ao controle por linha no Sincronizar,
  sinal sem try/finally). Limite de uma volta de correção (plano, regra 4): **D sai desta rodada** (31 recusas);
  branch esc-d (dcefb92f1) fica para a próxima, com os 4 achados da 2ª revisão.

## Fechamento (08/12 ~16h)
- Gasto medido: 15,4 M em 12 agentes (estimativa 15, teto 19,5). Main b98ba3b45 (esteira VERDE na 2ª tentativa; a 1ª
  caiu no POL-4 por npm de outro projeto da VM escrevendo em ~/.npm/_logs).
- Sincronizar exec 83 (FCCTAEXT, FCDIAINT, PRITENSGERAL, PRCHKGERAL, PRCARACTLAN, com reprocessar): **concluída, 0
  entidades divergentes** (conta_hospitalar#2 e protocolo_prescricao_item_componente conferem).
- Dado corrigido: 4.757 materiais de protocolo retirados de prescricao_item_material; 15.337 linhas retiradas do
  componente de protocolo (3.792 materiais de paciente + 11.545 características de dieta); 20.094 pendências
  destino_retirado_pela_condicao; 0 horários em item retirado; observação de volta (15.502 contas com observação);
  diagnóstico informado em coluna própria (1).
- Fica para a próxima: ESC-D (parcelas de movimento_lote, 4 achados da 2ª revisão), as 13 declarações `complementa`
  com coluna de outro escritor, 485 características de dieta de item de protocolo no principal de PRCARACTLAN, e a
  medição da regravação em bloco numa mudança grande de mapa (esta execução regravou só 4.273 horários).
