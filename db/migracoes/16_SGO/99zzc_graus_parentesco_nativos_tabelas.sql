-- Parentesco (revisão das telas): os graus que a recepção oferece para o responsável pelo paciente. Sem eles, o cliente
-- novo perdia o parentesco escolhido na abertura do atendimento.
-- O código é um nome, e não um número, para não se confundir com o grau numerado que a carga traz do cadastro do hospital.
-- Só para frente e idempotente (código único): o grau que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO grau_parentesco_dependente (codigo, descricao, tipo_beneficiario, criado_em) VALUES
  ('conjuge', 'Cônjuge', 'dependente', UTC_TIMESTAMP(3)),
  ('pai', 'Pai', 'agregado', UTC_TIMESTAMP(3)),
  ('mae', 'Mãe', 'agregado', UTC_TIMESTAMP(3)),
  ('filho', 'Filho ou filha', 'dependente', UTC_TIMESTAMP(3)),
  ('mae_recem_nascido', 'Mãe (recém-nascido)', 'agregado', UTC_TIMESTAMP(3)),
  ('irmao', 'Irmão ou irmã', 'agregado', UTC_TIMESTAMP(3)),
  ('avo', 'Avô ou avó', 'agregado', UTC_TIMESTAMP(3)),
  ('tutor_curador', 'Tutor ou curador', 'agregado', UTC_TIMESTAMP(3)),
  ('outro', 'Outro', 'agregado', UTC_TIMESTAMP(3));
