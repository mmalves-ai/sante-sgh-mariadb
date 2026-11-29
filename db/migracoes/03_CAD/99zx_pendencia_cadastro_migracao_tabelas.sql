-- Cadastro, pendências de cadastro da migração (decisão 77, 29/11/2026): só para frente e idempotente (ADR 0002,
-- parte 2). Sem gatilho; a regra fica no domínio e na porta do @sgh/persistencia.
-- A carga publica aqui, no banco do cliente, as pendências acionáveis de cadastro (CNS inválido, CPF inválido e as que
-- vierem), e a tela "Cadastros > Pacientes > Pendências da migração" lê só esta tabela (a API não lê o controle da
-- carga). Uma linha por regra, entidade e registro do destino. O hospital corrige o cadastro (a pendência sai da lista
-- pela conferência na leitura) ou marca "não se aplica" com motivo. Nunca guarda o valor do documento (LGPD): só a
-- tabela e a chave da origem, para rastrear a carga.
CREATE TABLE IF NOT EXISTS pendencia_cadastro_migracao (
  id                     BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  regra                  VARCHAR(60) NOT NULL COMMENT 'Regra violada no cadastro (cns_invalido, cpf_invalido...)',
  entidade               VARCHAR(30) NOT NULL DEFAULT 'paciente' COMMENT 'Entidade do destino com a pendência',
  id_destino             BIGINT UNSIGNED NOT NULL COMMENT 'Id do registro no destino (paciente.id quando a entidade é paciente)',
  paciente_id            BIGINT UNSIGNED AS (IF(entidade = 'paciente', id_destino, NULL)) PERSISTENT
    COMMENT 'O paciente, quando a entidade é paciente (para a chave estrangeira)',
  gravidade              VARCHAR(10) NOT NULL DEFAULT 'media' COMMENT 'Gravidade apontada pela carga',
  tabela_origem          VARCHAR(80) NULL COMMENT 'Tabela da origem que trouxe o registro (rastreio da carga)',
  chave_original         VARCHAR(200) NULL COMMENT 'Chave do registro na origem (rastreio da carga, nunca o valor do documento)',
  situacao               VARCHAR(20) NOT NULL DEFAULT 'aberta' COMMENT 'aberta, resolvida ou nao_se_aplica',
  motivo                 VARCHAR(500) NULL COMMENT 'Por que não se aplica (obrigatório nessa situação)',
  resolvido_em           DATETIME(3) NULL COMMENT 'Quando deixou de estar aberta',
  resolvido_por          BIGINT UNSIGNED NULL COMMENT 'Usuário que marcou (nulo quando resolvida pela carga)',
  criado_em              DATETIME(3) NOT NULL,
  criado_por             BIGINT UNSIGNED NULL,
  alterado_em            DATETIME(3) NULL,
  alterado_por           BIGINT UNSIGNED NULL,
  versao                 INT UNSIGNED NOT NULL DEFAULT 1,
  CONSTRAINT ck_pendencia_cadastro_migracao_entidade CHECK (entidade IN ('paciente')),
  CONSTRAINT ck_pendencia_cadastro_migracao_gravidade CHECK (gravidade IN ('critica','alta','media','baixa')),
  CONSTRAINT ck_pendencia_cadastro_migracao_situacao CHECK (situacao IN ('aberta','resolvida','nao_se_aplica')),
  CONSTRAINT ck_pendencia_cadastro_migracao_motivo CHECK (situacao <> 'nao_se_aplica' OR CHAR_LENGTH(TRIM(motivo)) >= 3),
  CONSTRAINT ck_pendencia_cadastro_migracao_resolvido CHECK ((situacao = 'aberta') = (resolvido_em IS NULL)),
  UNIQUE KEY uq_pendencia_cadastro_migracao_regra_entidade_destino (regra, entidade, id_destino),
  KEY ix_pendencia_cadastro_migracao_situacao_regra (situacao, regra),
  KEY ix_pendencia_cadastro_migracao_paciente (paciente_id)
) COMMENT='Pendências de cadastro apontadas pela migração, para o hospital corrigir ou marcar que não se aplicam';
