# Orçamento: s14-cauda (12/12/2026)

estimativa_M: 16
teto_M: 20.8

Base: medido na s13-cauda, ~0,77 M por agente (11 agentes, 8,47 M), e na s12, ~0,85 M.
- 7 construtores a ~1,1 M: 7,7 M.
- 6 revisões (todas menos a T) a ~0,55 M: 3,3 M.
- Volta de correção em cerca de metade das frentes: ~2,5 M.
- Orquestrador (integração, esteira, Sincronizar, painel): ~1,5 M.
- Total ≈ 15 M, arredondado para 16 M. O teto fica 30% acima. Sem segunda volta.

Objetivo: fechar a cauda de 16 recusas (meta do dono: nenhuma fica, salvo lixo ou redundante provado), os 7 arquivos de
teste com banco que ainda falham e os testes de vazio em bytes do motor, e lançar o **ensaio do zero** em seguida
(o dono mandou seguir até ele sem parar, 12/12).
- Base de todas as frentes: a0bf4dd2a (= origin/main).
- Fatia (16 linhas em 13 grupos do painel v10 e os relatos da s13, sem refazer):
  `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s14/fatia-cauda.md`.
- Lição da s12 e s13: a frente de um item difícil fica com no máximo 2 itens. Frente com 5 itens fechou só 1.

## Frentes

Cada frente tem um agente, no worktree `sante-sgh-wt/s14-<x>` e na branch `s14-<x>`.

### A1: segurado da conta e lote TISS (mapa e motor)

Rótulo S14-A1, worktree s14-a1.
- **conta_hospitalar_segurado FCDIAINT 1062 (4):** o formulário ligado à conta de outra competência (aviso
  `conta_de_outra_competencia`) recebe o número 1, e a conta ligada já tem o segurado 1. O número tem de seguir a
  conta LIGADA (o próximo livre nela, ou o critério do FCDIAEXT da competência da conta), nunca descartar. Feche também
  os BAIXA da S13-RA que tocam o mesmo trecho: complemento de conta_hospitalar.id sem `presumida` (L8-06.tsv:111-113) e
  teste do código repetido em várias competências (deve dar pai_ambiguo, nunca a primeira conta).
- **lote_tiss_conta pai_pendente (1, FCCTAEXT_FCTISSLOTEPROT 73467|15965):** hipótese medida pela S13-A: o diferencial
  pula a linha recusada com hash igual (`puladas_iguais`, carga_mapa.py ~6770-6799) e não a retenta quando o pai entra.
  Confirme pelo motor; a correção é retentar a linha cuja recusa é `pai_pendente` (ou qualquer recusa aberta), sem
  reler o que já gravou. Teste pelo motor.

### A2: equivalência TUSS, lote de estoque e regra de repasse (mapa)

Rótulo S14-A2, worktree s14-a2.
- **equivalencia_matmed_tuss TBREFMEMTUSS 1062 (1):** meça quem tem a chave no destino (outra linha da origem ou
  outra tabela) e classifique: redundante provado, ou variante que precisa de outra chave de negócio.
- **movimento_lote GECTRVMM 1048 (1):** o lote está preenchido e não foi achado. Meça o lote na origem e no destino.
- **regra_repasse 4025 (1):** PERC e VALOR > 0 ao mesmo tempo (CHECK em 12_FAT/06_tabelas.sql:334). Meça o uso na
  origem e decida pela prática de mercado (decisão N?); nunca afrouxe o CHECK sem a decisão registrada.

### B1: reserva de sala sem paciente e via de uso (motor e mapa)

Rótulo S14-B1, worktree s14-b1.
- **agendamento_cirurgico CCAGENDA 4025 (1):** reserva de sala sem paciente. O destino certo é
  `bloqueio_sala_cirurgica`. Falta o mecanismo de principal condicional por valor: a linha vai a um destino ou a outro
  conforme um teste declarado no mapa. Construa o mecanismo de forma geral (declarado no mapa, com teste pelo motor e
  pelo `verificar_mapa`), ou, se o motor já tiver um equivalente (`destino_se`), use-o. O registro assistencial não se
  descarta.
