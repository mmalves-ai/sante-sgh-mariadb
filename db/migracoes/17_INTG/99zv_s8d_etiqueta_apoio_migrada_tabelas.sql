-- Sobras da carga (S8-D, decisão N?): etiqueta devolvida pelo laboratório de apoio migrada sem a amostra e sem o
-- comando de impressão. A origem guarda da etiqueta só o exame, o identificador no laboratório, o retorno e o leiaute
-- usado (o modelo de etiqueta, que entra em modelo_etiqueta_amostra_biologica); não tem cadastro de amostra biológica
-- (nenhuma tabela da origem alimenta amostra_biologica) nem o comando de cada etiqueta. Dado ausente provado
-- (precedente da decisão 72): amostra e conteúdo nulos só no registro migrado; a etiqueta nova continua exigindo os dois.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE etiqueta_amostra_apoio
  MODIFY amostra_biologica_id BIGINT UNSIGNED NULL COMMENT 'Obrigatória, salvo no registro migrado (a origem não registra a amostra)',
  DROP CONSTRAINT IF EXISTS ck_etiqueta_amostra_apoio_conteudo,
  DROP CONSTRAINT IF EXISTS ck_etiqueta_amostra_apoio_amostra;
ALTER TABLE etiqueta_amostra_apoio
  ADD CONSTRAINT ck_etiqueta_amostra_apoio_conteudo CHECK (comando_impressao IS NOT NULL OR arquivo_id IS NOT NULL OR origem = 'migracao'),
  ADD CONSTRAINT ck_etiqueta_amostra_apoio_amostra CHECK (amostra_biologica_id IS NOT NULL OR origem = 'migracao');
