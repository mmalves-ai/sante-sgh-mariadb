-- Catálogo de relatórios do produto (packages/contratos/src/relatorio/catalogo.ts): a linha de cada relatório, sem a qual
-- gerar, exportar e agendar recusam com "relatorio-nao-cadastrado". Vale para todos os estabelecimentos (sem
-- estabelecimento). A fórmula, os parâmetros e a consulta continuam no código do produto. Só para frente; idempotente
-- (código único; módulo criado só se faltar). O teste do catálogo confere que nenhum relatório ficou de fora.
INSERT INTO modulo_sistema (codigo, descricao, ativo, ordem, criado_em)
  SELECT 'relatorio', 'Relatórios', TRUE, 0, UTC_TIMESTAMP(3) FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM modulo_sistema WHERE codigo = 'relatorio');
INSERT IGNORE INTO relatorio (codigo, titulo, modulo_sistema_id, area, consulta_definicao, criado_em)
  SELECT x.codigo, x.titulo, m.id, x.area, 'infra/consultas-catalogo.ts', UTC_TIMESTAMP(3)
  FROM (
    SELECT 'faturamentoPorConvenio' AS codigo, 'Faturamento por convênio' AS titulo, 'Diretoria e faturamento de convênios' AS area
    UNION ALL SELECT 'glosasPorConvenio', 'Glosas por convênio', 'Faturamento de convênios'
    UNION ALL SELECT 'contasNaoFechadas', 'Contas não emitidas ou não fechadas', 'Faturamento de convênios'
    UNION ALL SELECT 'examesPorSetor', 'Exames por setor do diagnóstico', 'Diagnóstico (SADT)'
    UNION ALL SELECT 'mapaCirurgicoDia', 'Mapa cirúrgico do dia', 'Centro cirúrgico'
    UNION ALL SELECT 'cirurgiasPorPeriodo', 'Cirurgias por período', 'Diretoria e centro cirúrgico'
    UNION ALL SELECT 'internadosNaData', 'Pacientes internados na data', 'Recepção interna e coordenação de leitos'
    UNION ALL SELECT 'atendimentosPorDia', 'Atendimentos por dia', 'Diretoria e recepção'
    UNION ALL SELECT 'censoDiarioPorUnidade', 'Censo diário por unidade', 'Recepção interna e coordenação de leitos'
    UNION ALL SELECT 'altasEObitos', 'Altas e óbitos', 'Recepção interna, coordenação de leitos e diretoria'
    UNION ALL SELECT 'producaoPorProfissionalSetor', 'Produção por profissional e setor', 'Diretoria, faturamento e repasse médico'
    UNION ALL SELECT 'consumoPorCentroCusto', 'Consumo por centro de custo', 'Suprimentos, custos e diretoria'
    UNION ALL SELECT 'curvaAbcConsumo', 'Curva ABC do consumo', 'Suprimentos e farmácia'
    UNION ALL SELECT 'validadeLote', 'Validade e lote', 'Suprimentos e farmácia'
    UNION ALL SELECT 'dietasServidas', 'Dietas servidas', 'Nutrição e dietética'
    UNION ALL SELECT 'prontuariosEmprestados', 'Prontuários emprestados (SAME)', 'SAME e arquivo médico'
    UNION ALL SELECT 'atendimentosPorConvenio', 'Atendimentos por convênio', 'Recepção, faturamento e diretoria'
    UNION ALL SELECT 'producaoSus', 'Produção SUS (BPA e AIH)', 'Faturamento SUS e diretoria'
    UNION ALL SELECT 'escalaAgendas', 'Escala das agendas', 'Recepção externa, agenda e diretoria clínica'
  ) x JOIN modulo_sistema m ON m.codigo = 'relatorio';
