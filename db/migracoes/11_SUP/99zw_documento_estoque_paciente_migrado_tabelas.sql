-- Recusas da carga (fase 3, S2b): saída a paciente migrada sem atendimento identificável
-- na origem (fica com a pendência da referência, visível).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE documento_estoque DROP CONSTRAINT IF EXISTS ck_documento_estoque_paciente;
ALTER TABLE documento_estoque
  ADD CONSTRAINT ck_documento_estoque_paciente CHECK (tipo <> 'saida_paciente' OR atendimento_id IS NOT NULL OR origem = 'migracao');
