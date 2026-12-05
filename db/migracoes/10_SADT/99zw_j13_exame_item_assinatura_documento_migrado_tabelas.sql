-- Rodada J (J-13; precedente da decisão 72): a assinatura de exame migrada cujo exame não tem ligação com o documento
-- assinado na origem (a tabela de ligação da origem não tem linha para ela: 689.232 de 1.515.404 na contagem de
-- 05/12/2026) não diz qual documento do prontuário a cobre. Ligar pelo grupo de exames ou pelo paciente seria vínculo
-- presumido (decisão 47). O registro migrado entra com o documento nulo ("não informado"), com o aviso
-- assinatura_sem_documento_na_origem; a assinatura nova (laudo assinado pelo sistema) continua exigindo o documento.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repete a mesma definição e o CHECK é apagado com IF EXISTS
-- antes de recriado.
ALTER TABLE exame_item_assinatura
  MODIFY COLUMN documento_prontuario_id BIGINT UNSIGNED NULL COMMENT 'Documento assinado que cobre o exame; nulo só na assinatura migrada sem a ligação na origem (não informado)';
ALTER TABLE exame_item_assinatura
  DROP CONSTRAINT IF EXISTS ck_exame_item_assinatura_documento_migrado;
ALTER TABLE exame_item_assinatura
  ADD CONSTRAINT ck_exame_item_assinatura_documento_migrado CHECK (documento_prontuario_id IS NOT NULL OR origem = 'migracao');
