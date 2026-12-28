-- Agenda (revisão das telas): os cadastros que a marcação, o cancelamento, o bloqueio e a confirmação procuram pelo
-- código ou pela natureza (decisão 229). Sem eles, o hospital novo não marca, não cancela, não bloqueia e não confirma
-- ("motivo de cancelamento OUTRO não está configurado").
-- Só para frente e idempotente: o código que o hospital já tem fica como está, inclusive inativo; o tipo de marcação só
-- entra na natureza que o hospital ainda não tem.
INSERT IGNORE INTO motivo_cancelamento_operacao (codigo, descricao, exige_justificativa, criado_em) VALUES
  ('PAC-DESISTIU', 'Paciente desistiu da consulta', FALSE, UTC_TIMESTAMP(3)),
  ('PAC-OUTRA-DATA', 'Paciente pediu outra data', FALSE, UTC_TIMESTAMP(3)),
  ('PAC-SAUDE', 'Paciente sem condição de comparecer (saúde)', FALSE, UTC_TIMESTAMP(3)),
  ('PAC-OBITO', 'Óbito do paciente', FALSE, UTC_TIMESTAMP(3)),
  ('PROF-AUSENTE', 'Profissional indisponível na data', FALSE, UTC_TIMESTAMP(3)),
  ('HOSP-AGENDA', 'Ajuste da agenda pelo hospital', FALSE, UTC_TIMESTAMP(3)),
  ('CONV-NAO-AUTORIZOU', 'Convênio não autorizou o atendimento', FALSE, UTC_TIMESTAMP(3)),
  ('ERRO-MARCACAO', 'Marcação feita por engano', FALSE, UTC_TIMESTAMP(3)),
  ('DUPLICADA', 'Marcação em duplicidade', FALSE, UTC_TIMESTAMP(3)),
  ('ENCAIXE-DESFEITO', 'Encaixe desfeito', FALSE, UTC_TIMESTAMP(3)),
  ('OUTRO', 'Outro motivo', FALSE, UTC_TIMESTAMP(3));

INSERT IGNORE INTO canal_marcacao (codigo, descricao, canal_digital, criado_em) VALUES
  ('presencial', 'Presencial', FALSE, UTC_TIMESTAMP(3)),
  ('telefone', 'Telefone', FALSE, UTC_TIMESTAMP(3)),
  ('whatsapp', 'WhatsApp', FALSE, UTC_TIMESTAMP(3)),
  ('portal', 'Portal do paciente', TRUE, UTC_TIMESTAMP(3)),
  ('nao-informado', 'Não informado', FALSE, UTC_TIMESTAMP(3));

-- 'feriado' e 'manutencao' têm o código e a descrição que a carga do hospital também usa para o horário bloqueado: a
-- linha da carga adota a daqui sem diferença para guardar.
INSERT IGNORE INTO motivo_bloqueio_agenda (codigo, descricao, criado_em) VALUES
  ('FERIAS', 'Férias do profissional', UTC_TIMESTAMP(3)),
  ('LICENCA', 'Licença do profissional', UTC_TIMESTAMP(3)),
  ('CONGRESSO', 'Congresso ou curso', UTC_TIMESTAMP(3)),
  ('PLANTAO', 'Plantão em outro setor', UTC_TIMESTAMP(3)),
  ('manutencao', 'Manutenção', UTC_TIMESTAMP(3)),
  ('feriado', 'Feriado', UTC_TIMESTAMP(3)),
  ('OUTRO', 'Outro motivo', UTC_TIMESTAMP(3));

INSERT IGNORE INTO situacao_confirmacao (codigo, descricao, significado, ordem, criado_em) VALUES
  ('nao-confirmado', 'Não confirmado (sem contato)', 'sem_resposta', 1, UTC_TIMESTAMP(3)),
  ('confirmado', 'Confirmado', 'confirmada', 2, UTC_TIMESTAMP(3)),
  ('refutado', 'Recusou (não virá)', 'recusada', 3, UTC_TIMESTAMP(3)),
  ('cancelado', 'Pediu o cancelamento', 'recusada', 4, UTC_TIMESTAMP(3));

INSERT IGNORE INTO tipo_marcacao (codigo, descricao, natureza, conta_como_retorno, criado_em)
  SELECT n.natureza, n.descricao, n.natureza, n.natureza = 'retorno', UTC_TIMESTAMP(3)
    FROM (SELECT 'primeira_vez' AS natureza, 'Primeira vez' AS descricao
          UNION ALL SELECT 'retorno', 'Retorno'
          UNION ALL SELECT 'encaixe', 'Encaixe'
          UNION ALL SELECT 'exame', 'Exame'
          UNION ALL SELECT 'procedimento', 'Procedimento'
          UNION ALL SELECT 'sessao', 'Sessão'
          UNION ALL SELECT 'teleconsulta', 'Teleconsulta'
          UNION ALL SELECT 'outro', 'Outro') n
   WHERE NOT EXISTS (SELECT 1 FROM tipo_marcacao t WHERE t.natureza = n.natureza);
