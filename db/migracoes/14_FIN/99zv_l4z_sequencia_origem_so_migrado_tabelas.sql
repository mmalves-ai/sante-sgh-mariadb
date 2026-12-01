-- Recusas da cauda (rodada L, L''3, R2-8): a numeração da origem (sequencia_origem, G4) existe só no registro migrado,
-- como no 08_CC/99zv_l6b. O registro novo nunca a tem. Idempotente.
-- L'''1: era a 99zv_l3c, que o instalador aplicava ANTES das 99zv_l4a/l4b que criam a coluna ('Unknown column
-- sequencia_origem in CHECK'; nunca aplicou num banco); o nome 99zv_l4z a põe depois delas.
ALTER TABLE ajuste_titulo DROP CONSTRAINT IF EXISTS ck_ajuste_titulo_sequencia_origem_migrado;
ALTER TABLE ajuste_titulo
  ADD CONSTRAINT ck_ajuste_titulo_sequencia_origem_migrado CHECK (sequencia_origem IS NULL OR origem = 'migracao');
ALTER TABLE parcela_receber DROP CONSTRAINT IF EXISTS ck_parcela_receber_sequencia_origem_migrado;
ALTER TABLE parcela_receber
  ADD CONSTRAINT ck_parcela_receber_sequencia_origem_migrado CHECK (sequencia_origem IS NULL OR origem = 'migracao');
