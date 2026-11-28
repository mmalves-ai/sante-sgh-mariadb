-- Recusas da carga (fase 3, S2a): regra de alerta migrada sem cenário entra com pendência para o hospital escolher o cenário. Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE regra_alerta
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN cenario_alerta_id BIGINT UNSIGNED NULL COMMENT 'Ponto do sistema onde a regra é avaliada; nulo só na regra migrada sem cenário (o hospital escolhe pela pendência)',
  DROP CONSTRAINT IF EXISTS ck_regra_alerta_origem,
  DROP CONSTRAINT IF EXISTS ck_regra_alerta_cenario;
ALTER TABLE regra_alerta
  ADD CONSTRAINT ck_regra_alerta_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_regra_alerta_cenario CHECK (cenario_alerta_id IS NOT NULL OR origem = 'migracao');
