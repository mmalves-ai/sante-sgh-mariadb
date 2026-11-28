-- Recusas da carga (fase 3, S2b): prestador terceiro migrado: uma linha por prestador da
-- origem, e o mesmo CPF ou CNPJ pode repetir só entre linhas migradas; a unicidade do documento no estabelecimento
-- vale para o cadastro novo (colunas geradas cpf_unico e cnpj_unico). A regra de domínio compara também com os migrados.
-- RTRIM: o MariaDB não aceita coluna CHAR crua na expressão gerada (depende do modo de preenchimento); o documento
-- só tem dígitos.
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE prestador_terceiro
  ADD COLUMN IF NOT EXISTS cpf_unico CHAR(11) AS (IF(origem = 'migracao', NULL, RTRIM(cpf))) PERSISTENT COMMENT 'CPF para a unicidade: nulo na linha migrada',
  ADD COLUMN IF NOT EXISTS cnpj_unico CHAR(14) AS (IF(origem = 'migracao', NULL, RTRIM(cnpj))) PERSISTENT COMMENT 'CNPJ para a unicidade: nulo na linha migrada';
ALTER TABLE prestador_terceiro
  DROP INDEX IF EXISTS uq_prestador_terceiro_estabelecimento_cpf,
  DROP INDEX IF EXISTS uq_prestador_terceiro_estabelecimento_cnpj,
  ADD UNIQUE KEY uq_prestador_terceiro_estabelecimento_cpf (estabelecimento_id, cpf_unico),
  ADD UNIQUE KEY uq_prestador_terceiro_estabelecimento_cnpj (estabelecimento_id, cnpj_unico);
ALTER TABLE prestador_terceiro
  ADD KEY IF NOT EXISTS ix_prestador_terceiro_cpf (estabelecimento_id, cpf),
  ADD KEY IF NOT EXISTS ix_prestador_terceiro_cnpj (estabelecimento_id, cnpj);
