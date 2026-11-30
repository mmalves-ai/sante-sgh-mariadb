-- Recusas da cauda (rodada L, L3): solicitação de limpeza migrada sem o tipo de limpeza na origem
-- (na ProntoCardio, 6.868 de 6.868 solicitações sem tipo; o cadastro de tipos tem 6 linhas, nenhuma citada).
-- A modalidade fica nula só no registro migrado, com o aviso modalidade_limpeza_nao_informada; nenhum tipo presumido
-- (decisão 47). A solicitação nova continua exigindo a modalidade.
-- Só relaxa no registro migrado (origem = 'migracao'). Idempotente e válida em qualquer ordem (ADR 0002): MODIFY
-- repetível, DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE solicitacao_limpeza
  MODIFY COLUMN modalidade_limpeza_id BIGINT UNSIGNED NULL COMMENT 'Concorrente, terminal e outras; nula só na solicitação migrada sem o tipo na origem',
  DROP CONSTRAINT IF EXISTS ck_solicitacao_limpeza_modalidade_migrada;
ALTER TABLE solicitacao_limpeza
  ADD CONSTRAINT ck_solicitacao_limpeza_modalidade_migrada CHECK (modalidade_limpeza_id IS NOT NULL OR origem = 'migracao');
