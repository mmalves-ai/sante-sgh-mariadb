-- Sobras da carga (S14-B2, decisão N?): endereço do paciente migrado sem CEP, com o município informado na origem
-- (código IBGE achado no catálogo). A origem não guarda o CEP desse endereço; o logradouro e o município existem. Dado
-- ausente provado (precedente da decisão 72): o CEP nulo vale só no registro migrado nacional com município; o endereço
-- novo continua exigindo CEP e município, e o exterior segue como antes. A carga deixa o aviso `cep_nao_informado`.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE endereco_pessoa
  DROP CONSTRAINT IF EXISTS ck_endereco_pessoa_local;
ALTER TABLE endereco_pessoa
  ADD CONSTRAINT ck_endereco_pessoa_local CHECK ((NOT exterior AND cep IS NOT NULL AND municipio_ibge_id IS NOT NULL) OR (exterior AND pais_referencia_id IS NOT NULL AND cidade_exterior IS NOT NULL) OR (NOT exterior AND cep IS NULL AND municipio_ibge_id IS NOT NULL AND origem = 'migracao'));
