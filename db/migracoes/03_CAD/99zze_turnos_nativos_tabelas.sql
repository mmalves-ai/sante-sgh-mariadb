-- Cadastro (revisão das telas): os turnos de 12 horas da passagem de plantão. Sem eles, a enfermagem do cliente novo não
-- passa o plantão.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO turno_padrao (codigo, descricao, hora_inicio, hora_fim, ordem_exibicao, criado_em) VALUES
  ('diurno', 'Diurno', '07:00:00', '19:00:00', 1, UTC_TIMESTAMP(3)),
  ('noturno', 'Noturno', '19:00:00', '07:00:00', 2, UTC_TIMESTAMP(3));
