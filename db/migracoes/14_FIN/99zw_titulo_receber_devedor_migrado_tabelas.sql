-- Recusas da carga (fase 3, S2b): título a receber migrado com devedor que a origem não
-- identifica (tipo nao_identificado, sem devedor ligado, pendência visível; não gera boleto nem cobrança até ser
-- reclassificado).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE titulo_receber
  DROP CONSTRAINT IF EXISTS ck_titulo_receber_tipo_devedor,
  DROP CONSTRAINT IF EXISTS ck_titulo_receber_devedor;
ALTER TABLE titulo_receber
  ADD CONSTRAINT ck_titulo_receber_tipo_devedor CHECK (tipo_devedor IN ('fonte_pagadora','paciente','cliente') OR (origem = 'migracao' AND tipo_devedor = 'nao_identificado')),
  ADD CONSTRAINT ck_titulo_receber_devedor CHECK (
    (tipo_devedor = 'fonte_pagadora' AND fonte_pagadora_id IS NOT NULL AND paciente_id IS NULL AND cliente_financeiro_id IS NULL)
    OR (tipo_devedor = 'paciente' AND paciente_id IS NOT NULL AND fonte_pagadora_id IS NULL AND cliente_financeiro_id IS NULL)
    OR (tipo_devedor = 'cliente' AND cliente_financeiro_id IS NOT NULL AND fonte_pagadora_id IS NULL AND paciente_id IS NULL)
    OR (origem = 'migracao' AND tipo_devedor = 'nao_identificado' AND fonte_pagadora_id IS NULL AND paciente_id IS NULL AND cliente_financeiro_id IS NULL));
