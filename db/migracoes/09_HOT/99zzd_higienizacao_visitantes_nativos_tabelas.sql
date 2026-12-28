-- Higienização e portaria (revisão das telas): as etapas e os tipos de limpeza e os tipos, a identificação e a situação
-- de acesso do visitante. Sem eles, o hospital novo não pede a limpeza do leito na alta nem registra visitante.
-- Só para frente e idempotente: a etapa ou o tipo que o hospital já tem (com qualquer código) não ganha outro; os
-- cadastros do visitante só entram quando o hospital não tem nenhum. A ordem das etapas nativas começa em 1001: a ordem é
-- única, e as posições baixas ficam para as situações que o hospital traz na carga.
INSERT IGNORE INTO situacao_limpeza (codigo, descricao, ordem, cor, etapa, libera_leito, criado_em)
  SELECT s.etapa, s.descricao, (SELECT GREATEST(COALESCE(MAX(m.ordem), 0), 1000) FROM situacao_limpeza m) + s.ordem, s.cor, s.etapa, s.etapa = 'liberada', UTC_TIMESTAMP(3)
    FROM (SELECT 'solicitada' AS etapa, 'Solicitada' AS descricao, 1 AS ordem, '#F9A825' AS cor
          UNION ALL SELECT 'aguardando', 'Aguardando o início', 2, '#EF6C00'
          UNION ALL SELECT 'em_higienizacao', 'Em higienização', 3, '#1565C0'
          UNION ALL SELECT 'pos_higienizacao', 'Aguardando a inspeção', 4, '#6A1B9A'
          UNION ALL SELECT 'liberada', 'Liberada', 5, '#388E3C'
          UNION ALL SELECT 'cancelada', 'Cancelada', 6, '#616161') s
   WHERE NOT EXISTS (SELECT 1 FROM situacao_limpeza x WHERE x.etapa = s.etapa);

INSERT IGNORE INTO modalidade_limpeza (codigo, descricao, tipo, tempo_previsto_minutos, padrao, exige_inspecao, libera_leito, criado_em)
  SELECT m.tipo, m.descricao, m.tipo, m.tempo, m.tipo = 'terminal', FALSE, TRUE, UTC_TIMESTAMP(3)
    FROM (SELECT 'terminal' AS tipo, 'Limpeza terminal' AS descricao, 60 AS tempo
          UNION ALL SELECT 'concorrente', 'Limpeza concorrente', 30
          UNION ALL SELECT 'imediata', 'Limpeza imediata', 20) m
   WHERE NOT EXISTS (SELECT 1 FROM modalidade_limpeza x WHERE x.tipo = m.tipo);

INSERT IGNORE INTO tipo_visitante (codigo, descricao, categoria, exige_documento, exige_autorizacao, criado_em)
  SELECT v.categoria, v.descricao, v.categoria, TRUE, FALSE, UTC_TIMESTAMP(3)
    FROM (SELECT 'visitante' AS categoria, 'Visitante' AS descricao
          UNION ALL SELECT 'acompanhante', 'Acompanhante'
          UNION ALL SELECT 'fornecedor', 'Fornecedor'
          UNION ALL SELECT 'terceiro', 'Prestador de serviço') v
   WHERE NOT EXISTS (SELECT 1 FROM tipo_visitante);

INSERT IGNORE INTO forma_identificacao_visitante (codigo, descricao, biometrica, exige_cracha, criado_em)
  SELECT f.codigo, f.descricao, FALSE, f.codigo = 'cracha', UTC_TIMESTAMP(3)
    FROM (SELECT 'documento' AS codigo, 'Documento com foto' AS descricao
          UNION ALL SELECT 'cracha', 'Crachá') f
   WHERE NOT EXISTS (SELECT 1 FROM forma_identificacao_visitante);

INSERT IGNORE INTO situacao_acesso_visitante (codigo, descricao, permite_entrada, exige_autorizacao, criado_em)
  SELECT s.codigo, s.descricao, s.codigo <> 'bloqueado', s.codigo = 'restrito', UTC_TIMESTAMP(3)
    FROM (SELECT 'liberado' AS codigo, 'Liberado' AS descricao
          UNION ALL SELECT 'restrito', 'Restrito: só com autorização'
          UNION ALL SELECT 'bloqueado', 'Bloqueado') s
   WHERE NOT EXISTS (SELECT 1 FROM situacao_acesso_visitante);
