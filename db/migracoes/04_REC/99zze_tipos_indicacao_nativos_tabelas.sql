-- Recepção (revisão das telas): quem indicou o paciente. Sem os tipos, a captação do paciente não se registra no cliente
-- novo. Um por natureza; o código é um nome, e não um número, para não se confundir com o tipo que a carga traz.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO tipo_indicacao (codigo, descricao, categoria, exige_profissional, exige_complemento, criado_em) VALUES
  ('proprio_paciente', 'O próprio paciente', 'proprio_paciente', FALSE, FALSE, UTC_TIMESTAMP(3)),
  ('medico_externo', 'Médico de fora', 'medico_externo', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('hospital', 'Outro hospital ou clínica', 'hospital', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('colaborador', 'Colaborador do hospital', 'colaborador', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('parceiro', 'Empresa parceira', 'parceiro', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('formador_opiniao', 'Influenciador ou mídia', 'formador_opiniao', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('outro', 'Outra indicação', 'outro', FALSE, TRUE, UTC_TIMESTAMP(3));
