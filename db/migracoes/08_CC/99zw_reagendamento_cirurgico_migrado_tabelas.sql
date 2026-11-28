-- Recusas da carga (fase 3, S2a): remarcação cirúrgica migrada cuja agenda não se acha pelo novo horário entra sem a agenda, com o retrato e pendência. Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE reagendamento_cirurgico
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN agendamento_cirurgico_id BIGINT UNSIGNED NULL COMMENT 'Agendamento remarcado; nulo só na remarcação migrada cuja agenda não foi achada',
  DROP CONSTRAINT IF EXISTS ck_reagendamento_cirurgico_origem,
  DROP CONSTRAINT IF EXISTS ck_reagendamento_cirurgico_agendamento;
ALTER TABLE reagendamento_cirurgico
  ADD CONSTRAINT ck_reagendamento_cirurgico_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_reagendamento_cirurgico_agendamento CHECK (agendamento_cirurgico_id IS NOT NULL OR origem = 'migracao');
