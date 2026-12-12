-- PEP, componentes do item de protocolo de prescrição (S14-T, 12/12/2026): as chaves para insumo (11_SUP) e
-- caracteristica_dieta (09_HOT) saem do arquivo de tabelas 99zw_j2b porque essas tabelas nascem em módulos posteriores:
-- no banco novo do "criar cliente" a FK adiantada era recusada (errno 150) e o cliente não nascia. Roda depois de todas
-- as tabelas (arquivo de chaves). Nos bancos que já têm as chaves, nada muda (IF NOT EXISTS). Só para frente e
-- idempotente. Sem gatilho.
ALTER TABLE protocolo_prescricao_item_componente
  ADD CONSTRAINT fk_protocolo_prescricao_item_componente_insumo FOREIGN KEY IF NOT EXISTS (insumo_id) REFERENCES insumo (id) ON DELETE RESTRICT;
ALTER TABLE protocolo_prescricao_item_componente
  ADD CONSTRAINT fk_protocolo_prescricao_item_componente_caracteristica_dieta FOREIGN KEY IF NOT EXISTS (caracteristica_dieta_id) REFERENCES caracteristica_dieta (id) ON DELETE RESTRICT;
