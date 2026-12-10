-- S10-Q3: a resposta do prestador, pelo portal, a uma interação da operadora no protocolo de atendimento dele. A
-- resposta é um registro novo ligado à interação respondida (o andamento `interacao` do protocolo) e ao andamento que a
-- resposta gera; o anexo opcional (um por resposta) vai à porta de armazenamento de arquivos (ADR 0004: disco local,
-- imutável, guarda legal fixada depois do COMMIT) e aqui ficam só o id do arquivo, o nome limpo, o tipo e o tamanho
-- conferidos pelo conteúdo no domínio e o SHA-256. Nada se edita depois (a resposta é prova do que o prestador enviou).
-- Escopo por estabelecimento. Idempotente (CREATE TABLE IF NOT EXISTS); as chaves estrangeiras vão no _chaves.sql.
CREATE TABLE IF NOT EXISTS resposta_prestador_interacao (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  estabelecimento_id BIGINT UNSIGNED NOT NULL,
  protocolo_beneficiario_id BIGINT UNSIGNED NOT NULL,
  interacao_andamento_id BIGINT UNSIGNED NOT NULL COMMENT 'A interação da operadora que esta resposta atende',
  resposta_andamento_id BIGINT UNSIGNED NOT NULL COMMENT 'O andamento do protocolo gerado pela resposta',
  prestador_rede_id BIGINT UNSIGNED NOT NULL COMMENT 'Prestador que respondeu (o do protocolo)',
  conta_portal_prestador_id BIGINT UNSIGNED NOT NULL COMMENT 'Conta do portal que enviou',
  texto VARCHAR(1000) NOT NULL,
  arquivo_id BIGINT UNSIGNED NULL COMMENT 'Binário do anexo guardado na porta de arquivos',
  nome_arquivo VARCHAR(120) NULL COMMENT 'Nome limpo do arquivo enviado',
  tipo_mime VARCHAR(30) NULL COMMENT 'Tipo conferido pelo conteúdo',
  tamanho_bytes INT UNSIGNED NULL,
  hash_sha256 CHAR(64) NULL,
  respondido_em DATETIME(3) NOT NULL,
  origem VARCHAR(20) NOT NULL DEFAULT 'sistema',
  criado_em DATETIME(3) NOT NULL,
  criado_por BIGINT UNSIGNED NULL,
  alterado_em DATETIME(3) NULL,
  alterado_por BIGINT UNSIGNED NULL,
  versao INT UNSIGNED NOT NULL DEFAULT 1,
  excluido_em DATETIME(3) NULL,
  excluido_por BIGINT UNSIGNED NULL,
  CONSTRAINT ck_resposta_prestador_interacao_origem CHECK (origem IN ('sistema','migracao','integracao')),
  CONSTRAINT ck_resposta_prestador_interacao_texto CHECK (CHAR_LENGTH(TRIM(texto)) >= 3),
  CONSTRAINT ck_resposta_prestador_interacao_anexo CHECK (
    (arquivo_id IS NULL AND nome_arquivo IS NULL AND tipo_mime IS NULL AND tamanho_bytes IS NULL AND hash_sha256 IS NULL)
    OR (arquivo_id IS NOT NULL AND nome_arquivo IS NOT NULL AND tipo_mime IN ('application/pdf','image/png','image/jpeg')
        AND tamanho_bytes BETWEEN 1 AND 2097152 AND CHAR_LENGTH(hash_sha256) = 64)),
  UNIQUE KEY uq_resposta_prestador_interacao_resposta_andamento (resposta_andamento_id),
  KEY ix_resposta_prestador_interacao_estabelecimento_protocolo (estabelecimento_id, protocolo_beneficiario_id),
  KEY ix_resposta_prestador_interacao_protocolo_beneficiario_id (protocolo_beneficiario_id),
  KEY ix_resposta_prestador_interacao_interacao_andamento_id (interacao_andamento_id),
  KEY ix_resposta_prestador_interacao_prestador_rede_id (prestador_rede_id),
  KEY ix_resposta_prestador_interacao_conta_portal_prestador_id (conta_portal_prestador_id),
  KEY ix_resposta_prestador_interacao_arquivo_id (arquivo_id)
) COMMENT='Resposta do prestador pelo portal a uma interação do protocolo de atendimento, com o anexo na porta de arquivos';
