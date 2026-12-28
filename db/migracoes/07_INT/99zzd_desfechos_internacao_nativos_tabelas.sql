-- Internação (revisão das telas): os desfechos da internação e a ligação dos motivos de saída com eles. A alta
-- hospitalar grava o desfecho do motivo escolhido; sem a ligação, o hospital novo não dava alta ("o motivo não tem
-- desfecho"). Os motivos entram aqui já ligados (os mesmos códigos e descrições das sementes, que só completam o que
-- faltar). Só para frente e idempotente: o que o hospital já tem fica como está, e só o motivo de fábrica ainda sem
-- desfecho é ligado. Código TISS: tabela de motivo de encerramento; a permanência não tem um só, fica sem.
INSERT IGNORE INTO desfecho_internacao (codigo, descricao, obito, transferencia, codigo_tiss_saida, verifica_pendencias, criado_em) VALUES
  ('alta_melhorado', 'Alta melhorado', FALSE, FALSE, '12', TRUE, UTC_TIMESTAMP(3)),
  ('alta_curado', 'Alta curado', FALSE, FALSE, '11', TRUE, UTC_TIMESTAMP(3)),
  ('alta_a_pedido', 'Alta a pedido', FALSE, FALSE, '14', TRUE, UTC_TIMESTAMP(3)),
  ('alta_administrativa', 'Alta administrativa', FALSE, FALSE, '51', TRUE, UTC_TIMESTAMP(3)),
  ('transferencia', 'Transferência para outro estabelecimento', FALSE, TRUE, '31', TRUE, UTC_TIMESTAMP(3)),
  ('evasao', 'Evasão', FALSE, FALSE, '16', FALSE, UTC_TIMESTAMP(3)),
  ('obito', 'Óbito', TRUE, FALSE, '41', FALSE, UTC_TIMESTAMP(3)),
  ('permanencia', 'Permanência (mudança de procedimento ou reinternação)', FALSE, FALSE, NULL, FALSE, UTC_TIMESTAMP(3));

INSERT IGNORE INTO motivo_saida_hospitalar
    (codigo, descricao, tipo_saida, desfecho_internacao_id, exige_declaracao_obito, alta_a_revelia, encerra_internacao, criado_em)
  SELECT d.codigo, d.descricao,
         CASE d.codigo WHEN 'alta_a_pedido' THEN 'a_pedido' WHEN 'alta_administrativa' THEN 'administrativa'
                       WHEN 'alta_melhorado' THEN 'alta' WHEN 'alta_curado' THEN 'alta' ELSE d.codigo END,
         d.id, d.codigo = 'obito', d.codigo = 'evasao', d.codigo <> 'permanencia', UTC_TIMESTAMP(3)
    FROM desfecho_internacao d
   WHERE d.codigo IN ('alta_melhorado', 'alta_curado', 'alta_a_pedido', 'alta_administrativa', 'transferencia',
                      'evasao', 'obito', 'permanencia');

UPDATE motivo_saida_hospitalar m
  JOIN desfecho_internacao d ON d.codigo = m.codigo
   SET m.desfecho_internacao_id = d.id, m.alterado_em = UTC_TIMESTAMP(3), m.versao = m.versao + 1
 WHERE m.desfecho_internacao_id IS NULL
   AND m.codigo IN ('alta_melhorado', 'alta_curado', 'alta_a_pedido', 'alta_administrativa', 'transferencia',
                    'evasao', 'obito', 'permanencia');
