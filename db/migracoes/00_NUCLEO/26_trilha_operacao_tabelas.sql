-- Revisão geral das telas (29/12/2026): o acompanhamento da competência conta as gravações de cada operação pela trilha.
-- Sem índice, lia todos os registros do mês (3,3 milhões numa carga completa) e esgotava o tempo. A coluna é gerada do
-- próprio JSON (não muda o conteúdo da linha nem o hash da cadeia) e só ocupa espaço no índice. Idempotente.
ALTER TABLE trilha_auditoria
  ADD COLUMN IF NOT EXISTS operacao VARCHAR(120) AS (LEFT(JSON_VALUE(dados_depois, '$.operacao'), 120)) VIRTUAL COMMENT 'Operação que gravou o registro, lida de dados_depois, para filtrar pela trilha';
ALTER TABLE trilha_auditoria
  ADD INDEX IF NOT EXISTS ix_trilha_auditoria_operacao (estabelecimento_id, operacao, ocorrido_em);
