-- Rodada J (J-5): a numeração do exame na requisição da origem não identifica o item (a mesma numeração se repete
-- para exames diferentes e para o mesmo exame da requisição; sem duplicata exata). Pela regra G4, o item migrado é
-- numerado 1..n na ordem da origem dentro da requisição (sequencia do produto) e a numeração da origem fica guardada
-- aqui, só no registro migrado. Fora do migrado a coluna é nula.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN IF NOT EXISTS e DROP CONSTRAINT IF EXISTS antes de
-- recriar.

ALTER TABLE exame_item
  ADD COLUMN IF NOT EXISTS sequencia_origem INT NULL
    COMMENT 'Numeração do exame na requisição como veio na migração (só no registro migrado); a ordem do produto é sequencia'
    AFTER sequencia;

ALTER TABLE exame_item DROP CONSTRAINT IF EXISTS ck_exame_item_sequencia_origem;
ALTER TABLE exame_item
  ADD CONSTRAINT ck_exame_item_sequencia_origem CHECK (sequencia_origem IS NULL OR origem = 'migracao');
