-- C12 C2-074 (08-SGO L113): o documento exigido enviado pelo portal do prestador (arquivo_enviado_prestador com
-- tipo_conteudo 'documento') aponta a regra da operadora que ele atende, para o portal mostrar o que já foi enviado e o
-- que falta. A CHECK deixa a regra só no documento (no lote de guias e nos demais conteúdos ela fica nula); o documento
-- migrado pode vir sem ela.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN/KEY IF NOT EXISTS, DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE arquivo_enviado_prestador
  ADD COLUMN IF NOT EXISTS regra_arquivo_prestador_id BIGINT UNSIGNED NULL COMMENT 'Regra de documento exigido que o arquivo atende (só no documento)',
  ADD KEY IF NOT EXISTS ix_arquivo_enviado_prestador_regra_arquivo_prestador_id (regra_arquivo_prestador_id),
  DROP CONSTRAINT IF EXISTS ck_arquivo_enviado_prestador_regra,
  DROP FOREIGN KEY IF EXISTS fk_arquivo_enviado_prestador_regra_arquivo_prestador_id;
ALTER TABLE arquivo_enviado_prestador
  ADD CONSTRAINT ck_arquivo_enviado_prestador_regra CHECK (
    regra_arquivo_prestador_id IS NULL OR tipo_conteudo = 'documento'),
  ADD CONSTRAINT fk_arquivo_enviado_prestador_regra_arquivo_prestador_id FOREIGN KEY (regra_arquivo_prestador_id)
    REFERENCES regra_arquivo_prestador (id) ON DELETE RESTRICT;
