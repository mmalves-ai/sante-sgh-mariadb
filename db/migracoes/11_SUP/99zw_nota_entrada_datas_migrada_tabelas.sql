-- Recusas da carga (fase 3, S2b): nota de entrada migrada com a entrada antes da emissão
-- (as datas entram como estão na origem).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE nota_entrada DROP CONSTRAINT IF EXISTS ck_nota_entrada_datas;
ALTER TABLE nota_entrada
  ADD CONSTRAINT ck_nota_entrada_datas CHECK (data_entrada >= data_emissao OR origem = 'migracao');
