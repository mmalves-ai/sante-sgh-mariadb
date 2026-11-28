-- Recusas da carga (fase 3, S2b): conta bancária do credor migrada sem banco do catálogo
-- (com número) ou com documento do titular inválido; a regra de domínio bloqueia a remessa de conta incompleta.
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
-- O CHECK do documento nunca dá NULL (o nulo fora do migrado é FALSE, não desconhecido): a conta nova sem titular é recusada.
ALTER TABLE conta_bancaria_credor
  MODIFY COLUMN titular_documento VARCHAR(14) NULL COMMENT 'CPF ou CNPJ do titular, só dígitos; nulo só na conta migrada com documento inválido',
  DROP CONSTRAINT IF EXISTS ck_conta_bancaria_credor_destino,
  DROP CONSTRAINT IF EXISTS ck_conta_bancaria_credor_titular_documento;
ALTER TABLE conta_bancaria_credor
  ADD CONSTRAINT ck_conta_bancaria_credor_destino CHECK ((banco_id IS NOT NULL AND numero_conta IS NOT NULL) OR iban IS NOT NULL OR chave_pix IS NOT NULL OR (origem = 'migracao' AND numero_conta IS NOT NULL)),
  ADD CONSTRAINT ck_conta_bancaria_credor_titular_documento CHECK ((titular_documento IS NULL AND origem = 'migracao') OR (titular_documento IS NOT NULL AND titular_documento REGEXP '^([0-9]{11}|[0-9]{14})$'));
