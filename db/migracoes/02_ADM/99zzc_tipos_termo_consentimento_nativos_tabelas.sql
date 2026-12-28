-- Administração (revisão das telas): os tipos de termo de proteção de dados que a ficha do paciente e o portal procuram
-- pelo código (decisão 229). Sem eles, o cliente novo não registra consentimento no balcão nem pelo portal ("O tipo de
-- termo do consentimento... não está cadastrado neste cliente").
-- Só para frente e idempotente: o código que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO tipo_termo_lgpd (codigo, descricao, finalidade, criado_em) VALUES
  ('cadastro_paciente', 'Consentimento registrado no balcão', 'consentimento', UTC_TIMESTAMP(3)),
  ('portal_paciente', 'Consentimento registrado pelo portal do paciente', 'consentimento', UTC_TIMESTAMP(3));
