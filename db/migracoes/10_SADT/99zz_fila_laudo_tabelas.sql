-- Revisão geral das telas (29/12/2026): a fila de laudos e a fila de agravos partem dos exames feitos e dos resultados
-- liberados no período. Sem estes índices, percorriam todos os exames do hospital (1,8 milhão numa carga completa) a cada
-- abertura. Idempotente.
ALTER TABLE exame_item
  ADD INDEX IF NOT EXISTS ix_exame_item_situacao_realizado (situacao, realizado_em);
ALTER TABLE resultado_exame
  ADD INDEX IF NOT EXISTS ix_resultado_exame_liberado (liberado_em);
