-- SUP (revisão das telas): os tipos que o estoque procura pelo código ao gravar. Sem eles, o cliente novo não dá entrada
-- em nota, não dispensa, não transfere, não devolve nem acerta inventário ("não está no catálogo do estoque deste
-- cliente"). São nativos do produto: o hospital não escolhe o código.
-- Só para frente e idempotente (código único): o que o hospital já tem fica como está.
INSERT IGNORE INTO tipo_movimento_estoque (codigo, descricao, natureza, sentido, gera_consumo, sistema, criado_em) VALUES
  ('saida_setor', 'Saída para o setor', 'consumo_setor', 'saida', TRUE, TRUE, UTC_TIMESTAMP(3)),
  ('saida_paciente', 'Saída para o paciente', 'consumo_paciente', 'saida', TRUE, TRUE, UTC_TIMESTAMP(3)),
  ('saida_terceiro', 'Saída para terceiro', 'saida', 'saida', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('devolucao_interna', 'Devolução ao estoque', 'devolucao', 'entrada', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('transferencia_saida', 'Transferência entre locais (saída)', 'transferencia', 'saida', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('transferencia_entrada', 'Transferência entre locais (entrada)', 'transferencia', 'entrada', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('transferencia_envio', 'Envio a outro estabelecimento', 'transferencia', 'saida', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('entrada_nota', 'Entrada por nota fiscal', 'entrada', 'entrada', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('acerto_entrada', 'Acerto de inventário (sobra)', 'inventario', 'entrada', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('acerto_saida', 'Acerto de inventário (falta)', 'inventario', 'saida', FALSE, TRUE, UTC_TIMESTAMP(3)),
  ('estoque_inicial', 'Saldo inicial', 'entrada', 'entrada', FALSE, TRUE, UTC_TIMESTAMP(3));
INSERT IGNORE INTO tipo_entrada_estoque (codigo, descricao, natureza, tipo_movimento_estoque_id, exige_documento_fiscal, exige_fornecedor, gera_conta_pagar, criado_em)
  SELECT 'compra', 'Compra com nota fiscal', 'compra', id, TRUE, TRUE, TRUE, UTC_TIMESTAMP(3)
    FROM tipo_movimento_estoque WHERE codigo = 'entrada_nota';
INSERT IGNORE INTO motivo_ajuste_estoque (codigo, descricao, efeito, criado_em) VALUES
  ('inventario', 'Acerto do inventário', 'ambos', UTC_TIMESTAMP(3));
