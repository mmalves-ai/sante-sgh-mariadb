-- Recusas da carga (fase 3, S2b): o histórico da situação especial da empresa inclui o período normal (código oficial 0)
-- entre as situações especiais. O gerador da escrituração ignora 'normal' ao montar o indicador de situação especial.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE situacao_especial_empresa DROP CONSTRAINT IF EXISTS ck_situacao_especial_empresa_situacao;
ALTER TABLE situacao_especial_empresa
  ADD CONSTRAINT ck_situacao_especial_empresa_situacao CHECK (situacao IN ('normal','cisao_total','cisao_parcial','fusao','incorporacao_incorporada','incorporacao_incorporadora','extincao','transformacao'));
