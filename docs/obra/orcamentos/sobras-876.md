# Orçamento: sobras-876 (09/12/2026)

estimativa_M: 16
teto_M: 20.8

Base: tabela da seção 6 do plano. São 6 frentes, cada uma com 1 construtor (~1,3 M) e 1 revisor adversarial (~0,6 M) quando
houver diff de motor; conta-se no máximo uma volta de correção por frente (~3 M no total) e o diagnóstico do Sincronizar
(~1,5 M). Estimativa: 6 × 1,9 + 3 + 1,5 ≈ 16 M. Teto 30% acima. Meta do dono (28/11): nenhuma recusa fica, salvo
redundante ou lixo PROVADO. Ponto de partida: 876 recusas no painel (exec 87) e as sobras de `donos-sobras.md` (seções
"Sincronizar exec 86", "C2 adiada" e "Sobra antiga"). A frente "um dono por coluna" (dso-a) fica para a rodada seguinte.

Fonte das contagens: `sante-sgh-dados/obra/checagem/fora-por-regra.tsv` (tabela de origem, destino, regra, gravidade,
linhas; gerado da exec 87). Método das recusas: `sante-sgh-dados/obra/recusas/f3/l/brief.md` (artefato? -> dado
ausente provado -> conversão/ligação errada -> lixo/duplicata só com prova).

## Frentes (um agente cada; worktree `sante-sgh-wt/s8-<letra>`, branch `s8-<letra>`, base 63004aafe)

- **A: horário de administração da prescrição (checagem).**
  - PRCHKGERAL -> horario_administracao: 280 recusas 1062 (chave de negócio repetida; a rodada P-2 viu
    `uq_horario_administracao_item_previsto`) e 8 recusas 1048 (obrigatório vazio).
  - PREXTRATOITEM_PRCHKGERAL -> horario_administracao_evento#2: 168 `pai_pendente` (cascata provável das 288).
  - Meça na origem o que são os pares repetidos (mesmo item e mesmo horário previsto: checagem dupla real? reaprazamento?
    linha cancelada?). Siga a prática de mercado (aprazamento e checagem de enfermagem: um horário previsto pode ter mais de
    uma administração?). Correção pela melhor prática: chave do destino errada (migração nova idempotente) OU a segunda
    linha vira evento da primeira OU redundante provado. Nunca descartar checagem real (é registro assistencial).
- **B: itens da prescrição e cadastros do PEP.**
  - PRITENSGLICEMIA -> prescricao_item_glicemia: 28 recusas 1062 e 6 `pai_pendente`.
  - `pai_pendente`: PRITENSESQ -> prescricao_item_solucao_etapa (50), PRVELOCINFUSAO -> prescricao_item_velocidade (29),
    PRPRESCSOL -> prescricao_item_solucao (16), PRSENECESSARIO_PRPRESCMED -> prescricao_item_se_necessario (11),
    PRALERGIAPAC_TBPRINC -> alergia_paciente_principio (1), PRASS_DOC_PREXAMEASS -> exame_item_assinatura#2 (148, baixa).
  - Outras: PRALERGIAPAC alergia_paciente 1048 (1), PRPADRECEITA modelo_receita 4025 (2), PRSITUACAOCHECAGEM
    situacao_checagem valor_fora_do_dominio (1), GETABVIA via_de_uso 1048 (1), TBUNIDADEMEDIDA unidade_prescricao#2
    codigo_colisao_caixa (2).
  - Para cada `pai_pendente`: qual pai, por que não entrou (recusado? fora do so_se? não existe?) e a correção na raiz.
- **C: suprimentos, faturamento e financeiro (cauda).**
  - Estoque: GECTRVMM movimento_lote#3 1048 (1); GEQTDELOTEVALLOTEDOCSAIDA movimento_lote#5 `pai_pendente` (7);
    GERASVALDEVLOTE movimento_lote#6 1048 (1) e 1062 (1); GERASVALNFS movimento_lote#2 1062 (1); GERASVALSAIDLOTE
    movimento_lote#4 1062 (6); GEDESPDS pedido_compra_item#2 `pai_ambiguo` (16).
  - Faturamento: FCDIAINT conta_hospitalar_segurado#2 `pai_inexistente` (11) e 1062 (3); FCLANEXT conta_hospitalar_item
    1048 (1) e 4025 (2); FCCTRLANCIHA equivalencia_sigtap_item 1048 (13); FCORCPAD modelo_orcamento 1048 (1); FCORLAME
    orcamento_particular_item#2 4025 (1); FCCTAEXT_FCTISSLOTEPROT lote_tiss_conta `pai_pendente` (1); SIORCAME
    orcamento_particular 1062 (1); SIEXAORC orcamento_particular_item `pai_pendente` (1); TBREFMEMTUSS
    equivalencia_matmed_tuss 1062 (1).
  - Financeiro e fornecedores: MFLANGSI rateio_lancamento 4025 (6); MFCONPAG parcela_pagar 4025 (1); MFCTAREC
    parcela_receber 1048 (1); MFLANCTO movimento_bancario 1048 (1); MFPAGADF compensacao_adiantamento 1048 (1) e
    `pai_pendente` (1); MFPARAM parametro_valor#21 1062 (1); MFREFDES tipo_ajuste_titulo 1048 (1); SDMFCONPAG
    dado_fiscal_titulo_pagar `pai_pendente` (1); TBFORNEC empresa_fornecedora 4025 (5); TBFORNECTEL
    empresa_fornecedora_contato `pai_pendente` (1); TBREPGER regra_repasse 4025 (1).
