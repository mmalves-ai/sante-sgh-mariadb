-- Recusas da carga (fase 3, R2e): terminologia por tipo de lançamento migrada cuja tabela do padrão TISS é de edição
-- anterior à do catálogo carregado (número que a edição vigente não tem mais). O catálogo oficial de terminologias
-- continua só do carregador versionado (AGENTS.md regra 7): a ligação migrada entra com a terminologia nula e o número
-- da tabela guardado, com pendência para o hospital; quando o carregador trouxer a edição anterior, o reprocessamento
-- liga pelo número. Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua exigindo a terminologia.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, ADD COLUMN IF NOT EXISTS, DROP CONSTRAINT IF
-- EXISTS antes de recriar.
ALTER TABLE terminologia_tipo_lancamento
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  ADD COLUMN IF NOT EXISTS numero_tabela_tiss_origem VARCHAR(5) NULL COMMENT 'Número da tabela do padrão TISS informado na origem migrada; guarda a ligação quando a edição carregada não tem a tabela',
  MODIFY COLUMN terminologia_id BIGINT UNSIGNED NULL COMMENT 'Terminologia aplicada ao tipo de lançamento; nula só na ligação migrada de tabela TISS de edição anterior (número guardado)',
  DROP CONSTRAINT IF EXISTS ck_terminologia_tipo_lancamento_origem,
  DROP CONSTRAINT IF EXISTS ck_terminologia_tipo_lancamento_terminologia;
ALTER TABLE terminologia_tipo_lancamento
  ADD CONSTRAINT ck_terminologia_tipo_lancamento_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_terminologia_tipo_lancamento_terminologia CHECK (terminologia_id IS NOT NULL OR (origem = 'migracao' AND numero_tabela_tiss_origem IS NOT NULL));
