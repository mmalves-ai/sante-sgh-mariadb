# Orçamento: carater-conta (29/11 12h15)

Decisão 72: o caráter do atendimento (1 eletivo, 2 urgência; campo obrigatório da guia TISS) fica NULL nos atendimentos
migrados sem caráter (204.945 na ProntoCardio). A montagem da guia já recusa sem caráter (tiss/operacoes.ts, faltas), e a
leitura do atendimento passou a LEFT JOIN. Falta o faturista conseguir INFORMAR o caráter: hoje só a abertura do
atendimento o grava. Um agente: ação na conta/atendimento, regra no domínio, tela e testes.

estimativa_M: 1.5
teto_M: 2

## BRIEF
- Ação "Informar o caráter do atendimento" (só quando está NULL; não troca um caráter já gravado), na tela da conta do
  paciente (faturamento) e, se natural, na do atendimento. Permissão de faturamento. Trilha com o valor escolhido.
- A guia volta a ser montada depois de informado. O padrão por fonte pagadora (CAMPOS_PADRAO_TISS.caraterAtendimento)
  NÃO preenche sozinho um migrado (decisão 72): só a ação do faturista.
- Na lista da conta, um aviso visível "caráter do atendimento não informado (migração)" quando NULL.
