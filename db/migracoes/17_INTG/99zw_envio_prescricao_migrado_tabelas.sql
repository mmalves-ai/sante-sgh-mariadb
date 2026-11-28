-- Recusas da carga (fase 3, S2b): envio de receita digital migrado sem o documento ligado
-- (a origem não guarda a receita nem a prescrição do envio).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE envio_prescricao_plataforma DROP CONSTRAINT IF EXISTS ck_envio_prescricao_plataforma_documento;
ALTER TABLE envio_prescricao_plataforma
  ADD CONSTRAINT ck_envio_prescricao_plataforma_documento CHECK (receita_medica_id IS NOT NULL OR prescricao_id IS NOT NULL OR origem = 'migracao');
