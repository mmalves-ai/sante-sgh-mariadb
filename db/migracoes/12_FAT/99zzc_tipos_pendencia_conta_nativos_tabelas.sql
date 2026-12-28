-- Conta do paciente (revisão das telas): os tipos de pendência de fábrica, um por categoria. Sem eles, o cliente novo não
-- registra pendência em conta nenhuma: a lista da tela vem vazia e a gravação recusa.
-- O código é um nome, e não um número, para não se confundir com o tipo numerado que a carga traz do cadastro do hospital.
-- Só para frente e idempotente: a categoria que o hospital já tem fica como está, inclusive inativa.
INSERT IGNORE INTO tipo_pendencia_conta (codigo, descricao, categoria, controle, criado_em)
SELECT n.categoria, n.descricao, n.categoria, 'alerta', UTC_TIMESTAMP(3) FROM (
  SELECT 'diagnostico' AS categoria, 'Falta o diagnóstico' AS descricao UNION ALL
  SELECT 'assinatura' AS categoria, 'Falta assinatura' AS descricao UNION ALL
  SELECT 'guia_autorizacao' AS categoria, 'Falta guia ou autorização do convênio' AS descricao UNION ALL
  SELECT 'laudo' AS categoria, 'Falta laudo de exame' AS descricao UNION ALL
  SELECT 'documento' AS categoria, 'Falta documento do paciente' AS descricao UNION ALL
  SELECT 'prescricao' AS categoria, 'Falta prescrição' AS descricao UNION ALL
  SELECT 'outra' AS categoria, 'Outra pendência' AS descricao) n
 WHERE NOT EXISTS (SELECT 1 FROM tipo_pendencia_conta t WHERE t.categoria = n.categoria);
