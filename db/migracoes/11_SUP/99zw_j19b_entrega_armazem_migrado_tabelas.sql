-- Rodada J (J-19b; decisão 136, precedente da decisão 72): a entrega ao setor migrada cujo documento de saída não é
-- achado na origem por nenhuma das duas chaves (o id do documento na entrega e a chave antiga DOC/ANO/MES que o
-- lançamento ao paciente guarda; ~9.613 entregas) não diz de que armazém saiu. Entra com o armazém nulo, só no
-- registro migrado, com o aviso agregado armazem_nao_informado do conector; nunca armazém presumido. O armazém
-- informado e não achado continua recusado pelo conector. A entrega nova continua exigindo o armazém.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repete a mesma definição e o CHECK é apagado com
-- IF EXISTS antes de recriado.
ALTER TABLE entrega_setor
  MODIFY COLUMN origem_local_estoque_id BIGINT UNSIGNED NULL COMMENT 'Armazém de onde saiu; nulo só na entrega migrada sem documento de saída achado na origem',
  DROP CONSTRAINT IF EXISTS ck_entrega_setor_armazem_migrado;
ALTER TABLE entrega_setor
  ADD CONSTRAINT ck_entrega_setor_armazem_migrado CHECK (origem_local_estoque_id IS NOT NULL OR origem = 'migracao');