- **via_de_uso GETABVIA 1048 (1):** inativa sem COD, com gêmea de mesma descrição também inativa. Proposta da S13-B:
  adotar a gêmea de mesma descrição mesmo inativa (redundante provado pela descrição). Decida e registre.

### B2: escala, sangue, endereço e documento da internação (mapa)

Rótulo S14-B2, worktree s14-b2.
- **agenda_escala RECTRAGE 1048 (1)** (hora_fim), **bolsa_hemocomponente SHBOLSA 1048 (1)**, **paciente
  endereco_sem_cep_ou_municipio (1)** e **regra_documento_internacao 1048 (1)**. Meça cada um (as pendências estão nas
  execs 59 e 101) e feche pela classe certa: dado ausente provado (decisão 72), lixo provado, ou correção do mapa.
  O paciente nunca é descartado: endereço incompleto não recusa o cadastro do paciente se a prática permitir gravar o
  endereço parcial com aviso.

### C: financeiro (motor e mapa)

Rótulo S14-C, worktree s14-c.
- **compensacao_adiantamento MFPAGADF 1048 (1):** aponta para o adiantamento 3732, que não existe; a parcela 52236 está
  paga (PAGO >= VLR_UTIL) e a baixa dela está no destino. Proposta da S13-C: `pai_inexistente_redundante` com prova
  pela comparação PAGO >= VLR_UTIL na encadeada; falta no motor a condição de comparação entre colunas. Construa de
  forma geral, com teste pelo motor.
- **parametro MFPARAM 1062 (1):** o uq_parametro_valor_escopo_vigencia colide no desdobramento NMESES/QTDE_DIA_VENC.
  Falta o mecanismo "redundante pelo valor já existente" (a linha que chegaria igual ao que já está no destino fecha
  como redundante), sem fixar a chave do cliente.
- BAIXA 3 da S13-RC: teste do ramo novo das encadeadas paradas no 0 com `pai_inexistente_lixo` para TBESPPRO PROCTO
  (L5-04.tsv:130) e SIREFCON CODAMB (L8-02.tsv:113); se o ramo descartar sem prova nesses casos, restrinja-o.

### V: testes de vazio em bytes e achados BAIXA do motor

Rótulo S14-V, worktree s14-v.
- O leitor do Firebird entrega texto como bytes (CAST OCTETS). A s13 corrigiu `?vazio=ausente` (carga_mapa.py:1901).
  Confira TODO teste de vazio, sentinela e comparação de texto do motor que pode receber valor cru (pelo menos
  ~5479, ~5892 e ~5949; use grep por `isinstance(.*str)`, `== ""`, `.strip()`), meça pelo plano real qual recebe bytes
  e corrija com teste pelo motor usando os tipos do colunas.tsv. Diga na devolução a lista dos pontos e a classe de
  cada um (corrigido, seguro por decodificar antes, não recebe bytes).
- BAIXA da S13-RB: limitar a checagem de `_colide_sec` aos secundários (carga_mapa.py ~3970), com teste.
- Confirme na base a0bf4dd2a o erro de test_cpe_c4_resultado.ContaRefeitaSemAtendimento (`_PelaGravacao` sem `ctl`) e
  corrija o FALSO do teste (stub das travas, como em test_recusas_f3_r3a), sem afrouxar asserção.

### T: testes com banco que ainda falham (7 arquivos)

Rótulo S14-T, worktree s14-t.
- Os 7 (relato da S13-T na fatia): cadastro/acesso-restrito, tiss/apresentacao, config/dominios-propria (consulta
  "uso pelo domínio" > 15 s: defeito de desempenho do produto, corrigir a consulta), catalogos/porta-propria,
  precos/agenda-preco (cliente `adr9_api`), sessao/recusa-senha (`criar_cliente` sai 3) e plataforma-onboarding.
- **Exceção ao BRIEF, só nesta frente:** pode gravar nos bancos de teste sintéticos `cliente_f22_o1` a
  `cliente_f22_o5`, `cliente_teste_login` e nos que a própria spec cria e apaga (como `adr9_api`), e rodar os
  `.int.spec`. NUNCA em `cliente_ensaio_pc14`, no cliente da ProntoCardio (5310), no controle do conector nem na
  plataforma de produção.
