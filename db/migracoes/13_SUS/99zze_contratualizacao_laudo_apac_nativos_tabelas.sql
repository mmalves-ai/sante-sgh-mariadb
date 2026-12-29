-- SUS (revisão das telas): as listas da contratualização e a família do laudo de APAC. Sem elas, o cliente novo não grava
-- contrato, meta nem laudo. Os itens são os de CARGA_DOMINIOS_CONTRATUALIZACAO (apps/api, contratualizacao/vocabulario.ts).
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO dominio_contratualizacao_sus (lista, codigo, descricao, meses_periodo, ordem, criado_em) VALUES
  ('esfera', 'federal', 'Federal', NULL, 1, UTC_TIMESTAMP(3)),
  ('esfera', 'estadual', 'Estadual', NULL, 2, UTC_TIMESTAMP(3)),
  ('esfera', 'municipal', 'Municipal', NULL, 3, UTC_TIMESTAMP(3)),
  ('rede_assistencial', 'nao_informada', 'Não informada', NULL, 1, UTC_TIMESTAMP(3)),
  ('rede_assistencial', 'rede_cegonha', 'Rede Cegonha', NULL, 2, UTC_TIMESTAMP(3)),
  ('rede_assistencial', 'urgencia_emergencia', 'Rede de Urgência e Emergência', NULL, 3, UTC_TIMESTAMP(3)),
  ('rede_assistencial', 'atencao_psicossocial', 'Rede de Atenção Psicossocial', NULL, 4, UTC_TIMESTAMP(3)),
  ('rede_assistencial', 'pessoa_com_deficiencia', 'Rede de Cuidado à Pessoa com Deficiência', NULL, 5, UTC_TIMESTAMP(3)),
  ('rede_assistencial', 'doencas_cronicas', 'Rede de Atenção à Saúde das Pessoas com Doenças Crônicas', NULL, 6, UTC_TIMESTAMP(3)),
  ('periodicidade', 'mensal', 'Mensal', 1, 1, UTC_TIMESTAMP(3)),
  ('periodicidade', 'bimestral', 'Bimestral', 2, 2, UTC_TIMESTAMP(3)),
  ('periodicidade', 'trimestral', 'Trimestral', 3, 3, UTC_TIMESTAMP(3)),
  ('periodicidade', 'quadrimestral', 'Quadrimestral', 4, 4, UTC_TIMESTAMP(3)),
  ('periodicidade', 'cinco_meses', 'Cinco meses', 5, 5, UTC_TIMESTAMP(3)),
  ('periodicidade', 'semestral', 'Semestral', 6, 6, UTC_TIMESTAMP(3)),
  ('periodicidade', 'sete_meses', 'Sete meses', 7, 7, UTC_TIMESTAMP(3)),
  ('periodicidade', 'oito_meses', 'Oito meses', 8, 8, UTC_TIMESTAMP(3)),
  ('periodicidade', 'nove_meses', 'Nove meses', 9, 9, UTC_TIMESTAMP(3)),
  ('periodicidade', 'dez_meses', 'Dez meses', 10, 10, UTC_TIMESTAMP(3)),
  ('periodicidade', 'onze_meses', 'Onze meses', 11, 11, UTC_TIMESTAMP(3)),
  ('periodicidade', 'anual', 'Anual', 12, 12, UTC_TIMESTAMP(3)),
  ('periodicidade', 'bianual', 'Bianual', 24, 13, UTC_TIMESTAMP(3)),
  ('tipo_indicador', 'condicionantes_remuneracao', 'Condicionantes da remuneração', NULL, 1, UTC_TIMESTAMP(3)),
  ('tipo_indicador', 'qualidade_assistencia', 'Qualidade da assistência', NULL, 2, UTC_TIMESTAMP(3)),
  ('tipo_indicador', 'qualidade_informacao', 'Qualidade da informação', NULL, 3, UTC_TIMESTAMP(3)),
  ('tipo_indicador', 'gestao_clinica', 'Gestão clínica', NULL, 4, UTC_TIMESTAMP(3)),
  ('tipo_indicador', 'humanizacao', 'Humanização', NULL, 5, UTC_TIMESTAMP(3)),
  ('tipo_indicador', 'manutencao_conservacao', 'Manutenção e conservação', NULL, 6, UTC_TIMESTAMP(3)),
  ('tipo_indicador', 'formacao_continuada', 'Formação continuada', NULL, 7, UTC_TIMESTAMP(3)),
  ('complexidade', 'teto_mac', 'Teto MAC', NULL, 1, UTC_TIMESTAMP(3)),
  ('complexidade', 'alta_ambulatorial', 'Alta complexidade ambulatorial', NULL, 2, UTC_TIMESTAMP(3)),
  ('complexidade', 'media_ambulatorial', 'Média complexidade ambulatorial', NULL, 3, UTC_TIMESTAMP(3)),
  ('complexidade', 'alta_hospitalar', 'Alta complexidade hospitalar', NULL, 4, UTC_TIMESTAMP(3)),
  ('complexidade', 'media_hospitalar', 'Média complexidade hospitalar', NULL, 5, UTC_TIMESTAMP(3)),
  ('complexidade', 'extra_teto_ambulatorial', 'Extra teto ambulatorial', NULL, 6, UTC_TIMESTAMP(3)),
  ('complexidade', 'extra_teto_hospitalar', 'Extra teto hospitalar', NULL, 7, UTC_TIMESTAMP(3)),
  ('escore', 'otimo', 'Ótimo', NULL, 1, UTC_TIMESTAMP(3)),
  ('escore', 'bom', 'Bom', NULL, 2, UTC_TIMESTAMP(3)),
  ('escore', 'regular', 'Regular', NULL, 3, UTC_TIMESTAMP(3)),
  ('escore', 'ruim', 'Ruim', NULL, 4, UTC_TIMESTAMP(3)),
  ('tipo_afericao', 'sistema_hospital', 'Sistema de gestão do hospital', NULL, 1, UTC_TIMESTAMP(3)),
  ('tipo_afericao', 'sistemas_datasus', 'Sistemas do DATASUS', NULL, 2, UTC_TIMESTAMP(3)),
  ('tipo_afericao', 'sistemas_terceiros', 'Sistemas de terceiros', NULL, 3, UTC_TIMESTAMP(3)),
  ('tipo_afericao', 'planilhas', 'Planilhas eletrônicas', NULL, 4, UTC_TIMESTAMP(3)),
  ('componente_orcamento', 'pre_fixado', 'Pré-fixado', NULL, 1, UTC_TIMESTAMP(3)),
  ('componente_orcamento', 'pos_fixado', 'Pós-fixado', NULL, 2, UTC_TIMESTAMP(3)),
  ('tipo_item_indicador', 'sim_nao', 'Sim ou não', NULL, 1, UTC_TIMESTAMP(3)),
  ('tipo_item_indicador', 'valor_decimal', 'Valor decimal', NULL, 2, UTC_TIMESTAMP(3)),
  ('tipo_item_indicador', 'valor_inteiro', 'Valor inteiro', NULL, 3, UTC_TIMESTAMP(3));

INSERT IGNORE INTO tipo_laudo_apac (codigo, descricao, grupo_laudo, criado_em)
  SELECT n.codigo, n.descricao, n.grupo_laudo, UTC_TIMESTAMP(3) FROM (
    SELECT 'nefrologia' AS codigo, 'Laudo de nefrologia' AS descricao, 'nefrologia' AS grupo_laudo
    UNION ALL SELECT 'outro', 'Laudo geral', 'outro') n
   WHERE NOT EXISTS (SELECT 1 FROM tipo_laudo_apac x WHERE x.grupo_laudo <=> n.grupo_laudo);
