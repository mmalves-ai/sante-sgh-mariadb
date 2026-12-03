-- Chaves dos dados oncológicos do pedido de autorização prévia (06-FAT linha 27, C2-081, 01/12/2026): só para frente e
-- idempotente.

ALTER TABLE solicitacao_autorizacao_oncologia
  ADD CONSTRAINT fk_solicitacao_autorizacao_oncologia_solicitacao_autorizacao_id FOREIGN KEY IF NOT EXISTS (solicitacao_autorizacao_id) REFERENCES solicitacao_autorizacao (id) ON DELETE RESTRICT;
ALTER TABLE solicitacao_autorizacao_droga
  ADD CONSTRAINT fk_solicitacao_autorizacao_droga_solicitacao_autorizacao_id FOREIGN KEY IF NOT EXISTS (solicitacao_autorizacao_id) REFERENCES solicitacao_autorizacao (id) ON DELETE RESTRICT;
