# Orçamento: s10-fecho (10/12/2026)

estimativa_M: 15
teto_M: 19.5

Base: medido na s9-clinico, cerca de 1,0 a 1,14 M por agente.
- 7 construtores a ~1,2 M: 8,4 M.
- 3 revisões adversariais (V, R1 e Q1) a ~0,6 M: 1,8 M.
- Uma volta de correção por frente revisada, já estimada desta vez: 3 × ~1,0 M = 3 M.
- Sincronizar e medição, só do orquestrador: ~1,5 M.
- Total ≈ 14,7 M, arredondado para 15 M. O teto fica 30% acima.

Segunda volta: não entra. O que sobrar vai para a rodada seguinte, com orçamento próprio.

Lição da s9: a cauda de recusas consumiu a meta de ferramentas em medição. Nesta rodada a medição já feita vai pronta na
fatia, e cada agente da cauda corrige **por classe** e não refaz medida.

Objetivo: fechar o que falta antes do **ensaio do zero** (Iniciar Carga de 0 a 100% numa execução) e avançar o produto.
- Ponto de partida: painel v6 com 96 recusas em 41 grupos.
- Base de todas as frentes: cffefd17f (= origin/main).
- Fatia da cauda (grupos, origem e medições da s9): `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s10/fatia-cauda.md`.

## Frentes

Cada frente tem um agente, no worktree `sante-sgh-wt/s10-<x>` e na branch `s10-<x>`, com base em cffefd17f.

### V: infusão (motor)

Rótulo S10-V, worktree s10-v.
1. **827 zeros de velocidade sem velocidade anterior** na PRVELOCINFUSAO → `prescricao_item_velocidade`.
   - Hoje esses zeros ficam gravados como 0.
   - O certo (decisão da A2): só o zero que vem depois de uma velocidade > 0 do mesmo item e da mesma etapa é pausa real e fica 0. O zero que é o primeiro ou o único registro vira "não informada": nulo só no migrado, como na decisão 72, com o aviso agregado da decisão 65.
   - O `#grupo_pausa` atual não cobre esses 827. Meça por quê, com um agregado na cópia da origem: a ordenação, a chave do grupo e o tipo real das colunas.
   - Corrija e prove com um teste de comportamento pelo motor.
2. **Baixas da revisão A2:**
   - `#grupo_pausa` duplicado na memória: uma estrutura só, sem guardar o grupo duas vezes.
   - O diferencial da pausa depende da etapa anterior. Num Sincronizar que relê só a linha mudada, a regra tem de dar o mesmo resultado da carga completa. Prove com um teste.
3. **Teste do X-1 que já falhava na base:** procure `test_j7_memoria_substituicao` ou o teste de memória do X-1 que falha em cffefd17f.
   - Rode só esse módulo.
   - Corrija a causa. Se a causa for o teste, corrija o teste sem afrouxar o limite.

Ao terminar, diga quais tabelas o Sincronizar refaz.

### R1: cauda de recusas, regras de motor

Rótulo S10-R1, worktree s10-r1. Use a fatia da cauda, já medida.
- **ocupacao_leito, RICTRLOC 4025 (4), período invertido.**
  - Regra do motor para este destino: fim = início da próxima ocupação da mesma internação, ou a alta; se não houver nenhuma das duas, fim nulo, que quer dizer "vigente".
  - O aviso fica aberto e verdadeiro.
  - Não use o `periodo_invertido` genérico: ele só vale para colunas `*fim_em`.
- **ocupacao_leito, RICTRLOC 1048 (2).** O REG não existe na internação. É órfão assistencial: entra ligado a uma internação "não localizada na origem", pelo padrão de órfão que o motor já tiver, ou fica como recusa provada de dado ausente, com decisão registrada. Nunca descartar.
- **bloqueio_agenda, AGDIASINDISP 4025 (1).** Conversor "hora final 00:00 com a mesma data = fim do dia", que dá dia inteiro indisponível. Teste.
- **marcacao_horario, REPACAGD 1048 (4).** Agenda sem nome: veja a medição da fatia e corrija pela melhor prática.
- **pedido_compra_item pai_ambiguo (16).** A GELANPED não é única por (OQUE, ANO, DOC, SEQ). Nas 16 linhas o ITEM é o mesmo. Regra de desempate determinística e documentada (por exemplo, o item igual e a menor chave, com aviso), ou uma chave composta melhor. Teste.
- **agendamento_cirurgico, CCAGENDA 4025 (3).**
  - HR (2): horário reservado.
  - ck_sala (1): sala 0, sem situação.
  - Para as duas: melhor prática, com decisão registrada.
