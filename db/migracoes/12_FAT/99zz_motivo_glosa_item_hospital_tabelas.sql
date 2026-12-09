-- Sobras S8-E2 (09/12/2026): motivo de glosa próprio do hospital ao lado da terminologia oficial (tabela 38 do padrão
-- TISS), na mesma tabela, como os demais catálogos oficiais (03_CAD/40_tabelas.sql; ADR 0006, item 4; regra 7).
-- O hospital usa 175 códigos de motivo fora da edição oficial carregada (cerca de 277 mil itens da conta glosados):
-- entram ativos, marcados como item do hospital, pelo conector a partir do cadastro de motivos da origem, e ligados
-- pelo código; o carregador oficial nunca os altera. Idempotente e válida em qualquer ordem.
ALTER TABLE motivo_glosa
  ADD COLUMN IF NOT EXISTS item_hospital BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Item próprio do hospital (não veio da fonte oficial); o carregador oficial não o altera',
  ADD COLUMN IF NOT EXISTS motivo_item_hospital VARCHAR(30) NULL COMMENT 'Por que é item do hospital: versao_antiga (código revogado em uso) ou codigo_local';
ALTER TABLE motivo_glosa
  ADD CONSTRAINT IF NOT EXISTS ck_motivo_glosa_item_hospital CHECK ((item_hospital AND motivo_item_hospital IN ('versao_antiga','codigo_local')) OR (NOT item_hospital AND motivo_item_hospital IS NULL));
ALTER TABLE motivo_glosa
  ADD KEY IF NOT EXISTS ix_motivo_glosa_item_hospital (item_hospital);
