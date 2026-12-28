-- FAT (revisão das telas): a origem "estoque" do item da conta, que o consumo do paciente procura pelo código ao lançar o
-- material e o medicamento na conta. Só para frente e idempotente (código único).
INSERT IGNORE INTO origem_lancamento (codigo, descricao, automatica, criado_em) VALUES
  ('estoque', 'Estoque (consumo do paciente)', TRUE, UTC_TIMESTAMP(3));
