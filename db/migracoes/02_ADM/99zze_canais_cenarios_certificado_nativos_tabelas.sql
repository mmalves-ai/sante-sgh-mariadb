-- Administração (revisão das telas): canais do aviso de resultado crítico, cenários da regra de alerta da prescrição e o
-- certificado em nuvem. Sem eles, o cliente novo não registra a comunicação do crítico, não publica regra de alerta nem
-- cadastra o provedor de assinatura.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO canal_notificacao (codigo, descricao, tipo_canal, criado_em) VALUES
  ('painel', 'Painel do sistema', 'painel', UTC_TIMESTAMP(3)),
  ('telefone', 'Telefone', 'central', UTC_TIMESTAMP(3)),
  ('presencial', 'Presencial', 'central', UTC_TIMESTAMP(3)),
  ('portal_medico_externo', 'Portal do médico externo', 'central', UTC_TIMESTAMP(3));

INSERT IGNORE INTO cenario_alerta (codigo, descricao, verificador, criado_em) VALUES
  ('alergia', 'Alergia', 'pep.prescricao.alergia', UTC_TIMESTAMP(3)),
  ('duplicidade', 'Duplicidade', 'pep.prescricao.duplicidade', UTC_TIMESTAMP(3)),
  ('dose-maxima', 'Dose máxima', 'pep.prescricao.dose-maxima', UTC_TIMESTAMP(3)),
  ('dose-minima', 'Dose mínima', 'pep.prescricao.dose-minima', UTC_TIMESTAMP(3)),
  ('ajuste-renal', 'Ajuste renal', 'pep.prescricao.ajuste-renal', UTC_TIMESTAMP(3)),
  ('interacao', 'Interação', 'pep.prescricao.interacao', UTC_TIMESTAMP(3)),
  ('via-forma', 'Via e forma', 'pep.prescricao.via-forma', UTC_TIMESTAMP(3)),
  ('alto-alerta', 'Alta vigilância', 'pep.prescricao.alto-alerta', UTC_TIMESTAMP(3)),
  ('antimicrobiano', 'Antimicrobiano', 'pep.prescricao.antimicrobiano', UTC_TIMESTAMP(3)),
  ('controlado', 'Controlado', 'pep.prescricao.controlado', UTC_TIMESTAMP(3)),
  ('cobertura', 'Cobertura do convênio', 'pep.prescricao.cobertura', UTC_TIMESTAMP(3)),
  ('se-necessario', 'Se necessário', 'pep.prescricao.se-necessario', UTC_TIMESTAMP(3)),
  ('dieta-de-outro', 'Dieta de outro profissional', 'pep.prescricao.dieta-de-outro', UTC_TIMESTAMP(3)),
  ('categoria', 'Categoria do prescritor', 'pep.prescricao.categoria', UTC_TIMESTAMP(3)),
  ('base-nao-contratada', 'Base não contratada', 'pep.prescricao.base-nao-contratada', UTC_TIMESTAMP(3)),
  ('restricao-posologia', 'Restrição de posologia', 'pep.prescricao.restricao-posologia', UTC_TIMESTAMP(3));

INSERT IGNORE INTO tipo_certificado (codigo, descricao, modalidade, repositorio, icp_brasil, exige_provedor, criado_em)
  SELECT n.codigo, n.descricao, n.modalidade, n.repositorio, n.icp_brasil, n.exige_provedor, UTC_TIMESTAMP(3) FROM (
    SELECT 'nuvem' AS codigo, 'Certificado em nuvem' AS descricao, 'nuvem' AS modalidade, 'nuvem' AS repositorio, TRUE AS icp_brasil, TRUE AS exige_provedor) n
   WHERE NOT EXISTS (SELECT 1 FROM tipo_certificado x WHERE x.modalidade <=> n.modalidade);
