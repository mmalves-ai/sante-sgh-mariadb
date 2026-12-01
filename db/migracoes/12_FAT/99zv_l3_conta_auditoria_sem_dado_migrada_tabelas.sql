-- Recusas da cauda (rodada L, L3 e L'3): conta externa e auditoria de conta migradas sem o dado na origem.
-- Conta externa sem data de baixa (4.689 na ProntoCardio, todas abertas): início nulo, com o aviso
-- inicio_conta_nao_informado; competência sem ano ou mês válidos (11, todas abertas), nula com competencia_nao_informada.
-- A fonte pagadora NÃO relaxa: CON=0 é o convênio de chave 0 (G1, zero_e_chave). Auditoria sem data de gravação nem de
-- fechamento (153): início da auditoria e momento da versão nulos, com data_auditoria_nao_informada. Nenhuma data
-- presumida (decisões 47, 72 e 80): o domínio barra o fechamento da conta sem competência ou início
-- (conta-sem-dado-migrado). O registro novo continua exigindo tudo.
-- Só relaxa no registro migrado (origem = 'migracao'). Idempotente e válida em qualquer ordem (ADR 0002): MODIFY
-- repetível, DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE conta_hospitalar
  MODIFY COLUMN competencia DATE NULL COMMENT 'Primeiro dia do mês de competência; nula só na conta migrada sem competência válida na origem',
  MODIFY COLUMN inicio_em DATETIME(3) NULL COMMENT 'Abertura da conta; nula só na conta migrada sem data na origem',
  DROP CONSTRAINT IF EXISTS ck_conta_hospitalar_dado_migrado;
ALTER TABLE conta_hospitalar
  ADD CONSTRAINT ck_conta_hospitalar_dado_migrado CHECK ((competencia IS NOT NULL AND inicio_em IS NOT NULL) OR origem = 'migracao');
ALTER TABLE auditoria_conta
  MODIFY COLUMN iniciada_em DATETIME(3) NULL COMMENT 'Início da auditoria; nulo só na auditoria migrada sem data na origem',
  DROP CONSTRAINT IF EXISTS ck_auditoria_conta_inicio_migrado;
ALTER TABLE auditoria_conta
  ADD CONSTRAINT ck_auditoria_conta_inicio_migrado CHECK (iniciada_em IS NOT NULL OR origem = 'migracao');
ALTER TABLE auditoria_conta_versao
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN ocorrido_em DATETIME(3) NULL COMMENT 'Momento da versão; nulo só na versão migrada sem data na origem',
  DROP CONSTRAINT IF EXISTS ck_auditoria_conta_versao_momento_migrado;
ALTER TABLE auditoria_conta_versao
  ADD CONSTRAINT ck_auditoria_conta_versao_momento_migrado CHECK (ocorrido_em IS NOT NULL OR origem = 'migracao');
