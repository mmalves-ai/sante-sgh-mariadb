-- Chaves dos anexos da resposta ao complemento pelo portal (P09, 08-SGO L103): só para frente e idempotente.
ALTER TABLE anexo_complemento_autorizacao
  ADD CONSTRAINT fk_anexo_complemento_autorizacao_estabelecimento_id FOREIGN KEY IF NOT EXISTS (estabelecimento_id) REFERENCES estabelecimento (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_anexo_complemento_autorizacao_pedido_autorizacao_plano_id FOREIGN KEY IF NOT EXISTS (pedido_autorizacao_plano_id) REFERENCES pedido_autorizacao_plano (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_anexo_complemento_autorizacao_historico_id FOREIGN KEY IF NOT EXISTS (pedido_autorizacao_plano_historico_id) REFERENCES pedido_autorizacao_plano_historico (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_anexo_complemento_autorizacao_prestador_rede_id FOREIGN KEY IF NOT EXISTS (prestador_rede_id) REFERENCES prestador_rede (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_anexo_complemento_autorizacao_conta_portal_prestador_id FOREIGN KEY IF NOT EXISTS (conta_portal_prestador_id) REFERENCES conta_portal_prestador (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_anexo_complemento_autorizacao_arquivo_id FOREIGN KEY IF NOT EXISTS (arquivo_id) REFERENCES arquivo (id) ON DELETE RESTRICT;
