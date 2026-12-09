-- S8-B (sobras-876, 09/12/2026): detalhes do item de PROTOCOLO de prescrição que o modelo ainda não guardava. O item de
-- protocolo já guarda a solução (tipo 'solucao', volume total e unidade); faltavam o tipo de infusão e o kit da solução,
-- os componentes da solução por etapa (com a dose e o componente principal), a velocidade de cada etapa, a escala de
-- glicemia (faixas com dose) e as condições "se necessário". São os mesmos dados que o item da PRESCRIÇÃO guarda em
-- prescricao_item_solucao, _solucao_etapa, _velocidade, _glicemia e _se_necessario (nada se perde ao aplicar o
-- protocolo nem na migração). Só para frente e idempotente (ADR 0002, parte 2). Sem gatilho.
ALTER TABLE protocolo_prescricao_item
  ADD COLUMN IF NOT EXISTS tipo_infusao_id BIGINT UNSIGNED NULL COMMENT 'Tipo de infusão da solução do item',
  ADD COLUMN IF NOT EXISTS kit_prescricao_id BIGINT UNSIGNED NULL COMMENT 'Kit de solução do item',
  ADD KEY IF NOT EXISTS ix_protocolo_prescricao_item_tipo_infusao (tipo_infusao_id),
  ADD KEY IF NOT EXISTS ix_protocolo_prescricao_item_kit (kit_prescricao_id);
