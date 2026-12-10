// Operações de gravação do SADT pelo executor (M26): a entrada de cada uma (o Zod do contrato das telas) e a situação
// no banco do cliente. A porta em memória valida pela mesma entrada; a porta própria grava pelo Executor do núcleo.
// Pendência (pedido do lote 02-09): as entradas do contrato ainda levam a chave de 7 colunas do exame, o carimbo de
// data como versão, os retratos do atendimento e o prestador/local do sistema de origem. No banco do cliente o exame é
// o exame_item (id + versão inteira) e o prestador é o setor executante: até o contrato novo (exame lido = { id,
// versao: número }, setor executante no lugar de prestador/local, sem retratos), as operações abaixo ficam desligadas
// no banco com o motivo exposto à tela (podeGravar), nunca em silêncio.
import {
  esquemaAbrirRequisicao,
  esquemaCadastrarSolicitante,
  esquemaCriarOrcamento,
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
  'sadt.lancarExame': esquemaLancarExame,
  'sadt.registrarResultado': esquemaRegistrarResultado,
  'sadt.registrarLaudo': esquemaRegistrarResultado,
  'sadt.liberarExame': esquemaLiberarExame,
  'sadt.retificarResultado': esquemaRetificarResultado,
  'sadt.emitirLaudo': esquemaEmitirLaudo,
  'sadt.criarOrcamento': esquemaCriarOrcamento,
  'sadt.registrarVisualizacaoPortal': esquemaRegistrarVisualizacaoPortal,
  'sadt.abrirRequisicao': esquemaAbrirRequisicao,
  // O médico solicitante do autocadastro do portal (a recepção aprova sem cadastro; porta própria: a operação do cadastro).
  'cadastro.cadastrarSolicitante': esquemaCadastrarSolicitante,
};

const CONTRATO =
  'aguarda o contrato novo da tela (exame pelo id e versão do banco, setor executante no lugar de prestador e local)';

/**
 * Operações do contrato antigo que o banco do cliente não grava por este caminho, com o motivo mostrado na tela (a tela
 * fica em consulta). A entrada delas leva identificadores do sistema de origem (exame e convênio pelo código, prestador
 * e local) e o modelo do contrato antigo (a requisição vazia, aberta antes dos exames), que o banco do cliente não tem:
 * a requisição nasce com os exames e o setor executante. O banco do cliente grava o mesmo efeito pelo contrato novo, na
 * rota citada no motivo (aplicacao/pedido-propria.ts e aplicacao/orcamento-propria.ts, com contrato de efeito e teste).
 */
export const OPERACOES_SADT_PENDENTES: Readonly<Record<string, string>> = {
  'sadt.lancarExame': `o lançamento de exame no setor ${CONTRATO}; no banco do cliente, lance pelo pedido de exames (POST /api/sadt/pedidos, tipo lançado no setor)`,
  'sadt.criarOrcamento': `o orçamento do diagnóstico ${CONTRATO}; no banco do cliente, grave pelo orçamento de exames (POST /api/sadt/orcamentos-exames)`,
  'sadt.abrirRequisicao': `a abertura da requisição vazia ${CONTRATO}; no banco do cliente, a requisição abre com os exames (POST /api/sadt/pedidos)`,
};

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
