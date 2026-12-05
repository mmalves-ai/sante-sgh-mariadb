-- P10 P04: canal push da comunicação com o paciente pela Hal-AI. O destino do push é o aparelho do paciente que a
-- Hal-AI recebeu do aplicativo, cadastrado com o consentimento de comunicação dado no próprio aparelho; o pedido de
-- envio só usa o aparelho ativo do cadastro (nunca um identificador solto). Revogar mantém o registro (com motivo).
-- Idempotente e válida em qualquer ordem (ADR 0002): CREATE TABLE IF NOT EXISTS, chaves no próprio CREATE.
CREATE TABLE IF NOT EXISTS aparelho_comunicacao_paciente (
  id                                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  paciente_id                          BIGINT UNSIGNED NOT NULL,
  identificador                        VARCHAR(254) NOT NULL COMMENT 'Identificador do aparelho para notificação, recebido da Hal-AI',
  plataforma                           VARCHAR(10) NOT NULL COMMENT 'android, ios ou web',
  aceita_comunicacao                   BOOLEAN NOT NULL COMMENT 'Consentimento de comunicação dado no aparelho',
  principal                            BOOLEAN NOT NULL DEFAULT FALSE,
  pedido_mensagem_paciente_id          BIGINT UNSIGNED NULL COMMENT 'Pedido pelo qual a Hal-AI identificou o paciente no cadastro',
  revogado_em                          DATETIME(3) NULL,
  motivo_revogacao                     VARCHAR(500) NULL,
  origem                               VARCHAR(20) NOT NULL DEFAULT 'integracao' COMMENT 'Como o registro entrou: sistema, migracao ou integracao',
  criado_em                            DATETIME(3) NOT NULL,
  criado_por                           BIGINT UNSIGNED NULL,
  alterado_em                          DATETIME(3) NULL,
  alterado_por                         BIGINT UNSIGNED NULL,
  versao                               INT UNSIGNED NOT NULL DEFAULT 1,
  excluido_em                          DATETIME(3) NULL,
  excluido_por                         BIGINT UNSIGNED NULL,
  CONSTRAINT ck_aparelho_comunicacao_paciente_plataforma CHECK (plataforma IN ('android','ios','web')),
  CONSTRAINT ck_aparelho_comunicacao_paciente_origem CHECK (origem IN ('sistema','migracao','integracao')),
  CONSTRAINT ck_aparelho_comunicacao_paciente_revogacao CHECK (revogado_em IS NULL OR motivo_revogacao IS NOT NULL),
  CONSTRAINT ck_aparelho_comunicacao_paciente_identificador CHECK (CHAR_LENGTH(identificador) >= 8),
  UNIQUE KEY uk_aparelho_comunicacao_paciente (paciente_id, identificador),
  KEY ix_aparelho_comunicacao_paciente_pedido_mensagem_paciente (pedido_mensagem_paciente_id),
  CONSTRAINT fk_aparelho_comunicacao_paciente_paciente_id FOREIGN KEY (paciente_id) REFERENCES paciente (id) ON DELETE RESTRICT,
  CONSTRAINT fk_aparelho_comunicacao_paciente_pedido_mensagem_paciente_id FOREIGN KEY (pedido_mensagem_paciente_id) REFERENCES pedido_mensagem_paciente (id) ON DELETE RESTRICT
) COMMENT='Aparelho do paciente para notificação (push) pela Hal-AI, com o consentimento de comunicação';
