# Orçamento: s12-cauda (11/12/2026)

estimativa_M: 15
teto_M: 19.5

Base: medido na s11-cauda, ~1,0 M por agente.
- 5 construtores a ~1,2 M: 6 M; a continuação dos testes com banco (T2): 1,2 M.
- 4 revisões (A, B, C e P) a ~0,6 M: 2,4 M.
- Uma volta de correção por frente revisada: até 3,2 M.
- Orquestrador (integração, esteira, Sincronizar, painel): ~1,5 M.
- Total ≈ 14,3 M, arredondado para 15 M. O teto fica 30% acima. Sem segunda volta.

Objetivo: fechar a cauda de 51 recusas (meta do dono: nenhuma fica, salvo lixo ou redundante provado), rodar pela
primeira vez os testes com banco do produto e fechar as pontas, para lançar o **ensaio do zero** em seguida.
- Base de todas as frentes: fa0b2c741 (= origin/main).
- Fatia da cauda (51 linhas em 31 grupos do painel v8, mais os relatos da s11 e o ponteiro para as medições da s9 e da
  s10, sem refazer): `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s12/fatia-cauda.md`.

## Frentes

Cada frente tem um agente, no worktree `sante-sgh-wt/s12-<x>` e na branch `s12-<x>`.

### A: faturamento e orçamento (motor e mapa)

Rótulo S12-A, worktree s12-a.
- **1062 que não é colisão consigo mesma** (achado da S11-A): em SIORCAME, SIEXAORC, TBREFMEMTUSS, lote_tiss_conta,
  FCORLAME e GECTRVMM o `conector_origem` da chave é só a marca de recusa. No SIORCAME, outra chave tem o mesmo
  NOME+ATO com um espaço a mais e o texto normalizado dá o mesmo hash: são 2 orçamentos distintos. Decida pela
  melhor prática (o número de negócio não pode fundir dois registros distintos; sufixo determinístico na colisão é o
  candidato) e aplique a cada tabela com a causa medida (quem tem a chave no destino).
- **conta_hospitalar_segurado (FCDIAINT): 14** (pai_inexistente 11 e 1062 3). As 3 referências concorrentes
  (RICONTAS e FCCTAEXT I/E) estão em L8-06.tsv:92. Corrija a resolução da conta.
- **modelo_orcamento_item 4025 (FCORLAME):** PROCTO em 2 tabelas de honorários.
- **regra_repasse 4025:** PERC e VALOR > 0 ao mesmo tempo (CHECK em 12_FAT/06_tabelas.sql:334). Meça o uso na origem
  e decida pela prática de mercado; nunca afrouxe o CHECK sem a decisão registrada.
- **movimento_lote 1048 (GECTRVMM):** o lote está preenchido e não foi achado.

### B: atendimento, agenda, cirurgia, PEP e sangue (motor e mapa)

Rótulo S12-B, worktree s12-b.
- **marcacao_horario REPACAGD 1048 (4):** a S11-B criou `?vazio=ausente`, mas no Sincronizar só das recusadas a agenda
  "não identificada" não foi criada (agenda_servico_id segue nulo). Corrija no motor, para valer também no reprocesso
  só das recusadas, com teste pelo motor.
- **REPACAGD ~71 mil `pai_ambiguo`** (aviso, não recusa) no item faturável do procedimento da marcação: meça a causa e
  corrija o desempate, ou prove que o aviso é correto.
- **ocupacao_leito 4025 (2):** a ocupação anterior passa da alta (a S11-BC deixou a recusa). Decida pela melhor
  prática, sem descartar registro assistencial.
- **agendamento_cirurgico CCAGENDA 4025 (3):** horário reservado (2) e sala 0 (1).
- **unidade_prescricao codigo_colisao_caixa (2):** TBUNIDADEMEDIDA 'm'/'M' (mesmo símbolo, nomes diferentes).
- **agenda_escala RECTRAGE 1048** (hora_fim), **via_de_uso GETABVIA** (COD vazio; a S11-B achou que `redundante_gemea`
  só vale na referência), **bolsa_hemocomponente SHBOLSA**, **paciente endereco_sem_cep_ou_municipio** e
  **regra_documento_internacao 1048**.

### B1 e B2: a frente B dividida (10h35)