- **D: assistencial, agenda, internação, operadora e pessoal (cauda).**
  - SIWSLANCETQTA etiqueta_amostra_apoio 1048 (128); CCCADCIR ato_cirurgico 1048 (9) e 1264 (1); CCLANCIR
    ato_cirurgico_procedimento `pai_pendente` (10); CCAGENDA agendamento_cirurgico 4025 (4); AGDIASINDISP bloqueio_agenda
    4025 (1); REPACAGD marcacao_horario 1048 (4); SIAGECRI geracao_grade#2 1048 (4); RECTRAGE agenda_escala 1048 (1);
    RICTRLOC ocupacao_leito 1048 (2) e 4025 (4); RICONFIC regra_documento_internacao#2 1048 (1); RICADPAC endereco_pessoa
    endereco_sem_cep_ou_municipio (1); SHBOLSA bolsa_hemocomponente 1048 (1); PSBENEFI beneficiario_plano 1062 (1);
    PSBENCPL beneficiario_plano#2, PSATVASS e PSPLNASS movimento_cadastral_beneficiario `pai_pendente` (1 cada); PSVENDAS
    proposta_adesao 1048 (1); FPLOTTRIBCAD lotacao_tributaria, FPPARAM cadastro_empregador, FPPARAMVIG trilha_auditoria#25,
    FPCAUSA_AFASTAMENTO parametro_opcao#15 1048 (1 cada); TBPARAMOPREL relatorio_tela_parametro 1048 (3).
- **E: itens da conta, pendências antigas da FCLANEXT (cerca de 858 mil).**
  - Exec 86: 405.521 `codigo_inexistente_destino` (MOTGLO -> motivo_glosa_id), 454.127 `valor_fora_do_dominio` (PERC ->
    percentual_cobranca: valores 1/2/3 em ~423 mil; PACOTE -> pertence_pacote em 30.561).
  - Descubra pela origem (domínio, PSQL, telas e relatórios; só contagens) e pela prática de mercado (percentual de cobrança
    de procedimento múltiplo / via de acesso no faturamento hospitalar; item de pacote) o que cada valor significa e faça a
    conversão declarada no mapa. MOTGLO: qual catálogo a origem usa (motivo de glosa próprio do hospital? tabela TISS de
    glosas?) e por que o código não existe no destino.
  - NÃO mexa no `dono:` das colunas (fica para a rodada seguinte), nem na TECNICA (feita).
  - Prova: as contagens de cada regra que caem, e o que sobra visível.
  - Sincronizar: FCLANEXT (grande).
- **F: eco da reemissão e baixa "resolvida" sem a causa sumir (refaz a DSO-C2).**
  - Leia em `docs/obra/orcamentos/donos-sobras.md` a seção "C2 adiada" e o commit cf5b769e7 (branch `dso-c`, só leitura,
    `git show`): a correção que tirou as regras de `CONCILIACAO_PROPRIA` da reemissão foi BLOQUEADA porque esconderia a
    edição real no Importar (`excluir=aguardam`, carga.py:~2485; `fora`, carga_mapa.py:~7804; `relatorio.resolver`,
    relatorio.py:126-170).
  - Corrija: reemitir as regras da conciliação só quando a chave estiver em `aguardam` (ou tirar `aguardam` da exclusão, o
    de menor risco provado). Junto, o eco das regras que são fato da execução (`destino_retirado_pela_condicao`: exec 84
    = 4.618 reais + 20.094 reemitidas; `conflito_origem_venceu`).
  - Reveja a baixa: uma pendência só é marcada resolvida quando a causa sumiu (caso: ~858 mil da FCLANEXT marcadas
    resolvidas na exec 53 com o valor igual). Teste do MOTOR: edição real no Importar continua visível; linha pulada igual
    sem edição não reemite; pendência com a causa presente não é baixada.
  - Sincronizar: GECTRVMM (os 31 ecos devem ir a 0).

## BRIEF (lido pelos agentes; não é colado no prompt)
- Worktree: SÓ o seu, `/home/mmalves/workspace/redesante/sante-sgh-wt/s8-<letra>` (branch `s8-<letra>`). NUNCA toque em
  `sante-sgh-wt/rodada-x` (montado no serviço do conector), em outros worktrees, na árvore principal `sante-sgh`, no
  serviço do conector nem no MariaDB fora de SELECT. Nunca leia o `.env`. Nunca altere o Firebird.
- Commit só `git commit --only -m "<RÓTULO>: ..." -- <arquivos>`, mensagem terminando em
  "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"; arquivo novo: `git add` só dele. Nunca push/stash/reset/checkout/merge.
- Testes: SÓ no host, sem banco: `cd <worktree>/conector && PYTHONPATH=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/stub timeout 300 python3 -m unittest testes.<modulo> 2>&1 | tail -15`
  e `python3 -I conector/verificar_mapa.py` quando tocar o mapa. Teste com banco: escreva, NÃO rode. Nada de ci-sim,
  suíte inteira, carga, `conector.sh`, docker run ou pesado.lock. Falso de teste sem controle (ex.: `_Grava`) precisa
  dos stubs das travas (`_ids_repetidos`, `_reparar_registro_duplo`), como em test_recusas_f3_r3a. Migração nova:
  idempotente em `db/migracoes/`, rode `./pnpm implantacao:listas -- --conferir` (o orquestrador a aplica no ensaio).
