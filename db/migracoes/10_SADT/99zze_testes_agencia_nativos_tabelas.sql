-- Agência transfusional (revisão das telas): os testes do paciente. Sem eles, o cliente novo não registra a tipagem, a
-- pesquisa de anticorpos nem a prova cruzada.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO tipo_teste_imuno_hematologico (codigo, descricao, ordem, aplica_pre_transfusional, criado_em) VALUES
  ('abo_rh', 'Tipagem ABO e RhD', 1, TRUE, UTC_TIMESTAMP(3)),
  ('pai', 'Pesquisa de anticorpos irregulares', 2, TRUE, UTC_TIMESTAMP(3)),
  ('prova_cruzada', 'Prova cruzada', 3, TRUE, UTC_TIMESTAMP(3));
