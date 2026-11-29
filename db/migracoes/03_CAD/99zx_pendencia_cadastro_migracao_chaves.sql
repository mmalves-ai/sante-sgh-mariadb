-- Cadastro, chaves das pendências de cadastro da migração (decisão 77): só para frente e idempotente, do
-- 99zx_pendencia_cadastro_migracao_tabelas. A chave para o paciente vale quando a entidade é paciente (coluna gerada).
ALTER TABLE pendencia_cadastro_migracao ADD CONSTRAINT fk_pendencia_cadastro_migracao_paciente_id FOREIGN KEY IF NOT EXISTS (paciente_id) REFERENCES paciente (id) ON DELETE RESTRICT;
ALTER TABLE pendencia_cadastro_migracao ADD CONSTRAINT fk_pendencia_cadastro_migracao_resolvido_por FOREIGN KEY IF NOT EXISTS (resolvido_por) REFERENCES usuario (id) ON DELETE RESTRICT;