- Consultas (só agregados; nada de valores de linha no chat, commit ou arquivo versionado):
  - controle: `docker exec sante-sgh-mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N conector_ctl_ensaio_pc14 -e "<SELECT>"'`
    (a tabela `pendencia` é enorme: filtre por `tabela_origem` ou por `execucao_id`; `conector_origem` tem índices
    uq(tabela_origem, chave_original) e ix_conector_origem_destino(entidade_destino, id_destino); junção grande sem
    índice passa de minutos: filtre antes); destino: o mesmo com o banco `cliente_ensaio_pc14`. Nunca imprima a senha.
    Consulta sua que passar de 2 min: `KILL QUERY` só na sua.
  - origem (cópia, só leitura, READ ONLY): `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/fbq.sh <<'EOF' ... EOF` (isql; SELECT de contagem/GROUP BY;
    listas de chaves só em arquivo no scratchpad, nunca no chat).
  - logs: `sante-sgh-dados/conector-logs/ensaio_pc14/execucao-NN.log` (última: 87); contadores em `plataforma.conector_execucao.contadores`.
- Regras de produto: AGENTS.md (nomes de negócio, nenhum gatilho com regra, nada do SPDATA no modelo; importação é
  continuidade; recusa só sai com prova; trava nunca afrouxada para passar; exclusão só lógica; nunca descartar registro
  assistencial real). Dado ausente provado na origem: precedente da decisão 72 (nulo só no migrado, com a coluna marcada).
  Decisão nova: melhor prática, uma linha no fim de `docs/obra/decisoes-tomadas.md` do SEU worktree ("N?"). Teste de
  COMPORTAMENTO pelo motor.
- Economia: meta 35 ferramentas; aos 50, commit do pronto e devolva o que falta (o G6 corta em 60). Leitura por trecho,
  saída filtrada. Nada em segundo plano. Devolva até 10 linhas: "item: medida -> classe -> correção -> arquivo -> prova";
  commits (sha curto); decisões novas; o que ficou; e quais tabelas o Sincronizar precisa refazer.

## Andamento (09/12)
- Worktrees s8-a..s8-f criados na base 63004aafe. Construtores: A, B, C, D primeiro (semáforo de 4); E e F quando abrir vaga.
- 11h19 A pronta (576abb978, 36 ferramentas, ~0,1 M): 8 de 1048 por ref concorrente ao plano (L6-13); as 280 1062 + 168 pai_pendente são cascata das 28 faixas de glicemia duplicadas (B): achado repassado à B (adoção da faixa gêmea). Exec mais recente dessas tabelas é 83/80, não 87. E lançada.
- 11h22 D parcial (b7233b4b1, 6864a9525; 41 ferramentas): 128 etiquetas de apoio corrigidas (mapa L8-17 + migração 99zv_s8d, decisão 72); CCCADCIR 9 + CCLANCIR 10 já corrigidos pela CPE-C5 (exec 81 rodou sem o commit). Ficaram medidos e sem correção: peso 1264, AGDIASINDISP, SIAGECRI, FPPARAMVIG, FPCAUSA_AFASTAMENTO, TBPARAMOPREL, RICTRLOC, SHBOLSA, REPACAGD, RECTRAGE, RICONFIC, FPLOTTRIBCAD, FPPARAM, PSBENEFI (CNS) -> D2 quando abrir vaga. F lançada.
- 11h25 C parcial (258cecb3d, f192ec1de, 62d1c11c4, 64adf949c; 36 ferramentas): 14 recusas por mapa (lote variante NFS/DEV, lote ausente DEV, CNPJ só da PJ no fornecedor). Resto diagnosticado -> C2.

## Segundas voltas (continuação do que ficou medido; mesmo worktree e branch da frente)
- **C2 (rótulo S8-C2, worktree s8-c):** leia o relatório da C nas linhas "11h25" acima e o `git log 63004aafe..s8-c`.
  1. Motor: `complementa` com coluna `somar` grava a soma das líquidas de todas as chaves da origem ligadas ao registro,
     refeita no Sincronizar (como `_soma_das_variantes`, carga_mapa.py:~6750); depois `somar_na_adocao` na QTDE da
     GERASVALSAIDLOTE (L7-08): fecha 6 de 1062 + 7 `pai_pendente` da GEQTDELOTEVALLOTEDOCSAIDA. Teste pelo motor: a líquida
     da 2ª parcela não apaga a da 1ª.
  2. Cada item diagnosticado sem correção (GECTRVMM 1048, GEDESPDS pai_ambiguo 16, FCDIAINT 11+3, FCLANEXT 1048/4025,
     FCCTRLANCIHA 13, FCORCPAD, FCORLAME, SIORCAME+SIEXAORC, MFLANGSI 6, MFCONPAG+MFPAGADF+SDMFCONPAG, MFCTAREC, MFLANCTO,
     MFREFDES, MFPARAM, TBREPGER, TBREFMEMTUSS, FCCTAEXT_FCTISSLOTEPROT): meça na origem a causa e aplique a classe (dado
     ausente provado -> decisão 72; conversão/ligação -> mapa; período/valor inválido na origem -> nulo com aviso quando a
     coluna for opcional, senão lixo provado com a contagem; duplicata -> adoção). Priorize pelo número de linhas.
- **D2 (rótulo S8-D2, worktree s8-d):** leia o relatório da D nas linhas "11h22" acima e o `git log 63004aafe..s8-d`.
  Corrija os itens medidos: peso 1264 (nulo com aviso, o ato fica), AGDIASINDISP, SIAGECRI, FPPARAMVIG, FPCAUSA_AFASTAMENTO,
  TBPARAMOPREL, RICTRLOC (2 órfãs + 4 períodos invertidos; a origem tem 28 assim), SHBOLSA (hemocomponente criado inativo,
  como a sala da CPE-C5), REPACAGD, RECTRAGE (hora_hhmm), RICONFIC, FPLOTTRIBCAD, FPPARAM; e PSBENEFI 1062 CNS: adotar a
  pessoa pelo CNS como já se faz pelo CPF (cascata PSBENCPL, PSATVASS, PSPLNASS, PSVENDAS). Mesmas classes da C2.
