-- Recusas da carga (fase 3, S2b): contador de guia migrado de tipo sem cadastro na origem
-- (tipo nao_identificado, que o gerador de número nunca pede; o cliente reclassifica).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE sequencial_guia
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  DROP CONSTRAINT IF EXISTS ck_sequencial_guia_origem,
  DROP CONSTRAINT IF EXISTS ck_sequencial_guia_tipo_guia;
ALTER TABLE sequencial_guia
  ADD CONSTRAINT ck_sequencial_guia_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_sequencial_guia_tipo_guia CHECK (tipo_guia IN ('consulta','sp_sadt','internacao','resumo_internacao','honorario','outras_despesas','odontologia','prorrogacao','anexo_quimioterapia','anexo_radioterapia','anexo_opme','lote','recurso_glosa') OR (origem = 'migracao' AND tipo_guia = 'nao_identificado'));
