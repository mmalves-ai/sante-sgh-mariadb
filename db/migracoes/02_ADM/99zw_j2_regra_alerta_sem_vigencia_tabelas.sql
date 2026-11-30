-- Recusas residuais (rodada J, J2): regra de alerta migrada sem data de início (vazia ou sentinela na origem) entra
-- com a pendência alerta_sem_vigencia para o hospital informar a data. Só relaxa no registro migrado; no sistema a
-- obrigatoriedade continua (precedente da decisão 72: dado ausente só no migrado, com aviso).
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN IF NOT EXISTS, MODIFY repetível, DROP CONSTRAINT IF
-- EXISTS antes de recriar.

ALTER TABLE regra_alerta
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao',
  MODIFY COLUMN vigencia_inicio DATE NULL COMMENT 'Início da vigência da regra; nulo só na regra migrada sem data (o hospital informa pela pendência)',
  DROP CONSTRAINT IF EXISTS ck_regra_alerta_vigencia_inicio;
ALTER TABLE regra_alerta
  ADD CONSTRAINT ck_regra_alerta_vigencia_inicio CHECK (vigencia_inicio IS NOT NULL OR origem = 'migracao');
