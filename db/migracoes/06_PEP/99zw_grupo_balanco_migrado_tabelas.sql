-- Recusas da carga (fase 3, S2a): grupo de balanço hídrico migrado cujo nome não indica o lado entra sem o tipo, com pendência (nunca presumir o lado). Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE grupo_balanco_hidrico
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN tipo VARCHAR(20) NULL COMMENT 'Lado do balanço em que o grupo soma; nulo só no grupo migrado cujo nome não indica o lado',
  DROP CONSTRAINT IF EXISTS ck_grupo_balanco_hidrico_origem,
  DROP CONSTRAINT IF EXISTS ck_grupo_balanco_hidrico_tipo_obrigatorio;
ALTER TABLE grupo_balanco_hidrico
  ADD CONSTRAINT ck_grupo_balanco_hidrico_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_grupo_balanco_hidrico_tipo_obrigatorio CHECK (tipo IS NOT NULL OR origem = 'migracao');
