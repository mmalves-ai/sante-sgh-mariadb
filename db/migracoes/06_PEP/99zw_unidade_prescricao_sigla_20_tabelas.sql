-- Recusas da carga (fase 3, S2a): sigla da unidade de prescrição com até 20 letras (símbolo legítimo da origem). Vale para todo registro. Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE unidade_prescricao
  MODIFY COLUMN sigla VARCHAR(20) NOT NULL COMMENT 'Sigla da unidade (até 20 letras)';
