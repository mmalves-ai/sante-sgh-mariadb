-- Recusas da carga (fase 3, F15): código do sistema externo migrado sem par interno. O catálogo do parceiro traz
-- códigos que nenhum registro do hospital aponta; eles entram sem o registro interno (origem 'migracao'), para o
-- hospital ligar no painel. Só relaxa no registro migrado (col IS NOT NULL OR origem = 'migracao'); a equivalência
-- nova continua exigindo o registro interno. Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE mapeamento_codigo_externo
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN entidade_id BIGINT UNSIGNED NULL COMMENT 'Registro interno mapeado; nulo só no código migrado sem par no hospital',
  DROP CONSTRAINT IF EXISTS ck_mapeamento_codigo_externo_origem,
  DROP CONSTRAINT IF EXISTS ck_mapeamento_codigo_externo_entidade;
ALTER TABLE mapeamento_codigo_externo
  ADD CONSTRAINT ck_mapeamento_codigo_externo_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_mapeamento_codigo_externo_entidade CHECK (entidade_id IS NOT NULL OR origem = 'migracao');
