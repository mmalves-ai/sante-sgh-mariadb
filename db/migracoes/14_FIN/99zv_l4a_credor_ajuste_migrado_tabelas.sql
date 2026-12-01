-- Recusas da cauda (rodada L', L'4a; decisões gerais G2 e G4 e precedentes das decisões 47, 72 e 80).
-- 1) Credor que a origem não liga a nenhum cadastro com par seguro: o título a pagar e o adiantamento MIGRADOS entram
--    sem o credor ligado, com o código como a origem o informou (credor_informado) e o aviso agregado
--    credor_sem_cadastro_na_origem; o hospital liga o credor pela tela antes de pagar (o pagamento recusa com
--    credor-nao-informado). Na ProntoCardio: 9.963 títulos de prestador (TP_FORNPRES P) com código fora do cadastro de
--    fornecedores e sem espaço de código provado (com o beneficiário informado, o código bate com a inscrição dele em
--    240 de 1.662 e com o profissional em 1 de 1.662), 1 de fornecedor fora do cadastro, os RPA sem profissional e os
--    7 adiantamentos de empresa médica (E) sem prestador com profissional único. Nunca vínculo presumido.
-- 2) Ajuste com a sequência repetida na mesma parcela (a origem numera por parcela E tipo de ajuste; 0 duplicatas
--    exatas): o migrado é renumerado na ordem da origem (o único fica, o repetido ganha o próximo livre) e a sequência
--    da origem fica em sequencia_origem, só do migrado.
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): ADD COLUMN IF NOT EXISTS e DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE titulo_pagar
  ADD COLUMN IF NOT EXISTS credor_informado VARCHAR(30) NULL COMMENT 'Só no migrado: código do credor como a origem o informou (sem par seguro no cadastro, o credor fica sem ligação e o hospital o liga pela tela)';
ALTER TABLE titulo_pagar
  DROP CONSTRAINT IF EXISTS ck_titulo_pagar_credor;
ALTER TABLE titulo_pagar
  ADD CONSTRAINT ck_titulo_pagar_credor CHECK ((empresa_fornecedora_id IS NOT NULL) + (profissional_id IS NOT NULL) + (colaborador_id IS NOT NULL) = 1 OR (origem = 'migracao' AND credor_informado IS NOT NULL AND empresa_fornecedora_id IS NULL AND profissional_id IS NULL AND colaborador_id IS NULL));
ALTER TABLE adiantamento
  ADD COLUMN IF NOT EXISTS credor_informado VARCHAR(30) NULL COMMENT 'Só no migrado: código do credor como a origem o informou (sem par seguro no cadastro, o credor fica sem ligação e o hospital o liga pela tela)';
ALTER TABLE adiantamento
  DROP CONSTRAINT IF EXISTS ck_adiantamento_credor;
ALTER TABLE adiantamento
  ADD CONSTRAINT ck_adiantamento_credor CHECK ((tipo_credor = 'fornecedor' AND empresa_fornecedora_id IS NOT NULL AND profissional_id IS NULL) OR (tipo_credor = 'profissional' AND profissional_id IS NOT NULL AND empresa_fornecedora_id IS NULL) OR (origem = 'migracao' AND credor_informado IS NOT NULL AND empresa_fornecedora_id IS NULL AND profissional_id IS NULL));
ALTER TABLE ajuste_titulo
  ADD COLUMN IF NOT EXISTS sequencia_origem INT NULL COMMENT 'Só no migrado: sequência como a origem a numerou (repetida na parcela entre tipos de ajuste)';
