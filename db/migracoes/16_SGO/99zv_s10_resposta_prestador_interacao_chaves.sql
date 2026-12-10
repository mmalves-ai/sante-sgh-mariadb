-- Chaves da resposta do prestador à interação do protocolo (S10-Q3): só para frente e idempotente.
ALTER TABLE resposta_prestador_interacao
  ADD CONSTRAINT fk_resposta_prestador_interacao_estabelecimento_id FOREIGN KEY IF NOT EXISTS (estabelecimento_id) REFERENCES estabelecimento (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_resposta_prestador_interacao_protocolo_beneficiario_id FOREIGN KEY IF NOT EXISTS (protocolo_beneficiario_id) REFERENCES protocolo_beneficiario (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_resposta_prestador_interacao_interacao_andamento_id FOREIGN KEY IF NOT EXISTS (interacao_andamento_id) REFERENCES protocolo_beneficiario_andamento (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_resposta_prestador_interacao_resposta_andamento_id FOREIGN KEY IF NOT EXISTS (resposta_andamento_id) REFERENCES protocolo_beneficiario_andamento (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_resposta_prestador_interacao_prestador_rede_id FOREIGN KEY IF NOT EXISTS (prestador_rede_id) REFERENCES prestador_rede (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_resposta_prestador_interacao_conta_portal_prestador_id FOREIGN KEY IF NOT EXISTS (conta_portal_prestador_id) REFERENCES conta_portal_prestador (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_resposta_prestador_interacao_arquivo_id FOREIGN KEY IF NOT EXISTS (arquivo_id) REFERENCES arquivo (id) ON DELETE RESTRICT;
