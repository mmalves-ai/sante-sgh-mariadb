# Orçamento: donos-sobras (09/12/2026)

estimativa_M: 12.5
teto_M: 16

Base: tabela da seção 6 do plano. São 4 frentes de correção do motor e do mapa, cada uma com 1 construtor (~1,3 M) e
1 revisor adversarial (~0,6 M); conta-se no máximo uma volta de correção por frente (~1 M) e o diagnóstico do Sincronizar.
Estimativa: 4 × 1,9 + ~3 (voltas) + ~1,5 (diagnóstico) ≈ 12,5 M. Teto 30% acima. As sobras vêm da rodada
parcelas-complementos (ver `docs/obra/orcamentos/parcelas-complementos.md`, seções "Adiamento da frente B", "Frentes
abertas depois do Sincronizar" e "Fechamento").

## Frentes (um agente cada; worktree `sante-sgh-wt/dso-<letra>`, branch `dso-<letra>`, base b8975e7cb)

- **A: um dono por coluna do destino (refaz a PAR-B).**
  - O worktree dso-a JÁ traz a PAR-B e a PAR-B2 (commit 4b09f7d28): sintaxe `dono:A+B`, trava `erros_dono_coluna` no mapa inteiro, coluna de outro dono fora do UPDATE e do resumo.
  - Corrigir os dois bloqueios da revisão:
    1. GECADTRA DOC → documento_estoque.documento_referencia está com `dono:GEINFVENEXT`. São linhas disjuntas (a transferência e a saída), então deve ser `dono:GECADTRA+GEINFVENEXT` nas duas declarações (L7-05.tsv:82 e a da L7-08).
    2. RETITFIC/REMODFIC, RPLANEVE_TBCBOPRO, MFADIFOR_TBCBOPRO e PRASS_DOC_PREXAMEASS: o dono é o principal, que lê o complemento por ref. Com a coluna de outro dono sempre fora do UPDATE, e o hash do principal cobrindo só as próprias colunas, a mudança só no complemento não chega ao destino. Escolha a correção de menor risco: dono = o complemento (a linha que muda), com o principal só no INSERT; ou a trava aceitar escritores concordantes. Teste do MOTOR que prove que a mudança só no complemento atualiza o destino.
  - Confira de novo, para cada uma das 6 tabelas que a B2 declarou (MFADIFOR, GECADTRA, PREXAMEASSINATURA, RPLANEVE, REMODFIC, FCLANEXT), quem preenche a coluna de fato.
  - Não decida o significado das letras da TECNICA (frente D).
- **B: chave única do componente contando linhas excluídas (refaz a C2).**
  - Na exec 84, 121 PRCARACTLAN caíram em 1062 em `uq_protocolo_prescricao_item_componente_caracteristica`. As linhas que colidem são de OUTRA chave da origem, gravadas na exec 75 com o id de `prescricao_item_dieta` usado como item de protocolo, e retiradas de propósito na exec 83 (`destino_retirado_pela_condicao`, caso (b) de `_retirar_anterior`, sem registro no controle).
  - Hoje as 117 características continuam no principal, debaixo de dietas de protocolo retiradas.
  - NÃO reativar linha de outra origem (foi o erro da C2, commit 2833576e8, branch par-c2: só leitura).
  - Caminho indicado: as chaves únicas valem só para linhas ativas, com uma coluna gerada nula quando `excluido_em` está preenchido, dentro do UNIQUE. Confira se o ADR 0002 parte 2 (convenções do DDL) já prevê algo para exclusão lógica e siga o padrão. Migração idempotente nova em `db/migracoes/` e verificadores do DDL em ordem. Escreva a migração; o orquestrador a aplica no ensaio.
  - Meça também as 828 PRITENSGERAL com 1062 em `uq_protocolo_prescricao_item_componente_sequencia` (recusadas desde a exec 51) e as 3.792 PRITENSGERAL excluídas sem registro: o mesmo caso ou outro.
  - Sincronizar: PRCARACTLAN (e PRITENSGERAL, se mudar), com reprocessar.
- **C: fidelidade do Sincronizar (resumo e conflito).**
  1. Os 31 registros de movimento_lote com parcelas somadas (GECTRVMM, `parcelas_somadas_no_registro`) dão `edicao_no_destino` a cada execução, sem conflito: 31 pendências na exec 84 e 62 na exec 85. O resumo guardado não acompanha a soma. Corrija para que a execução seguinte dê 0.
  2. A ressalva da revisão da PAR-E: numa execução que regrava no lugar, a edição feita pelo usuário só na `#seq` é sobrescrita sem registro. `estado_destino`, que agora roda antes de `_seq_temporaria`, guarda o valor de `#seq` de antes das linhas editadas, e `conflito` compara com esse valor. Falta também um teste ponta a ponta (resumo real + temporário = 0 conflito; edição real só na `#seq` = conflito registrado).
  - Sincronizar: GECTRVMM.
- **D: a TECNICA do item da conta em letras (FCLANEXT).**
  - 1,79 M pendências `catalogo_codigo_inexistente`: a coluna da origem traz letras, e o mapa a liga a um catálogo de terminologia por código.
  - Descubra, pela origem (PSQL, tabelas de domínio, telas e relatórios que a usam; só contagens) e pela prática de mercado (TISS: técnica utilizada no procedimento, ex.: convencional, videolaparoscópica, robótica), o que cada letra significa.
  - Faça o de-para declarado (valores.d) para o termo certo da terminologia oficial já carregada.
  - NÃO mexa no `dono:` da linha (frente A). Toque só no de-para e na referência da coluna.
  - Prova: a contagem de `catalogo_codigo_inexistente` que cai, e as letras sem correspondência que ficam visíveis.
  - Sincronizar: FCLANEXT (grande: anote o volume).

## BRIEF (lido pelos agentes; não é colado no prompt)
- Worktree: SÓ o seu, `/home/mmalves/workspace/redesante/sante-sgh-wt/dso-<letra>` (branch `dso-<letra>`). NUNCA toque em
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


## Andamento (09/12)

- **B aprovada** (88a5f11b2). A migração `06_PEP/99zy_componente_item_protocolo_ativo_chaves.sql` é aplicada no ensaio antes do Sincronizar (PRITENSGERAL e PRCARACTLAN, com reprocessar). Ressalva baixa: `sequencia` é SMALLINT UNSIGNED, e um histórico de excluídos ligados acima de 32.767 pararia a numeração temporária (hoje são 8.573 materiais).
- **A bloqueada no item b** (resumo guardado do outro dono fica velho). A volta DSO-A2 está com o autor.
- **Sobra menor:** a pendência `destino_retirado_pela_condicao` volta a ser registrada (aberta) em todo Sincronizar, sem nova retirada: exec 83 e 84 com 8.549 em PRITENSGERAL, e 11.545 e 11.913 em PRCARACTLAN. Todas as exclusões no destino são de 08/12 18h. É ruído na tabela de pendências e não muda o painel.
- **C aprovada** (bd4467dd6). Ressalvas menores para rodada futura:
  1. `_seq_antes` usa o id do de-para (`ex[kx][0]`, sincronizar.py:117), mas `conflito` às vezes recebe outro id (`_atualizar[0]`, `dup`, `v["id"]`, carga_mapa.py:6728-6751). Guardar o rid e usar o valor só quando os ids forem iguais.
  2. Falta um teste ponta a ponta pelo `_tabela` com a renumeração real.
- **D aprovada** (9867bfdf8). Os gatilhos da origem confirmam 2→C, 3→V, 4→R e o resto→N; N+n+C+V+R+d = 1.793.792, que bate com as pendências antigas. 3 de 65 itens têm REPROEXT ≠ FCLANEXT, e vale o dono (REPROEXT), conforme a frente A.
- **A adiada de novo** (dso-a: e3690954a e a volta ed463ef3a). A revisão da A2 bloqueou:
  1. GRAVE: `_renovar_codonos` (carga_mapa.py:7527-7529) faz `k in og` e `og[k]=` sobre `origem[ent_B]`. Terminada a tabela do outro dono, esse objeto é `paralelo.Compacto` (≥ 20 mil chaves, paralelo.py:537-539) ou `_Longe` no gravador, que não têm `__contains__`/`__setitem__`: dá TypeError e a tabela cai no caso real. Pular quando for Compacto, ou abrir e recompactar, com teste usando `origem` compactado e `existente` sob demanda.
  2. `self.existente.get(o_t)` pode carregar o de-para inteiro do outro dono (`_DeParaSobDemanda`); mexer só quando já estiver carregado.
  3. A renovação depois do commit se perde numa queda. Renovar antes do `self._commit()` (carga_mapa.py:6942), na mesma transação.
  4. Baixo: com `itens_principal`, o resumo guardado é o hash dos itens e a renovação nunca bate.
  5. Juntar os UPDATE de controle com `executemany`.
  - O que fica aproveitável: os donos novos (GECADTRA+GEINFVENEXT; PRINCIPAL+COMPLEMENTO nos 4 complementos, com concordância medida na origem), a trava no mapa inteiro e o `nd` fora do `conflito` (correto pela revisão).
  - Lição: a frente mexe no núcleo do motor (de-para entre tabelas). Numa próxima rodada, entra com um construtor que comece pelo teste com `origem` compactado e o paralelo real.

## Sincronizar exec 86 (09/12, 01h32–04h08; 6 tabelas, commit 93b2ef736)

- **D confirmada:**
  - A TECNICA ficou só com as 602 "d" (`valor_fora_do_dominio`); a `catalogo_codigo_inexistente` da TECNICA zerou.
  - 65 conflitos FCLANEXT em `tecnica_termo_terminologia_id`, mais 3 da REPROEXT: é a correção dos 65 itens. A FCLANEXT e a REPROEXT continuam escrevendo a coluna juntas (a frente A foi adiada).
- **B não resolveu:** 828 PRITENSGERAL (sequencia_ativo) e 79 PRCARACTLAN (caracteristica_ativo; eram 121) seguem com 1062, agora contra linhas ATIVAS. Volta DSO-B2 aberta.
- **C não resolveu:** 31 `edicao_no_destino` em GECTRVMM continuam. Volta DSO-C2 aberta.
- **Sobra antiga (não é desta rodada):**
  - Achado: a FCLANEXT reprocessada voltou a registrar 405.521 `codigo_inexistente_destino` (MOTGLO → motivo_glosa_id), 454.127 `valor_fora_do_dominio` (PERC → percentual_cobranca, com valores 1/2/3 em 423 mil; PACOTE → pertence_pacote em 30.561) e as 602 da TECNICA.
  - Origem: as execuções 47 e 48 tinham cerca de 858 mil dessas pendências, marcadas como "resolvida" depois (exec 53) sem que o valor mudasse.
  - Para a próxima rodada: o significado de PERC 1/2/3 e de PACOTE na origem, e o motivo de glosa inexistente.
  - O mesmo padrão do achado acima aparece na baixa de pendência: ela pode ser marcada como resolvida sem que a causa tenha sumido.
- **C2 adiada** (cf5b769e7, branch dso-c). A causa está provada:
  - A conciliação da exec 86 deu 0 edições. As 31 `edicao_no_destino` são o eco da exec 85: `_reemitir_avisos` (carga.py:1328), chamado pela linha pulada igual.
  - A correção (tirar as regras de `CONCILIACAO_PROPRIA` da reemissão) foi bloqueada. No Importar, a linha alterada na origem e não regravada fica fora da busca de edição (`excluir=aguardam`, carga.py:2485; `fora`, carga_mapa.py:~7804). A edição real só continuava visível pela reemissão; sem ela, `relatorio.resolver` (relatorio.py:126-170) a marcaria resolvida com a edição ainda no destino.
  - Próxima rodada: reemitir as regras da conciliação só quando a chave estiver em `aguardam`, ou tirar `aguardam` da exclusão. Fazer junto o eco das regras que são fato da execução: `destino_retirado_pela_condicao` (exec 84 = 4.618 reais + 20.094 reemitidas; exec 86 = 41 reais em 20.503) e `conflito_origem_venceu`.
  - Na mesma rodada: rever a baixa "resolvida sem a causa ter sumido" (as 858 mil da FCLANEXT).
- **B2 aprovada** (ad6d986c6, decisão 144). Exec 87 (PRITENSGERAL e PRCARACTLAN, com reprocessar, 05h13–05h32):
  - 0 impostores ativos (15.295 retirados por exclusão lógica: 3.792 materiais e 11.503 características);
  - 0 recusas 1062;
  - 6.111 componentes ativos.
  - Ressalva: falta um teste ponta a ponta pelo `_tabela`.

## Fechamento (09/12, 06h)

- **Gasto:** 9,62 M medidos (medir_consumo, 13 agentes) contra a estimativa de 12,5 M e o teto de 16 M.
- **Integradas:** B + B2 (chave só de ativos e sem impostores), C (conciliação com o J-10 antes; `#seq` de antes no conflito) e D (técnica: C/V/R). Commits 93b2ef736 e 8d7dee32f; decisões 141 a 144.
- **Ensaio:**
  - técnica de 1,79 M pendências para 602 ("d");
  - 65 procedimentos com a técnica corrigida;
  - impostores do protocolo: 0;
  - recusas que pedem ação no painel: de 1.708 para **876**;
  - destino com mais 832 linhas.
  - Painel republicado (áreas, motivos, recusas e não carregadas, v4).
- **Adiadas, com os achados acima:**
  - A (dono por coluna; a volta A2 quebra com `origem` compactado);
  - C2 (eco da reemissão das pendências da conciliação e das regras que são fato da execução).
- **Sobras para a próxima rodada:**
  - A e C2.
  - As 858 mil pendências da FCLANEXT (MOTGLO, PERC 1/2/3, PACOTE), marcadas como resolvidas sem a causa sumir.
  - O "d" da TECNICA (602).
  - `secundario_ausente` (1,24 M + 74 mil por execução), a medir se é aviso legítimo ou eco.
  - Ressalvas menores de C e de B2.
