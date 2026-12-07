-- Senha migrada (dono, 07/12/2026): o usuário migrado entra com a senha que usava no sistema de origem e escolhe uma
-- nova na entrada. O resumo SHA-1 da origem nunca fica solto: vai EMBRULHADO em argon2id ('sha1_argon2id': o PHC do
-- argon2id sobre o hex minúsculo do SHA-1), com o sal da origem à parte (não é segredo). A API confere, regrava em
-- argon2id puro e exige a troca. O mesmo embrulho vale para o histórico migrado (historico_senha não tem CHECK de
-- algoritmo). Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE credencial_usuario
  ADD COLUMN IF NOT EXISTS sal_origem VARCHAR(100) NULL COMMENT 'Sal da senha do sistema de origem (não é segredo); só na credencial embrulhada (sha1_argon2id)',
  DROP CONSTRAINT IF EXISTS ck_credencial_usuario_algoritmo,
  DROP CONSTRAINT IF EXISTS ck_credencial_usuario_sal_origem,
  DROP CONSTRAINT IF EXISTS ck_credencial_usuario_embrulhada;
ALTER TABLE credencial_usuario
  ADD CONSTRAINT ck_credencial_usuario_algoritmo CHECK (algoritmo IN ('argon2id','bcrypt','scrypt','md5','sha1','sha256','sha512','sha1_argon2id')),
  ADD CONSTRAINT ck_credencial_usuario_sal_origem CHECK (sal_origem IS NULL OR algoritmo = 'sha1_argon2id'),
  ADD CONSTRAINT ck_credencial_usuario_embrulhada CHECK (algoritmo <> 'sha1_argon2id' OR (regravar_no_login AND troca_obrigatoria AND resumo_senha LIKE '$argon2id$%'));
