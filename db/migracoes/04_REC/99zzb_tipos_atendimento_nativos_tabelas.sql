-- REC (revisão das telas): os tipos de atendimento que a abertura procura pelo código. Sem eles, o cliente novo não abre
-- nenhum atendimento ("Tipo de atendimento não configurado no cliente") e nenhuma tela diz quais códigos cadastrar.
-- Só para frente e idempotente (código único): o tipo que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO categoria_atendimento (codigo, descricao, tipo_base, laboratorio, criado_em) VALUES
  ('consulta', 'Consulta ambulatorial', 'ambulatorio', FALSE, UTC_TIMESTAMP(3)),
  ('pa', 'Pronto atendimento', 'pronto_atendimento', FALSE, UTC_TIMESTAMP(3)),
  ('exame', 'Exame ambulatorial', 'externo', FALSE, UTC_TIMESTAMP(3)),
  ('requisicaoLab', 'Requisição de laboratório sem consulta', 'externo', TRUE, UTC_TIMESTAMP(3));
