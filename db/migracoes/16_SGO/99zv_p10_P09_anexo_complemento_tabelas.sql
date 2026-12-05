-- P09 (08-SGO L103, F7): os anexos da resposta do prestador ao complemento pedido pela auditoria, enviados pelo portal.
-- Cada anexo é um registro novo ligado à resposta (o evento complemento_resposta do histórico do pedido), com o binário
-- na porta de armazenamento de arquivos (ADR 0004: disco local, imutável, guarda legal fixada depois do COMMIT); aqui
-- ficam só o id do arquivo, o nome limpo, o tipo e o tamanho conferidos pelo conteúdo no domínio e o SHA-256. Nada se
-- edita depois (a resposta é prova do que o prestador enviou). Escopo por estabelecimento.
-- Idempotente (CREATE TABLE IF NOT EXISTS); as chaves estrangeiras vão no _chaves.sql.
CREATE TABLE IF NOT EXISTS anexo_complemento_autorizacao (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  estabelecimento_id BIGINT UNSIGNED NOT NULL,
  pedido_autorizacao_plano_id BIGINT UNSIGNED NOT NULL,
  pedido_autorizacao_plano_historico_id BIGINT UNSIGNED NOT NULL COMMENT 'A resposta ao complemento (evento complemento_resposta) a que o anexo pertence',
  prestador_rede_id BIGINT UNSIGNED NOT NULL COMMENT 'Prestador que respondeu (o solicitante do pedido)',
  conta_portal_prestador_id BIGINT UNSIGNED NOT NULL COMMENT 'Conta do portal que enviou',
  arquivo_id BIGINT UNSIGNED NOT NULL COMMENT 'Binário guardado na porta de arquivos',
  ordem TINYINT UNSIGNED NOT NULL COMMENT 'Posição do anexo na resposta (1 a 5)',
  nome_arquivo VARCHAR(120) NOT NULL COMMENT 'Nome limpo do arquivo enviado',
  tipo_mime VARCHAR(30) NOT NULL COMMENT 'Tipo conferido pelo conteúdo',
  tamanho_bytes INT UNSIGNED NOT NULL,
  hash_sha256 CHAR(64) NOT NULL,
  recebido_em DATETIME(3) NOT NULL,
  origem VARCHAR(20) NOT NULL DEFAULT 'sistema',
  criado_em DATETIME(3) NOT NULL,
  criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL,
  alterado_por BIGINT UNSIGNED NULL,
  versao INT UNSIGNED NOT NULL DEFAULT 1,
  excluido_em DATETIME(3) NULL,
  excluido_por BIGINT UNSIGNED NULL,
  CONSTRAINT ck_anexo_complemento_autorizacao_origem CHECK (origem IN ('sistema','migracao','integracao')),
  CONSTRAINT ck_anexo_complemento_autorizacao_tipo_mime CHECK (tipo_mime IN ('application/pdf','image/png','image/jpeg')),
  CONSTRAINT ck_anexo_complemento_autorizacao_ordem CHECK (ordem BETWEEN 1 AND 5),
  CONSTRAINT ck_anexo_complemento_autorizacao_tamanho CHECK (tamanho_bytes BETWEEN 1 AND 2097152),
  CONSTRAINT ck_anexo_complemento_autorizacao_hash CHECK (CHAR_LENGTH(hash_sha256) = 64),
  UNIQUE KEY uq_anexo_complemento_autorizacao_historico_ordem (pedido_autorizacao_plano_historico_id, ordem),
  KEY ix_anexo_complemento_autorizacao_estabelecimento_pedido (estabelecimento_id, pedido_autorizacao_plano_id),
  KEY ix_anexo_complemento_autorizacao_pedido_autorizacao_plano_id (pedido_autorizacao_plano_id),
  KEY ix_anexo_complemento_autorizacao_prestador_rede_id (prestador_rede_id),
  KEY ix_anexo_complemento_autorizacao_conta_portal_prestador_id (conta_portal_prestador_id),
  KEY ix_anexo_complemento_autorizacao_arquivo_id (arquivo_id)
) COMMENT='Anexo da resposta do prestador ao complemento pedido pela auditoria (portal), com o arquivo na porta de arquivos';
