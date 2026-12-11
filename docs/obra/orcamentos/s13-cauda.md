# Orçamento: s13-cauda (11/12/2026)

estimativa_M: 14
teto_M: 18.2

Base: medido na s12-cauda, ~0,85 M por agente (16 agentes, 13,63 M).
- 5 construtores a ~1,2 M: 6 M.
- 4 revisões (M, A, B e C) a ~0,6 M: 2,4 M.
- Uma volta de correção por frente revisada: até 3,2 M.
- Orquestrador (integração, esteira, Sincronizar, painel): ~1,5 M.
- Total ≈ 13,1 M, arredondado para 14 M. O teto fica 30% acima. Sem segunda volta.

Objetivo: fechar a cauda de 37 recusas (meta do dono: nenhuma fica, salvo lixo ou redundante provado) e os 15 arquivos
de teste com banco que ainda falham, para lançar o **ensaio do zero** na rodada seguinte.
- Base de todas as frentes: 58536bc8a (= origin/main).
- Fatia (37 linhas em 20 grupos do painel v9, a medição do orquestrador na exec 104 e os relatos da s12, sem refazer):
  `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s13/fatia-cauda.md`.
- Lição da s12: defeito que só aparece no banco não se acha com simulação. Por isso a frente M tem banco próprio.

## Frentes

Cada frente tem um agente, no worktree `sante-sgh-wt/s13-<x>` e na branch `s13-<x>`.

### M: marcação de horário com banco (motor)

Rótulo S13-M, worktree s13-m.
- **marcacao_horario REPACAGD 1048 (4):** a agenda "Agenda não identificada na origem" não é criada no banco real, e
  nenhuma pendência dela fica no controle. A simulação (`_valores`, `_tabela` com gravação falsa) cria a agenda. A
  S12-B1 refutou a gravação adiada (`_adiavel` dá False, por `adotar_ativo`) e o código velho no worker.
- **Exceção ao BRIEF, só nesta frente:** pode criar e apagar bancos com o prefixo `s13m_` no MariaDB e gravar neles.
  - Monte uma cópia mínima: `CREATE TABLE s13m_dest.x LIKE cliente_ensaio_pc14.x` para as tabelas que a REPACAGD
    toca, com as linhas de referência que o motor lê; o mesmo para o controle (`s13m_ctl`), com o `conector_origem`
    e a `pendencia` só das 4 chaves e dos pais delas.
  - Rode o motor REAL (a mesma classe e o mesmo plano do serviço, conexão real) só nas 4 chaves, lendo a cópia
    somente leitura do Firebird.
  - NUNCA grave em `cliente_ensaio_pc14`, no controle `conector_ctl_ensaio_pc14`, no cliente 5310 nem na plataforma.
    Nada de dado de pessoa no chat ou no commit: só contagens e nomes de coluna.
  - Apague os bancos `s13m_` ao terminar.
  - O motor real precisa do driver do Firebird e do MariaDB, que o host não tem (no host só há os stubs). Pode rodar um
    script SEU no contêiner da imagem do conector, montando o worktree só leitura, nas mesmas redes que
    `conector/conector.sh` usa (leia o script para copiar a montagem de rede e de senha, sem imprimir valores), com
    `docker run --rm`. Proibido: `conector.sh servico`, parar ou recriar o serviço do conector, e qualquer contêiner
    que não seja descartável.
- Ache a causa, corrija no motor com teste que falha antes (pelo motor; teste com banco escrito, se precisar) e diga
  na devolução como provou.
- Se sobrar fôlego: os ~71 mil `pai_ambiguo` do item faturável da marcação (aviso, não recusa).

### A: faturamento e estoque (motor e mapa)

Rótulo S13-A, worktree s13-a.
- **conta_hospitalar_segurado (FCDIAINT): 14** (pai_inexistente 11 e 1062 3). As 3 referências concorrentes
  (RICONTAS e FCCTAEXT I/E) estão em L8-06.tsv:92. Meça de quem é a chave no destino e corrija a resolução da conta.
- **lote_tiss_conta pai_pendente (1):** a conta FCCTAEXT 73467 já tem destino; o pai entrou e o motor não religou.
- **equivalencia_matmed_tuss 1062 (TBREFMEMTUSS):** meça quem tem a chave no destino.
- **movimento_lote 1048 (GECTRVMM):** o lote está preenchido e não foi achado.
- **regra_repasse 4025:** PERC e VALOR > 0 ao mesmo tempo (CHECK em 12_FAT/06_tabelas.sql:334). Meça o uso na origem
  e decida pela prática de mercado; nunca afrouxe o CHECK sem a decisão registrada.

### B: atendimento, PEP, cirurgia e sangue (motor e mapa)

Rótulo S13-B, worktree s13-b.
- **unidade_prescricao codigo_colisao_caixa (2):** na origem 'M' é Metro e 'm' é Mês, os dois com o símbolo 'm';
  a colisão está no secundário unidade_medida.codigo (SIGLA_API). Proposta da S12-B2: o Mês não adota nem cria a
  unidade de dose, com aviso. Decida e registre.
- **agendamento_cirurgico CCAGENDA 4025 (1):** reserva de sala sem paciente; o destino certo é
  bloqueio_sala_cirurgica, e falta o mecanismo de principal condicional por valor.
