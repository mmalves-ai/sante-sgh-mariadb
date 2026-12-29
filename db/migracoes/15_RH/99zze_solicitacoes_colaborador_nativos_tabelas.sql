-- Pessoas (revisão das telas): os tipos de pedido do autoatendimento. Sem eles, o colaborador do cliente novo não pede férias,
-- abono nem ajuste de ponto.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO tipo_solicitacao_colaborador (codigo, descricao, criado_em) VALUES
  ('ferias', 'Férias', UTC_TIMESTAMP(3)),
  ('abono', 'Abono de falta ou atraso', UTC_TIMESTAMP(3)),
  ('ajuste_ponto', 'Ajuste de ponto', UTC_TIMESTAMP(3)),
  ('alteracao_cadastral', 'Alteração cadastral', UTC_TIMESTAMP(3)),
  ('atestado', 'Atestado', UTC_TIMESTAMP(3));