O 1º construtor da B gastou ~50 ferramentas só estreitando o REPACAGD e não fez commit. O relato dele está na fatia
`/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s12/b-relato.txt`. NÃO refaça o que ele mediu.
- **B1** (rótulo S12-B1, worktree s12-b): só o marcacao_horario REPACAGD 1048 (4). A suspeita é a gravação adiada
  (`_linha_adiada`/`_ad_chaves`/`_ad_cabeca`, carga_mapa.py:5749-5765) ou o `_alvo_secundario` da regravação
  (carga_mapa.py:7196-7200). Os testes atuais usam `duas_fases=set()`, mas o plano real traz {'REPACAGD'}. Escreva
  primeiro um teste pelo motor com `_adiando` ligado, 2 ou mais linhas de NOME vazio no mesmo bloco e `_regravar`; ele
  tem de falhar antes da correção. Se sobrar fôlego, meça os ~71 mil `pai_ambiguo` do item faturável da marcação.
- **B2** (rótulo S12-B2, worktree s12-b2, branch s12-b2, base fa0b2c741): o resto da frente B, menos o REPACAGD:
  ocupação 4025 (2), CCAGENDA 4025 (3), unidade_prescricao m/M (2), RECTRAGE, GETABVIA, SHBOLSA,
  paciente sem CEP ou município e regra_documento_internacao 1048. Comece pelos de mais linhas.

### C: financeiro, pessoal e operadora (mapa, catálogos e motor)

Rótulo S12-C, worktree s12-c.
- **Financeiro:** MFPAGADF adiantamento_id 1048; MFCTAREC data_emissao (APRES sentinela, decisão 72); MFLANCTO
  data_movimento; MFREFDES TIPO 16 "Rendimentos não tributáveis ou isentos" (decida a natureza); MFPARAM 1062
  (redundante provado: mecanismo de linha sem fixar a chave do cliente).
- **Pessoal:** carregador oficial do FPAS (o destino está vazio; regra 7, carregador versionado); FPLOTTRIBCAD fpas_id;
  FPPARAM tributaria_codigo_esocial_id; codigo_esocial; FPPARAMVIG (ocorrido_em e pai_pendente).
- **Operadora:** beneficiario_plano (agora contrato_plano_id nulo, depois do `nulo_na_colisao` da S11-C), pai_pendente
  (2), movimento_cadastral_beneficiario e proposta_adesao; PSVENDAS plano_comercializado_id 1048.

### P: pontas do produto

Rótulo S12-P, worktree s12-p.
1. **Protocolo de prescrição:** a leitura do componente traz o nome do item, porque hoje a tela mostra "Item id". Ache a
   API e a tela pelo texto "Item id".
2. **Teste com banco do marcador de risco:** escreva o caso em
   `apps/api/src/modulos/pep/formulario-novo-porta-propria.int.spec.ts`, se a S11-PC não o deixou completo. Não rode.
3. **Limpeza:** retire `esquemaAbrirRequisicao` e `esquemaCriarOrcamento` de `packages/contratos/src/sadt/entradas.ts`,
   se não houver uso.
4. **eSocial:** `servico-esocial.ts:500` grava a trilha da ficha como entidade 'vinculo_trabalho' com o id da FICHA.
   Corrija para a entidade certa, com teste, e registre a decisão.

### T: testes com banco do produto (564 `.int.spec` que nunca rodaram)

Rótulo S12-T, worktree s12-t. Depois dele vem a continuação T2, no mesmo worktree.
- **Exceção ao BRIEF, só nesta frente:** pode gravar nos bancos de teste sintéticos `cliente_f22_o1` a
  `cliente_f22_o5` e rodar os `.int.spec`. NUNCA em `cliente_ensaio_pc14`, no cliente da ProntoCardio (5310), no
  controle do conector nem na plataforma de produção.
- Comando que a S11-T usou: `SGH_ARQUIVO_AMBIENTE=/home/mmalves/workspace/redesante/sante-sgh/.env
  ARQUIVOS_RAIZ=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/arquivos-s12t ./pnpm exec vitest run --config apps/api/vitest.integracao.config.ts <specs>`.
  - O agente não LÊ o `.env`: só aponta para ele.
  - Rode por módulo, sob `flock /home/mmalves/workspace/redesante/sante-sgh-dados/obra/pesado.lock flock
    /tmp/vm-pesado.lock timeout 600 ...`, com a saída resumida num arquivo do scratchpad.
