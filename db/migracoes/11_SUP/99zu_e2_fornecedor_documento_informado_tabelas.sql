-- Rodada U (U-e2, ensaio 9): documento do fornecedor como a origem o informou, só no registro migrado (G2).
-- A jurídica com CPF no campo do documento e o documento inválido migram sem cnpj/cpf (a CHECK do documento já relaxa
-- só no migrado, 99zw_fornecedor_documento_migrado) e o número continua à vista para o cadastro corrigir.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN IF NOT EXISTS, DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE empresa_fornecedora
  ADD COLUMN IF NOT EXISTS documento_informado VARCHAR(20) NULL COMMENT 'Documento como a origem o informou (só no migrado)',
  DROP CONSTRAINT IF EXISTS ck_empresa_fornecedora_documento_informado;
ALTER TABLE empresa_fornecedora
  ADD CONSTRAINT ck_empresa_fornecedora_documento_informado CHECK (documento_informado IS NULL OR origem = 'migracao');
