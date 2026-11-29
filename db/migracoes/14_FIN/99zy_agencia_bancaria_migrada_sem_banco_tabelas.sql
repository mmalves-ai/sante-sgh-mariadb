-- Recusas da carga (fase 3, ensaio 1): agência bancária migrada sem banco identificável. A origem tem agências cujo
-- banco não existe mais no cadastro de bancos dela ou existe sem o código de compensação; sem o código não há como
-- ligar o banco ao catálogo oficial (o nome da origem é livre). A agência entra com banco nulo, como registro migrado,
-- para o hospital completar (a pendência da carga aponta a agência). Só relaxa no registro migrado (origem = 'migracao');
-- a agência nova continua exigindo o banco. Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repete a mesma
-- definição e o CHECK é apagado com IF EXISTS antes de recriado.
-- Divergência intencional (decisão 75): a agência sem banco NÃO é adotada entre empresas. A adoção do conector é por
-- (banco_id, codigo_agencia) e só vale com as duas preenchidas, e a chave única uq_agencia_bancaria_banco_codigo não
-- colide com NULL: a mesma agência sem banco em duas empresas vira duas linhas, cada uma com a pendência. Sem o banco,
-- o código da agência não a identifica (o mesmo número existe em bancos diferentes) e o nome é livre; ao completar o
-- banco, a segunda colide na chave única e o hospital une as duas.
ALTER TABLE agencia_bancaria
  MODIFY COLUMN banco_id BIGINT UNSIGNED NULL COMMENT 'Banco da agência; nulo só na agência migrada cujo banco a origem não identifica (o hospital completa)';
ALTER TABLE agencia_bancaria
  DROP CONSTRAINT IF EXISTS ck_agencia_bancaria_banco_migrado;
ALTER TABLE agencia_bancaria
  ADD CONSTRAINT ck_agencia_bancaria_banco_migrado CHECK (banco_id IS NOT NULL OR origem = 'migracao');