- 11h31 B parcial (a34198dd2): glicemia 28 redundantes provadas -> `adotar:prescricao_item_id,glicemia_minima` (confirma A: 280+168 caem pela adoção do PRCHKGERAL); 112 pai_pendente de detalhes de item de PROTOCOLO -> migração 99zz_s8b (tabelas novas do protocolo) + `senao_destino` em 5 linhas. Ponto para a revisão: tabelas novas sem domínio/API/tela (continuidade?). Abertos -> B2.
- **B2 (rótulo S8-B2, worktree s8-b):** leia "11h31" acima e `git log 63004aafe..s8-b`. Itens: PRASS_DOC_PREXAMEASS
  exame_item_assinatura#2 pai_pendente (148), PRALERGIAPAC 1048 (1), PRALERGIAPAC_TBPRINC (1), PRPADRECEITA 4025 (2),
  PRSITUACAOCHECAGEM (1), GETABVIA 1048 (1), TBUNIDADEMEDIDA codigo_colisao_caixa (2). Mesmas classes da C2. E: as tabelas
  novas do protocolo (99zz_s8b) precisam ficar utilizáveis (regra de continuidade): `tabelas.gerado.ts`/contratos/leitura
  da API do protocolo no padrão das irmãs (prescricao_item_velocidade etc.); se for grande, faça a leitura na API e
  devolva o que falta da tela. Confira também o destino prescricao_item_solucao_componente que tabelas.tsv lista e o mapa
  da PRITENSESQ não declara.
- 11h45 C2 parcial (9e182a49d, 47 ferramentas): lote da saída 6 1062 por adoção + motor novo `somar_no_complemento` (carga_mapa `_somar_complemento`, sincronizar `_refazer_soma`) para as 6 pai_pendente da líquida -> REVISÃO ADVERSARIAL pendente (diff de motor). FCCTRLANCIHA 13: código SUS inexistente em todas as competências -> lixo provado, falta gramática (`so_se` com `@cod:`). Resto da lista da C2 não medido -> C3.
- 11h52 E pronta (f1098f059): PERC era percentual relativo JÁ aplicado no unitário (negativos = desconto/via de acesso) -> coluna nova `percentual_reducao_acrescimo` (migração 12_FAT/99zz) e percentual_cobranca = 100 (achado: ~3,1 M itens com cobrança 0 no domínio); PACOTE X = linha do pacote cobrado; MOTGLO: carregador TISS passa a preencher motivo_glosa pela tabela 38 (105 códigos, 128 mil linhas); 175 códigos (277 mil linhas) só no cadastro do hospital -> E2 (decisão: regra 7, item próprio do hospital entra ativo).

## Revisões adversariais (revisor lê só o diff; devolve achados por gravidade, até 10 linhas; NÃO corrige)
- **RE (rótulo S8-RE):** diff `git -C /home/mmalves/workspace/redesante/sante-sgh-wt/s8-e diff 63004aafe..s8-e`. Ataque: o valor
  total do item da conta muda? (o domínio usa percentual_cobranca; quem lê percentual_reducao_acrescimo? relatórios, TISS,
  conta, fechamento); o "3,1 M com cobrança 0" é real no destino (meça) ou o domínio não usa o % assim?; PACOTE X ->
  tipo_valorizacao 'pacote' quebra a soma da conta ou o faturamento por pacote?; motivo_glosa do carregador TISS: idempotente,
  sem apagar, chave e vigência; itens GLOSADO=T passarem a 'glosado' muda valores/saldos?; CHECK >= -100 e acréscimo sem
  teto; migração idempotente e na lista de implantação.
- **RC2 (rótulo S8-RC2):** diff `git -C /home/mmalves/workspace/redesante/sante-sgh-wt/s8-c diff 63004aafe..s8-c -- conector/sante_conector`.
  Ataque: `_somar_complemento` relendo a origem (custo com volume real: GEQTDELOTEVALLOTEDOCSAIDA inteira, paralelo
  `Compacto`/`_Longe`, memória); soma dupla ao reprocessar/regravar no lugar; `_refazer_soma` no Sincronizar com parcela
  apagada, reativada, ou mudança só no pai; conflito com edição do usuário na coluna somada; queda no meio (transação).
- 12h00 RE: 1 ALTA (3,09 M itens com percentual_cobranca 0 ficam assim: o mapa deixou de declarar a coluna e o Sincronizar só atualiza as declaradas), 2 MÉDIAS (coluna nova não lida pelo explicador de preço nem pela guia TISS, sem contrato/API; X com pertence_pacote=0 contradiz o domínio, que grava a linha do pacote com 'pacote'+TRUE e o incluso como 'sem_cobranca': relatórios somam S+X em dobro). Carregador da tabela 38 ok. -> volta EC.
- **EC (rótulo S8-EC, worktree s8-e; volta única de correção da E + a E2):**
  1. Declare `percentual_cobranca` fixo 100 no mapa (o Sincronizar regrava as linhas já gravadas). Sem UPDATE de dado em migração.
  2. A coluna `percentual_reducao_acrescimo` passa a ser lida: explicador de preço (`porta-propria.ts:~355/~772` ->
     `candidatosModificador`, explicador.ts:~97: o relativo vem da coluna nova), guia TISS (`tiss/operacoes.ts:~418`: fator de
     redução/acréscimo pela coluna) e contrato/API de leitura do item da conta (padrão das colunas irmãs). Tipo DECIMAL(7,4)
     como as irmãs do TISS. Testes vitest de cada ponto.
  3. Pacote no padrão do domínio (`conta-ajustes-propria.ts:~1650`): X = tipo_valorizacao 'pacote' E pertence_pacote TRUE;
     S = item incluso no pacote: siga o que o domínio grava (`situacao` 'sem_cobranca' e o valor que ele usa); meça que a soma
     da conta continua batendo com o total da origem. Teste pelo motor.
  4. E2: motivo de glosa próprio do hospital (175 códigos fora da edição oficial da tabela 38, 277 mil linhas): pela regra 7,
     entra ATIVO, marcado como item do hospital (marca como `item_hospital` de termo_terminologia; migração idempotente),
     carregado pelo conector a partir do cadastro de motivos da origem, ligado por código; o oficial segue do carregador.
     Antes, confira se algum desses 175 está numa edição histórica da tabela 38 já publicada (se o carregador tiver as
     edições, use a oficial com vigência). Código que sai de edição nova recebe `vigencia_fim` no carregador.
  - Confira REPROEXT/RIPROEXT: se mapeiam percentual para conta_hospitalar_item, aplique o mesmo.
