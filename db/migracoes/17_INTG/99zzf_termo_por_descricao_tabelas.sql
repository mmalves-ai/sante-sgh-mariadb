-- Revisão geral das telas (29/12/2026): a lista de escolha de um termo clínico vem em ordem alfabética, de todas as
-- terminologias. O índice cobre a consulta: sem ele, ordenava 1,6 milhão de termos a cada abertura e esgotava o tempo. Idempotente.
ALTER TABLE termo_terminologia
  ADD INDEX IF NOT EXISTS ix_termo_terminologia_descricao_geral (descricao, ativo);
