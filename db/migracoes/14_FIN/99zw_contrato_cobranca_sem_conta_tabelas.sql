-- Recusas da carga (fase 3, S2b): contrato de cobrança migrado de banco com várias contas
-- (conta a escolher pelo hospital, pendência pai_ambiguo visível); a remessa recusa contrato sem conta.
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE contrato_cobranca_bancaria
  MODIFY COLUMN conta_bancaria_id BIGINT UNSIGNED NULL COMMENT 'Conta do contrato; nula só no contrato migrado de banco com várias contas, a escolher',
  DROP CONSTRAINT IF EXISTS ck_contrato_cobranca_bancaria_conta;
ALTER TABLE contrato_cobranca_bancaria
  ADD CONSTRAINT ck_contrato_cobranca_bancaria_conta CHECK (conta_bancaria_id IS NOT NULL OR origem = 'migracao');
