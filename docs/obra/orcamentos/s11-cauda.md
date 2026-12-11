# Orçamento: s11-cauda (11/12/2026)

estimativa_M: 13
teto_M: 16.9

Base: medido na s10-fecho, ~1,02 M por agente.
- 5 construtores a ~1,2 M: 6 M.
- 3 revisões (A, B e P) a ~0,6 M: 1,8 M.
- Uma volta de correção por frente revisada: 3 M.
- Orquestrador (integração, esteira, Sincronizar, painel): ~1,5 M.
- Total ≈ 12,3 M, arredondado para 13 M. O teto fica 30% acima. Sem segunda volta.

Objetivo: fechar a cauda de 72 recusas (meta do dono: nenhuma fica, salvo lixo ou redundante provado) e as pontas do
produto, para lançar o **ensaio do zero** na rodada seguinte.
- Base de todas as frentes: 3aa5d46e4 (= origin/main).
- Fatia da cauda (grupos do painel v7, medições da s9 e da s10, sem refazer): `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s11/fatia-cauda.md`.
- Scripts e medições da R2 da s10: `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s11/r2-medicoes/`. A lista de CODSUS da R1 da s10 está em `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s10r1/codsus.txt`.

## Frentes

Cada frente tem um agente, no worktree `sante-sgh-wt/s11-<x>` e na branch `s11-<x>`.

### A: cauda de faturamento, SUS e orçamento (motor e mapa)

Rótulo S11-A, worktree s11-a.
- **equivalencia_sigtap_item 1048 (13):** dois CODSUS ausentes do procedimento_sigtap. A proposta da R1 é pôr TBPROSUS→procedimento_sigtap em `itens_hospital.FONTES` e marcar `itens_hospital=S` em catalogos.tsv, generalizando antes o `sql_gravar`, que hoje tem as colunas fixas do motivo_glosa.
  - Siga a regra 7 do AGENTS.md: catálogo oficial pelo carregador; o código do hospital que falta no oficial entra como item próprio do hospital, ligado.
- **conta_hospitalar_segurado (FCDIAINT):** 1062 (3) e pai_inexistente (11). Três chaves acham a conta por caminhos diferentes (RICONTAS ou FCCTAEXT I/E). Corrija a resolução da conta.
- **lote_tiss_conta pai_pendente (1):** o pai já entrou e o motor não religou.
- **orcamento_particular 1062 (SIORCAME)** e **orcamento_particular_item pai_pendente (SIEXAORC):** provável colisão consigo mesma no Sincronizar.
- **equivalencia_matmed_tuss 1062 (TBREFMEMTUSS):** colisão no destino.
- **modelo_orcamento_item 4025 e FCORLAME:** PROCTO em 2 tabelas de honorários.
- **regra_repasse 4025:** PERC e VALOR > 0 ao mesmo tempo.
- **GECTRVMM / movimento_lote 1048:** o lote está preenchido e não foi achado.

### B: cauda de atendimento, agenda, cirurgia, sangue e PEP (motor e mapa)

Rótulo S11-B, worktree s11-b.
- **ocupacao_leito, RICTRLOC 4025 (3):** a alta está antes do início.
  - Meça quanto antes.
  - Melhor prática: o fim é a alta, e o início vira a alta quando a diferença é de dias e a ocupação seguinte confirma? Ou recusa provada como dado ausente?
  - Decida e registre. Nunca descarte.
- **ocupacao_leito, RICTRLOC 1048 (2):** o REG não existe na internação. É órfão assistencial e nunca pode ser descartado.
- **marcacao_horario, REPACAGD 1048 (4):** agenda de NOME vazio; falta a variante `#N` do agenda_servico inativa.
- **agendamento_cirurgico, CCAGENDA 4025 (3):** horário reservado (2) e sala 0 (1).
- **agenda_escala, RECTRAGE 1048:** hora_fim nula.
- **bolsa_hemocomponente, SHBOLSA:** linha com tudo sentinela. Prove o lixo pela regra R2b, ou trate pela decisão 72 nas colunas que faltarem.
- **situacao_checagem 'l'** ("Salvo").
- **via_de_uso, GETABVIA:** COD vazio. Prova R2b.
- **unidade_prescricao, codigo_colisao_caixa (2):** TBUNIDADEMEDIDA 'm'/'M'.
- **paciente:** endereco_sem_cep_ou_municipio.
- **regra_documento_internacao 1048.**

