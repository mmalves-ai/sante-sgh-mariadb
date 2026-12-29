-- Chaves do escore do pronto atendimento (revisão das telas). Idempotente.
ALTER TABLE escore_pronto_atendimento
  ADD CONSTRAINT fk_escore_pronto_atendimento_atendimento_id FOREIGN KEY IF NOT EXISTS (atendimento_id) REFERENCES atendimento (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_escore_pronto_atendimento_aferido_por_usuario_id FOREIGN KEY IF NOT EXISTS (aferido_por_usuario_id) REFERENCES usuario (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_escore_pronto_atendimento_estornado_por_usuario_id FOREIGN KEY IF NOT EXISTS (estornado_por_usuario_id) REFERENCES usuario (id) ON DELETE RESTRICT,
  ADD CONSTRAINT fk_escore_pronto_atendimento_substitui_escore_id FOREIGN KEY IF NOT EXISTS (substitui_escore_id) REFERENCES escore_pronto_atendimento (id) ON DELETE RESTRICT;
