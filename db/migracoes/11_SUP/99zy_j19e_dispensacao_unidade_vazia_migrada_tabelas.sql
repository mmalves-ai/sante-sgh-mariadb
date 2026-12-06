-- Rodada J (J-19e; decisão 147, mesmo padrão das decisões 134 e 136): item de dispensação migrado cujo insumo não tem
-- unidade de estoque no cadastro da origem (campo vazio; 8.271 itens de 21 insumos no ensaio_pc14, contados na origem).
-- Antes (J-19a) o destino recusava a unidade nula sem o código informado; a dispensação aconteceu e é histórico do
-- paciente e do estoque, então entra com a unidade nula SÓ no registro migrado, sem unidade presumida e sem código
-- informado. O registro novo continua exigindo a unidade. A tela da farmácia já mostra a sigla com LEFT JOIN.
-- Idempotente e válida em qualquer ordem (ADR 0002): o CHECK é apagado com IF EXISTS antes de recriado.
ALTER TABLE dispensacao_item
  MODIFY COLUMN unidade_medida_id BIGINT UNSIGNED NULL COMMENT 'Unidade de medida dispensada; nula só no item migrado cuja unidade não existe no cadastro da origem (código em unidade_medida_informada) ou está vazia na origem';
ALTER TABLE dispensacao_item
  DROP CONSTRAINT IF EXISTS ck_dispensacao_item_unidade_migrada;
ALTER TABLE dispensacao_item
  ADD CONSTRAINT ck_dispensacao_item_unidade_migrada CHECK (unidade_medida_id IS NOT NULL OR origem = 'migracao');
