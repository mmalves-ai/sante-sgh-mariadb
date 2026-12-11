// Operações de gravação do SADT pelo executor (M26): a entrada de cada uma (o Zod do contrato das telas) e a situação
// no banco do cliente. A porta em memória valida pela mesma entrada; a porta própria grava pelo Executor do núcleo.
// O contrato antigo (requisição vazia, orçamento e lançamento pela chave do sistema de origem) saiu na S11-P: a tela
// grava pelo pedido de exames e pelo orçamento de exames (aplicacao/pedido-propria.ts, aplicacao/orcamento-propria.ts).
import {
  esquemaCadastrarSolicitante,
  esquemaEmitirLaudo,
  esquemaLancarExame,
  esquemaLiberarExame,
  esquemaReceberSolicitacao,
  esquemaRegistrarResultado,
  esquemaRegistrarVisualizacaoPortal,
  esquemaRetificarResultado,
} from '@sgh/contratos';
import type { ZodType } from 'zod';

/** A entrada (Zod do contrato) de cada operação do SADT. */
export const ENTRADAS_SADT: Readonly<Record<string, ZodType<unknown>>> = {
  'sadt.receberSolicitacao': esquemaReceberSolicitacao,
  // Só a porta em memória (o semeador dos exames lançados nos testes): o banco do cliente lança pelo pedido de exames
  // (POST /api/sadt/pedidos), e a porta própria recusa esta operação como desconhecida.
  'sadt.lancarExame': esquemaLancarExame,
  'sadt.registrarResultado': esquemaRegistrarResultado,
  'sadt.registrarLaudo': esquemaRegistrarResultado,
  'sadt.liberarExame': esquemaLiberarExame,
  'sadt.retificarResultado': esquemaRetificarResultado,
  'sadt.emitirLaudo': esquemaEmitirLaudo,
  'sadt.registrarVisualizacaoPortal': esquemaRegistrarVisualizacaoPortal,
  // O médico solicitante do autocadastro do portal (a recepção aprova sem cadastro; porta própria: a operação do cadastro).
  'cadastro.cadastrarSolicitante': esquemaCadastrarSolicitante,
};

/**
 * Operações do contrato antigo que o banco do cliente não grava por este caminho, com o motivo mostrado na tela. Vazio
 * desde a S11-P: a requisição abre com os exames (POST /api/sadt/pedidos, tela /sadt/pedido), o lançamento no setor é o
 * pedido de exames e o orçamento grava e converte por /api/sadt/orcamentos-exames; as operações antigas
 * (sadt.abrirRequisicao, sadt.criarOrcamento, sadt.lancarExame) e a rota POST /api/sadt/requisicoes foram retiradas.
 */
export const OPERACOES_SADT_PENDENTES: Readonly<Record<string, string>> = {};

/**
 * Operações que o banco do cliente já grava pelo contrato novo (o exame pedido pelo id), cada uma com a rota que a tela
 * usa: digitar, liberar e retificar o resultado (F3.5, 05-SADT linha 10; aplicacao/resultado-propria.ts).
 */
export const OPERACOES_SADT_NO_CONTRATO_NOVO: Readonly<Record<string, string>> = {
  // O recebimento do pedido do prontuário no setor (05-SADT linha 4; aplicacao/pedido-propria.ts receberNoSetor).
  'sadt.receberSolicitacao': 'POST /api/sadt/exames-pedidos/receber',
  'sadt.registrarResultado': 'POST /api/sadt/exames-pedidos/:exame/resultado',
  'sadt.liberarExame': 'POST /api/sadt/exames-pedidos/:exame/resultado/liberar',
  'sadt.retificarResultado': 'POST /api/sadt/exames-pedidos/:exame/resultado/retificar',
  // O laudo de imagem e de métodos gráficos (05-SADT linha 16) grava pela redação do laudo (aplicacao/laudo-redacao.ts).
  'sadt.registrarLaudo': 'POST /api/sadt/laudos/redacao/:item',
};

/**
 * Operações que gravam direto pela porta (gravarSgh, com a trilha na mesma transação), sem esperar o contrato novo: a
 * emissão do laudo (F3.5, linha 16) grava a emissão com o número do laudo, o código de autenticação, o hash e os exames.
 * As do contrato novo também estão ligadas para a tela (podeGravar), que grava pela rota do contrato novo.
 */
export const OPERACOES_SADT_DIRETAS: ReadonlySet<string> = new Set([
  'sadt.emitirLaudo',
  // A primeira abertura do laudo no portal (a publicação pelo id, a ação e o IP; porta-propria OPERACAO_VISUALIZACAO_PORTAL).
  'sadt.registrarVisualizacaoPortal',
  ...Object.keys(OPERACOES_SADT_NO_CONTRATO_NOVO),
]);
