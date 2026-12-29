-- Centro cirúrgico (revisão das telas): os cadastros que o agendamento, o registro do ato, a anestesia e a movimentação do
-- bloco procuram pelo código. Sem eles, o cliente novo não agenda, não suspende e não registra cirurgia nem anestesia.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO funcao_equipe_cirurgica (codigo, descricao, grau_participacao_tiss, funcao_medica, ordem, criado_em) VALUES
  ('cirurgiao', 'Cirurgião', '00', TRUE, 1, UTC_TIMESTAMP(3)),
  ('auxiliar1', '1º auxiliar', '01', TRUE, 2, UTC_TIMESTAMP(3)),
  ('auxiliar2', '2º auxiliar', '02', TRUE, 3, UTC_TIMESTAMP(3)),
  ('auxiliar3', '3º auxiliar', '03', TRUE, 4, UTC_TIMESTAMP(3)),
  ('instrumentador', 'Instrumentador', '05', FALSE, 5, UTC_TIMESTAMP(3)),
  ('anestesista', 'Anestesista', '06', TRUE, 6, UTC_TIMESTAMP(3)),
  ('pediatra', 'Pediatra', '10', TRUE, 7, UTC_TIMESTAMP(3)),
  ('circulante', 'Circulante', NULL, FALSE, 8, UTC_TIMESTAMP(3));

INSERT IGNORE INTO motivo_suspensao_cirurgia (codigo, descricao, responsavel, aplicacao, criado_em) VALUES
  ('PAC-DESISTIU', 'Paciente desistiu da cirurgia', 'paciente', 'todas', UTC_TIMESTAMP(3)),
  ('PAC-CLINICO', 'Condição clínica do paciente', 'clinico', 'todas', UTC_TIMESTAMP(3)),
  ('PAC-JEJUM', 'Jejum não cumprido', 'paciente', 'todas', UTC_TIMESTAMP(3)),
  ('PAC-AUSENTE', 'Paciente não compareceu', 'paciente', 'todas', UTC_TIMESTAMP(3)),
  ('EQUIPE-INDISPONIVEL', 'Equipe cirúrgica indisponível', 'equipe', 'todas', UTC_TIMESTAMP(3)),
  ('SALA-INDISPONIVEL', 'Sala indisponível', 'estrutura', 'todas', UTC_TIMESTAMP(3)),
  ('MATERIAL', 'Falta de material ou equipamento', 'estrutura', 'todas', UTC_TIMESTAMP(3)),
  ('LEITO-UTI', 'Sem leito de UTI reservado', 'estrutura', 'todas', UTC_TIMESTAMP(3)),
  ('CONV-NAO-AUTORIZOU', 'Convênio não autorizou', 'fonte_pagadora', 'todas', UTC_TIMESTAMP(3)),
  ('URGENCIA', 'Sala cedida a uma urgência', 'estrutura', 'todas', UTC_TIMESTAMP(3)),
  ('ERRO-AGENDAMENTO', 'Agendamento feito por engano', 'administrativo', 'todas', UTC_TIMESTAMP(3)),
  ('OUTRO', 'Outro motivo', 'administrativo', 'todas', UTC_TIMESTAMP(3));

INSERT IGNORE INTO tipo_pendencia_cirurgica (codigo, descricao, categoria, criado_em) VALUES
  ('autorizacao', 'Autorização do convênio', 'autorizacao', UTC_TIMESTAMP(3)),
  ('apa', 'Avaliação pré-anestésica', 'risco_cirurgico', UTC_TIMESTAMP(3)),
  ('termo', 'Termo de consentimento', 'documento', UTC_TIMESTAMP(3)),
  ('asa', 'Classificação ASA', 'risco_cirurgico', UTC_TIMESTAMP(3)),
  ('jejum', 'Orientação de jejum', 'outra', UTC_TIMESTAMP(3)),
  ('exames', 'Exames pré-operatórios', 'exame', UTC_TIMESTAMP(3)),
  ('sangue', 'Reserva de sangue', 'hemocomponente', UTC_TIMESTAMP(3)),
  ('leito-uti', 'Leito de UTI', 'vaga_uti', UTC_TIMESTAMP(3));

INSERT IGNORE INTO porte_cirurgico (codigo, descricao, sigla, ordem, criado_em) VALUES
  ('pequeno', 'Pequeno porte', 'P', 1, UTC_TIMESTAMP(3)),
  ('medio', 'Médio porte', 'M', 2, UTC_TIMESTAMP(3)),
  ('grande', 'Grande porte', 'G', 3, UTC_TIMESTAMP(3));

