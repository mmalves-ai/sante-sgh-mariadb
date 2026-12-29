-- Revisão geral das telas (29/12/2026): "Acessos ao prontuário" filtra a trilha pelo evento gravado em dados_depois. Sem
-- índice, a consulta lia a trilha inteira (15 milhões de linhas numa carga completa) e esgotava o tempo. A coluna é
-- gerada do próprio JSON (não muda o conteúdo da linha nem o hash da cadeia) e só ocupa espaço no índice. Idempotente.
ALTER TABLE trilha_auditoria
  ADD COLUMN IF NOT EXISTS evento VARCHAR(80) AS (LEFT(JSON_VALUE(dados_depois, '$.evento'), 80)) VIRTUAL COMMENT 'Evento auditado, lido de dados_depois, para filtrar pela trilha';
ALTER TABLE trilha_auditoria
  ADD INDEX IF NOT EXISTS ix_trilha_auditoria_evento (estabelecimento_id, evento);
