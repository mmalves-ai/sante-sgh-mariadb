-- PEP (revisão das telas): os cadastros que o prontuário, a prescrição e a enfermagem procuram pela categoria ou pelo código
-- fixo. Sem eles, o cliente novo não emite receita nem termo, não prescreve, não apraza, não registra escala nem ferida.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
-- O código é um nome, e não um número, para não se confundir com o cadastro numerado que a carga traz.
INSERT IGNORE INTO tipo_receita (codigo, descricao, padrao, controle_especial, antimicrobiano, numero_vias, validade_dias, criado_em)
  SELECT n.codigo, n.descricao, n.padrao, n.controle_especial, n.antimicrobiano, n.numero_vias, n.validade_dias, UTC_TIMESTAMP(3) FROM (
    SELECT 'simples' AS codigo, 'Receita simples' AS descricao, TRUE AS padrao, FALSE AS controle_especial, FALSE AS antimicrobiano, 1 AS numero_vias, NULL AS validade_dias
    UNION ALL SELECT 'controle_especial', 'Receita de controle especial', FALSE, TRUE, FALSE, 2, 30
    UNION ALL SELECT 'antimicrobiano', 'Receita de antimicrobiano', FALSE, FALSE, TRUE, 2, 10) n
   WHERE NOT EXISTS (SELECT 1 FROM tipo_receita x WHERE x.controle_especial <=> n.controle_especial AND x.antimicrobiano <=> n.antimicrobiano);

INSERT IGNORE INTO situacao_termo_consentimento (codigo, descricao, etapa, final, autoriza_procedimento, ordem, criado_em)
  SELECT n.codigo, n.descricao, n.etapa, n.final, n.autoriza_procedimento, n.ordem, UTC_TIMESTAMP(3) FROM (
    SELECT 'pendente' AS codigo, 'Pendente' AS descricao, 'pendente' AS etapa, FALSE AS final, FALSE AS autoriza_procedimento, 1 AS ordem
    UNION ALL SELECT 'emitido', 'Emitido', 'emitido', FALSE, FALSE, 2
    UNION ALL SELECT 'assinado', 'Assinado', 'assinado', TRUE, TRUE, 3
    UNION ALL SELECT 'recusado', 'Recusado', 'recusado', TRUE, FALSE, 4
    UNION ALL SELECT 'revogado', 'Revogado', 'revogado', TRUE, FALSE, 5
    UNION ALL SELECT 'cancelado', 'Cancelado', 'cancelado', TRUE, FALSE, 6) n
   WHERE NOT EXISTS (SELECT 1 FROM situacao_termo_consentimento x WHERE x.etapa <=> n.etapa);

INSERT IGNORE INTO situacao_assinatura_documento (codigo, descricao, categoria, final, criado_em)
  SELECT n.codigo, n.descricao, n.categoria, n.final, UTC_TIMESTAMP(3) FROM (
    SELECT 'pendente' AS codigo, 'Pendente' AS descricao, 'pendente' AS categoria, FALSE AS final
    UNION ALL SELECT 'em_processamento', 'Em processamento', 'em_processamento', FALSE
    UNION ALL SELECT 'assinado', 'Assinado', 'assinado', TRUE
    UNION ALL SELECT 'recusado', 'Recusado', 'recusado', TRUE
    UNION ALL SELECT 'expirado', 'Expirado', 'expirado', TRUE
    UNION ALL SELECT 'erro', 'Erro na assinatura', 'erro', FALSE
    UNION ALL SELECT 'cancelado', 'Cancelado', 'cancelado', TRUE) n
   WHERE NOT EXISTS (SELECT 1 FROM situacao_assinatura_documento x WHERE x.categoria <=> n.categoria);

INSERT IGNORE INTO situacao_aprazamento (codigo, descricao, categoria, ordem, criado_em)
  SELECT n.codigo, n.descricao, n.categoria, n.ordem, UTC_TIMESTAMP(3) FROM (
    SELECT 'pendente' AS codigo, 'Pendente' AS descricao, 'pendente' AS categoria, 1 AS ordem
    UNION ALL SELECT 'aprazado', 'Aprazado', 'aprazado', 2
    UNION ALL SELECT 'reaprazado', 'Reaprazado', 'reaprazado', 3
    UNION ALL SELECT 'suspenso', 'Suspenso', 'suspenso', 4
    UNION ALL SELECT 'cancelado', 'Cancelado', 'cancelado', 5) n
   WHERE NOT EXISTS (SELECT 1 FROM situacao_aprazamento x WHERE x.categoria <=> n.categoria);

