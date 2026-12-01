-- Rodada L (L'6, G4, decisão L6-5): procedimento do ato cirúrgico com a sequência repetida no mesmo ato na origem
-- (106 de 4.395 lançamentos repetem ato e sequência com OUTRO procedimento; 0 duplicatas exatas). O migrado é
-- renumerado na ordem da origem (a sequência única no ato fica, a repetida ganha a próxima livre) e a sequência da
-- origem fica em sequencia_origem, só do migrado. A unicidade (ato, sequência) continua valendo para todos.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN IF NOT EXISTS e DROP CONSTRAINT IF EXISTS antes de
-- recriar.
ALTER TABLE ato_cirurgico_procedimento
  ADD COLUMN IF NOT EXISTS sequencia_origem SMALLINT UNSIGNED NULL COMMENT 'Só no migrado: sequência como a origem a numerou (repetida no ato com outro procedimento)';
ALTER TABLE ato_cirurgico_procedimento
  DROP CONSTRAINT IF EXISTS ck_ato_cirurgico_procedimento_sequencia_origem;
ALTER TABLE ato_cirurgico_procedimento
  ADD CONSTRAINT ck_ato_cirurgico_procedimento_sequencia_origem CHECK (sequencia_origem IS NULL OR origem = 'migracao');
