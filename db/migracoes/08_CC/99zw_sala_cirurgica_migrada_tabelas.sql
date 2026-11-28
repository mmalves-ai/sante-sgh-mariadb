-- Recusas da carga (fase 3, F04): a sala cirúrgica migrada pode entrar sem unidade cirúrgica (a origem não tem a
-- unidade e o cliente não a cadastrou, ou tem várias); o hospital liga a sala à unidade pela pendência
-- unidade_cirurgica_indefinida. Só relaxa no registro migrado (col IS NOT NULL OR origem = 'migracao'); a sala nova
-- continua exigindo a unidade. Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE sala_cirurgica
  MODIFY COLUMN unidade_cirurgica_id BIGINT UNSIGNED NULL COMMENT 'Unidade cirúrgica da sala; nula só na sala migrada sem unidade definida',
  DROP CONSTRAINT IF EXISTS ck_sala_cirurgica_unidade_migrada;
ALTER TABLE sala_cirurgica
  ADD CONSTRAINT ck_sala_cirurgica_unidade_migrada CHECK (unidade_cirurgica_id IS NOT NULL OR origem = 'migracao');