ALTER TABLE protocolo_prescricao_item
  ADD CONSTRAINT fk_protocolo_prescricao_item_tipo_infusao FOREIGN KEY IF NOT EXISTS (tipo_infusao_id) REFERENCES tipo_infusao (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_protocolo_prescricao_item_kit FOREIGN KEY IF NOT EXISTS (kit_prescricao_id) REFERENCES kit_prescricao (id) ON DELETE RESTRICT;

ALTER TABLE protocolo_prescricao_item_componente
  ADD COLUMN IF NOT EXISTS etapa SMALLINT UNSIGNED NULL COMMENT 'Etapa da solução (componente_solucao)',
  ADD COLUMN IF NOT EXISTS dose DECIMAL(15,4) NULL COMMENT 'Dose do componente da solução',
  ADD COLUMN IF NOT EXISTS componente_principal BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Componente principal da solução',
  DROP CONSTRAINT IF EXISTS ck_protocolo_prescricao_item_componente_tipo,
  DROP CONSTRAINT IF EXISTS ck_protocolo_prescricao_item_componente_solucao,
  DROP CONSTRAINT IF EXISTS ck_protocolo_prescricao_item_componente_dose;
ALTER TABLE protocolo_prescricao_item_componente
  ADD CONSTRAINT ck_protocolo_prescricao_item_componente_tipo CHECK (tipo_componente IN ('material','caracteristica_dieta','componente_solucao')),
  ADD CONSTRAINT ck_protocolo_prescricao_item_componente_solucao CHECK (tipo_componente <> 'componente_solucao' OR (
    sequencia IS NOT NULL AND etapa IS NOT NULL AND caracteristica_dieta_id IS NULL AND resposta IS NULL
    AND (item_prescritivel_id IS NOT NULL) + (item_nao_padronizado_id IS NOT NULL) = 1)),
  ADD CONSTRAINT ck_protocolo_prescricao_item_componente_dose CHECK (dose IS NULL OR dose > 0);

CREATE TABLE IF NOT EXISTS protocolo_prescricao_item_velocidade (
  id                            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  protocolo_prescricao_item_id  BIGINT UNSIGNED NOT NULL COMMENT 'Item de protocolo (solução)',
  etapa                         SMALLINT UNSIGNED NOT NULL DEFAULT 1,
  velocidade                    DECIMAL(15,4) NULL COMMENT 'Velocidade de infusão da etapa',
  unidade_infusao_id            BIGINT UNSIGNED NULL,
  volume_ml                     DECIMAL(15,4) NULL,
  arredondar                    BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Arredondar a velocidade para a bomba de infusão',
  inicio_em                     DATETIME(3) NULL,
  fim_em                        DATETIME(3) NULL,
  profissional_id               BIGINT UNSIGNED NULL COMMENT 'Quem registrou a velocidade',
  origem                        VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'Como o registro entrou: sistema, migracao ou integracao',
  criado_em                     DATETIME(3) NOT NULL,
  criado_por                    BIGINT UNSIGNED NULL,
  alterado_em                   DATETIME(3) NULL,
  alterado_por                  BIGINT UNSIGNED NULL,
  versao                        INT UNSIGNED NOT NULL DEFAULT 1,
  excluido_em                   DATETIME(3) NULL,
  excluido_por                  BIGINT UNSIGNED NULL,
  CONSTRAINT ck_protocolo_prescricao_item_velocidade_origem CHECK (origem IN ('sistema','migracao','integracao')),
  CONSTRAINT ck_protocolo_prescricao_item_velocidade_valores CHECK ((velocidade IS NULL OR velocidade >= 0)
    AND (velocidade IS NULL OR unidade_infusao_id IS NOT NULL) AND (volume_ml IS NULL OR volume_ml > 0)),
  UNIQUE KEY uq_protocolo_prescricao_item_velocidade_etapa (protocolo_prescricao_item_id, etapa),
  KEY ix_protocolo_prescricao_item_velocidade_unidade (unidade_infusao_id),
  KEY ix_protocolo_prescricao_item_velocidade_profissional (profissional_id),
  CONSTRAINT fk_protocolo_prescricao_item_velocidade_item FOREIGN KEY (protocolo_prescricao_item_id) REFERENCES protocolo_prescricao_item (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_velocidade_unidade FOREIGN KEY (unidade_infusao_id) REFERENCES unidade_infusao (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_velocidade_profissional FOREIGN KEY (profissional_id) REFERENCES profissional (id) ON DELETE RESTRICT
) COMMENT='Velocidade de infusão por etapa da solução de um item de protocolo de prescrição';

CREATE TABLE IF NOT EXISTS protocolo_prescricao_item_glicemia (
  id                            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  protocolo_prescricao_item_id  BIGINT UNSIGNED NOT NULL COMMENT 'Item de protocolo (controle glicêmico)',
  sequencia                     SMALLINT UNSIGNED NOT NULL COMMENT 'Ordem da faixa na escala',
  glicemia_minima               SMALLINT UNSIGNED NOT NULL COMMENT 'Início da faixa, em mg/dL',
  glicemia_maxima               SMALLINT UNSIGNED NULL COMMENT 'Fim da faixa, em mg/dL; nulo: sem limite superior',
  dose                          DECIMAL(15,4) NOT NULL COMMENT 'Dose a aplicar na faixa; zero quando não se aplica',
  unidade_prescricao_id         BIGINT UNSIGNED NOT NULL,
  via_de_uso_id                 BIGINT UNSIGNED NOT NULL,
  item_prescritivel_id          BIGINT UNSIGNED NULL,
  item_nao_padronizado_id       BIGINT UNSIGNED NULL,
  justificativa_nao_padronizado VARCHAR(500) NULL,
  justificativa_alergia         VARCHAR(500) NULL,
  origem                        VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'Como o registro entrou: sistema, migracao ou integracao',
  criado_em                     DATETIME(3) NOT NULL,
  criado_por                    BIGINT UNSIGNED NULL,
  alterado_em                   DATETIME(3) NULL,
  alterado_por                  BIGINT UNSIGNED NULL,
  versao                        INT UNSIGNED NOT NULL DEFAULT 1,
  excluido_em                   DATETIME(3) NULL,
  excluido_por                  BIGINT UNSIGNED NULL,
  CONSTRAINT ck_protocolo_prescricao_item_glicemia_origem CHECK (origem IN ('sistema','migracao','integracao')),
  CONSTRAINT ck_protocolo_prescricao_item_glicemia_faixa CHECK (glicemia_maxima IS NULL OR glicemia_maxima >= glicemia_minima),
  CONSTRAINT ck_protocolo_prescricao_item_glicemia_dose CHECK (dose >= 0),
  CONSTRAINT ck_protocolo_prescricao_item_glicemia_item CHECK (item_prescritivel_id IS NULL OR item_nao_padronizado_id IS NULL),
  CONSTRAINT ck_protocolo_prescricao_item_glicemia_dose_item CHECK (dose = 0 OR item_prescritivel_id IS NOT NULL OR item_nao_padronizado_id IS NOT NULL),
  UNIQUE KEY uq_protocolo_prescricao_item_glicemia_sequencia (protocolo_prescricao_item_id, sequencia),
  UNIQUE KEY uq_protocolo_prescricao_item_glicemia_faixa (protocolo_prescricao_item_id, glicemia_minima),
  KEY ix_protocolo_prescricao_item_glicemia_unidade (unidade_prescricao_id),
  KEY ix_protocolo_prescricao_item_glicemia_via (via_de_uso_id),
  KEY ix_protocolo_prescricao_item_glicemia_item_prescritivel (item_prescritivel_id),
  KEY ix_protocolo_prescricao_item_glicemia_nao_padronizado (item_nao_padronizado_id),
  CONSTRAINT fk_protocolo_prescricao_item_glicemia_item FOREIGN KEY (protocolo_prescricao_item_id) REFERENCES protocolo_prescricao_item (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_glicemia_unidade FOREIGN KEY (unidade_prescricao_id) REFERENCES unidade_prescricao (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_glicemia_via FOREIGN KEY (via_de_uso_id) REFERENCES via_de_uso (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_glicemia_item_prescritivel FOREIGN KEY (item_prescritivel_id) REFERENCES item_prescritivel (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_glicemia_nao_padronizado FOREIGN KEY (item_nao_padronizado_id) REFERENCES item_nao_padronizado (id) ON DELETE RESTRICT
) COMMENT='Escala de glicemia (faixas com dose) de um item de protocolo de prescrição';

CREATE TABLE IF NOT EXISTS protocolo_prescricao_item_se_necessario (
  id                            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  protocolo_prescricao_item_id  BIGINT UNSIGNED NOT NULL,
  condicao_se_necessario_id     BIGINT UNSIGNED NOT NULL,
  origem                        VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'Como o registro entrou: sistema, migracao ou integracao',
  criado_em                     DATETIME(3) NOT NULL,
  criado_por                    BIGINT UNSIGNED NULL,
  alterado_em                   DATETIME(3) NULL,
  alterado_por                  BIGINT UNSIGNED NULL,
  versao                        INT UNSIGNED NOT NULL DEFAULT 1,
  excluido_em                   DATETIME(3) NULL,
  excluido_por                  BIGINT UNSIGNED NULL,
  CONSTRAINT ck_protocolo_prescricao_item_se_necessario_origem CHECK (origem IN ('sistema','migracao','integracao')),
  UNIQUE KEY uq_protocolo_prescricao_item_se_necessario_par (protocolo_prescricao_item_id, condicao_se_necessario_id),
  KEY ix_protocolo_prescricao_item_se_necessario_condicao (condicao_se_necessario_id),
  CONSTRAINT fk_protocolo_prescricao_item_se_necessario_item FOREIGN KEY (protocolo_prescricao_item_id) REFERENCES protocolo_prescricao_item (id) ON DELETE RESTRICT,
  CONSTRAINT fk_protocolo_prescricao_item_se_necessario_condicao FOREIGN KEY (condicao_se_necessario_id) REFERENCES condicao_se_necessario (id) ON DELETE RESTRICT
) COMMENT='Condições se necessário (dor, febre, náusea) de um item de protocolo de prescrição';
