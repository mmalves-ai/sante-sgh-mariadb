-- Tipos nativos do financeiro: o tipo de credor (fornecedor, médico, folha...) e o tipo de lançamento bancário (tarifa,
-- transferência, pagamento e recebimento de título...) que as operações do sistema procuram pelo código. Sem eles o
-- cliente não lança título a pagar, não lança movimento na conta nem dá baixa ("falta no cadastro do financeiro").
-- Espelha db/sementes/14_financeiro.json para o cliente que já existe. Idempotente e válida em qualquer ordem (ADR
-- 0002): só inclui o código que falta. O que o cliente já tem (editado ou inativado) fica como está.
INSERT INTO tipo_credor (codigo, descricao, natureza, sentido, criado_em)
  SELECT 'fornecedor', 'Fornecedor', 'fornecedor', 'pagar', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_credor WHERE codigo = 'fornecedor');
INSERT INTO tipo_credor (codigo, descricao, natureza, sentido, criado_em)
  SELECT 'medico', 'Médico', 'medico', 'pagar', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_credor WHERE codigo = 'medico');
INSERT INTO tipo_credor (codigo, descricao, natureza, sentido, criado_em)
  SELECT 'empresa_medica', 'Empresa médica', 'prestador', 'pagar', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_credor WHERE codigo = 'empresa_medica');
INSERT INTO tipo_credor (codigo, descricao, natureza, sentido, criado_em)
  SELECT 'folha', 'Folha de pagamento', 'folha', 'pagar', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_credor WHERE codigo = 'folha');
INSERT INTO tipo_credor (codigo, descricao, natureza, sentido, criado_em)
  SELECT 'colaborador', 'Colaborador', 'outro', 'pagar', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_credor WHERE codigo = 'colaborador');
INSERT INTO tipo_credor (codigo, descricao, natureza, sentido, criado_em)
  SELECT 'tributos', 'Tributos e encargos', 'tributo', 'pagar', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_credor WHERE codigo = 'tributos');
INSERT INTO tipo_lancamento_bancario (codigo, descricao, sentido, transferencia, tarifa, uso_caixa, criado_em)
  SELECT 'tarifa', 'Tarifa e outros débitos da conta', 'debito', FALSE, TRUE, FALSE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_lancamento_bancario WHERE codigo = 'tarifa');
INSERT INTO tipo_lancamento_bancario (codigo, descricao, sentido, transferencia, tarifa, uso_caixa, criado_em)
  SELECT 'fechamento_caixa', 'Fechamento de caixa', 'credito', FALSE, FALSE, TRUE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_lancamento_bancario WHERE codigo = 'fechamento_caixa');
INSERT INTO tipo_lancamento_bancario (codigo, descricao, sentido, transferencia, tarifa, uso_caixa, criado_em)
  SELECT 'transferencia', 'Transferência entre contas', 'transferencia', TRUE, FALSE, FALSE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_lancamento_bancario WHERE codigo = 'transferencia');
INSERT INTO tipo_lancamento_bancario (codigo, descricao, sentido, transferencia, tarifa, uso_caixa, criado_em)
  SELECT 'credito_avulso', 'Crédito avulso', 'credito', FALSE, FALSE, FALSE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_lancamento_bancario WHERE codigo = 'credito_avulso');
INSERT INTO tipo_lancamento_bancario (codigo, descricao, sentido, transferencia, tarifa, uso_caixa, criado_em)
  SELECT 'debito_avulso', 'Débito avulso', 'debito', FALSE, FALSE, FALSE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_lancamento_bancario WHERE codigo = 'debito_avulso');
INSERT INTO tipo_lancamento_bancario (codigo, descricao, sentido, transferencia, tarifa, uso_caixa, criado_em)
  SELECT 'pagamento_titulo', 'Pagamento de título', 'debito', FALSE, FALSE, FALSE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_lancamento_bancario WHERE codigo = 'pagamento_titulo');
INSERT INTO tipo_lancamento_bancario (codigo, descricao, sentido, transferencia, tarifa, uso_caixa, criado_em)
  SELECT 'recebimento_titulo', 'Recebimento de título', 'credito', FALSE, FALSE, FALSE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_lancamento_bancario WHERE codigo = 'recebimento_titulo');
INSERT INTO tipo_lancamento_bancario (codigo, descricao, sentido, transferencia, tarifa, uso_caixa, criado_em)
  SELECT 'coparticipacao', 'Coparticipação descontada em folha', 'credito', FALSE, FALSE, FALSE, UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tipo_lancamento_bancario WHERE codigo = 'coparticipacao');
