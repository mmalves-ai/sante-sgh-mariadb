-- Recusas da cauda (rodada L, L''3, G2 do orquestrador): o hemocomponente prescrito na origem é apontado pelo
-- procedimento (910 de 910 hemocomponentes prescritos casam com o cadastro de procedimentos, em 4 códigos; 0 com o
-- cadastro de hemocomponentes da origem, que tem 1 linha). Sem par seguro no catálogo, o hemocomponente fica nulo SÓ no
-- item migrado, com o código como a origem o informou em hemocomponente_informado e o aviso
-- hemocomponente_sem_cadastro_na_origem do conector. Nenhum hemocomponente presumido (decisão 47). O item novo continua
-- exigindo o hemocomponente do catálogo. A lista de itens da hemoterapia mostra o código informado (LEFT JOIN), e a
-- requisição transfusional escolhe o próprio hemocomponente (não lê este). Idempotente.
ALTER TABLE prescricao_item_hemocomponente
  ADD COLUMN IF NOT EXISTS hemocomponente_informado VARCHAR(60) NULL COMMENT 'Só no migrado: código do hemocomponente como a origem o informou, sem par no catálogo',
  MODIFY COLUMN hemocomponente_id BIGINT UNSIGNED NULL COMMENT 'Hemocomponente do catálogo; nulo só no item migrado sem par no catálogo (código em hemocomponente_informado)',
  DROP CONSTRAINT IF EXISTS ck_prescricao_item_hemocomponente_catalogo_migrado;
ALTER TABLE prescricao_item_hemocomponente
  ADD CONSTRAINT ck_prescricao_item_hemocomponente_catalogo_migrado CHECK (
    (hemocomponente_id IS NOT NULL AND hemocomponente_informado IS NULL)
    OR (origem = 'migracao' AND (hemocomponente_id IS NOT NULL OR hemocomponente_informado IS NOT NULL)));
