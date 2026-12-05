-- Rodada J (carga por jobs, J-2; precedente da decisão 72): o item de protocolo migrado (o item da origem sem prescrição
-- nem planejamento, ligado a um protocolo) é gravado pela linha do item, e o tipo e o conteúdo (item prescritível ou
-- descrição) vêm do detalhe dele na origem (medicamento, procedimento, dieta), que completa a mesma linha depois. O item
-- sem esse detalhe na origem não diz o tipo nem o conteúdo: fica nulo SÓ no registro migrado, para o hospital
-- completar. O item novo continua exigindo os dois. Idempotente.
ALTER TABLE protocolo_prescricao_item
  MODIFY COLUMN tipo_item VARCHAR(20) NULL COMMENT 'Tipo do item; nulo só no item migrado sem o detalhe na origem',
  DROP CONSTRAINT IF EXISTS ck_protocolo_prescricao_item_conteudo,
  DROP CONSTRAINT IF EXISTS ck_protocolo_prescricao_item_tipo_migrado;
ALTER TABLE protocolo_prescricao_item
  ADD CONSTRAINT ck_protocolo_prescricao_item_conteudo CHECK (item_prescritivel_id IS NOT NULL OR exame_id IS NOT NULL OR descricao IS NOT NULL OR origem = 'migracao'),
  ADD CONSTRAINT ck_protocolo_prescricao_item_tipo_migrado CHECK (tipo_item IS NOT NULL OR origem = 'migracao');
