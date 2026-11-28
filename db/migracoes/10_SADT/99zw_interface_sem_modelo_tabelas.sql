-- Recusas da carga (fase 3, S2a): interface de equipamento inativa ainda não configurada pode ficar sem modelo de comunicação; a ativação exige o modelo (mesmo padrão de ck_interface_equipamento_alvo). Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE interface_equipamento
  MODIFY COLUMN modelo_comunicacao_id BIGINT UNSIGNED NULL COMMENT 'Modelo de comunicação; nulo só na interface inativa ainda não configurada',
  DROP CONSTRAINT IF EXISTS ck_interface_equipamento_modelo;
ALTER TABLE interface_equipamento
  ADD CONSTRAINT ck_interface_equipamento_modelo CHECK (modelo_comunicacao_id IS NOT NULL OR ativo = FALSE);
