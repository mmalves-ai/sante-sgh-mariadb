-- Recusas residuais (ensaio 8, rodada K, decisão do orquestrador, precedente das decisões 72 e 17_INTG/99zw): a
-- incidência do eSocial (RPEVENTOESOC, 12) e a integração contábil (RPINTEVE, 1) cujo evento de repasse não existe na
-- origem trazem rubricas e grupos próprios do hospital, informação que não está noutro lugar (não é lixo provado).
-- Entram com o evento nulo, só no registro migrado, com o aviso evento_repasse_inexistente_na_origem do conector, para
-- o hospital ligar ao evento certo ou apagar. O registro novo continua exigindo o evento. Idempotente.
ALTER TABLE evento_repasse_incidencia
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN evento_repasse_id BIGINT UNSIGNED NULL COMMENT 'Evento de repasse; nulo só na incidência migrada cujo evento não existe na origem',
  DROP CONSTRAINT IF EXISTS ck_evento_repasse_incidencia_origem,
  DROP CONSTRAINT IF EXISTS ck_evento_repasse_incidencia_evento_migrado;
ALTER TABLE evento_repasse_incidencia
  ADD CONSTRAINT ck_evento_repasse_incidencia_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_evento_repasse_incidencia_evento_migrado CHECK (evento_repasse_id IS NOT NULL OR origem = 'migracao');
ALTER TABLE evento_repasse_contabil
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN evento_repasse_id BIGINT UNSIGNED NULL COMMENT 'Evento de repasse; nulo só na ligação migrada cujo evento não existe na origem',
  DROP CONSTRAINT IF EXISTS ck_evento_repasse_contabil_origem,
  DROP CONSTRAINT IF EXISTS ck_evento_repasse_contabil_evento_migrado;
ALTER TABLE evento_repasse_contabil
  ADD CONSTRAINT ck_evento_repasse_contabil_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_evento_repasse_contabil_evento_migrado CHECK (evento_repasse_id IS NOT NULL OR origem = 'migracao');
