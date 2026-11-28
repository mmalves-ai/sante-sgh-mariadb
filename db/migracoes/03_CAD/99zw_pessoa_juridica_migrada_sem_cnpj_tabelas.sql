-- Recusas da carga (fase 3, S2a): pessoa jurídica migrada sem CNPJ na origem entra sem ele, com pendência para o hospital informar. Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE pessoa_juridica DROP CONSTRAINT IF EXISTS ck_pessoa_juridica_cnpj;
ALTER TABLE pessoa_juridica
  ADD CONSTRAINT ck_pessoa_juridica_cnpj CHECK (estrangeira <> 0 AND cnpj IS NULL OR estrangeira = 0 AND cnpj IS NOT NULL AND cnpj REGEXP '^[0-9]{14}$' OR origem = 'migracao' AND cnpj IS NULL);