### C: cauda de financeiro, pessoal e operadora (mapa e catálogos)

Rótulo S11-C, worktree s11-c.
- **Cascata do título a pagar MFCONPAG 27461** (VALOR=0 e PAGO>VALOR): raiz de dado_fiscal_titulo_pagar, compensacao_adiantamento (2) e rateio ck_pai (1). Corrija a raiz.
- **titulo_pagar 4025, titulo_receber 1048** (MFCTAREC: APRES sentinela, decisão 72), **movimento_bancario 1048** (MFLANCTO), **tipo_ajuste_titulo** (MFREFDES TIPO 16, rendimentos isentos) e **parametro 1062** (MFPARAM redundante provado: precisa de mecanismo de linha sem fixar a chave do cliente).
- **Cascata do beneficiário PSBENEFI** pelo CNS repetido: adoção da pessoa pelo CNS. Raiz de beneficiario_plano 1062 e pai_pendente (2), movimento_cadastral_beneficiario e proposta_adesao.
- **Pessoal:**
  - catálogo FPAS vazio no destino: carregador oficial, regra 7;
  - codigo_esocial;
  - lotacao_tributaria;
  - cadastro_empregador e o histórico dele.

### P: pontas do produto

Rótulo S11-P, worktree s11-p.
1. **SADT:** a AtendimentosSadtTela abre a requisição pela rota antiga `/api/sadt/requisicoes`. Passe para o contrato novo (POST /api/sadt/pedidos e orcamentos-exames). Depois retire as 3 operações de `OPERACOES_SADT_PENDENTES` e as rotas antigas, com os testes.
2. **Qualidade:** o marcador `modelo_documento_clinico.gerenciamento_risco` tem de poder ser marcado pela API do cadastro de modelos (`formulario-novo-porta-propria.ts:807`) e pela tela. Hoje o histórico de riscos fica em 503 para todo cliente.
3. **Protocolo de prescrição:** a leitura do componente traz o nome do item, porque hoje a tela mostra "Item id".

### T: testes com banco que nunca rodaram

Rótulo S11-T, worktree s11-t.
- O runner da esteira não tem MariaDB, então os `.int.spec` do produto ficam pulados (`SGH_NUCLEO_SEM_BANCO`).
- Rode, contra o banco de TESTE sintético que a configuração de integração usa (descubra em `packages/testes/vitest.integracao.config.ts` e no `.int.spec`), os 3 testes da s10:
  - `pessoas/esocial/porta-esocial-propria.int.spec.ts`;
  - `pessoas/folha/folha-executor-proprio.int.spec.ts`;
  - `operadora/s10-resposta-prestador.int.spec.ts`.
- Corrija o que falhar no código, nunca afrouxando o teste. Confirme que nenhum caso foi pulado.
- **Exceção ao BRIEF, só nesta frente:** o teste pode gravar no banco de teste sintético da integração. NUNCA em `cliente_ensaio_pc14`, no cliente da ProntoCardio (5310), no controle do conector nem na plataforma de produção.
  - Se o banco de teste não existir, ou se a config apontar para um banco com dado real, pare e devolva isso.
- Depois, liste os outros `.int.spec` do apps/api que nunca rodaram, com uma contagem por módulo, sem rodar.

## BRIEF

Este arquivo é lido pelos agentes; o BRIEF não é colado no prompt.

### Worktree e git

- Trabalhe SÓ no seu worktree: `/home/mmalves/workspace/redesante/sante-sgh-wt/s11-<x>`, branch `s11-<x>`.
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
  - A tabela `pendencia` é enorme: filtre SEMPRE por `tabela_origem` e por `execucao_id` (últimas: 100 e 101).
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
- Devolva no máximo 10 linhas:
  - "item: medida -> classe -> correção -> arquivo -> prova";
  - os commits (sha curto);
  - as decisões novas;
  - o que ficou;
  - as tabelas que o Sincronizar precisa refazer.

## Revisão adversarial

Vale para as frentes V, R1 e Q1. O revisor lê só o diff da frente, devolve os achados por gravidade em no máximo 10 linhas e NÃO corrige.
- **O que atacar:**
  - comportamento errado com dado real: tipos da origem, nulos, zero, volume;
  - desempenho e memória nas tabelas de milhões;
  - trava afrouxada;
  - aviso fechado sem causa;
  - teste que não prova o comportamento;
  - no produto: contrato de efeito incompleto, gravação fora da porta, exclusão física, falta de checagem de permissão.
