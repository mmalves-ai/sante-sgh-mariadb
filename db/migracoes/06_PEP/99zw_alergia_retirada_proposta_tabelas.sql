-- Recusas da carga (fase 3, S2a): rascunho de alergia que propõe retirar a alergia confirmada de mesmo alérgeno (volta ao autor). Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE alergia_paciente
  ADD COLUMN IF NOT EXISTS retirada_proposta BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Rascunho que propõe retirar a alergia confirmada de mesmo alérgeno (ao finalizar, inativa a confirmada)',
  DROP CONSTRAINT IF EXISTS ck_alergia_paciente_retirada_proposta;
ALTER TABLE alergia_paciente
  ADD CONSTRAINT ck_alergia_paciente_retirada_proposta CHECK (NOT retirada_proposta OR situacao_registro IN ('rascunho','descartado'));
