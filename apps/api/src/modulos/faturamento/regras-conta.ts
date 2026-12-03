// C2-035: as regras da conta sobre o modelo próprio moram no domínio
// (packages/dominio-faturamento/src/conta/regras/regras-conta.ts); este arquivo só reexporta do domínio, com os nomes
// de antes, para que os importadores da API não mudem. Reexporta do domínio, C2-035.
export {
  SITUACOES_CONTA_MODELO as SITUACOES_CONTA,
  SITUACOES_ABERTAS,
  ehSituacaoConta,
  situacaoNaTela,
  situacaoInferida,
  contaEmProducao,
  filtroDaSituacao,
  tipoContaDaNatureza,
  naturezasDoTipoConta,
  tipoDaTela,
  tiposDoGrupo,
  contaAceitaLancamento,
  conferirLancamento,
  conferirFechamentoConta,
  conferirReaberturaConta,
  transicaoDaEtapa,
  conferirConferenciaItens,
  valorDoItem,
  competenciaDaDataConta as competenciaDe,
  competenciaFechada,
  conferirCompetenciaDaConta,
  pendenciaBloqueiaFechamento,
  conferirRegistroPendencia,
  conferirRecebimentoDaConta,
  ESPECIE_DA_FORMA,
  formaDaEspecie,
} from '@sgh/dominio-faturamento';
export type {
  SituacaoContaModelo as SituacaoConta,
  ContaParaFecharPropria,
  ContaParaReabrirPropria,
  EtapaConta,
} from '@sgh/dominio-faturamento';
