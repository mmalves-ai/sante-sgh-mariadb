-- Recusas da cauda (rodada L, L''3, opção A do orquestrador): a origem registra como substituição também o horário
-- dispensado com o MESMO insumo do prescrito (802.111 de 1.531.745 registros: 520.491 medicamentos e 281.620 horários de
-- material ou solução; 0 com dose, unidade ou nome comercial diferentes; duplicata exata do evento não provada). Esses
-- registros entram SÓ no migrado (origem = 'migracao') sem o insumo anterior (é o próprio dispensado), com o aviso
-- substituicao_sem_troca_na_origem do conector. Nenhum leitor do domínio lê anterior_insumo_id. A substituição nova
-- continua exigindo o anterior, diferente do novo. Idempotente.
ALTER TABLE substituicao_dispensacao
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'Como o registro entrou: sistema, migracao ou integracao',
  MODIFY COLUMN anterior_insumo_id BIGINT UNSIGNED NULL COMMENT 'Insumo prescrito; nulo só no migrado em que a origem registrou o mesmo insumo (sem troca)',
  DROP CONSTRAINT IF EXISTS ck_substituicao_dispensacao_origem,
  DROP CONSTRAINT IF EXISTS ck_substituicao_dispensacao_insumos_distintos;
ALTER TABLE substituicao_dispensacao
  ADD CONSTRAINT ck_substituicao_dispensacao_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_substituicao_dispensacao_insumos_distintos CHECK (
    (anterior_insumo_id IS NOT NULL AND anterior_insumo_id <> novo_insumo_id) OR origem = 'migracao');
