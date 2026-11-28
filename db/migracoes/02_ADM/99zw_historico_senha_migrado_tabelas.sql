-- Recusas da carga (fase 3, S2a): troca de senha migrada com resumo de formato não reconhecido entra sem o resumo (a regra de não reutilizar ignora o nulo). Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE historico_senha
  MODIFY COLUMN hash_senha VARCHAR(255) NULL COMMENT 'Resumo com sal embutido (a senha nunca é guardada); nulo só na troca migrada de resumo não reconhecido',
  DROP CONSTRAINT IF EXISTS ck_historico_senha_hash;
ALTER TABLE historico_senha
  ADD CONSTRAINT ck_historico_senha_hash CHECK (hash_senha IS NOT NULL OR forma_troca = 'migracao');