- Comando: `SGH_ARQUIVO_AMBIENTE=/home/mmalves/workspace/redesante/sante-sgh/.env
  ARQUIVOS_RAIZ=/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/arquivos-s14t ./pnpm exec vitest run --config apps/api/vitest.integracao.config.ts <specs>`, sob
  `flock /home/mmalves/workspace/redesante/sante-sgh-dados/obra/pesado.lock flock /tmp/vm-pesado.lock timeout 600`.
  O agente não LÊ o `.env`: só aponta para ele.
- Corrija sem afrouxar asserção nem pular caso. Registre em N? a decisão da unificação de pacientes que a S13-T tomou e
  não registrou. Ao fim, rode os 7 de novo e devolva a tabela final.

## BRIEF

Este arquivo é lido pelos agentes; o BRIEF não é colado no prompt.

### Worktree e git

- Trabalhe SÓ no seu worktree: `/home/mmalves/workspace/redesante/sante-sgh-wt/s14-<x>`, branch `s14-<x>`.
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
  - A tabela `pendencia` é enorme: filtre SEMPRE por `tabela_origem` e por `execucao_id` (últimas: 106 e 107).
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

## Revisão adversarial

Vale para as frentes A1, A2, B1, B2, C e V (só se tiver commit). O revisor lê só o diff da frente, devolve os achados
por gravidade em no máximo 10 linhas e NÃO corrige.
- **O que atacar:**
  - comportamento errado com dado real: tipos da origem (texto em bytes), nulos, zero, volume;
  - desempenho e memória nas tabelas de milhões;
  - trava afrouxada;
  - descarte sem prova linha a linha;
  - registro assistencial descartado;
  - aviso fechado sem causa;
  - teste que não prova o comportamento;
  - mecanismo novo do motor que muda o resultado de outras tabelas sem teste delas.
- Cada achado leva a gravidade (ALTA, MÉDIA ou BAIXA) e arquivo:linha.
- **Correção:** uma volta só, feita pelo construtor da frente no mesmo worktree, só sobre ALTA e MÉDIA.

## Andamento (12/12)
- 02h27 1ª leva concluída em 39 min: 15 agentes, **14,09 M**. Fecharam 14 das 16 recusas (falta a regra do documento da
  internação: `redundante_gemea` só vê a gêmea lida antes). A frente T achou defeito crítico para o ensaio do zero:
  `criar_cliente` caía num banco novo (FK para tabela ainda não criada, 06_PEP/99zw_j2b) e foi corrigido.
- 02h50 Integração a95e46ad9 (decisões 206 a 214). ci-sim lançado.

## Frentes da 2ª leva (base a95e46ad9, mesmo BRIEF; worktrees s14-r, s14-t2a e s14-t2b)

Orçamento da 2ª leva: 3 construtores e 1 revisão, ~4 M, dentro do teto (14,1 + 1 + 4 ≈ 19 M).

### R: gêmea gravada depois (motor)

Rótulo S14-R, worktree s14-r.
- **regra_documento_internacao RICONFIC 1048 (1):** relato da S14-B2 na fatia
  (`/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s14/fatia-2.md`).
  O `_gemea_gravada` do `redundante_gemea` só vê a gêmea lida ANTES na mesma passada. Construa a 2ª fase: as linhas
  recusadas por falta de gêmea são reavaliadas no fim da tabela (ou a prova consulta o destino/conector_origem da gêmea
  pela chave), sem reler a tabela e sem memória proporcional ao volume. Teste pelo motor com a gêmea depois.

### T2a e T2b: testes com banco que sobraram (mesma exceção da frente T)

- **T2a** (rótulo S14-T2a, worktree s14-t2a): cadastro/acesso-restrito-proprio (`id1` nulo), tiss/apresentacao-propria
  (montador dá erro-interno) e config/dominios-propria (consulta "uso pelo domínio" leva 15 s: corrigir a consulta do
  PRODUTO, com índice ou forma da consulta; não aumentar o tempo do teste).
