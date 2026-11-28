-- Recusas da carga (fase 3, R3a): equivalência de mat/med para a TUSS migrada cujo código não está na edição da TUSS
-- carregada (termo de edição anterior). O catálogo de terminologias continua só do carregador versionado (AGENTS.md
-- regra 7): a equivalência migrada entra com o termo nulo e o código da origem guardado, com pendência para o hospital;
-- quando o carregador trouxer a edição anterior, o reprocessamento liga pelo código. Só relaxa no registro migrado
-- (origem = 'migracao'); o dado novo continua exigindo o termo.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, ADD COLUMN IF NOT EXISTS, DROP CONSTRAINT IF
-- EXISTS antes de recriar.
ALTER TABLE equivalencia_matmed_tuss
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  ADD COLUMN IF NOT EXISTS codigo_tuss_origem VARCHAR(20) NULL COMMENT 'Código TUSS informado na origem migrada; guarda a equivalência quando a edição carregada não tem o termo',
  MODIFY COLUMN termo_terminologia_id BIGINT UNSIGNED NULL COMMENT 'Termo TUSS (materiais, medicamentos); nulo só na equivalência migrada de termo de edição anterior (código guardado)',
  DROP CONSTRAINT IF EXISTS ck_equivalencia_matmed_tuss_origem,
  DROP CONSTRAINT IF EXISTS ck_equivalencia_matmed_tuss_termo;
ALTER TABLE equivalencia_matmed_tuss
  ADD CONSTRAINT ck_equivalencia_matmed_tuss_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_equivalencia_matmed_tuss_termo CHECK (termo_terminologia_id IS NOT NULL OR (origem = 'migracao' AND codigo_tuss_origem IS NOT NULL));