- **conta_hospitalar_segurado** 1062 (3) e pai_inexistente (11): FCDIAINT, com 3 chaves que acham a conta por caminhos diferentes. Corrija a resolução da conta.
- **equivalencia_sigtap_item, FCCTRLANCIHA 1048 (13).** Dois CODSUS fora da competência: confira no destino e corrija.

### R2: cauda de recusas, decisões por classe

Rótulo S10-R2, worktree s10-r2. É o resto dos grupos de 1 a 6 linhas da fatia.
- Primeiro, um script em lote mede o que a fatia ainda não mediu: uma consulta por grupo, com saída no scratchpad do worktree. Reaproveite `s9e/medir.sh` e `gera_origem*.py`, que estão na pasta s9e do scratchpad do orquestrador.
- Depois, corrija **por classe**:
  - campo obrigatório vazio de registro real → decisão 72 (nulo só no migrado, com a coluna marcada e uma migração idempotente);
  - código sentinela ou duplicata provada linha a linha → `descartada_redundante` ou `descartada_lixo`, com a prova (regra R2b);
  - 1062 repetido → casar com o existente ou usar uma chave melhor;
  - pai_pendente → conferir se o pai já entrou e o motor não religou.
- Grupos:
  - rateio_lancamento 4025 (6);
  - regra_repasse 4025 (1): PERC e VALOR > 0;
  - modelo_orcamento 1048 e modelo_orcamento_item 4025;
  - orcamento_particular 1062 e orcamento_particular_item pai_pendente;
  - equivalencia_matmed_tuss 1062;
  - lote_tiss_conta pai_pendente;
  - unidade_prescricao codigo_colisao_caixa (2);
  - beneficiario_plano pai_pendente (2) e 1062 (1);
  - movimento_cadastral_beneficiario;
  - proposta_adesao;
  - codigo_esocial, lotacao_tributaria, cadastro_empregador e o histórico dele;
  - movimento_lote 1048;
  - via_de_uso;
  - titulo_pagar 4025, titulo_receber, movimento_bancario, compensacao_adiantamento (2), parametro 1062, tipo_ajuste_titulo e dado_fiscal_titulo_pagar;
  - situacao_checagem valor_fora_do_dominio;
  - agenda_escala;
  - paciente endereco_sem_cep_ou_municipio;
  - regra_documento_internacao;
  - bolsa_hemocomponente: registro assistencial, nunca descartar.
- Ao terminar, devolva:
  - a tabela "grupo → classe → correção";
  - o que o Sincronizar refaz (tabela de origem e se precisa de `CONECTOR_REPROCESSAR_RECUSADAS=1`);
  - o SQL de reparo, gerado por script e não executado.

### P: tela do protocolo de prescrição (produto)

Rótulo S10-P, worktree s10-p.
- A `PadroesPrescricaoTela.vue` mostra e edita:
  - componentes da solução, com o item;
  - velocidades por etapa;
  - escala de glicemia;
  - condições "se necessário";
  - tipo de infusão, kit e volume total com a unidade.
- O `api-padroes-prescricao.ts` envia esses campos no salvar.
- A API já grava e lê tudo isso (commit 3c9c712f7: `gravarProtocolo` e `acertarDetalhesDoItemProtocolo`). Leia o contrato dela, não refaça.
- Testes: vitest da tela e do cliente da API, typecheck filtrado e eslint dos arquivos tocados.

### Q1: métodos pendentes de pessoas (produto)

Rótulo S10-Q1, worktree s10-q1.
- Obrigações da folha (6 métodos com `sem(...)`): obrigacoesEmVigorComTrava, obrigacaoComTrava, incluirObrigacao, substituirObrigacao, registrarEntregaObrigacao, cancelarObrigacao.
- Ficha do eSocial do vínculo: gravarFicha, em `pessoas/esocial/porta-esocial-propria.ts:688`.
- Cada método ganha o adaptador no banco próprio, gravando pela porta própria, com contrato de efeito e teste. Se faltar tabela, a migração é idempotente.
- Use a recontagem `docs/obra/recontagem-produto-10-12.md`, tabela 1, que traz os arquivos e as linhas.

### Q2: SADT (produto)

Rótulo S10-Q2, worktree s10-q2.
- `OPERACOES_SADT_PENDENTES` em `sadt/operacoes.ts:45-50`: lancarExame, criarOrcamento, registrarVisualizacaoPortal e abrirRequisicao.
- Adaptador no banco próprio, com contrato de efeito e teste.

### Q3: PEP, qualidade e operadora (produto)

Rótulo S10-Q3, worktree s10-q3.
- Prescrição: ficha de antimicrobiano (registrarFicha) e regra de alerta (gravarRegra), em `pep/prescricao-propria-gravacao.ts:1352,1357`.
- Qualidade: historicoRiscos, em `qualidade/porta-propria-complemento-c.ts:277`.
- Operadora: responderInteracaoPrestador, em `operadora/atendimento-porta-propria.ts:953`. O anexo vai pela porta de armazenamento de arquivos, nunca S3.
- Adaptador no banco próprio, com contrato de efeito e teste.

