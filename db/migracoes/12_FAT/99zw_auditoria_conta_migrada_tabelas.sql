-- Recusas da carga (fase 3, S2b): auditoria de conta migrada cuja conta não existe mais na
-- origem (conta nula com a pendência conta_ausente_na_origem). A versão da auditoria ganha a origem, como as demais.
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE auditoria_conta
  MODIFY COLUMN conta_hospitalar_id BIGINT UNSIGNED NULL COMMENT 'Conta auditada; nula só na auditoria migrada cuja conta não existe mais na origem',
  DROP CONSTRAINT IF EXISTS ck_auditoria_conta_conta_migrada;
ALTER TABLE auditoria_conta
  ADD CONSTRAINT ck_auditoria_conta_conta_migrada CHECK (conta_hospitalar_id IS NOT NULL OR origem = 'migracao');
ALTER TABLE auditoria_conta_versao
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN conta_hospitalar_id BIGINT UNSIGNED NULL COMMENT 'Conta da versão; nula só na versão migrada cuja conta não existe mais na origem',
  DROP CONSTRAINT IF EXISTS ck_auditoria_conta_versao_origem,
  DROP CONSTRAINT IF EXISTS ck_auditoria_conta_versao_conta_migrada;
ALTER TABLE auditoria_conta_versao
  ADD CONSTRAINT ck_auditoria_conta_versao_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_auditoria_conta_versao_conta_migrada CHECK (conta_hospitalar_id IS NOT NULL OR origem = 'migracao');