INSERT IGNORE INTO tipo_item_prescricao (codigo, descricao, categoria, criado_em)
  SELECT n.codigo, n.descricao, n.categoria, UTC_TIMESTAMP(3) FROM (
    SELECT 'medicamento' AS codigo, 'Medicamento' AS descricao, 'medicamento' AS categoria
    UNION ALL SELECT 'solucao', 'Solução', 'solucao'
    UNION ALL SELECT 'dieta', 'Dieta', 'dieta'
    UNION ALL SELECT 'cuidado', 'Cuidado', 'cuidado'
    UNION ALL SELECT 'procedimento', 'Procedimento', 'procedimento'
    UNION ALL SELECT 'exame_laboratorio', 'Exame de laboratório', 'exame_laboratorio'
    UNION ALL SELECT 'exame_imagem', 'Exame de imagem', 'exame_imagem'
    UNION ALL SELECT 'ventilacao', 'Ventilação', 'ventilacao'
    UNION ALL SELECT 'oxigenoterapia', 'Oxigenoterapia', 'oxigenoterapia'
    UNION ALL SELECT 'hemocomponente', 'Hemocomponente', 'hemocomponente'
    UNION ALL SELECT 'material', 'Material', 'material'
    UNION ALL SELECT 'equipamento', 'Equipamento', 'equipamento'
    UNION ALL SELECT 'quimioterapia', 'Quimioterapia', 'quimioterapia'
    UNION ALL SELECT 'outro', 'Outro item', 'outro') n
   WHERE NOT EXISTS (SELECT 1 FROM tipo_item_prescricao x WHERE x.categoria <=> n.categoria);

INSERT IGNORE INTO tipo_intervencao_farmaceutica (codigo, descricao, categoria, criado_em)
  SELECT n.codigo, n.descricao, n.categoria, UTC_TIMESTAMP(3) FROM (
    SELECT 'dose' AS codigo, 'Ajuste da dose' AS descricao, 'dose' AS categoria
    UNION ALL SELECT 'via', 'Troca da via', 'via'
    UNION ALL SELECT 'diluicao', 'Diluição', 'diluicao'
    UNION ALL SELECT 'frequencia', 'Frequência', 'frequencia'
    UNION ALL SELECT 'interacao', 'Interação', 'interacao'
    UNION ALL SELECT 'duplicidade', 'Duplicidade', 'duplicidade'
    UNION ALL SELECT 'alergia', 'Alergia', 'alergia'
    UNION ALL SELECT 'troca_padronizado', 'Troca por item padronizado', 'troca_padronizado'
    UNION ALL SELECT 'tempo_tratamento', 'Tempo de tratamento', 'tempo_tratamento'
    UNION ALL SELECT 'outra', 'Outra intervenção', 'outra') n
   WHERE NOT EXISTS (SELECT 1 FROM tipo_intervencao_farmaceutica x WHERE x.categoria <=> n.categoria);

-- O ganho do hemocomponente no balanço hídrico: sem o grupo, a transfusão terminava sem entrar no balanço.
INSERT IGNORE INTO grupo_balanco_hidrico (codigo, descricao, tipo, criado_em) VALUES
  ('hemocomponente', 'Hemocomponente', 'ganho', UTC_TIMESTAMP(3));

-- Os dois sinais do NEWS2 que não estavam entre os parâmetros de fábrica (os demais vêm das sementes).
INSERT IGNORE INTO parametro_vital (codigo, descricao, sigla, tipo, unidade, casas_decimais, valor_minimo, valor_maximo, ordem, criado_em) VALUES
  ('oxigenio_suplementar', 'Oxigênio suplementar', 'O2', 'controle', 'L/min', 1, 0, 60, 14, UTC_TIMESTAMP(3)),
  ('nivel_consciencia', 'Nível de consciência (ACVPU)', 'ACVPU', 'controle', 'escala', 0, 0, 4, 15, UTC_TIMESTAMP(3));

