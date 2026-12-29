-- Higienização: cada etapa registrada da limpeza (atribuição, início, pausa, retomada, conclusão, inspeção, reprovação)
-- fica guardada em ordem. Só com os instantes da solicitação, a pausa se perdia (retomar era recusado e o cronômetro
-- contava a pausa) e a limpeza reprovada na inspeção não saía de "reprovada". A limpeza anterior segue pelos instantes.
-- Só para frente e idempotente (ADR 0002): ADD COLUMN IF NOT EXISTS.
ALTER TABLE solicitacao_limpeza
  ADD COLUMN IF NOT EXISTS historico_etapas JSON NULL COMMENT 'Etapas registradas em ordem: etapa, instante, quem, aparelho, profissional, prazo, itens conferidos e foto';