## BRIEF

Este arquivo é lido pelos agentes; o BRIEF não é colado no prompt.

### Worktree e git

- Trabalhe SÓ no seu worktree: `/home/mmalves/workspace/redesante/sante-sgh-wt/s10-<x>`, branch `s10-<x>`.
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
  - A tabela `pendencia` é enorme: filtre SEMPRE por `tabela_origem` e por `execucao_id` (últimas: 96 a 99).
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

## Andamento (10/12)
- 19h32 Worktrees s10-v..s10-q3 na base cffefd17f. Workflow wf_e3eb3eb7-d73: 7 construtores, revisão adversarial de V, R1 e Q1, uma volta de correção.
- 20h00 Workflow fechado: 13 agentes, **13,29 M** medido (~1,02 M por agente). Commits: V 869d727f6 + VC 71ce70962; R1 f32481be0, 28c5bbcab + R1C bc2db4d8b; R2 b00684c81; P 664eb406b; Q1 2f2f9716f + Q1C 1c923dc08; Q2 687e95f6d; Q3 1e42ba1e0. As 3 revisões vieram sem ALTA; as MÉDIAs foram corrigidas na volta única.
- 20h20 Integração fd7f23d3b (decisões 172 a 181). A esteira caiu só no api:typecheck: 2 erros de tipo da S10-Q3 no tsconfig.login. Correção 178262335, esteira **VERDE** e push.
- 21h04 sinc12: rodada-x em 178262335, 5 migrações (todas em ~1 s) e os privilégios. Lote 1 (PRVELOCINFUSAO) = exec 100, 14 min. Lote 2 (RICTRLOC, AGDIASINDISP, GEDESPDS, MFLANGSI, FCORCPAD, SHBOLSA, RECTRAGE) = exec 101, 14 min.
- 21h40 Medido no ensaio:
  - velocidades de infusão: as **827 antigas excluídas** (exclusão lógica), 27 zeros vivos (só as pausas reais);
  - recusas resolvidas: 24, a saber:
    - bloqueio de agenda 1;
    - item do pedido de compra 16;
    - modelo de orçamento 1;
    - rateio com valor zero 5, descartado como lixo provado;
    - ocupação de leito 1.
  - Continuam abertas com causa nova:
    - RICTRLOC 4025, 3 linhas: a alta está antes do início, e a recusa foi mantida de propósito pela R1C;
    - RECTRAGE: hora_fim nula, não é só reprocessar como a R2 supôs;
    - SHBOLSA: agora para em grupo_sanguineo_id. A linha tem todas as datas sentinela e volume 2, então é candidata a lixo provado.
- 21h55 Painel republicado (versão 7): recusas que pedem ação de **96 para 72** (38 grupos); no destino +19; fora com prova +5.

## Fechamento (10/12 21h55)
- Gasto: 13 agentes, **13,29 M** medido, mais ~1,5 M do orquestrador (integração, esteira, Sincronizar, painel) = **~14,8 M**, contra a estimativa de 15 M e o teto de 19,5 M. Dentro do orçamento.
  - Mudanças que funcionaram: a medição pronta na fatia, a segunda volta fora do orçamento e a cauda dividida por classe.
- Resultado medido:
  - Infusão: as 827 velocidades antigas excluídas; só as 27 pausas reais ficam como 0.
  - Recusas de 96 para 72.
  - Tela do protocolo de prescrição completa.
  - 13 dos 15 métodos do produto resolvidos. O SADT tem 3 com substituto no contrato novo; a tela de atendimentos ainda usa a rota antiga.
  - Corte de memória: a checagem e mais 60 tabelas entram nele (decisão 173). Falta medir no ensaio do zero.
- Próxima rodada:
  1. Cauda de 72 recusas: as medições estão em `s10/res.txt` do scratchpad e no relato da R2. Os grupos:
     - segurado da conta 14;
     - SIGTAP 13: carregar a TBPROSUS no espelho do hospital;
     - marcação de horário 4;
     - ocupação com alta antes do início 3;
     - agendamento cirúrgico 3;
     - cascatas do título MFCONPAG 27461 e do beneficiário pelo CNS;
     - catálogo FPAS vazio;
     - bolsa sentinela;
     - escala sem hora final.
  2. Produto:
     - marcar o modelo de gerenciamento de risco pela tela e pela API;
     - a tela de atendimentos do SADT no contrato novo;
     - rodar os int.spec da ficha do eSocial e da resposta do prestador.
  3. Ensaio do zero.
