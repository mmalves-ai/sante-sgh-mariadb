// @sgh/dominio-operadora (M56): regras puras da operadora própria, sem banco nem Nest. Etapa F0: chaves por fatia
// (regra 1), natureza do produto e registro na ANS (regras 2 e 3), destino dos envios e das mensagens (regras 6 e 7)
// e a conferência do inventário dos domínios. F1 (M56.2): documentos, operadora, plano (RN 63 e carências), contrato,
// beneficiário, carteirinha e elegibilidade. Etapa 4 (F3): a rede credenciada (documento, CNES, município, contrato,
// movimento do RPS e descredenciamento). As demais fatias acrescentam cobrança, autorização, contas médicas (XSD
// TISS) e os leiautes da ANS. Etapa 5 (F4): a autorização de guias e a auditoria médica (protocolo, prazo, críticas,
// decisão, junta e senha).
export * from './liberacao.js';
export * from './produto.js';
export * from './documentos.js';
export * from './plano.js';
export * from './contrato.js';
export * from './beneficiario.js';
export * from './carteirinha.js';
export * from './elegibilidade.js';
export * from './sinteticos.js';
export * from './rede.js';
export * from './cobranca.js';
// F7 (08-SGO L96, C1-086): índice de reajuste, agrupamento do coletivo pequeno e regra por sinistralidade.
export * from './reajuste-coletivo.js';
// F7 (08-SGO linha 98): coparticipação com tetos por evento, mês e ano.
export * from './coparticipacao.js';
export * from './regra-coparticipacao.js';
export * from './franquia.js';
export * from './limite-utilizacao.js';
export * from './autorizacao.js';
export * from './autorizacao-rol.js';
export * from './autorizacao-prazo-alcada.js';
// Etapa 6 (F5): as contas médicas recebidas (protocolo, críticas e glosa automática, revisão, recurso e pagamento).
export * from './conta.js';
export * from './conta-conferencia.js';
// Etapa 7 (F6): as obrigações com a ANS (SIB, SIP, DIOPS, TPS, monitoramento TISS e ressarcimento ao SUS).
export * from './ans/envio.js';
export * from './ans/comum.js';
export * from './ans/sib.js';
export * from './ans/sip.js';
export * from './ans/diops.js';
export * from './ans/tps.js';
export * from './ans/monitoramento.js';
export * from './ans/ressarcimento.js';
export * from './ans/retorno.js';
export * from './ans/declaracoes.js';
// Etapa 8 (F7): o atendimento ao beneficiário com protocolo e o acesso ao portal do prestador.
export * from './atendimento.js';
// F7 (08-SGO linhas 93 a 95): responsáveis, setores, parâmetros, aditivo, cancelamento, abrangência, carência e cartão.
export * from './cadastro-complementar.js';
// F7 (08-SGO linha 106, C2-047): reembolso ao beneficiário (pedido, tabela por município, glosa por item, tetos, prazo).
export * from './reembolso.js';
// F7 (08-SGO linha 107, C2-061): troca TISS recebida pela operadora (pedido, cancelamento, comunicação) e demonstrativo de pagamento.
export * from './troca-tiss.js';
// F7 (08-SGO linha 113, C2-074): portal do prestador — pedido de cadastro e alteração, avisos e regras de arquivo.
export * from './portal-prestador-pedidos.js';
export * from './credenciamento-publico.js';
// F8 (08-SGO linha 100, C2-095): comercial — proposta de adesão, metas, campanhas de desconto e comissão com estorno.
export * from './comercial.js';
// F8 (08-SGO linha 115, C2-102): promoção da saúde e gestão de crônicos — elegibilidade, acompanhamento, questionário,
// bonificação (RN ANS 264 e 265/2011) e custo do crônico antes e depois da entrada.
export * from './programa-saude.js';
// F7 (08-SGO linha 95, C2-113): declaração de saúde, doença preexistente com CPT ou agravo (RN 162) e portabilidade de
// carências (RN 438).
export * from './declaracao-saude.js';
// 08-SGO L101 (C2-118): locais, especialidades, qualificação divulgada e suspensão do prestador da rede.
export * from './rede-cadastro.js';
// 08-SGO L102 (C2-120): remuneração do prestador (tabela, valoração, pacote, reajuste, calendário, adiantamento, lote).
export * from './remuneracao-rede.js';
// 08-SGO L111 (C3-026): plano de contas padrão da ANS, mapa das contas, balancete ANS e provisões técnicas.
export * from './provisao-tecnica.js';
// 08-SGO L114 (C3-027): portais do beneficiário, da contratante e do corretor (conta, solicitação, exclusão em lote).
export * from './portais-operadora.js';
// 08-SGO L97 (C3-028): desconto em folha da mensalidade (remessa à contratante, retorno e conciliação).
export * from './desconto-folha.js';
// 08-SGO L103 (P10): cadastro das regras de cobertura do rol, das alçadas do autorizador e a ligação ao auditor.
export * from './cadastro-rol-alcada.js';
// 08-SGO L98 (P10-08a): coparticipação e franquia lançadas da conta médica recebida.
export * from './coparticipacao-conta.js';
