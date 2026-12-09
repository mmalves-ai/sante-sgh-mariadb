-- PEP, componentes do item de protocolo de prescrição (rodada donos-sobras, frente B; 09/12/2026): as chaves únicas
-- valem só para o componente ATIVO. A exclusão é lógica (ADR 0002, parte 2: excluido_em); o componente excluído fica
-- como histórico e não pode impedir que o componente vigente ocupe a mesma característica ou a mesma sequência no
-- item. Mesmo padrão de registro_hemodinamica (08_CC/91_hemodinamica_registro_vigente_chaves.sql): coluna gerada que
-- só tem valor quando excluido_em é nulo, dentro do UNIQUE (nulo não colide). Roda depois de todas as tabelas
-- (arquivo de chaves). Só para frente e idempotente. Sem gatilho.
ALTER TABLE protocolo_prescricao_item_componente
  ADD COLUMN IF NOT EXISTS item_ativo_id BIGINT UNSIGNED AS (IF(excluido_em IS NULL, protocolo_prescricao_item_id, NULL)) PERSISTENT COMMENT 'Só para a unicidade: o item do protocolo, quando o componente está ativo (não excluído)' AFTER protocolo_prescricao_item_id,
  ADD KEY IF NOT EXISTS ix_protocolo_prescricao_item_componente_item_tipo (protocolo_prescricao_item_id, tipo_componente),
  ADD UNIQUE KEY IF NOT EXISTS uq_protocolo_prescricao_item_componente_sequencia_ativo (item_ativo_id, tipo_componente, sequencia),
  ADD UNIQUE KEY IF NOT EXISTS uq_protocolo_prescricao_item_componente_caracteristica_ativo (item_ativo_id, caracteristica_dieta_id);
ALTER TABLE protocolo_prescricao_item_componente
  DROP INDEX IF EXISTS uq_protocolo_prescricao_item_componente_sequencia,
  DROP INDEX IF EXISTS uq_protocolo_prescricao_item_componente_caracteristica;