- **agenda_escala RECTRAGE 1048** (hora_fim), **via_de_uso GETABVIA** (COD vazio; `redundante_gemea` só vale na
  referência), **bolsa_hemocomponente SHBOLSA**, **paciente endereco_sem_cep_ou_municipio** e
  **regra_documento_internacao 1048**.

### C: operadora e financeiro (mapa e motor)

Rótulo S13-C, worktree s13-c.
- **Operadora:** beneficiario_plano 1048 (contrato_plano_id nulo, depois do `nulo_na_colisao` da S11-C), pai_pendente
  (2), movimento_cadastral_beneficiario, proposta_adesao e PSVENDAS plano_comercializado_id 1048.
- **Financeiro:** compensacao_adiantamento MFPAGADF adiantamento_id 1048; parametro MFPARAM 1062 (redundante provado:
  falta o mecanismo de linha sem fixar a chave do cliente).

### T: testes com banco que ainda falham (15 arquivos)

Rótulo S13-T, worktree s13-t.
- A lista e as classes estão em `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s12/testes-banco.tsv` e no relato da S12-T2, na fatia.
- **Exceção ao BRIEF, só nesta frente:** pode gravar nos bancos de teste sintéticos `cliente_f22_o1` a
  `cliente_f22_o5` e `cliente_teste_login` (migrações e `carregar_acoes`), e rodar os `.int.spec`. NUNCA em
  `cliente_ensaio_pc14`, no cliente da ProntoCardio (5310), no controle do conector nem na plataforma de produção.
- Comando: `SGH_ARQUIVO_AMBIENTE=/home/mmalves/workspace/redesante/sante-sgh/.env
  ARQUIVOS_RAIZ=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/arquivos-s13t ./pnpm exec vitest run --config apps/api/vitest.integracao.config.ts <specs>`, sob
  `flock /home/mmalves/workspace/redesante/sante-sgh-dados/obra/pesado.lock flock /tmp/vm-pesado.lock timeout 600`.
  O agente não LÊ o `.env`: só aponta para ele.
- Corrija os 8 de defeito ou massa e os de ambiente que estiverem ao alcance (banco do login, Valkey, porta de
  arquivos dos catálogos, onboarding), sem afrouxar asserção nem pular caso. Ao fim, rode os 564 de novo e devolva a
  tabela final por módulo.

## BRIEF

Este arquivo é lido pelos agentes; o BRIEF não é colado no prompt.

### Worktree e git

- Trabalhe SÓ no seu worktree: `/home/mmalves/workspace/redesante/sante-sgh-wt/s13-<x>`, branch `s13-<x>`.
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
  - A tabela `pendencia` é enorme: filtre SEMPRE por `tabela_origem` e por `execucao_id` (últimas: 104 e 105).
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

Vale para as frentes M, A, B e C (a M só se tiver commit). O revisor lê só o diff da frente, devolve os achados por gravidade em no máximo 10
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
- 17h47 Worktrees s13-m, a, b, c e t na base 58536bc8a. Workflow wf_b07f9223-142: 5 construtores, revisão adversarial de M, A, B e C, uma volta de correção.
- 19h34 1ª esteira do 6b1ad4e0e caiu só na checagem de escrita fora do repositório (~/.npm/_logs de outro projeto da VM mudou no meio); 2ª VERDE, push. sinc15 lançado.
- 20h00 sinc15 concluído: lote 1 = exec 106, lote 2 = exec 107.
- 20h25 Medido (painel v10): recusas que pedem ação de **37 para 16** (13 grupos), no destino +16.
  - Fecharam:
    - marcação de horário 4 (a agenda "Agenda não identificada na origem" agora existe);
    - unidade de prescrição m/M 2;
    - segurado da conta 10 (11 ligações presumidas com o aviso médio `conta_de_outra_competencia`);
    - beneficiário e a cascata da operadora 5.
  - Segurado da conta: sobram 4 linhas 1062, o caso que a revisão (BAIXA 3) previu. O formulário presumido de outra
    competência recebe o número 1 e colide com o segurado 1 que já existe na conta ligada.

## Fechamento (11/12 20h30)
- Gasto: 11 agentes (5 construtores, 4 revisores, 2 corretores), **8,47 M**, mais ~1,3 M do orquestrador = **~9,8 M**,
  contra a estimativa de 14 M e o teto de 18,2 M.
- Resultado:
  - recusas 37 → 16;
  - marcação de horário: o texto do Firebird chega em bytes e a regra do nome vazio só via `str`;
  - testes com banco: 8 dos 15 arquivos corrigidos, com 4 defeitos reais do produto (listagem de notas do estoque,
    teto da terminologia de enfermagem, unificação de pacientes, espaço do cache de configuração).
- Achados:
  - a esteira caiu uma vez na checagem "nada escrito fora do repositório" por logs do npm de outro projeto da VM. A 2ª
    deu VERDE. Se repetir, corrigir a checagem;
  - outros testes de vazio só para `str` no motor (carga_mapa.py ~5479, ~5892, ~5949), a conferir.
- Próxima rodada:
  1. Cauda de 16: segurado da conta 4 (número pela conta ligada), lote TISS (diferencial que pula a recusada como
     igual), lote de estoque, equivalência TUSS, regra de repasse, adiantamento, parâmetro, via de uso, reserva de
     sala sem paciente, escala, bolsa, endereço, documento da internação.
  2. Os 7 arquivos de teste com banco que faltam.
  3. Os testes de vazio em bytes.
  4. Ensaio do zero.