- **T (1º agente):**
  1. Leve os clientes sintéticos (hoje em 19_REL/04_chaves) até a migração atual, pelo caminho oficial da plataforma
     (ache o executor de migrações; não aplique arquivo à mão se houver executor). As migrações são idempotentes.
  2. Rode todos os módulos. Grave em `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s12/testes-banco.tsv` uma linha por arquivo: módulo, arquivo, passou, falhou,
     pulou e a classe da 1ª falha (ambiente, massa, teste errado, defeito do produto).
  3. Corrija primeiro as classes de ambiente e as comuns a muitos arquivos.
- **T2 (continuação):** lê o tsv e corrige os defeitos e as massas por ordem de quantidade, com testes rodados, sem
  afrouxar asserção nem pular caso. Devolve a tabela final por módulo (passou/falhou) e o que ficou.

## BRIEF

Este arquivo é lido pelos agentes; o BRIEF não é colado no prompt.

### Worktree e git

- Trabalhe SÓ no seu worktree: `/home/mmalves/workspace/redesante/sante-sgh-wt/s12-<x>`, branch `s12-<x>`.
- NUNCA toque:
  - em `sante-sgh-wt/rodada-x`, que está montado no serviço do conector;
  - em outros worktrees;
  - na árvore principal `sante-sgh`, que tem alterações de outra sessão;
  - no serviço do conector;
  - no MariaDB fora de SELECT.
- Nunca leia o `.env`. Nunca altere o Firebird.
- Commit só com `git commit --only -m "<RÓTULO>: ..." -- <arquivos>`.
  - A mensagem termina em "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
  - Arquivo novo: `git add` só dele.
  - Nunca push, stash, reset, checkout ou merge.
  - Os links `node_modules` do worktree não entram em commit.

### Testes

Só no host e sem banco.
- **Conector:**
  - `cd <worktree>/conector && PYTHONPATH=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/stub timeout 300 python3 -m unittest testes.<modulo> 2>&1 | tail -15`.
  - Quando tocar o mapa: `python3 -I conector/verificar_mapa.py`.
- **Produto:**
  - `./pnpm --filter @sante/api exec vitest run <arquivos>`;
  - o mesmo para `@sante/web`;
  - `./pnpm --filter <pacote> typecheck`;
  - eslint dos arquivos tocados.
- Teste com banco: escreva, NÃO rode.
- Proibido: ci-sim, suíte inteira, carga, `conector.sh`, `docker run` e o pesado.lock.
- Falso de teste sem controle (por exemplo `_Grava`) precisa dos stubs das travas, como em test_recusas_f3_r3a.
- Migração nova: idempotente, em `db/migracoes/`. Rode `./pnpm implantacao:listas -- --conferir`; se mudar privilégio, rode `./pnpm privilegios:gerar`.

### Consultas

Só agregados: nada de valores de linha no chat, no commit ou em arquivo versionado.
- **Controle:** `docker exec sante-sgh-mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N conector_ctl_ensaio_pc14 -e "<SELECT>"'`.
  - A tabela `pendencia` é enorme: filtre SEMPRE por `tabela_origem` e por `execucao_id` (últimas: 102 e 103).
  - `conector_origem` tem os índices uq(tabela_origem, chave_original) e ix(entidade_destino, id_destino).
- **Destino:** o mesmo comando com o banco `cliente_ensaio_pc14`.
- Nunca imprima a senha. Se uma consulta sua passar de 2 min, faça `KILL QUERY` só nela.
- **Origem:** `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/fbq.sh <<'EOF' ... EOF`.
  - É uma cópia, só leitura (isql).
  - Só contagens e GROUP BY.
  - Listas de chaves vão para um arquivo no scratchpad.

### Regras de produto

As regras do AGENTS.md valem inteiras:
- nomes de negócio;
- nenhum gatilho com regra de negócio;
- nada do SPDATA no modelo;
- importação é continuidade;
- recusa só sai com prova;
- trava nunca afrouxada para passar;
- exclusão só lógica;
- nunca descartar registro assistencial real;
- aviso só se fecha com a causa resolvida.

Mais:
- Dado ausente provado: decisão 72.
- Decisão nova: melhor prática, numa linha "N?" no fim de `docs/obra/decisoes-tomadas.md` do SEU worktree. O orquestrador numera.
- Teste de COMPORTAMENTO: pelo motor no conector, pela porta e pelo serviço no produto.
- Passo novo do motor que lê a origem: prove contra os TIPOS REAIS da cópia e diga na devolução como provou.

### ECONOMIA (regras do BRIEF)

