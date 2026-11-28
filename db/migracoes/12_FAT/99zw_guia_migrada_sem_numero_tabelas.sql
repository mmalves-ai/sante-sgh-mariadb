-- Recusas da carga (fase 3, S2b): guia migrada sem número na origem, para o hospital
-- completar (a guia sem número não sai em lote).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE guia_fonte_pagadora
  MODIFY COLUMN numero VARCHAR(20) NULL COMMENT 'Número da guia no prestador (sequencia_negocio), único por estabelecimento; nulo só na guia migrada sem número na origem',
  DROP CONSTRAINT IF EXISTS ck_guia_fonte_pagadora_numero;
ALTER TABLE guia_fonte_pagadora
  ADD CONSTRAINT ck_guia_fonte_pagadora_numero CHECK (numero IS NOT NULL OR origem = 'migracao');
