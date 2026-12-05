-- Rodada J (carga por jobs, J-1 c; decisão 115 do dono, precedente da decisão 72): a entrega ao setor migrada cujo
-- documento de saída não tem local de consumo na origem (nem pelo lançamento ao paciente) não diz para que setor foi.
-- Entra com o setor nulo, só no registro migrado, com o aviso agregado setor_nao_informado do conector, para o
-- hospital completar. A entrega nova continua exigindo o setor. Idempotente.
ALTER TABLE entrega_setor
  MODIFY COLUMN setor_funcional_id BIGINT UNSIGNED NULL COMMENT 'Setor que recebe; nulo só na entrega migrada sem local de consumo na origem',
  DROP CONSTRAINT IF EXISTS ck_entrega_setor_setor_migrado;
ALTER TABLE entrega_setor
  ADD CONSTRAINT ck_entrega_setor_setor_migrado CHECK (setor_funcional_id IS NOT NULL OR origem = 'migracao');
