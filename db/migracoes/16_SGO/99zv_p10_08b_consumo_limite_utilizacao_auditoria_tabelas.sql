-- SGO, lote 99zv (P10-08b): a auditoria completa do consumo do limite de utilização (ADR 0002, "auditoria em toda
-- tabela": alterado_em, alterado_por e versao). A inclusão auditada do núcleo grava criado_em, criado_por e versao; a
-- 99zv_p10_08 criou a tabela sem a versao e a inclusão do consumo falhava (coluna desconhecida). Só para frente;
-- idempotente.
ALTER TABLE consumo_limite_utilizacao
  ADD COLUMN IF NOT EXISTS alterado_em  DATETIME(3) NULL AFTER criado_por,
  ADD COLUMN IF NOT EXISTS alterado_por BIGINT UNSIGNED NULL AFTER alterado_em,
  ADD COLUMN IF NOT EXISTS versao       INT UNSIGNED NOT NULL DEFAULT 1 AFTER alterado_por;