- **T2b** (rótulo S14-T2b, worktree s14-t2b): catalogos/porta-propria (a spec não passa núcleo nem cliente ao `criarApp`)
  e plataforma-onboarding ("O serviço do conector não respondeu" em ponte-script.ts:50; registrar o stderr do execFile
  para achar a causa; o `conector.sh listar` à mão responde). Proibido mexer no serviço do conector de dev.
- ARQUIVOS_RAIZ: `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/arquivos-s14t2a` e `...-s14t2b`.
- 03h29 sinc16 (exec 108, base c84ea986c) caiu na GECTRVMM (movimento_lote): `GravadorFalhou ... IndexError (carga_mapa.py:5610)`.
  Leitura do orquestrador: com `_adiar_linha`, uma consulta pelo `_c()` no meio do `fazer()` chama `_esvaziar`, que leva
  também a linha ainda em montagem; o `_fila[-1]` seguinte (`_inserir`/`_registrar`, ~5589/5596) dá IndexError e o
  `except` do `_linha_adiada` repete no `pop`. Ainda: a GECTRVMM regravou ~100 mil linhas no Sincronizar (a coluna nova
  da S14-A2 muda o plano de todas). Queda é defeito: frente F abaixo. O teto vai passar um pouco (~21 M contra 20,8 M):
  causa = defeito do motor não previsto; otimização = uma frente só, com revisão, sem nova leva.

### F: queda do Sincronizar na GECTRVMM (motor, com banco descartável)

Rótulo S14-F, worktree s14-f, base c84ea986c.
- Log: `/home/mmalves/workspace/redesante/sante-sgh-dados/conector-logs/ensaio_pc14/execucao-108.log` (65 linhas, pilha no fim).
- Ache QUEM chama o `_c()` (ou outro esvaziamento) durante o `fazer()` de uma linha adiada na GECTRVMM, e por que só
  agora (mudança da S14-A2 em L7-05.tsv:191, `somar_na_adocao`, ou da S14-A1 `_retentar`). Corrija na causa: o
  esvaziamento no meio da linha nunca leva a linha em montagem, e a consulta continua vendo o que precisa ver (as linhas
  anteriores gravadas). Teste pelo motor que FALHA antes (o `_tabela` real com `_adiar_linha` e a consulta no meio).
- Confira também se a regravação das ~100 mil linhas de movimento_lote no Sincronizar com `somar_na_adocao` pode SOMAR
  de novo a quantidade já gravada (dobrar o saldo do lote). Se puder, é defeito ALTA: corrija e teste.
- **Exceção ao BRIEF (como a S13-M):** pode criar e apagar bancos com prefixo `s14f_` e rodar um script SEU no contêiner da
  imagem do conector com `docker run --rm` (copie montagem e redes de `conector/conector.sh`, sem imprimir senha). NUNCA
  grave em `cliente_ensaio_pc14`, no controle, no 5310 ou na plataforma; nada de `conector.sh servico`. Apague os `s14f_`.
