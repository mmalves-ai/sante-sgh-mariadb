-- Rodada J (J-2b, decisão 118 do dono, 04/12/2026): componentes do item de protocolo de prescrição. O item de protocolo
-- (protocolo_prescricao_item) guarda o conteúdo principal do item; os materiais que acompanham o item e as
-- características marcadas na dieta do item ficam nesta tabela filha, com os mesmos dados que o item da PRESCRIÇÃO guarda
-- em prescricao_item_material e prescricao_item_dieta_caracteristica (nada se perde na migração). O tipo do componente
-- diz quais colunas valem (CHECK). Só para frente e idempotente (ADR 0002, parte 2). Sem gatilho.
CREATE TABLE IF NOT EXISTS protocolo_prescricao_item_componente (
  id                                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  protocolo_prescricao_item_id      BIGINT UNSIGNED NOT NULL COMMENT 'Item do protocolo a que o componente pertence',
  tipo_componente                   VARCHAR(30) NOT NULL COMMENT 'material ou caracteristica_dieta',
  sequencia                         SMALLINT UNSIGNED NULL COMMENT 'Ordem do material dentro do item',
  item_prescritivel_id              BIGINT UNSIGNED NULL,
  item_nao_padronizado_id           BIGINT UNSIGNED NULL,
  insumo_id                         BIGINT UNSIGNED NULL COMMENT 'Produto específico do estoque',
  quantidade                        DECIMAL(15,4) NULL COMMENT 'Quantidade por dose do material',
  unidade_prescricao_id             BIGINT UNSIGNED NULL,
  formula_calculo_dose_id           BIGINT UNSIGNED NULL,
  kit_prescricao_id                 BIGINT UNSIGNED NULL,
  item_de_kit                       BOOLEAN NOT NULL DEFAULT FALSE,
  imprimir_folha_sala               BOOLEAN NOT NULL DEFAULT FALSE,
  dose_extra_antimicrobiano         BOOLEAN NOT NULL DEFAULT FALSE,
  observacao_enfermagem             VARCHAR(2000) NULL,
  justificativa_nao_padronizado     VARCHAR(500) NULL COMMENT 'Justificativa do uso de item fora da padronização',
  justificativa_alergia             VARCHAR(500) NULL COMMENT 'Justificativa de prescrever item com alergia registrada',
  justificativa_inclusao_enfermagem VARCHAR(500) NULL,
  caracteristica_dieta_id           BIGINT UNSIGNED NULL COMMENT 'Característica marcada na dieta do item',
  resposta                          VARCHAR(50) NULL COMMENT 'Valor informado quando a característica pede (ex.: gramas de sódio)',
  origem                            VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'Como o registro entrou: sistema, migracao ou integracao',
  criado_em                         DATETIME(3) NOT NULL,
  criado_por                        BIGINT UNSIGNED NULL,
  alterado_em                       DATETIME(3) NULL,
  alterado_por                      BIGINT UNSIGNED NULL,
  versao                            INT UNSIGNED NOT NULL DEFAULT 1,
  excluido_em                       DATETIME(3) NULL,
  excluido_por                      BIGINT UNSIGNED NULL,
  CONSTRAINT ck_protocolo_prescricao_item_componente_origem CHECK (origem IN ('sistema','migracao','integracao')),
  CONSTRAINT ck_protocolo_prescricao_item_componente_tipo CHECK (tipo_componente IN ('material','caracteristica_dieta')),
  CONSTRAINT ck_protocolo_prescricao_item_componente_material CHECK (tipo_componente <> 'material' OR (
    sequencia IS NOT NULL AND caracteristica_dieta_id IS NULL AND resposta IS NULL
    AND (item_prescritivel_id IS NOT NULL) + (item_nao_padronizado_id IS NOT NULL) + (insumo_id IS NOT NULL) >= 1
    AND (unidade_prescricao_id IS NOT NULL OR origem = 'migracao')
    AND (quantidade IS NOT NULL OR origem = 'migracao'))),
  CONSTRAINT ck_protocolo_prescricao_item_componente_caracteristica CHECK (tipo_componente <> 'caracteristica_dieta' OR (
    caracteristica_dieta_id IS NOT NULL AND item_prescritivel_id IS NULL AND item_nao_padronizado_id IS NULL
    AND insumo_id IS NULL AND quantidade IS NULL)),
  CONSTRAINT ck_protocolo_prescricao_item_componente_quantidade CHECK (quantidade IS NULL OR quantidade > 0),
  CONSTRAINT ck_protocolo_prescricao_item_componente_nao_padronizado CHECK (item_nao_padronizado_id IS NULL OR justificativa_nao_padronizado IS NOT NULL),
  UNIQUE KEY uq_protocolo_prescricao_item_componente_sequencia (protocolo_prescricao_item_id, tipo_componente, sequencia),
  UNIQUE KEY uq_protocolo_prescricao_item_componente_caracteristica (protocolo_prescricao_item_id, caracteristica_dieta_id),
  KEY ix_protocolo_prescricao_item_componente_item_prescritivel (item_prescritivel_id),
  KEY ix_protocolo_prescricao_item_componente_nao_padronizado (item_nao_padronizado_id),
  KEY ix_protocolo_prescricao_item_componente_insumo (insumo_id),
  KEY ix_protocolo_prescricao_item_componente_unidade (unidade_prescricao_id),
  KEY ix_protocolo_prescricao_item_componente_formula (formula_calculo_dose_id),
  KEY ix_protocolo_prescricao_item_componente_kit (kit_prescricao_id),
  KEY ix_protocolo_prescricao_item_componente_caracteristica_dieta (caracteristica_dieta_id),
  CONSTRAINT fk_protocolo_prescricao_item_componente_item FOREIGN KEY (protocolo_prescricao_item_id) REFERENCES protocolo_prescricao_item (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_componente_item_prescritivel FOREIGN KEY (item_prescritivel_id) REFERENCES item_prescritivel (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_componente_nao_padronizado FOREIGN KEY (item_nao_padronizado_id) REFERENCES item_nao_padronizado (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_componente_insumo FOREIGN KEY (insumo_id) REFERENCES insumo (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_componente_unidade FOREIGN KEY (unidade_prescricao_id) REFERENCES unidade_prescricao (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_componente_formula FOREIGN KEY (formula_calculo_dose_id) REFERENCES formula_calculo_dose (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_componente_kit FOREIGN KEY (kit_prescricao_id) REFERENCES kit_prescricao (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_componente_caracteristica_dieta FOREIGN KEY (caracteristica_dieta_id) REFERENCES caracteristica_dieta (id) ON DELETE RESTRICT
) COMMENT='Componentes do item de protocolo de prescrição: materiais do item e características da dieta do item';
