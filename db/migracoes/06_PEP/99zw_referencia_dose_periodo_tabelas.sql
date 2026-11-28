-- Recusas da carga (fase 3, S2a): base de cálculo 'periodo' (dose referida ao período, como a dose diária), sem unidade de base. Vale para todo registro, não só o migrado. Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE referencia_dose
  DROP CONSTRAINT IF EXISTS ck_referencia_dose_base_calculo,
  DROP CONSTRAINT IF EXISTS ck_referencia_dose_unidade_base;
ALTER TABLE referencia_dose
  ADD CONSTRAINT ck_referencia_dose_base_calculo CHECK (base_calculo IN ('peso','superficie_corporal','dose_fixa','idade','area_sob_curva','periodo')),
  ADD CONSTRAINT ck_referencia_dose_unidade_base CHECK (base_calculo IN ('dose_fixa','periodo') OR unidade_base IS NOT NULL);
