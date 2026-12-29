-- Conta (revisão das telas): as funções de cobrança da equipe cirúrgica. Sem elas, a equipe do ato não vai ao item da conta.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO funcao_equipe_cobranca (codigo, descricao, tipo_funcao, ordem_auxiliar, ordem_apresentacao, criado_em)
  SELECT n.codigo, n.descricao, n.tipo_funcao, n.ordem_auxiliar, n.ordem_apresentacao, UTC_TIMESTAMP(3) FROM (
    SELECT 'cirurgiao' AS codigo, 'Cirurgião' AS descricao, 'cirurgiao' AS tipo_funcao, NULL AS ordem_auxiliar, 1 AS ordem_apresentacao
    UNION ALL SELECT 'auxiliar1', '1º auxiliar', 'auxiliar', 1, 2
    UNION ALL SELECT 'auxiliar2', '2º auxiliar', 'auxiliar', 2, 3
    UNION ALL SELECT 'auxiliar3', '3º auxiliar', 'auxiliar', 3, 4
    UNION ALL SELECT 'anestesista', 'Anestesista', 'anestesista', NULL, 5
    UNION ALL SELECT 'instrumentador', 'Instrumentador', 'instrumentador', NULL, 6) n
   WHERE NOT EXISTS (SELECT 1 FROM funcao_equipe_cobranca x WHERE x.tipo_funcao <=> n.tipo_funcao AND x.ordem_auxiliar <=> n.ordem_auxiliar);
