-- Revisão geral das telas (29/12/2026): o painel de adesão da segurança do paciente conta as checagens do período. Sem
-- índice pela data do evento, a contagem lia todas as checagens do hospital e esgotava o tempo. Idempotente.
ALTER TABLE horario_administracao_evento
  ADD INDEX IF NOT EXISTS ix_horario_administracao_evento_data (evento, ocorrido_em);
