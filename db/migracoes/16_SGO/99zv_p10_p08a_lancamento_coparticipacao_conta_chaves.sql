-- P10-08a: a guia da conta médica do lançamento de coparticipação e franquia. Idempotente.
ALTER TABLE lancamento_coparticipacao ADD CONSTRAINT fk_lancamento_coparticipacao_guia_conta_recebida_id FOREIGN KEY IF NOT EXISTS (guia_conta_recebida_id) REFERENCES guia_conta_recebida (id) ON DELETE RESTRICT;
