-- Recusas da carga (fase 3, S2b): código de barras que a origem ligava a dois insumos.
-- O segundo insumo do mesmo código entra marcado em conflito; a unicidade do código vale para as linhas sem a marca
-- (coluna gerada codigo_barras_unico). A leitura do código prefere a linha sem conflito e avisa (regra no domínio).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE insumo_codigo_barras
  ADD COLUMN IF NOT EXISTS conflito_migracao BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Código migrado que a origem também ligava a outro insumo (o hospital escolhe o dono)';
ALTER TABLE insumo_codigo_barras
  ADD COLUMN IF NOT EXISTS codigo_barras_unico VARCHAR(60) AS (IF(conflito_migracao, NULL, codigo_barras)) PERSISTENT COMMENT 'Código para a unicidade: nulo na linha migrada em conflito';
ALTER TABLE insumo_codigo_barras
  DROP INDEX IF EXISTS uq_insumo_codigo_barras_codigo,
  ADD UNIQUE KEY uq_insumo_codigo_barras_codigo (codigo_barras_unico);
ALTER TABLE insumo_codigo_barras
  ADD KEY IF NOT EXISTS ix_insumo_codigo_barras_codigo (codigo_barras),
  DROP CONSTRAINT IF EXISTS ck_insumo_codigo_barras_conflito;
ALTER TABLE insumo_codigo_barras
  ADD CONSTRAINT ck_insumo_codigo_barras_conflito CHECK (conflito_migracao = FALSE OR origem = 'migracao');
