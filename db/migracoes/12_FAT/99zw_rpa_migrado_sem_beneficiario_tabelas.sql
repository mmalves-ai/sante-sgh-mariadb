-- Recusas da carga (fase 3, S2b): RPA migrado sem beneficiário identificável (pendência
-- pai_ambiguo ou pai_inexistente visível, para o hospital indicar).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE rpa
  MODIFY COLUMN profissional_id BIGINT UNSIGNED NULL COMMENT 'Beneficiário; nulo só no RPA migrado sem inscrição identificável',
  DROP CONSTRAINT IF EXISTS ck_rpa_profissional;
ALTER TABLE rpa
  ADD CONSTRAINT ck_rpa_profissional CHECK (profissional_id IS NOT NULL OR origem = 'migracao');
