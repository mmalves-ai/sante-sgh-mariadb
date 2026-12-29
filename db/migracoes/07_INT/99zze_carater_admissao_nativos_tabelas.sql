-- Internação (revisão das telas): o caráter eletivo e o de urgência. Sem eles, o cliente novo não faz a pré-internação.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO carater_admissao (codigo, descricao, codigo_tiss, urgencia, criado_em)
  SELECT n.codigo, n.descricao, n.codigo_tiss, n.urgencia, UTC_TIMESTAMP(3) FROM (
    SELECT 'eletiva' AS codigo, 'Eletiva' AS descricao, '1' AS codigo_tiss, FALSE AS urgencia
    UNION ALL SELECT 'urgencia', 'Urgência ou emergência', '2', TRUE) n
   WHERE NOT EXISTS (SELECT 1 FROM carater_admissao x WHERE x.urgencia <=> n.urgencia);