- Cada achado leva a gravidade (ALTA, MÉDIA ou BAIXA) e arquivo:linha.
- **Correção:** uma volta só, feita pelo construtor da frente no mesmo worktree, só sobre ALTA e MÉDIA.

## Revisão adversarial

Vale para as frentes A, B e P. O revisor lê só o diff da frente, devolve os achados por gravidade em no máximo 10 linhas e NÃO corrige.
- **O que atacar:**
  - comportamento errado com dado real: tipos da origem, nulos, zero, volume;
  - trava afrouxada;
  - descarte sem prova linha a linha;
  - registro assistencial descartado;
  - aviso fechado sem causa;
  - teste que não prova o comportamento;
  - no produto: contrato de efeito incompleto, gravação fora da porta, exclusão física, falta de checagem de permissão, rota antiga retirada com chamador vivo.
- Cada achado leva a gravidade (ALTA, MÉDIA ou BAIXA) e arquivo:linha.
- **Correção:** uma volta só, feita pelo construtor da frente no mesmo worktree, só sobre ALTA e MÉDIA.

## Andamento (11/12)
- 00h42 Worktrees s11-a..s11-t na base 3aa5d46e4. Workflow wf_8b1ff51f-4f7: 5 construtores, revisão adversarial de A, B e P, uma volta de correção.
- 01h16 Workflow fechado: 11 agentes, **10,94 M** medido (~1,0 M por agente). As 3 revisões vieram sem ALTA; as MÉDIAs foram corrigidas (A: teste com banco do SIGTAP e promoção a oficial; B: ponto do colapso fora dos períodos vizinhos; P: marcação de risco como operação própria, com permissão de publicar).
- 01h05 A sessão caiu durante a integração. O commit 863f3a82f já estava feito; refiz os testes do conector (70 OK) e o typecheck da API (0 erros).
- 02h05 A 1ª esteira caiu só no `prettier --check` (2 specs). A correção de7f246f1 deu esteira **VERDE**, com push às 02h36.
  - Lição: a autoconferência do construtor passa a incluir `prettier --check` dos arquivos tocados.
- 02h38 sinc13: migração 07_INT/99zz_s11b (2 s). Lote 1 = exec 102 (20 min); lote 2 = exec 103 (16 min).
- 03h40 Medido (painel v8): recusas que pedem ação de **72 para 51** (31 grupos), no destino +21.
  - Fecharam:
    - SIGTAP do hospital 13;
    - ocupação órfã 2;
    - ocupação com inversão curta 1;
    - checagem "Salvo" 1;
    - cascata do título a pagar 4 (parcela, dado fiscal, adiantamento, rateio);
    - CNS repetido 1.
  - Sobraram, com causa nova:
    - marcação de horário 4: agenda_servico_id continua nulo, porque a agenda "não identificada" não foi criada no Sincronizar só das recusadas;
    - beneficiário: agora contrato_plano_id nulo;
    - ocupação com inversão 2, que a revisão já previa: a ocupação anterior passa da alta.
  - Achado de aviso (não é recusa): REPACAGD tem ~71 mil `pai_ambiguo` no item faturável do procedimento da marcação, para medir.

## Fechamento (11/12 03h45)
- Gasto: 11 agentes, **10,94 M**, mais ~1,5 M do orquestrador = **~12,4 M**, contra a estimativa de 13 M e o teto de 16,9 M. Dentro do orçamento.
- Resultado:
  - recusas 72 → 51;
  - produto: os 15 métodos da recontagem resolvidos (SADT pelo contrato novo, com as rotas antigas retiradas) e a marcação de risco pela tela;
  - os 3 testes com banco da s10 rodaram, 37/37.
- Próxima rodada:
  1. Cauda de 51 recusas, entre elas:
     - segurado da conta 14;
     - item de pedido 16? Conferir no painel v8;
     - marcação 4;
     - agendamento cirúrgico 3;
     - pessoal/FPAS;
     - financeiro restante;
     - o `pai_ambiguo` em massa do item faturável da marcação.
  2. Testes com banco: atualizar as migrações dos clientes sintéticos e rodar os 564 `.int.spec` por módulo.
  3. Nome do item no componente do protocolo.
  4. Ensaio do zero.
