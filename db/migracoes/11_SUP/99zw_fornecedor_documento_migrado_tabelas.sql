-- Recusas da carga (fase 3, S2b): fornecedor migrado sem CNPJ ou CPF válido (pendência
-- documento_invalido visível).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE empresa_fornecedora DROP CONSTRAINT IF EXISTS ck_empresa_fornecedora_documento;
ALTER TABLE empresa_fornecedora
  ADD CONSTRAINT ck_empresa_fornecedora_documento CHECK ((tipo_pessoa = 'juridica' AND cpf IS NULL AND (cnpj IS NOT NULL OR origem = 'migracao')) OR (tipo_pessoa = 'fisica' AND cnpj IS NULL AND (cpf IS NOT NULL OR origem = 'migracao')));
