-- Recusas da carga (fase 3, S2a): alta efetivada migrada sem motivo de saída registrado entra (a alta nova continua exigindo o motivo). Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE alta_medica DROP CONSTRAINT IF EXISTS ck_alta_medica_efetivada;
ALTER TABLE alta_medica
  ADD CONSTRAINT ck_alta_medica_efetivada CHECK (situacao <> 'efetivada' OR (alta_medica_em IS NOT NULL AND (motivo_saida_hospitalar_id IS NOT NULL OR origem = 'migracao')));