- Meta de 35 ferramentas. Aos 50, faça commit do que está pronto e devolva o que falta; o G6 corta em 60.
- Não refaça a medição que a fatia já traz.
- Leia por trecho, com a saída filtrada. Nada em segundo plano.
- Autoconferência antes do commit: testes do que tocou, eslint e `node_modules/.bin/prettier --check <arquivos tocados>` (a esteira da s11 caiu só nisso).
- Devolva no máximo 10 linhas:
  - "item: medida -> classe -> correção -> arquivo -> prova";
  - os commits (sha curto);
  - as decisões novas;
  - o que ficou;
  - as tabelas que o Sincronizar precisa refazer.

## Revisão adversarial

Vale para as frentes A, B, C e P. O revisor lê só o diff da frente, devolve os achados por gravidade em no máximo 10
linhas e NÃO corrige.
- **O que atacar:**
  - comportamento errado com dado real: tipos da origem, nulos, zero, volume;
  - desempenho e memória nas tabelas de milhões;
  - trava afrouxada;
  - descarte sem prova linha a linha;
  - registro assistencial descartado;
  - aviso fechado sem causa;
  - teste que não prova o comportamento;
  - no produto: contrato de efeito incompleto, gravação fora da porta, exclusão física, falta de checagem de
    permissão.
- Cada achado leva a gravidade (ALTA, MÉDIA ou BAIXA) e arquivo:linha.
- **Correção:** uma volta só, feita pelo construtor da frente no mesmo worktree, só sobre ALTA e MÉDIA.

## Andamento (11/12)
- 09h43 Worktrees s12-a, b, c, p e t na base fa0b2c741. Workflow wf_a859b06a-daa: 5 construtores (T com continuação T2), revisão adversarial de A, B, C e P, uma volta de correção.
- 10h35 Relatório 1: A, C e P construídos e revisados (só A teve MÉDIA, já corrigida); B sem commit. A B foi dividida em B1 (REPACAGD) e B2 (o resto), num 2º workflow.
- 11h31 Esteira VERDE do 9760a2ba2 e push. sinc14: migração 08_CC/99zz_s12b2 ok; o carregador eSocial falhou no driver (worktree sem .env: 'cliente não encontrado') e foi rodado à parte com SGH_ARQUIVO_AMBIENTE: fpas 26, codigo_esocial 08 18. Lote 1 = exec 104.
- 12h03 sinc14 concluído: lote 1 = exec 104, lote 2 = exec 105 (0 recusa crítica aberta).
- 12h25 Medido (painel v9): recusas que pedem ação de **51 para 37** (20 grupos), no destino +14.
  - Fecharam: orçamento particular e item (número com espaço interno), item de honorários do orçamento, ocupação de
    leito 2, agenda cirúrgica HR 1, FPAS/lotação/empregador e histórico, código eSocial, vigência, título a receber,
    movimento bancário, natureza do rendimento isento.
  - **marcacao_horario 4 se repete com o código novo:** a agenda "Agenda não identificada na origem" não é criada no
    banco (0 linhas), embora o `_valores` e o `_tabela` simulados a criem. Sem pendência da agenda no controle: a
    gravação secundária some em silêncio. Causa só aparece com banco.

## Fechamento (11/12 12h30)
- Gasto: 16 agentes em 2 workflows, **13,63 M** (9,67 M + 3,96 M da frente B dividida), mais ~1,5 M do orquestrador =
  **~15,1 M**, contra a estimativa de 15 M e o teto de 19,5 M. Dentro do teto, ~1% acima da estimativa por causa da B.
- Resultado:
  - recusas 51 → 37;
  - testes com banco do produto: os 564 arquivos rodaram pela 1ª vez; 549 inteiros, 15 com falha (2.850 casos passam);
    defeitos reais corrigidos (feriado lido da tabela retirada em escala, plantão e licitação);
  - produto: nome do item no protocolo de prescrição, trilha da ficha do eSocial, limpeza do SADT.
- Lições:
  - defeito que só aparece no banco não vai a agente sem banco (B e B1 gastaram ~2,5 M sem commit);
  - o driver do Sincronizar passa `SGH_ARQUIVO_AMBIENTE` ao carregador de catálogo (o worktree não tem `.env`).
- Próxima rodada:
  1. Marcação de horário (4) com banco: Firebird simulado ou cliente sintético, rodando o motor real nas 4 linhas.
  2. Cauda de 37: segurado da conta 14, beneficiário 4, unidade de prescrição 2, e 15 linhas isoladas.
  3. Testes com banco: os 15 arquivos restantes (8 de defeito ou massa, 6 de ambiente, entre eles o banco de teste do
     login atrasado).
  4. Ensaio do zero.