INSERT IGNORE INTO escala_clinica (codigo, descricao, criado_em) VALUES
  ('news2', 'NEWS2 (alerta precoce)', UTC_TIMESTAMP(3)),
  ('braden', 'Braden (risco de lesão por pressão)', UTC_TIMESTAMP(3)),
  ('morse', 'Morse (risco de queda)', UTC_TIMESTAMP(3)),
  ('glasgow', 'Glasgow (nível de consciência)', UTC_TIMESTAMP(3)),
  ('rass', 'RASS (agitação e sedação)', UTC_TIMESTAMP(3)),
  ('camicu', 'CAM-ICU (delirium)', UTC_TIMESTAMP(3)),
  ('dor', 'Dor', UTC_TIMESTAMP(3)),
  ('caprini', 'Caprini (risco de TEV, cirúrgico)', UTC_TIMESTAMP(3)),
  ('padua', 'Padua (risco de TEV, clínico)', UTC_TIMESTAMP(3)),
  ('pews', 'PEWS (alerta precoce pediátrico)', UTC_TIMESTAMP(3)),
  ('bradenq', 'Braden Q (lesão por pressão, pediatria)', UTC_TIMESTAMP(3)),
  ('humpty', 'Humpty Dumpty (risco de queda, pediatria)', UTC_TIMESTAMP(3)),
  ('nips', 'NIPS (dor no recém-nascido)', UTC_TIMESTAMP(3)),
  ('flacc', 'FLACC (dor na criança)', UTC_TIMESTAMP(3)),
  ('meows', 'MEOWS (alerta precoce obstétrico)', UTC_TIMESTAMP(3));

INSERT IGNORE INTO tipo_lesao_pele (codigo, descricao, categoria, exige_estadiamento, criado_em) VALUES
  ('lpp', 'Lesão por pressão', 'lesao_pressao', TRUE, UTC_TIMESTAMP(3)),
  ('cirurgica', 'Ferida cirúrgica', 'ferida_operatoria', FALSE, UTC_TIMESTAMP(3)),
  ('traumatica', 'Ferida traumática', 'trauma', FALSE, UTC_TIMESTAMP(3)),
  ('venosa', 'Úlcera venosa', 'ulcera_venosa', FALSE, UTC_TIMESTAMP(3)),
  ('arterial', 'Úlcera arterial', 'ulcera_arterial', FALSE, UTC_TIMESTAMP(3)),
  ('diabetica', 'Úlcera do pé diabético', 'pe_diabetico', FALSE, UTC_TIMESTAMP(3)),
  ('dermatite', 'Dermatite associada à incontinência', 'dermatite', FALSE, UTC_TIMESTAMP(3)),
  ('queimadura', 'Queimadura', 'queimadura', FALSE, UTC_TIMESTAMP(3)),
  ('outra', 'Outra', 'outra', FALSE, UTC_TIMESTAMP(3));

INSERT IGNORE INTO estagio_lesao_pele (codigo, descricao, ordem, criado_em) VALUES
  ('estagio1', 'Estágio 1: pele íntegra com eritema que não embranquece', 1, UTC_TIMESTAMP(3)),
  ('estagio2', 'Estágio 2: perda da pele em sua espessura parcial, com exposição da derme', 2, UTC_TIMESTAMP(3)),
  ('estagio3', 'Estágio 3: perda da pele em sua espessura total', 3, UTC_TIMESTAMP(3)),
  ('estagio4', 'Estágio 4: perda da pele e do tecido em sua espessura total', 4, UTC_TIMESTAMP(3)),
  ('naoClassificavel', 'Não classificável: perda total obscurecida por esfacelo ou escara', 5, UTC_TIMESTAMP(3)),
  ('tissularProfunda', 'Lesão tissular profunda: descoloração vermelho-escura, marrom ou púrpura persistente', 6, UTC_TIMESTAMP(3)),
  ('mucosa', 'Lesão em membrana mucosa', 7, UTC_TIMESTAMP(3));

