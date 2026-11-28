-- Recusas da carga (fase 3, S2a): letra repetida na mesma recepção só é aceita entre geradores migrados (a origem permitia); o gerador novo continua com letra única na recepção. Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE gerador_senha
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  DROP CONSTRAINT IF EXISTS ck_gerador_senha_origem;
ALTER TABLE gerador_senha
  ADD CONSTRAINT ck_gerador_senha_origem CHECK (origem IN ('sistema','migracao','integracao'));
ALTER TABLE gerador_senha
  ADD COLUMN IF NOT EXISTS prefixo_unico VARCHAR(3) AS (IF(origem = 'migracao', NULL, prefixo)) PERSISTENT COMMENT 'Letra do gerador para a unicidade na recepção; nula no gerador migrado (a origem permitia letra repetida)';
-- A troca do índice único vai num comando só: o novo índice também começa por ponto_recepcao_id e serve à chave estrangeira.
ALTER TABLE gerador_senha
  DROP INDEX IF EXISTS uq_gerador_senha_ponto_prefixo,
  ADD UNIQUE KEY uq_gerador_senha_ponto_prefixo (ponto_recepcao_id, prefixo_unico);