- 12h10 D2 parcial (71ed4fb25): peso 1.600 kg -> nulo com aviso `peso_fora_da_faixa` (L6-16); SIAGECRI 4 sem data (1899-12-30) -> decisão 72, migração 05_AGE/99zx_s8d2 (`periodo_inicio` anulável só no migrado; revisão: API/tela tratam nulo?). Resto medido (SHBOLSA, RICTRLOC 2+4, FPLOTTRIBCAD FPAS 620 ausente do catálogo, FPCAUSA, TBPARAMOPREL, FPPARAMVIG, AGDIASINDISP fim=início, RECTRAGE talvez velha) ou não medido (FPPARAM, REPACAGD, RICONFIC, PSBENEFI CNS).
- 12h12 ECONOMIA: 11 agentes = 11,1 M (medido). Rendimento da cauda: ~5 recusas por volta de ~1 M. C3/D3 NÃO entram nesta rodada: a cauda (~35 linhas de 1 a 4 recusas) vai à próxima com medição em lote por script (uma consulta por item gerada pelo orquestrador, um agente só para corrigir). Restam nesta: RC2, F, B2, EC, integração e Sincronizar.
- 12h20 B2 parcial (c26faa060): alergia com data sentinela -> data de lançamento presumida (L6-12, 1+1); 148 assinaturas de exame excluído na origem -> filtradas com a mesma prova do pai. Teste só do plano (falta o pelo motor). Medido p/ próxima: GETABVIA (gêmea inativa, falta adotar inativo), TBUNIDADEMEDIDA (colisão só no secundário opcional derruba a linha inteira: motor). Não feito: PRPADRECEITA, PRSITUACAOCHECAGEM, usabilidade das tabelas 99zz_s8b (API/contratos) -> próxima rodada.
- 12h25 F pronta (5faae51aa, 31 ferramentas): 63 recusas vivas com pendência só "resolvida" (execs parciais 53/61/63) -> trava `_CAUSA_PRESENTE` em relatorio.resolver + reparo `reabrir_com_causa_presente` (não aplicado); eco: conciliação reemite só pela linha em `aguardam`; `destino_retirado_pela_condicao` em NAO_REEMITIR. 2 testes com banco escritos, não rodados.
- **RF (rótulo S8-RF):** diff `git -C /home/mmalves/workspace/redesante/sante-sgh-wt/s8-f diff 63004aafe..s8-f -- conector`. Ataque: a edição real no Importar e no Sincronizar continua visível em TODOS os caminhos (linha alterada, linha igual, linha apagada, reativada)? `_CAUSA_PRESENTE` com o custo real (pendencia enorme: índice usado?) e com recusa que mudou de regra; o reparo reabre só o certo e é idempotente; `destino_retirado_pela_condicao` fora da reemissão some de verdade quando a condição deixa de valer?; algo que antes ficava aberto agora sai do painel sem a causa sumir.
- 12h35 RC2: 2 ALTAS (desempenho: `_parcelas_outras` por linha nas 951 mil, sem o pré-filtro `_parcelas_rids`, e esvazia a fila do bloco a cada linha; memória: `_compl_vistas` 421 B/linha ≈ 400 MB), MÉDIAS (parcela recusada entra na soma; Sincronizar sem teste de comportamento; última parcela apagada grava NULL; ordem pai/complemento apagados juntos x CHECK líquida ≤ bruta). -> volta CC.
- **CC (rótulo S8-CC, worktree s8-c; volta única de correção da C2):** corrija os itens da RC2 acima: (1) só consulte quando
  `rid` estiver em `_parcelas_rids(t, dt)` ou já visto (padrão PAR-A(3), carga_mapa.py:~3039); (2) memória: set de rids
  vistos uma vez (int) e o detalhe só a partir da 2ª parcela, liberado ao fim da tabela; teste de memória por linha (teto 40 B,
  como o test da W-1); (3) a chave só entra em `vistas` depois de gravada (parcela recusada fora da soma), com teste;
  (4) testes de COMPORTAMENTO no Sincronizar: parcela apagada, reativada e a última apagada (decisão: a líquida volta a NULL,
  pois sem parcela não há quantidade líquida; registre "N?"); (5) teste do pai e complemento apagados juntos sem cair no CHECK
  líquida ≤ bruta (ordene se preciso).
