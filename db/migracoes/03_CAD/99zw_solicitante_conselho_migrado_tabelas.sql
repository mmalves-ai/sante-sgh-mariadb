-- Recusas da carga (fase 3, F02): solicitante externo migrado sem conselho conhecido. O conselho nulo na origem era
-- presumido; quando a chave presumida (conselho, UF, número) já existe, o conector retira o valor presumido em vez de
-- fundir duas pessoas por dado inventado, e a linha própria entra com a pendência valor_presumido_retirado. Só relaxa
-- no registro migrado (col IS NOT NULL OR origem = 'migracao'); o solicitante novo continua exigindo o conselho. A
-- chave única (conselho, UF, número) aceita o nulo. Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE solicitante_externo
  MODIFY COLUMN conselho_classe_id BIGINT UNSIGNED NULL COMMENT 'Conselho do registro; nulo só no solicitante migrado sem conselho conhecido',
  DROP CONSTRAINT IF EXISTS ck_solicitante_externo_conselho_classe;
ALTER TABLE solicitante_externo
  ADD CONSTRAINT ck_solicitante_externo_conselho_classe CHECK (conselho_classe_id IS NOT NULL OR origem = 'migracao');
