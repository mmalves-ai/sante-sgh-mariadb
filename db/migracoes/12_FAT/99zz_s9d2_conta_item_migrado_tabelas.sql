-- Cauda de recusas (S9-D2, decisão N?): item da conta migrado com a realização ou a quantidade como a origem informa.
-- Na origem da ProntoCardio (contagem de 10/12), 1 dos 4,3 milhões de itens tem a data sentinela 1899 (realização não
-- informada) e 2 têm a quantidade 0 (os dois incluídos no pacote, sem cobrança à parte; nenhum negativo). Dado ausente ou
-- informado como zero, provado (precedente da decisão 72): realização nula e quantidade zero SÓ no item migrado; o
-- aviso data_sentinela do conector fica aberto. O item novo continua exigindo a realização e a quantidade maior que zero.
-- Tabela grande (4,3 M linhas): o MODIFY reconstrói a tabela; o orquestrador mede o tempo ao aplicar.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS.
ALTER TABLE conta_hospitalar_item
  MODIFY realizado_em DATETIME(3) NULL COMMENT 'Realização do item; obrigatória, salvo no item migrado sem a data na origem',
  DROP CONSTRAINT IF EXISTS ck_conta_hospitalar_item_realizado_informado,
  DROP CONSTRAINT IF EXISTS ck_conta_hospitalar_item_quantidade;
ALTER TABLE conta_hospitalar_item
  ADD CONSTRAINT ck_conta_hospitalar_item_realizado_informado CHECK (realizado_em IS NOT NULL OR origem = 'migracao'),
  ADD CONSTRAINT ck_conta_hospitalar_item_quantidade CHECK (quantidade > 0 OR (origem = 'migracao' AND quantidade = 0));