- 03h37 Frente F integrada (decisão 216); sinc16 relançado (exec 109). T2a: 3 de 3 specs passam (consulta "uso pelo
  domínio" 1m55 -> <0,5 s). T2b parou no G6: onboarding lista/vincula passa; Importar da imagem sintética para na
  conciliação. Integração 9609050fb.

### T3: Importar sintético do onboarding (mesma exceção de banco da frente T)

Rótulo S14-T3, worktree s14-t3, base 9609050fb. Comece EXATAMENTE pelo próximo passo que a S14-T2b deixou:
- a spec plataforma-onboarding/ponta-a-ponta.int.spec.ts: o Importar para em `FalhaExecucao: recusa acima do limite`
  (11 entidades divergentes, 2598 recusadas: 1099 `estabelecimento_indefinido`, 654 `pai_pendente`);
- rode com `SGH_MANTER_EXEMPLO=1` pelo script da T2b
  (`/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s14/t2b/lote.sh <nome> .../s14/t2b/l-ob.txt 590`), leia `motivo_falha` e o
  `resumo.entidades` divergente em `plataforma_teste_onboarding` e corrija as fatias da imagem sintética
  (`conector/testes/sintetica_d/`) ou o esperado do manifesto. A imagem é SINTÉTICA: nada de dado real.
- Se a causa for do MOTOR (não da imagem), pare, descreva e devolva: o motor vai para o ensaio do zero e não muda sem
  revisão.
- Meta 40 ferramentas: aos 55, commit do que estiver pronto e devolva.
- 04h00 sinc16 exec 109 (base 3de4d2efe): as 15 tabelas passaram (GECTRVMM inteira, 0 recusadas nas tabelas), mas
  `FalhaExecucao: conciliação por entidade divergiu: paciente`. Paciente: origem 47.063 = destino 47.063, recusados 0,
  filtrados 0; `conferido=false` pela soma (`so == sd`, carga_mapa.py ~8429-8437). RICADPAC: gravadas 0, puladas_iguais
  47.063, 1 aviso `cep_nao_informado` (a recusa de endereço da S14-B2 retentada e gravada). Frente F2.

### F2: conciliação de paciente diverge pela soma (motor)

Rótulo S14-F2, worktree s14-f2, base 9609050fb.
- Log: `/home/mmalves/workspace/redesante/sante-sgh-dados/conector-logs/ensaio_pc14/execucao-109.log`; contadores em
  `plataforma.conector_execucao` id 109 (`json_extract(contadores,'$.entidades.paciente')`).
- Ache por que a soma de origem e a de destino do paciente divergem (hipóteses: o endereço gravado na retentativa
  da recusa `endereco_sem_cep_ou_municipio` não atualiza o hash do controle da linha do paciente; ou a soma do
  paciente sempre divergiu quando a RICADPAC roda num Sincronizar parcial). Meça só com SELECT (somas e contagens) e
  pelo código da conciliação; diga qual chave (só a contagem) diverge, nunca valores.
- Corrija na causa, com teste pelo motor que falha antes. A conciliação NUNCA é afrouxada.
- Pode rodar código seu no contêiner da imagem do conector com `docker run --rm` (só leitura no MariaDB; como a S13-M).
  Proibido gravar em qualquer banco real e mexer no serviço do conector.
- 05h05 T3 integrada com o percentual monótono do preparo (b9a9f5b81, decisão 218). A spec ponta a ponta do onboarding,
  rodada na integração, passa do percentual e cai adiante: `usuario: expected 14 to be 13`
  (ponta-a-ponta.int.spec.ts:221, contagem no banco do cliente `origem='migracao'`), enquanto a conciliação do motor
  (linha 207) dá 13. A T3 nunca chegou à linha 221. Frente F3.

### F3: usuário migrado a mais no banco do cliente (onboarding ponta a ponta)

Rótulo S14-F3, worktree s14-f3, base b9a9f5b81. Mesma exceção de banco da frente T (bancos de teste da própria spec).
- Log da rodada: `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s14/int/ob.log`; script: `/tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s14/int/lote.sh <nome> /tmp/claude-1000/-home-mmalves-workspace-redesante-sante-sgh/e2fb4618-420d-492d-9d1f-0d37cb8c429b/scratchpad/s14/t2b/l-ob.txt 900`
  (troque o worktree no script para o seu, ou copie). Rode com `SGH_MANTER_EXEMPLO=1` uma vez e meça no banco do
  cliente da spec qual usuário migrado a mais existe (só contagens e a regra: é uma das 2 linhas da TBUSERS recusadas
  de propósito na imagem? foi criado pela etapa `acesso_migrado`/`senha_migrada` ou por outra tabela?).
- Se for linha recusada que ficou gravada no destino, é defeito ALTA do motor (perda de equação origem = destino +
  recusados): corrija na causa com teste pelo motor. Se for registro legítimo criado por outra etapa com origem
  'migracao', decida pela melhor prática (marcar a origem certa, ou o esperado da spec) e registre N?.
- Meta 40 ferramentas; aos 55, commit e devolva.
- 05h27 sinc16 exec 110 CONCLUÍDA (a174912a7): 25 entidades, 0 divergentes (F e F2 provadas com dado real), 2 recusadas:
  só TBREPGER `restricao_destino_4025` crítica (1 linha; a origem tem exatamente 1 regra com PERC>0 e VALOR>0, 183 com
  os dois zero, 103.094 só percentual, 2.152 só valor). A correção da S14-A2 (L8-06.tsv:57, `=0.00` com
  `se:PERC>0&&VALOR>0`) passou no teste e não valeu na carga real. Frente G.

### G: regra de repasse com percentual e valor ainda recusada (mapa/motor)

Rótulo S14-G, worktree s14-g, base b9a9f5b81.
- Descubra por que, no caminho real, a linha com PERC>0 e VALOR>0 ainda grava valor_fixo > 0 (ordem das colunas do mesmo
  destino, `decimal_nao_negativo` da linha 58 vencendo o literal, tipo real NUMERIC/Decimal no `se:`, ou a linha
  pulada). O CHECK é `(percentual > 0) <> (valor_fixo > 0)` (12_FAT/06_tabelas.sql:334) e NÃO muda.
- Prove pelo motor REAL: `_valores` sobre o plano real com a linha montada pelo LEITOR real da cópia (só essa chave), num
  script seu no contêiner da imagem do conector (`docker run --rm`, só leitura, como a S13-M), sem imprimir valores.
  Corrija e escreva o teste que falha antes.
- Confira também como as 183 com os dois zero passam pelo CHECK (contagem no destino e no controle) e diga a classe.
- Meta 35 ferramentas.
- 05h45 G sem causa (46 ferramentas, sem commit): o mapa e o `_valores` reais (leitor real, contêiner) dão percentual > 0
  e valor_fixo 0, e a regra está GRAVADA certa no destino (exec 108, versão 1). O 4025 só nasce quando o Sincronizar
  REAPLICA a linha já gravada (execs 109 e 110), com detalhe nulo. Não afeta o ensaio do zero (execução única); fica
  para a s15: gravar o texto do erro da reaplicação, ou reproduzir o UPDATE em banco descartável. As 183 com os dois
  zero passam pela segunda parte do CHECK (origem migração, presumido visível).
- 05h55 F3 integrada (decisão 219): a conta a mais é a conta de serviço da migração (legítima, contada à parte); o
  percentual do painel nunca recua (Painel.progresso/estado). Spec ponta a ponta do onboarding: 4 de 4.
- 05h50 Painel v11: recusas que pedem ação **16 -> 0**; no destino +13, fora com prova +3.

## Fechamento (12/12 06h00)
- Gasto: 28 agentes em 8 workflows, **26,93 M** (1ª leva 14,09; R 1,82; T2 2,75; F 1,47; F2 1,65; T3 2,69; F3 1,09;
  G 1,37), mais ~2 M do orquestrador = **~29 M**, contra a estimativa de 16 M e o teto de 20,8 M (**+40% sobre o teto**).
- Causa do estouro: o Sincronizar com dado real achou 2 defeitos do motor não previstos (F: fila em bloco esvaziada no
  meio da linha; F2: conciliação do paciente com a mescla de outra tabela, que já existia na importação completa) e a
  frente de testes com banco teve 4 agentes (cada spec leva de 4 a 7 min e a T e a T2b bateram no G6). Otimização
  aplicada: um defeito por frente, com o próximo passo já medido no orçamento (F, F2 e F3 em 6 a 21 min cada).
- Resultado:
  - recusas que pedem ação 16 -> 0 (painel v11); a conciliação do Sincronizar fecha com 0 entidades divergentes;
  - testes com banco: os 15 que falhavam na s13 passam (incluindo o ponta a ponta do onboarding);
  - defeitos do produto e do motor corrigidos antes do ensaio do zero: `criar_cliente` em banco novo (FK adiantada),
    queda da gravação em bloco, conciliação do paciente, consulta "uso pelo domínio" (1m55 -> <0,5 s), percentual
    do painel que recuava, limite de recusa que não chegava ao contêiner.
- Fica para a s15: a regra de repasse com percentual e valor recusa só na REAPLICAÇÃO pelo Sincronizar (4025 com
  detalhe nulo; a linha está gravada certa). Não afeta o ensaio do zero.
- Próximo: ensaio do zero (bloqueado por disco: 199 GB livres contra ~214 GB do ensaio 14; pedido ao dono para apagar
  o controle antigo `conector_ctl_prontocardio`, 128 GB).
