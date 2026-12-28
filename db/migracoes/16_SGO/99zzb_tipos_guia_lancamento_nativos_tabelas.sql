-- SGO (revisão das telas): os tipos de guia e o lançamento de franquia que a conta e a cobrança da operadora procuram
-- pelo código. Sem eles, a operadora nova não recebe conta de prestador nem cobra franquia.
-- Só para frente e idempotente (código único): o que a operadora já tem fica como está.
INSERT IGNORE INTO tipo_guia_plano (codigo, descricao, internacao, criado_em) VALUES
  ('consulta', 'Guia de consulta', FALSE, UTC_TIMESTAMP(3)),
  ('sp_sadt', 'Guia de serviço profissional e exames', FALSE, UTC_TIMESTAMP(3)),
  ('internacao', 'Guia de solicitação de internação', TRUE, UTC_TIMESTAMP(3)),
  ('resumo_internacao', 'Guia de resumo de internação', TRUE, UTC_TIMESTAMP(3)),
  ('honorario', 'Guia de honorário individual', FALSE, UTC_TIMESTAMP(3));
INSERT IGNORE INTO tipo_lancamento_fatura (codigo, descricao, natureza, categoria, criado_em) VALUES
  ('franquia', 'Franquia', 'debito', 'franquia', UTC_TIMESTAMP(3));