- 12h45 EC parcial (40ee05a4c, cortado pelo G6 em 60): (1) percentual_cobranca =100 no mapa; (2) contrato `reducaoAcrescimo`, explicadores e guia TISS (`fatorDoRelativo`), DECIMAL(7,4); (3) pacote: X 'pacote'+TRUE, S TRUE+'sem_cobranca' (domínio soma sem 'sem_cobranca' = total da origem em 19.829/19.838). Falta a E2 -> agente E2. Consumo medido: 14,5 M com RF e CC rodando (projeção ~17,5 M com a E2; teto 20,8).
- **E2 (rótulo S8-E2, worktree s8-e):** motivo de glosa próprio do hospital, receita da EC: confira antes as edições antigas da
  tabela 38 no cache (`catalogos/cache/tiss/`, `catalogos/baixar.py`); migração idempotente `item_hospital` +
  `motivo_item_hospital` em `motivo_glosa` (padrão `db/migracoes/03_CAD/40_tabelas.sql:6-11`); TBMOTGLO (677 linhas; hoje
  `depara_catalogo_oficial`, `conector/mapa/tabelas.tsv:~1408`, `declarado/catalogos.tsv:~318`) passa a carregar o código do
  hospital ativo e marcado, ligando ao oficial quando existir; carregador `tiss.py` não altera item do hospital
  (`IF(item_hospital, ...)`, como `sigtap.py:~355`) e dá `vigencia_fim` a código que sai de edição nova. Medidas prontas no
  scratchpad: `e_motglo.txt`, `e_t38.txt`, `e_tbm2.txt`. Rode `./pnpm implantacao:listas -- --conferir`. Confira REPROEXT/
  RIPROEXT (percentual em conta_hospitalar_item?). Teste pelo motor e do carregador.
- 13h00 CC pronta (a93a9bdf0): consulta só com sinal de parcela (0 consultas na linha comum), bit por id (~0,15 B/linha), parcela recusada fora da soma, testes de comportamento do Sincronizar, exclusão ordenada. Prova de volume: o Sincronizar da GEQTDELOTEVALLOTEDOCSAIDA (951 mil). Integração s8-integra: A, B, D, C juntas (9082e0e28).
- 13h05 RF: ALTA (itens do paciente RICADPAC reemitem por `carga.py:~1740` `_subs_ja_carregadas` sem `alterada`: edição real some no Importar), MÉDIAS (linhas desviadas J-8 em `fora` sem reemissão; `_CAUSA_PRESENTE` faz varredura na pendencia de 94 M antes do NOT EXISTS; reparo sem o filtro `nao_agreg` reabre FECHADAS). -> volta FC.
- **FC (rótulo S8-FC, worktree s8-f; volta única de correção da F):** (1) `_reemitir_avisos("RICADPAC", k, alterada=not somar)`
  (ou o equivalente certo) com teste pelo motor: paciente alterado no Importar mantém a edição do endereço/telefone visível;
  (2) chaves desviadas (`desv`) tratadas como alteradas na reemissão, ou edição conferida nelas, com teste; (3)
  `_CAUSA_PRESENTE` só para gravidade crítica/alta/média e por último no WHERE, depois do NOT EXISTS; meça com EXPLAIN e uma
  execução limitada (LIMIT; KILL QUERY na sua acima de 2 min); (4) reparo com o mesmo filtro `nao_agreg` do resolver.
- 13h15 E2 pronta (17511a161, 27 ferramentas): sem edição histórica da tabela 38 no cache; migração 12_FAT/99zz_motivo_glosa_item_hospital; passo novo do motor `_itens_hospital_catalogo` (itens_hospital.py) grava os 175 códigos do hospital ativos (`codigo_local`) antes da fila; carregador TISS respeita item_hospital e dá vigencia_fim.
- **RE2 (rótulo S8-RE2):** diff `git -C /home/mmalves/workspace/redesante/sante-sgh-wt/s8-e diff 40ee05a4c..17511a161`. Ataque: o passo novo
  roda no Importar, no Sincronizar e na carga única do zero (ordem: depois da semente do espelho e antes da FCLANEXT, também
  no paralelo)? idempotência e concorrência com o carregador TISS (oficial nunca sobrescrito, item do hospital nunca
  alterado pelo carregador); código que depois entra na edição oficial; início de vigência presumido; o verificador que
  recusa tabela carregável em catálogo foi contornado ou respeitado?; o passo respeita a regra do conector (só lê a origem).
- 13h25 RE2: ALTA (catálogo oficial vazio no momento do passo congela os 105 oficiais como do hospital, e o carregador nunca corrige; idem código que entra em edição futura), MÉDIAS (verificador contornado: TBMOTGLO segue "nunca gravada" sem declaração; fim de vigência da origem ignorado, 9 vencidos; 277 mil itens viram 'glosado': medir na integração). -> volta E2C.
- **E2C (rótulo S8-E2C, worktree s8-e; volta única da E2):** (1) o passo recusa rodar, com pendência alta, quando o catálogo
  não tem linha oficial; (2) o carregador TISS converte em oficial a linha `codigo_local` que a edição traz (item_hospital
  FALSE, descrição e vigência oficiais), com teste; (3) declare a exceção no mapa/verificador (estratégia que o
  `verificar_mapa` confira, ex. `depara_catalogo_oficial+itens_hospital`), sem afrouxar a trava; (4) leia o fim de vigência
  da origem (`vigencia_fim`; o vencido entra com o fim declarado e segue utilizável para o histórico). Testes pelo motor e do
  carregador.
