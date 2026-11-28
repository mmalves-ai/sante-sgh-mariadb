-- Recusas da carga (fase 3, R2d): a regra de diária migrada pode entrar sem a diária cobrada (a origem associa a
-- fonte pagadora ao tipo de plano sem indicar a diária); o hospital indica a diária pela pendência
-- diaria_nao_informada. Só relaxa no registro migrado (col IS NOT NULL OR origem = 'migracao'); a regra nova continua
-- exigindo a diária. Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE diaria_por_plano_local
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN preco_diaria_taxa_id BIGINT UNSIGNED NULL COMMENT 'Diária cobrada; nula só na regra migrada sem diária, a indicar pelo hospital',
  DROP CONSTRAINT IF EXISTS ck_diaria_por_plano_local_origem,
  DROP CONSTRAINT IF EXISTS ck_diaria_por_plano_local_diaria_obrigatoria;
ALTER TABLE diaria_por_plano_local
  ADD CONSTRAINT ck_diaria_por_plano_local_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_diaria_por_plano_local_diaria_obrigatoria CHECK (preco_diaria_taxa_id IS NOT NULL OR origem = 'migracao');
