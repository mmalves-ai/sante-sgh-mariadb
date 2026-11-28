-- Recusas da carga (fase 3, F04): quarto implícito migrado. O leito da origem cujo quarto não existe no cadastro de
-- quartos da origem ganha um quarto implícito (origem 'migracao') sem categoria, que o hospital classifica pela
-- pendência quarto_inexistente_na_origem. Só relaxa no registro migrado (col IS NOT NULL OR origem = 'migracao'); o
-- quarto novo continua exigindo a categoria. Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE acomodacao
  MODIFY COLUMN categoria_acomodacao_id BIGINT UNSIGNED NULL COMMENT 'Categoria do quarto; nula só no quarto migrado implícito, a classificar pelo hospital',
  DROP CONSTRAINT IF EXISTS ck_acomodacao_categoria_migrada;
ALTER TABLE acomodacao
  ADD CONSTRAINT ck_acomodacao_categoria_migrada CHECK (categoria_acomodacao_id IS NOT NULL OR origem = 'migracao');
