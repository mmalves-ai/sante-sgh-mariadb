-- Motivos de fábrica do acesso de emergência ao prontuário ("quebra de vidro"), 28/12/2026: só para frente e idempotente
-- (ADR 0002, parte 2). Sem gatilho; a regra fica no domínio (@sgh/dominio-acesso, emergencia.ts). Sem a lista, o
-- cliente novo não abre nenhum acesso de emergência. O hospital acrescenta ou desliga os seus em Domínios.
-- INSERT IGNORE pelo código: não reescreve o que o hospital já ajustou.
INSERT IGNORE INTO motivo_acesso_emergencial (codigo, descricao, ativo, exige_complemento, exige_revisao, criado_em) VALUES
  ('intercorrencia-outro-setor', 'Intercorrência com paciente de outro setor', TRUE, FALSE, TRUE, NOW(3)),
  ('parada-cardiorrespiratoria', 'Parada cardiorrespiratória ou atendimento de urgência', TRUE, FALSE, TRUE, NOW(3)),
  ('interconsulta-sem-registro', 'Interconsulta ainda não registrada no sistema', TRUE, FALSE, TRUE, NOW(3)),
  ('transferencia-em-andamento', 'Transferência em andamento', TRUE, FALSE, TRUE, NOW(3)),
  ('outro', 'Outro (descrever na justificativa)', TRUE, TRUE, TRUE, NOW(3));
