-- Recusas da carga (fase 3, S2a): monitorização migrada sem responsável na origem entra sem ele (não se presume o responsável). Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE monitorizacao_paciente
  MODIFY COLUMN responsavel_profissional_id BIGINT UNSIGNED NULL COMMENT 'Profissional que iniciou a monitorização; nulo só na monitorização migrada sem responsável na origem',
  DROP CONSTRAINT IF EXISTS ck_monitorizacao_paciente_responsavel;
ALTER TABLE monitorizacao_paciente
  ADD CONSTRAINT ck_monitorizacao_paciente_responsavel CHECK (responsavel_profissional_id IS NOT NULL OR origem = 'migracao');
