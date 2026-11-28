-- Recusas da carga (fase 3, decisão 70): o horário de administração é por COMPONENTE do item prescrito. Um item
-- (ex.: solução com medicamentos, controle glicêmico com faixas) tem um horário por componente no mesmo instante; a
-- chave única por (item, previsto_em) recusava o 2º componente (1062) e perdia a checagem dele. Vale para todo registro:
-- o horário sem componente (item simples) continua único por item e instante.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN IF NOT EXISTS, FOREIGN KEY IF NOT EXISTS, DROP INDEX
-- IF EXISTS antes de recriar. NULL num índice único do MariaDB não colide com outro NULL: a chave usa a coluna gerada
-- componente_chave (nunca nula: 0 no componente ausente), para o item simples não aceitar horário repetido.

ALTER TABLE horario_administracao
  ADD COLUMN IF NOT EXISTS prescricao_item_material_id BIGINT UNSIGNED NULL COMMENT 'Componente material do item a que este horário se refere; nulo quando o horário é do item inteiro',
  ADD COLUMN IF NOT EXISTS prescricao_item_medicamento_id BIGINT UNSIGNED NULL COMMENT 'Componente medicamento do item a que este horário se refere; nulo quando o horário é do item inteiro',
  ADD COLUMN IF NOT EXISTS prescricao_item_solucao_etapa_id BIGINT UNSIGNED NULL COMMENT 'Componente etapa da solução do item a que este horário se refere; nulo quando o horário é do item inteiro',
  ADD COLUMN IF NOT EXISTS prescricao_item_glicemia_id BIGINT UNSIGNED NULL COMMENT 'Componente faixa da escala glicêmica do item a que este horário se refere; nulo quando o horário é do item inteiro',
  ADD COLUMN IF NOT EXISTS prescricao_item_procedimento_id BIGINT UNSIGNED NULL COMMENT 'Componente procedimento ou controle do item a que este horário se refere; nulo quando o horário é do item inteiro',
  ADD COLUMN IF NOT EXISTS prescricao_item_dieta_id BIGINT UNSIGNED NULL COMMENT 'Componente dieta do item a que este horário se refere; nulo quando o horário é do item inteiro',
  ADD COLUMN IF NOT EXISTS prescricao_item_ventilacao_id BIGINT UNSIGNED NULL COMMENT 'Componente ventilação do item a que este horário se refere; nulo quando o horário é do item inteiro',
  ADD COLUMN IF NOT EXISTS prescricao_item_hemocomponente_id BIGINT UNSIGNED NULL COMMENT 'Componente hemocomponente do item a que este horário se refere; nulo quando o horário é do item inteiro',
  ADD COLUMN IF NOT EXISTS componente_chave VARCHAR(200) AS (CONCAT_WS(',', IFNULL(prescricao_item_material_id, 0), IFNULL(prescricao_item_medicamento_id, 0), IFNULL(prescricao_item_solucao_etapa_id, 0), IFNULL(prescricao_item_glicemia_id, 0), IFNULL(prescricao_item_procedimento_id, 0), IFNULL(prescricao_item_dieta_id, 0), IFNULL(prescricao_item_ventilacao_id, 0), IFNULL(prescricao_item_hemocomponente_id, 0))) PERSISTENT COMMENT 'Componentes do horário para a unicidade (0 = ausente); nunca nula, para o NULL não escapar da chave única';
ALTER TABLE horario_administracao
  ADD INDEX IF NOT EXISTS ix_horario_administracao_prescricao_item_material_id (prescricao_item_material_id),
  ADD INDEX IF NOT EXISTS ix_horario_administracao_prescricao_item_medicamento_id (prescricao_item_medicamento_id),
  ADD INDEX IF NOT EXISTS ix_horario_administracao_prescricao_item_solucao_etapa_id (prescricao_item_solucao_etapa_id),
  ADD INDEX IF NOT EXISTS ix_horario_administracao_prescricao_item_glicemia_id (prescricao_item_glicemia_id),
  ADD INDEX IF NOT EXISTS ix_horario_administracao_prescricao_item_procedimento_id (prescricao_item_procedimento_id),
  ADD INDEX IF NOT EXISTS ix_horario_administracao_prescricao_item_dieta_id (prescricao_item_dieta_id),
  ADD INDEX IF NOT EXISTS ix_horario_administracao_prescricao_item_ventilacao_id (prescricao_item_ventilacao_id),
  ADD INDEX IF NOT EXISTS ix_horario_administracao_prescricao_item_hemocomponente_id (prescricao_item_hemocomponente_id);
ALTER TABLE horario_administracao ADD CONSTRAINT fk_horario_administracao_prescricao_item_material_id FOREIGN KEY IF NOT EXISTS (prescricao_item_material_id) REFERENCES prescricao_item_material (id) ON DELETE RESTRICT;
ALTER TABLE horario_administracao ADD CONSTRAINT fk_horario_administracao_prescricao_item_medicamento_id FOREIGN KEY IF NOT EXISTS (prescricao_item_medicamento_id) REFERENCES prescricao_item_medicamento (id) ON DELETE RESTRICT;
ALTER TABLE horario_administracao ADD CONSTRAINT fk_horario_administracao_prescricao_item_solucao_etapa_id FOREIGN KEY IF NOT EXISTS (prescricao_item_solucao_etapa_id) REFERENCES prescricao_item_solucao_etapa (id) ON DELETE RESTRICT;
ALTER TABLE horario_administracao ADD CONSTRAINT fk_horario_administracao_prescricao_item_glicemia_id FOREIGN KEY IF NOT EXISTS (prescricao_item_glicemia_id) REFERENCES prescricao_item_glicemia (id) ON DELETE RESTRICT;
ALTER TABLE horario_administracao ADD CONSTRAINT fk_horario_administracao_prescricao_item_procedimento_id FOREIGN KEY IF NOT EXISTS (prescricao_item_procedimento_id) REFERENCES prescricao_item_procedimento (id) ON DELETE RESTRICT;
ALTER TABLE horario_administracao ADD CONSTRAINT fk_horario_administracao_prescricao_item_dieta_id FOREIGN KEY IF NOT EXISTS (prescricao_item_dieta_id) REFERENCES prescricao_item_dieta (id) ON DELETE RESTRICT;
ALTER TABLE horario_administracao ADD CONSTRAINT fk_horario_administracao_prescricao_item_ventilacao_id FOREIGN KEY IF NOT EXISTS (prescricao_item_ventilacao_id) REFERENCES prescricao_item_ventilacao (id) ON DELETE RESTRICT;
ALTER TABLE horario_administracao ADD CONSTRAINT fk_horario_administracao_prescricao_item_hemocomponente_id FOREIGN KEY IF NOT EXISTS (prescricao_item_hemocomponente_id) REFERENCES prescricao_item_hemocomponente (id) ON DELETE RESTRICT;
-- A troca do índice único vai num comando só: o novo também começa por prescricao_item_id e serve à chave estrangeira.
ALTER TABLE horario_administracao
  DROP INDEX IF EXISTS uq_horario_administracao_item_previsto,
  ADD UNIQUE KEY uq_horario_administracao_item_previsto (prescricao_item_id, componente_chave, previsto_em);
