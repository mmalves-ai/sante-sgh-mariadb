-- Recusas da carga, rodada V (V-2, decisão 102 do dono, 01/12/2026): parcela a pagar migrada com o vencimento
-- sentinela na origem (22 de 71.267 na ProntoCardio). O vencimento e o vencimento original ficam vazios só na parcela
-- migrada, com os avisos data_sentinela e vencimento_nao_informado do conector; nunca a previsão de pagamento (data
-- presumida, decisão 47; precedente da decisão 72). O domínio trata a parcela sem vencimento como "vencimento não
-- informado": ela não entra em remessa de pagamento até o vencimento ser informado pela prorrogação, que grava o
-- passo com o vencimento anterior vazio. A parcela nova continua exigindo o vencimento.
-- Só relaxa no registro migrado (origem = 'migracao'). Idempotente: MODIFY repetível, DROP CONSTRAINT IF EXISTS.
ALTER TABLE parcela_pagar
  MODIFY COLUMN vencimento DATE NULL COMMENT 'Vencimento vigente; vazio só na parcela migrada sem o vencimento na origem',
  MODIFY COLUMN vencimento_original DATE NULL COMMENT 'Vencimento original; vazio só na parcela migrada sem o vencimento na origem',
  DROP CONSTRAINT IF EXISTS ck_parcela_pagar_vencimento_migrado;
ALTER TABLE parcela_pagar
  ADD CONSTRAINT ck_parcela_pagar_vencimento_migrado CHECK (
    (vencimento IS NOT NULL AND vencimento_original IS NOT NULL) OR origem = 'migracao');
ALTER TABLE prorrogacao_parcela
  MODIFY COLUMN vencimento_anterior DATE NULL COMMENT 'Vencimento antes do passo; vazio quando o passo informa o vencimento da parcela migrada que não o tinha';