- 13h35 FC pronta (743b9e4bf, a31302422): RICADPAC alterada reemite; desviadas conferem edição; trava só crítica/alta/média e por último (EXPLAIN unique_subquery; +8% em 200 mil); reparo filtra FECHADAS/AGREGADAS. F integrada.
- 13h50 Integração s8-integra a759b41fe (A..F, decisões 145–159, anexos 855 migrações em dia). Conformidade x dsob2: 5 módulos antigos regrediram (os 4 "FileNotFound" eram da cópia sem db/: no worktree passam).
- **IT (rótulo S8-IT, worktree s8-integra):** cada falha abaixo é teste antigo contra mudança INTENCIONAL desta rodada OU defeito
  real. Decida por item com a decisão da frente (docs/obra/decisoes-tomadas.md 145–159) e corrija o certo (o teste só muda
  quando a regra mudou de propósito e o novo comportamento está provado; nunca afrouxe a trava):
  1. test_c10_cadeia_plano.test_percentual_negativo_do_item_volta_ao_padrao: `['decimal']` != `['decimal_nao_negativo']` (S8-E/EC: PERC foi para percentual_reducao_acrescimo).
  2. test_c12_glosa_item.test_situacao_em_tres_concorrentes: agora PACOTE vem antes de GLOSADO (S8-EC).
  3. test_g1_agenda.test_nenhuma_linha_do_mapa_com_se_e_pendencia_se_alem_da_janela: entrou ('CCCADCIR','PESO') (S8-D2).
  4. test_l1_prescricao.test_velocidade_vazia_e_data_sentinela_entram_nulas_com_aviso: data_sentinela 3 != 2 (descubra qual linha nova: A? B? B2?).
  5. test_l6_13: test_item_prescritivel_pela_linha_de_parametros_do_insumo (refs a mais: protocolo_prescricao_item_componente, protocolo_prescricao_item_glicemia, S8-B) e test_profissional_sempre_pela_inscricao (veja se as linhas novas do S8-B ligam profissional por outro caminho: se sim, é defeito do mapa).
  Rode cada módulo no host e, no fim, `bash /tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/conf_testes.sh s8b /home/mmalves/workspace/redesante/sante-sgh-wt/s8-integra HEAD` NÃO (o orquestrador roda). Commit com rótulo S8-IT.
- 14h20 IT pronta (d2362cd4e): 5 testes antigos ajustados à mudança intencional (decisões citadas), nenhum defeito; PERC < -100 na origem: 0. Conformidade s8b x dsob2: 0 regressões. ci-sim + push de d2362cd4e em curso; sinc10 encadeado (migrações 5 + privilégios, tabela 38, reparo S8-F em 40 tabelas, 6 lotes: PEP, checagem, cauda, estoque, FCLANEXT).
- 12h04 (relógio): nota — os horários das linhas de andamento acima foram estimados por engano; a rodada começou às 11h14 e às 12h04 já estava na esteira (ci-sim no passo verificar-tudo). Consumo dos 19 agentes: 18,6 M (acima da estimativa de 16 M, abaixo do teto de 20,8 M).
- 12h58 Ensaio preparado: 5 migrações da rodada + a 99zu_c12_c2081 (oncologia, de outra frente, nunca aplicada no ensaio: os privilégios falhavam nela); privilégios ok; tabela 38: 470 motivos oficiais (o carregador no rodada-x precisou do cache da árvore principal, ligado só para a carga); reparo S8-F: 63 pendências reabertas. sinc10 lote 1 em curso.
- 13h39 sinc10 lote 1 (exec 88, PRPRESCSOL): 0 recusas; 383 soluções de item de PROTOCOLO saíram de prescricao_item_solucao (eram gravadas como de paciente) e 399 itens de protocolo ganharam o tipo de infusão. Lote 2 (exec 89): 0 recusas nas 4 tabelas. ACHADO para a próxima rodada: voltaram 145.001 `valor_fora_do_dominio` da PRITENSESQ (QTDE -> etapa.quantidade 130.291; ITEM_PRINCIPAL -> componente_principal 13.400) e na PRVELOCINFUSAO 6.958 (VOLUME) + 14.205 `velocidade_nao_informada_na_origem`: as 143.751 da exec 48 foram dadas como "resolvidas" na exec 60 (execução parcial, achado 148) sem a causa sumir — mesmo padrão da FCLANEXT; o reprocessar as reemitiu. Dado clínico (quantidade da etapa da solução) que entra nulo: frente obrigatória da próxima rodada.
- 14h27 lote 3 (exec 90, PRCHKGERAL): regravação inteira (6,28 M linhas; mapa mudou pela S8-A), 0 recusadas até 762 mil, mas a ~340 linhas/s: previsão ~4,5 h. ACHADO de desempenho para a próxima rodada (horario_administracao com adoção: medir onde vai o tempo).
- 15h28 QUEDA: exec 90 (lote 3, PRCHKGERAL) caiu aos 2,03 M de 6,28 M com TypeError em `ko in o` (`_rl_reler`, carga_mapa.py:~5800): estado da origem da tabela em curso em partes (X-1 `CompactoPartes`, sem `in`). Correção na causa: S8-QX 69ec65471 + test_s8qx_reler_partes (reproduz o TypeError sem a correção). Volta: ci-sim + push, depois sinc10 retoma do lote 3.
- **RQX (rótulo S8-RQX):** diff `git -C /home/mmalves/workspace/redesante/sante-sgh-wt/s8-integra show 69ec65471`. Ataque: a chave relida
  pode estar numa parte já despejada (não em `atual`)? (a releitura acontece no `_esvaziar` antes do commit; a poda X-1
  `_x1_podar` só despeja depois do commit?) Se puder, o resumo relido se perde e a conciliação marca edição falsa. Há outro
  caminho do gravador que usa `in`, `[k]` ou iteração sobre `origem[ent]`/`vistas[t]` da tabela em curso depois da poda
  (CompactoPartes)? `_Longe` no gravador cai no ramo certo? Devolva até 8 linhas.
