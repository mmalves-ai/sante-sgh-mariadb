-- Recusas da carga (fase 3, S2a): documento do prontuário migrado sem autor ou sem datas na origem entra com pendência. Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE documento_prontuario
  MODIFY COLUMN profissional_id BIGINT UNSIGNED NULL COMMENT 'Autor do documento; nulo só no documento migrado sem autor na origem',
  MODIFY COLUMN referencia_em DATETIME(3) NULL COMMENT 'Momento clínico a que o documento se refere (posição na linha do tempo); nulo só no documento migrado sem data na origem',
  MODIFY COLUMN lancado_em DATETIME(3) NULL COMMENT 'Momento da gravação; nulo só no documento migrado sem data na origem',
  DROP CONSTRAINT IF EXISTS ck_documento_prontuario_profissional_migrado,
  DROP CONSTRAINT IF EXISTS ck_documento_prontuario_datas_migrado;
ALTER TABLE documento_prontuario
  ADD CONSTRAINT ck_documento_prontuario_profissional_migrado CHECK (profissional_id IS NOT NULL OR origem = 'migracao'),
  ADD CONSTRAINT ck_documento_prontuario_datas_migrado CHECK ((referencia_em IS NOT NULL AND lancado_em IS NOT NULL) OR origem = 'migracao');
