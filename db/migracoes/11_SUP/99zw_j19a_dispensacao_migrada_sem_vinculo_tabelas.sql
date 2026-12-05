-- Rodada J (J-19a; precedente da decisão 72 e regra G2): três vínculos da dispensação que a origem não tem.
-- (133) Substituição de insumo registrada na checagem cujo horário não tem nenhuma dose dispensada na origem
--       (224.301 de 1.531.745): entra com o item de dispensação nulo, aviso substituicao_sem_item_dispensado_na_origem (o mesmo
--       aviso quando a dose existe mas não tem item na origem, decisão 135);
--       o item prescrito e os insumos anterior e novo continuam ligados.
-- (134) Item de dispensação cujo insumo tem a unidade de estoque preenchida com código inexistente no cadastro de
--       unidades da origem (18.463): a unidade fica nula e o código vai para unidade_medida_informada, aviso
--       unidade_estoque_inexistente_na_origem; nunca unidade presumida.
-- (135) Dose dispensada sem item de dispensação na origem (1.711 de 2.338.230): entra com o item nulo, aviso
--       dose_sem_item_dispensacao_na_origem; não é lixo (todas com quantidade).
-- A unidade só fica nula com o código informado guardado (unidade vazia na origem continua recusada pelo destino).
-- Tudo SÓ no registro migrado (CHECK com origem = 'migracao'); o registro novo continua exigindo os vínculos.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repete a mesma definição, ADD COLUMN IF NOT EXISTS e os
-- CHECK apagados com IF EXISTS antes de recriados.
ALTER TABLE substituicao_dispensacao
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'Como o registro entrou: sistema, migracao ou integracao';
ALTER TABLE substituicao_dispensacao
  MODIFY COLUMN dispensacao_item_id BIGINT UNSIGNED NULL COMMENT 'Item de dispensação do horário; nulo só na substituição migrada cujo horário não tem dose dispensada na origem (não informado)';
ALTER TABLE substituicao_dispensacao
  DROP CONSTRAINT IF EXISTS ck_substituicao_dispensacao_item_migrado;
ALTER TABLE substituicao_dispensacao
  ADD CONSTRAINT ck_substituicao_dispensacao_item_migrado CHECK (dispensacao_item_id IS NOT NULL OR origem = 'migracao');

ALTER TABLE dispensacao_item
  ADD COLUMN IF NOT EXISTS unidade_medida_informada VARCHAR(20) NULL COMMENT 'Código da unidade de estoque informado na origem e inexistente no cadastro de unidades; só no item migrado';
ALTER TABLE dispensacao_item
  MODIFY COLUMN unidade_medida_id BIGINT UNSIGNED NULL COMMENT 'Unidade de medida dispensada; nula só no item migrado cuja unidade da origem não existe no cadastro (ver unidade_medida_informada)';
ALTER TABLE dispensacao_item
  DROP CONSTRAINT IF EXISTS ck_dispensacao_item_unidade_migrada;
ALTER TABLE dispensacao_item
  ADD CONSTRAINT ck_dispensacao_item_unidade_migrada CHECK (
    unidade_medida_id IS NOT NULL OR (origem = 'migracao' AND unidade_medida_informada IS NOT NULL));
ALTER TABLE dispensacao_item
  DROP CONSTRAINT IF EXISTS ck_dispensacao_item_unidade_informada_migrada;
ALTER TABLE dispensacao_item
  ADD CONSTRAINT ck_dispensacao_item_unidade_informada_migrada CHECK (unidade_medida_informada IS NULL OR origem = 'migracao');

ALTER TABLE dose_dispensada
  MODIFY COLUMN dispensacao_item_id BIGINT UNSIGNED NULL COMMENT 'Item de dispensação da dose; nulo só na dose migrada sem item de dispensação na origem (não informado)';
ALTER TABLE dose_dispensada
  DROP CONSTRAINT IF EXISTS ck_dose_dispensada_item_migrado;
ALTER TABLE dose_dispensada
  ADD CONSTRAINT ck_dose_dispensada_item_migrado CHECK (dispensacao_item_id IS NOT NULL OR origem = 'migracao');
