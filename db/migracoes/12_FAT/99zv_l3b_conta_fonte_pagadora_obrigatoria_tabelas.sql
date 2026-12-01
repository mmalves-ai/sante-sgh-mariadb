-- Recusas da cauda (rodada L'3, corrigida na L'''1 sem editar a 99zv_l3 já aplicada): a fonte pagadora da conta volta
-- a ser obrigatória também no migrado. CON=0 é o convênio de chave 0 (G1, zero_e_chave): a conta externa sem convênio
-- liga a ele, e sem a chave 0 na origem a linha é recusada (nunca uma fonte presumida). A competência e o início
-- continuam nulos só na conta migrada sem o dado na origem (12_FAT/99zv_l3), com os avisos competencia_nao_informada e
-- inicio_conta_nao_informado, e o domínio barra o fechamento dessa conta (conta-sem-dado-migrado).
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE conta_hospitalar
  MODIFY COLUMN fonte_pagadora_id BIGINT UNSIGNED NOT NULL,
  DROP CONSTRAINT IF EXISTS ck_conta_hospitalar_dado_migrado;
ALTER TABLE conta_hospitalar
  ADD CONSTRAINT ck_conta_hospitalar_dado_migrado CHECK ((competencia IS NOT NULL AND inicio_em IS NOT NULL) OR origem = 'migracao');
