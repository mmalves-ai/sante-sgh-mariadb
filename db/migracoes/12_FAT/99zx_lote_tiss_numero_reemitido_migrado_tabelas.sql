-- Recusas da cauda (rodada G, G2, ensaio 7; precedente da decisão 72): número do lote TISS reemitido na origem. O
-- número do lote é único por prestador e fonte pagadora (TISS); a origem reemitiu o mesmo número em outra data (23.506
-- lotes, 23.338 pares fonte + número, 23.506 com a data e hora). Nenhum lote real é descartado: o lote migrado guarda a
-- ordem da emissão do número (1 = primeira, na ordem da chave da origem; 2 em diante = reemissão) e a unicidade passa
-- a valer por (estabelecimento, fonte, número, ordem). Só o migrado pode ter ordem maior que 1 (CHECK): o lote novo
-- continua com o número único, inclusive contra os números migrados (todo número migrado tem a ordem 1). Aviso: o
-- lote reemitido fica visível pela ordem maior que 1 (contagem agregada). Idempotente e válida em qualquer ordem.
ALTER TABLE lote_tiss
  ADD COLUMN IF NOT EXISTS emissao_numero SMALLINT UNSIGNED NOT NULL DEFAULT 1 COMMENT 'Ordem da emissão do número do lote; maior que 1 só no lote migrado reemitido com o mesmo número na origem' AFTER numero_lote;
ALTER TABLE lote_tiss
  DROP CONSTRAINT IF EXISTS ck_lote_tiss_emissao_numero_migrado;
ALTER TABLE lote_tiss
  ADD CONSTRAINT ck_lote_tiss_emissao_numero_migrado CHECK (emissao_numero = 1 OR (emissao_numero > 1 AND origem = 'migracao'));
ALTER TABLE lote_tiss
  ADD UNIQUE KEY IF NOT EXISTS uq_lote_tiss_numero_emissao (estabelecimento_id, fonte_pagadora_id, numero_lote, emissao_numero);
ALTER TABLE lote_tiss
  DROP INDEX IF EXISTS uq_lote_tiss_numero;
