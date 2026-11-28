-- Recusas da carga (fase 3, S2b): período da conta migrado sem fim válido na origem
-- (fim nulo com a pendência data_sentinela; o período aberto).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE conta_hospitalar_periodo
  MODIFY COLUMN fim_em DATETIME(3) NULL COMMENT 'Fim do período; nulo só no período migrado cuja origem não informa o fim',
  DROP CONSTRAINT IF EXISTS ck_conta_hospitalar_periodo_fim;
ALTER TABLE conta_hospitalar_periodo
  ADD CONSTRAINT ck_conta_hospitalar_periodo_fim CHECK (fim_em IS NOT NULL OR origem = 'migracao');
