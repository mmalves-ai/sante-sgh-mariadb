-- Recusas da carga (fase 3, R2d): a lotação migrada pode entrar sem a ocupação (a origem não informa o código da
-- ocupação ou traz um código fora do catálogo oficial); o hospital indica a ocupação pela pendência
-- ocupacao_nao_informada. Só relaxa no registro migrado (col IS NOT NULL OR origem = 'migracao'); a lotação nova
-- continua exigindo a ocupação. Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE lotacao_profissional
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN ocupacao_cbo_id BIGINT UNSIGNED NULL COMMENT 'Ocupação do catálogo oficial; nula só na lotação migrada sem ocupação informada',
  DROP CONSTRAINT IF EXISTS ck_lotacao_profissional_origem,
  DROP CONSTRAINT IF EXISTS ck_lotacao_profissional_ocupacao_obrigatoria;
ALTER TABLE lotacao_profissional
  ADD CONSTRAINT ck_lotacao_profissional_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_lotacao_profissional_ocupacao_obrigatoria CHECK (ocupacao_cbo_id IS NOT NULL OR origem = 'migracao');
