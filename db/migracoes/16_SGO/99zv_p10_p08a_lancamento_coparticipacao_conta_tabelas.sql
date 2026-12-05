-- P10-08a (08-SGO L98): coparticipação e franquia lançadas a partir da conta médica recebida. Idempotente.
-- A franquia é do atendimento (a guia); a coparticipação, do item. A chave do evento na conta é única: a análise
-- repetida não lança de novo (nula no lançamento manual, que não vem da conta, e no lançamento estornado, excluido_em
-- preenchido: o estorno libera o evento para ser lançado de novo).
ALTER TABLE lancamento_coparticipacao
  ADD COLUMN IF NOT EXISTS guia_conta_recebida_id BIGINT UNSIGNED NULL COMMENT 'Guia da conta médica que originou a cobrança' AFTER regra_coparticipacao_id,
  ADD COLUMN IF NOT EXISTS chave_evento_conta VARCHAR(40) AS (CASE
      WHEN excluido_em IS NOT NULL THEN NULL
      WHEN guia_conta_recebida_item_id IS NOT NULL THEN CONCAT(tipo_cobranca, ':i', guia_conta_recebida_item_id)
      WHEN guia_conta_recebida_id IS NOT NULL THEN CONCAT(tipo_cobranca, ':g', guia_conta_recebida_id)
    END) PERSISTENT COMMENT 'Evento da conta médica (item na coparticipação, guia na franquia): um lançamento só',
  ADD UNIQUE KEY IF NOT EXISTS uq_lancamento_coparticipacao_chave_evento_conta (chave_evento_conta),
  ADD KEY IF NOT EXISTS ix_lancamento_coparticipacao_guia_conta_recebida_id (guia_conta_recebida_id);
