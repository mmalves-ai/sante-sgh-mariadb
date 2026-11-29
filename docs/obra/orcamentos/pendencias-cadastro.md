# Orçamento: pendencias-cadastro (29/11 09h50)

Tela para o HOSPITAL trabalhar as pendências da migração que pedem correção de cadastro, a começar pelo CNS inválido do
paciente (47.055 no ensaio 3). Hoje as pendências só aparecem no relatório da carga do admin da plataforma
(RelatorioExecucao.vue em CargaSincronismoTela). Um agente; construção com teste de unidade, contrato e E2E.

estimativa_M: 3.5
teto_M: 4.5

## BRIEF
- Dados: `conector_ctl_<cliente>.pendencia` (tabela_origem, chave_original, regra, gravidade, situacao). O paciente no
  destino se acha pela chave original pelo de-para do controle (ver o conector: tabela de de-para no controle).
- Só o packages/persistencia fala com o MariaDB (AGENTS regra 3): porta nova, sem SQL na API.
- Tela no cliente (não na plataforma): Cadastro > Pendências da migração. Lista por regra acionável de cadastro
  (cns_invalido primeiro; deixe a lista de regras aberta para telefone/CPF inválidos), com filtro, paginação no servidor,
  link para o cadastro do paciente; ao corrigir o cadastro, a pendência sai da lista (situação resolvida pela correção
  ou conferência na leitura). Permissão própria do cadastro (recepção/cadastro), não do admin.
- LGPD: o CNS aparece só na tela para quem tem a permissão; nunca em log, trilha de texto ou commit.

Revisão 29/11 10h: decisão 77 (tabela própria no banco do cliente, publicada pela carga). Primeiro agente ~1,3 M (tela, porta, API); segundo agente: migração, porta sobre a tabela nova, ação 'não se aplica', testes de API/web, E2E.
