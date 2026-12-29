-- Qualidade (revisão das telas): os tipos, a classificação e o dano do incidente e os sítios de infecção. Sem eles, o cliente
-- novo não registra notificação de incidente nem infecção relacionada à assistência.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO tipo_incidente (codigo, descricao, nivel, criado_em) VALUES
  ('medicacao', 'Medicação', 'tipo', UTC_TIMESTAMP(3)),
  ('queda', 'Queda', 'tipo', UTC_TIMESTAMP(3)),
  ('lesao_pressao', 'Lesão por pressão', 'tipo', UTC_TIMESTAMP(3)),
  ('identificacao', 'Identificação do paciente', 'tipo', UTC_TIMESTAMP(3)),
  ('cirurgia', 'Cirurgia ou procedimento', 'tipo', UTC_TIMESTAMP(3)),
  ('infeccao', 'Infecção relacionada à assistência', 'tipo', UTC_TIMESTAMP(3)),
  ('transfusao', 'Transfusão', 'tipo', UTC_TIMESTAMP(3)),
  ('dispositivo', 'Dispositivo, equipamento ou material', 'tipo', UTC_TIMESTAMP(3)),
  ('flebite', 'Flebite (acesso venoso periférico)', 'tipo', UTC_TIMESTAMP(3)),
  ('outro', 'Outro', 'tipo', UTC_TIMESTAMP(3));

INSERT IGNORE INTO classificacao_incidente (codigo, descricao, atingiu_paciente, houve_dano, ordem, criado_em) VALUES
  ('circunstancia_notificavel', 'Circunstância notificável', FALSE, FALSE, 1, UTC_TIMESTAMP(3)),
  ('quase_erro', 'Quase erro', FALSE, FALSE, 2, UTC_TIMESTAMP(3)),
  ('incidente_sem_dano', 'Incidente sem dano', TRUE, FALSE, 3, UTC_TIMESTAMP(3)),
  ('evento_adverso', 'Evento adverso', TRUE, TRUE, 4, UTC_TIMESTAMP(3));

INSERT IGNORE INTO grau_dano (codigo, descricao, ordem, criado_em) VALUES
  ('nenhum', 'Nenhum', 0, UTC_TIMESTAMP(3)),
  ('leve', 'Leve', 1, UTC_TIMESTAMP(3)),
  ('moderado', 'Moderado', 2, UTC_TIMESTAMP(3)),
  ('grave', 'Grave', 3, UTC_TIMESTAMP(3)),
  ('obito', 'Óbito', 4, UTC_TIMESTAMP(3));

INSERT IGNORE INTO sitio_infeccao (codigo, descricao, versao_criterio, dispositivo_associado, criado_em) VALUES
  ('ipcs', 'Infecção primária da corrente sanguínea', '1', 'cateter_venoso_central', UTC_TIMESTAMP(3)),
  ('pav', 'Pneumonia associada à ventilação mecânica', '1', 'ventilacao_mecanica', UTC_TIMESTAMP(3)),
  ('itu', 'Infecção do trato urinário', '1', 'sonda_vesical', UTC_TIMESTAMP(3)),
  ('isc', 'Infecção de sítio cirúrgico', '1', NULL, UTC_TIMESTAMP(3)),
  ('pneumonia', 'Pneumonia não associada à ventilação', '1', NULL, UTC_TIMESTAMP(3)),
  ('outra', 'Outra IRAS', '1', NULL, UTC_TIMESTAMP(3));
