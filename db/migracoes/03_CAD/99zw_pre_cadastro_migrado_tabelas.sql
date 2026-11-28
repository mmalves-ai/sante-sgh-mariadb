-- Recusas da carga (fase 3, F02): pré-cadastro migrado. A marcação da origem sem nome de quem marcou (sem prontuário
-- nem nascimento que levem a um paciente) e o pré-cadastro convertido cujo próprio paciente não tem nascimento entram
-- com a pendência de aviso já registrada. Só relaxa no registro migrado (col IS NOT NULL OR origem = 'migracao'); o
-- dado novo continua exigindo o nome e o nascimento na conversão. Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE pre_cadastro
  MODIFY COLUMN nome VARCHAR(150) NULL COMMENT 'Nome de quem marcou; nulo só no pré-cadastro migrado sem nome na origem',
  DROP CONSTRAINT IF EXISTS ck_pre_cadastro_nascimento_conversao,
  DROP CONSTRAINT IF EXISTS ck_pre_cadastro_nome;
ALTER TABLE pre_cadastro
  ADD CONSTRAINT ck_pre_cadastro_nascimento_conversao CHECK (situacao <> 'convertido' OR data_nascimento IS NOT NULL OR origem = 'migracao'),
  ADD CONSTRAINT ck_pre_cadastro_nome CHECK (nome IS NOT NULL OR origem = 'migracao');