INSERT IGNORE INTO classe_contaminacao_cirurgica (codigo, descricao, classe, ordem, criado_em) VALUES
  ('limpa', 'Limpa', 'limpa', 1, UTC_TIMESTAMP(3)),
  ('potencialmente_contaminada', 'Potencialmente contaminada', 'potencialmente_contaminada', 2, UTC_TIMESTAMP(3)),
  ('contaminada', 'Contaminada', 'contaminada', 3, UTC_TIMESTAMP(3)),
  ('infectada', 'Infectada', 'infectada', 4, UTC_TIMESTAMP(3));

INSERT IGNORE INTO classificacao_asa (codigo, descricao, classe, rotulo, criado_em) VALUES
  ('asa_1', 'Paciente saudável', 1, 'I', UTC_TIMESTAMP(3)),
  ('asa_2', 'Doença sistêmica leve', 2, 'II', UTC_TIMESTAMP(3)),
  ('asa_3', 'Doença sistêmica grave', 3, 'III', UTC_TIMESTAMP(3)),
  ('asa_4', 'Doença sistêmica grave com ameaça constante à vida', 4, 'IV', UTC_TIMESTAMP(3)),
  ('asa_5', 'Moribundo, sem expectativa de sobreviver sem a cirurgia', 5, 'V', UTC_TIMESTAMP(3)),
  ('asa_6', 'Morte encefálica, doador de órgãos', 6, 'VI', UTC_TIMESTAMP(3));

-- Os locais têm o número que o rastreio e o painel para familiares usam (LOCAIS_BLOCO): só entram no bloco sem local.
INSERT IGNORE INTO local_bloco (id, codigo, descricao, etapa_painel, ordem, sala_cirurgica, recuperacao, criado_em)
  SELECT n.id, n.codigo, n.descricao, n.etapa_painel, n.id, n.id = 3, n.id = 4, UTC_TIMESTAMP(3) FROM (
    SELECT 1 AS id, 'pre_operatorio' AS codigo, 'Pré-operatório' AS descricao, 'preparo' AS etapa_painel
    UNION ALL SELECT 2, 'espera', 'Sala de espera', 'aguardando'
    UNION ALL SELECT 3, 'sala', 'Sala cirúrgica', 'cirurgia'
    UNION ALL SELECT 4, 'srpa', 'Recuperação pós-anestésica', 'recuperacao'
    UNION ALL SELECT 5, 'outros', 'Outro local do bloco', 'no_bloco') n
   WHERE NOT EXISTS (SELECT 1 FROM local_bloco);

INSERT IGNORE INTO tipo_movimento_bloco (codigo, descricao, efeito, criado_em) VALUES
  ('admissao', 'Entrada no bloco', 'admissao', UTC_TIMESTAMP(3)),
  ('transferencia', 'Mudança de local', 'transferencia_interna', UTC_TIMESTAMP(3)),
  ('alta', 'Saída do bloco', 'alta_bloco', UTC_TIMESTAMP(3)),
  ('readmissao', 'Retorno ao bloco', 'admissao', UTC_TIMESTAMP(3)),
  ('cancelamentoAlta', 'Saída do bloco desfeita', 'admissao', UTC_TIMESTAMP(3));

-- A sigla é única e o hospital pode trazer "PAS" ou "FC" na carga: a de fábrica leva o prefixo "F-" (ficha anestésica).
INSERT IGNORE INTO tipo_sinal_monitorado (codigo, descricao, sigla, unidade_medida, valor_minimo, valor_maximo, casas_decimais, ordem_exibicao, criado_em) VALUES
  ('pas', 'Pressão arterial sistólica', 'F-PAS', 'mmHg', 20, 300, 0, 1, UTC_TIMESTAMP(3)),
  ('pad', 'Pressão arterial diastólica', 'F-PAD', 'mmHg', 10, 200, 0, 2, UTC_TIMESTAMP(3)),
  ('pam', 'Pressão arterial média', 'F-PAM', 'mmHg', 15, 250, 0, 3, UTC_TIMESTAMP(3)),
  ('fc', 'Frequência cardíaca', 'F-FC', 'bpm', 10, 300, 0, 4, UTC_TIMESTAMP(3)),
  ('spo2', 'Saturação de oxigênio', 'F-SPO2', '%', 30, 100, 0, 5, UTC_TIMESTAMP(3)),
  ('etco2', 'CO₂ expirado', 'F-ETCO2', 'mmHg', 0, 120, 0, 6, UTC_TIMESTAMP(3)),
  ('fr', 'Frequência respiratória', 'F-FR', 'irpm', 0, 70, 0, 7, UTC_TIMESTAMP(3)),
  ('temperatura', 'Temperatura', 'F-TEMP', '°C', 25, 43, 1, 8, UTC_TIMESTAMP(3)),
  ('bis', 'Índice bispectral', 'F-BIS', '0 a 100', 0, 100, 0, 9, UTC_TIMESTAMP(3));