INSERT IGNORE INTO regiao_corporal (codigo, descricao, nivel, ordem, criado_em) VALUES
  ('occipital', 'Occipital', 'parte', 1, UTC_TIMESTAMP(3)),
  ('orelhaD', 'Orelha direita', 'parte', 2, UTC_TIMESTAMP(3)),
  ('orelhaE', 'Orelha esquerda', 'parte', 3, UTC_TIMESTAMP(3)),
  ('nariz', 'Nariz', 'parte', 4, UTC_TIMESTAMP(3)),
  ('escapulaD', 'Escápula direita', 'parte', 5, UTC_TIMESTAMP(3)),
  ('escapulaE', 'Escápula esquerda', 'parte', 6, UTC_TIMESTAMP(3)),
  ('cotoveloD', 'Cotovelo direito', 'parte', 7, UTC_TIMESTAMP(3)),
  ('cotoveloE', 'Cotovelo esquerdo', 'parte', 8, UTC_TIMESTAMP(3)),
  ('sacral', 'Sacral', 'parte', 9, UTC_TIMESTAMP(3)),
  ('coccigea', 'Coccígea', 'parte', 10, UTC_TIMESTAMP(3)),
  ('isquiaticaD', 'Isquiática direita', 'parte', 11, UTC_TIMESTAMP(3)),
  ('isquiaticaE', 'Isquiática esquerda', 'parte', 12, UTC_TIMESTAMP(3)),
  ('trocanterD', 'Trocantérica direita', 'parte', 13, UTC_TIMESTAMP(3)),
  ('trocanterE', 'Trocantérica esquerda', 'parte', 14, UTC_TIMESTAMP(3)),
  ('joelhoD', 'Joelho direito', 'parte', 15, UTC_TIMESTAMP(3)),
  ('joelhoE', 'Joelho esquerdo', 'parte', 16, UTC_TIMESTAMP(3)),
  ('maleoloD', 'Maléolo direito', 'parte', 17, UTC_TIMESTAMP(3)),
  ('maleoloE', 'Maléolo esquerdo', 'parte', 18, UTC_TIMESTAMP(3)),
  ('calcaneoD', 'Calcâneo direito', 'parte', 19, UTC_TIMESTAMP(3)),
  ('calcaneoE', 'Calcâneo esquerdo', 'parte', 20, UTC_TIMESTAMP(3)),
  ('abdome', 'Abdome', 'parte', 21, UTC_TIMESTAMP(3)),
  ('torax', 'Tórax', 'parte', 22, UTC_TIMESTAMP(3)),
  ('membroSuperiorD', 'Membro superior direito', 'membro', 23, UTC_TIMESTAMP(3)),
  ('membroSuperiorE', 'Membro superior esquerdo', 'membro', 24, UTC_TIMESTAMP(3)),
  ('membroInferiorD', 'Membro inferior direito', 'membro', 25, UTC_TIMESTAMP(3)),
  ('membroInferiorE', 'Membro inferior esquerdo', 'membro', 26, UTC_TIMESTAMP(3)),
  ('peD', 'Pé direito', 'parte', 27, UTC_TIMESTAMP(3)),
  ('peE', 'Pé esquerdo', 'parte', 28, UTC_TIMESTAMP(3)),
  ('outra', 'Outra região', 'parte', 29, UTC_TIMESTAMP(3));

-- Os modelos de impressão do atestado, da declaração e do requerimento: a emissão exige um modelo, e nenhuma tela o cria.
-- O nome diz o tipo do documento; o único campo recebe o texto escrito pelo médico.
INSERT IGNORE INTO tipo_modelo_impressao (codigo, descricao, exige_assinatura, ordem, criado_em) VALUES
  ('ficha', 'Ficha clínica', FALSE, 1, UTC_TIMESTAMP(3)),
  ('relatorio', 'Relatório clínico', FALSE, 2, UTC_TIMESTAMP(3)),
  ('atestado', 'Atestado, declaração ou requerimento', TRUE, 3, UTC_TIMESTAMP(3));

INSERT IGNORE INTO modelo_impressao_clinica (codigo, nome, tipo_modelo_impressao_id, conteudo, criado_em)
  SELECT n.codigo, n.nome, t.id, '{"componentes":[{"nome":"texto"}]}', UTC_TIMESTAMP(3) FROM (
    SELECT 'atestado_medico' AS codigo, 'Atestado médico' AS nome
    UNION ALL SELECT 'declaracao_comparecimento', 'Declaração de comparecimento'
    UNION ALL SELECT 'requerimento', 'Requerimento') n
    JOIN tipo_modelo_impressao t ON t.codigo = 'atestado';
