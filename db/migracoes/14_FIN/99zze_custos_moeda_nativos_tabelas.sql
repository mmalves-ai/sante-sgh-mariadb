-- Custos e contabilidade (revisão das telas): as classes do centro de custo, as estatísticas do rateio e a moeda nacional.
-- Sem elas, o cliente novo não classifica centro de custo, não lança estatística nem cria grupo de consolidação.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO classificacao_centro_custo (codigo, descricao, classe, ordem, criado_em)
  SELECT n.codigo, n.descricao, n.classe, n.ordem, UTC_TIMESTAMP(3) FROM (
    SELECT 'produtivo' AS codigo, 'Produtivo' AS descricao, 'produtivo' AS classe, 1 AS ordem
    UNION ALL SELECT 'auxiliar', 'Auxiliar', 'auxiliar', 2
    UNION ALL SELECT 'administrativo', 'Administrativo', 'administrativo', 3) n
   WHERE NOT EXISTS (SELECT 1 FROM classificacao_centro_custo x WHERE x.classe <=> n.classe);

INSERT IGNORE INTO tipo_dado_estatistico (codigo, descricao, unidade_medida, direcionador_rateio, criado_em) VALUES
  ('paciente_dia', 'Paciente-dia', 'paciente-dia', TRUE, UTC_TIMESTAMP(3)),
  ('horas_sala', 'Horas de sala cirúrgica', 'hora', TRUE, UTC_TIMESTAMP(3)),
  ('cirurgias', 'Cirurgias', 'cirurgia', TRUE, UTC_TIMESTAMP(3)),
  ('exames', 'Exames realizados', 'exame', TRUE, UTC_TIMESTAMP(3)),
  ('requisicoes', 'Requisições de material', 'requisição', TRUE, UTC_TIMESTAMP(3)),
  ('colaboradores', 'Colaboradores', 'colaborador', TRUE, UTC_TIMESTAMP(3)),
  ('horas_contratadas', 'Horas semanais contratadas', 'hora', TRUE, UTC_TIMESTAMP(3)),
  ('leitos', 'Leitos', 'leito', TRUE, UTC_TIMESTAMP(3)),
  ('area_m2', 'Área', 'm²', TRUE, UTC_TIMESTAMP(3)),
  ('kg_roupa', 'Roupa processada', 'kg', TRUE, UTC_TIMESTAMP(3)),
  ('refeicoes', 'Refeições servidas', 'refeição', TRUE, UTC_TIMESTAMP(3));

INSERT IGNORE INTO moeda (codigo, descricao, codigo_iso, simbolo, nome_singular, nome_plural, fracao_singular, fracao_plural, moeda_nacional, criado_em) VALUES
  ('real', 'Real brasileiro', 'BRL', 'R$', 'real', 'reais', 'centavo', 'centavos', TRUE, UTC_TIMESTAMP(3));
