-- Recusas da carga (fase 3, S2b): conta hospitalar migrada sem atendimento na origem
-- (conta externa sem registro, conta de internação sem internação): atendimento e paciente nulos, com a pendência
-- visível; a regra de domínio impede o envio da conta sem atendimento.
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE conta_hospitalar
  MODIFY COLUMN atendimento_id BIGINT UNSIGNED NULL COMMENT 'Atendimento da conta; nulo só na conta migrada sem atendimento na origem',
  MODIFY COLUMN paciente_id BIGINT UNSIGNED NULL COMMENT 'Paciente da conta; nulo só na conta migrada sem atendimento na origem',
  DROP CONSTRAINT IF EXISTS ck_conta_hospitalar_atendimento_migrado;
ALTER TABLE conta_hospitalar
  ADD CONSTRAINT ck_conta_hospitalar_atendimento_migrado CHECK ((atendimento_id IS NOT NULL AND paciente_id IS NOT NULL) OR origem = 'migracao');