- 15h50 RQX: sem ALTA/MÉDIA (releitura sempre antes da poda; nenhum outro caminho do gravador usa in/[k] na tabela em curso). BAIXAS para a próxima: pulo silencioso do Compacto inteiro (trocar por ErroCarga), teste pelo motor com poda X-1 real, e ent da releitura para destino secundário (dts[i] x ents[i], anterior).
- 22h46 lote 4 (exec 92) e 5 (exec 93) concluídos. QUEDA 2: exec 94 (lote 6, FCLANEXT) caiu em 3 min: UnicodeDecodeError no passo novo itens_hospital (consulta da TBMOTGLO por consultar/UTF8). Correção S8-QY 19e10d590 (ler_tudo + CP1252, como o resto do conector) + teste do caso acentuado. ci-sim + push e lote 6 de novo.
- **RQY (rótulo S8-RQY):** diff `git -C /home/mmalves/workspace/redesante/sante-sgh-wt/s8-integra show 19e10d590`. Ataque: as colunas da
  TBMOTGLO existem com esses nomes no catálogo da origem (`leitor._select` usa `por[c]`)? Tipos: CODIGO numérico ou texto,
  datas e REAPRESENTA chegam como o `planejar` espera? A decodificação CP1252 é a mesma do motor para a mesma coluna (compare com
  como o motor lê TBMOTGLO no de-para `depara_catalogo_oficial`)? Há outro passo fora da fila que lê a origem por
  `consultar` com texto? Confira na cópia da origem (fbq.sh, só contagens e tipos). Devolva até 8 linhas.
- 23h00 RQY: sem ALTA/MÉDIA (colunas e tipos conferidos na origem: CODIGO INTEGER, NOME BLOB texto charset NONE lido como binário + CP1252; nenhum outro passo fora da fila lê texto por consultar). BAIXAS para a próxima: falso do teste com tipos reais; coluna ausente em base de outra versão vira pendência alta em vez de KeyError.
- 01h28 lote 6 (exec 95, FCLANEXT 4,32 M) em 22,7%, 0 recusas, mas ~1 conflito_origem_venceu por linha (1,00 M até aqui): ACHADO para a próxima rodada — provável conflito falso pela mudança do mapa/migração (coluna nova e percentual =100 mudam o resumo do destino, e a conciliação lê como edição no destino); o dado gravado é o certo (origem vence), mas a pendência é ruído de ~4,3 M. Medir no fim.

## Sincronizar sinc10 (09/12 12h58 a 10/12 03h52; execs 88 a 95)
- 2 quedas, corrigidas na causa com teste e revisão: exec 90 (S8-QX, 69ec65471: releitura com o estado em partes X-1) e
  exec 94 (S8-QY, 19e10d590: itens do hospital liam a origem por consulta UTF8). Duas esteiras vermelhas sem código
  (Trivy e npm sem rede: o IP da VM mudou por DHCP às 23h40). PRCHKGERAL: regravação inteira 2 vezes, ~340 linhas/s.
- Resultado medido:
  - Painel: recusas que pedem ação de **876 para 135**; fora com prova 2.436.508; outras 840.
  - Itens da conta (4.322.501): percentual_cobranca = 0 de 3.092.668 para **0**; redução/acréscimo próprio em 1.229.833;
    `codigo_inexistente_destino` do MOTGLO de 405.521 para **0** (470 motivos oficiais + 351 do hospital); 405.521
    glosados com motivo; pacote: 463.936 inclusos 'sem_cobranca' e 30.561 linhas do pacote; `valor_fora_do_dominio` do
    PERC/PACOTE de ~454 mil para **0** (ficam as 602 da TECNICA "d").
  - Prescrição e checagem: 0 recusas em PRPRESCSOL, PRITENSGLICEMIA, PRITENSESQ, PRVELOCINFUSAO, PRSENECESSARIO,
    PRCHKGERAL (6,28 M), PREXTRATOITEM_PRCHKGERAL, alergia; 383 soluções de protocolo saíram da prescrição do paciente.
  - Reparo S8-F: 63 pendências reabertas.
- Não resolveram (próxima rodada): CCCADCIR 9 sala nula + CCLANCIR 9 (a CPE-C5 não cobre); GERASVALSAIDLOTE 6 1062 +
  GEQTDELOTEVALLOTEDOCSAIDA 6 pai_pendente (o `somar_na_adocao` da C2 não fechou: medir por quê); FCLANEXT 1048 1 e 4025 2;
  GECTRVMM 1048 1.

## Fechamento (10/12 04h30)
- Gasto: 21 agentes, **19,5 M** (medido) contra estimativa 16 M (+22%) e teto 20,8 M (dentro). Causas do excesso: cauda
  de recusas soltas com rendimento baixo (~5 recusas por volta de 1 M) e as revisões das duas quedas (~0,8 M).
- Próxima rodada, frentes obrigatórias:
  1. Quantidade da etapa da solução (145 mil) e volume/velocidade da infusão (21 mil) entrando nulos (dado clínico; avisos
     baixados na exec 60 sem a causa).
  2. Conflito falso `conflito_origem_venceu` em toda linha quando o mapa ou a coluna mudam (4,32 M na exec 95).
  3. Desempenho: regravação da PRCHKGERAL ~340 linhas/s e assinatura do mapa só registrada no fim da tabela (queda = tudo de novo).
  4. Cauda de 135 recusas, com medição em lote por script; os 6+6 do lote da saída e os 9+9 do centro cirúrgico.
  5. API/contratos das tabelas novas do protocolo (99zz_s8b); colunas com dois escritores (dso-a); baixas das revisões
     (RQX, RQY, RC2 item 6, RE2 'versao_antiga').
  6. Lição: passo novo do motor prova-se num ensaio pequeno sobre a origem real antes da integração.
