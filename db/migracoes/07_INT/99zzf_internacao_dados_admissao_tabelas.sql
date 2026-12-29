-- Internação (revisão das telas): o que a admissão pergunta e não tinha onde ficar — de onde o paciente veio, o primeiro
-- nível de cuidado e a acomodação que o plano cobre (a do leito, em acomodacao_id, pode ser outra). Só para frente e
-- idempotente; as internações anteriores ficam sem a informação.
ALTER TABLE internacao
  ADD COLUMN IF NOT EXISTS forma_entrada VARCHAR(30) NULL COMMENT 'De onde o paciente veio na admissão' AFTER procedencia_internacao_id,
  ADD COLUMN IF NOT EXISTS nivel_cuidado_admissao VARCHAR(30) NULL COMMENT 'Primeiro nível de cuidado, informado na admissão' AFTER forma_entrada,
  ADD COLUMN IF NOT EXISTS acomodacao_plano VARCHAR(30) NULL COMMENT 'Acomodação coberta pelo plano do paciente' AFTER acomodacao_id;
ALTER TABLE internacao
  ADD CONSTRAINT IF NOT EXISTS ck_internacao_forma_entrada CHECK (forma_entrada IS NULL OR forma_entrada IN ('pronto_atendimento', 'ambulatorio', 'transferencia_externa', 'eletiva', 'cirurgia'));
ALTER TABLE internacao
  ADD CONSTRAINT IF NOT EXISTS ck_internacao_nivel_cuidado_admissao CHECK (nivel_cuidado_admissao IS NULL OR nivel_cuidado_admissao IN ('minimo', 'intermediario', 'alta_dependencia', 'semi_intensivo', 'intensivo'));
ALTER TABLE internacao
  ADD CONSTRAINT IF NOT EXISTS ck_internacao_acomodacao_plano CHECK (acomodacao_plano IS NULL OR acomodacao_plano IN ('apartamento', 'enfermaria'));
