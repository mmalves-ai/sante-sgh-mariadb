-- Recusas da carga (fase 3, recusas-e2 W2, decisão 72): caráter do atendimento (eletivo ou urgência, TISS 23) não
-- informado na origem. A origem deixa o caráter vazio ou 0 na maior parte dos atendimentos; estimá-lo pela categoria
-- seria presumir um dado que vai à guia TISS e mexe na cobrança (decisão 47: nada de estado acionável presumido). O
-- atendimento migrado entra com o caráter nulo ("não informado"); a guia da conta aponta a falta ao faturar e o
-- hospital completa pela correção do atendimento. Só relaxa no registro migrado (origem = 'migracao'); o atendimento
-- novo continua exigindo o caráter. Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repete a mesma definição
-- e o CHECK é apagado com IF EXISTS antes de recriado.
ALTER TABLE atendimento
  MODIFY COLUMN carater_atendimento_tiss_id BIGINT UNSIGNED NULL COMMENT 'Caráter do atendimento (TISS 23); nulo só no atendimento migrado sem o caráter na origem (não informado: o hospital completa antes da guia)';
ALTER TABLE atendimento
  DROP CONSTRAINT IF EXISTS ck_atendimento_carater_migrado;
ALTER TABLE atendimento
  ADD CONSTRAINT ck_atendimento_carater_migrado CHECK (carater_atendimento_tiss_id IS NOT NULL OR origem = 'migracao');
