-- Motivos de baixa do bem de fábrica (revisão das telas, 28/12/2026), um por tipo. A baixa exige o motivo do cadastro:
-- sem a lista, o cliente novo não dá baixa em bem nenhum. O hospital acrescenta, renomeia ou desliga os seus em Domínios.
-- Só para frente e idempotente (ADR 0002): o tipo que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO motivo_baixa_bem (codigo, descricao, tipo_baixa, exige_laudo, criado_em)
SELECT n.tipo, n.descricao, n.tipo, n.laudo, UTC_TIMESTAMP(3) FROM (
  SELECT 'obsolescencia' AS tipo, 'Obsolescência ou sem conserto' AS descricao, TRUE AS laudo UNION ALL
  SELECT 'venda' AS tipo, 'Venda' AS descricao, FALSE AS laudo UNION ALL
  SELECT 'doacao' AS tipo, 'Doação' AS descricao, FALSE AS laudo UNION ALL
  SELECT 'perda' AS tipo, 'Perda ou extravio' AS descricao, FALSE AS laudo UNION ALL
  SELECT 'furto' AS tipo, 'Furto ou roubo' AS descricao, FALSE AS laudo UNION ALL
  SELECT 'sinistro' AS tipo, 'Sinistro (incêndio, alagamento, acidente)' AS descricao, FALSE AS laudo UNION ALL
  SELECT 'outro' AS tipo, 'Outro motivo (descrever na justificativa)' AS descricao, FALSE AS laudo) n
 WHERE NOT EXISTS (SELECT 1 FROM motivo_baixa_bem m WHERE m.tipo_baixa = n.tipo);
