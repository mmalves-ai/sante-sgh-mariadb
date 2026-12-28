-- PEP (revisão das telas): os tipos de documento e as situações que o prontuário procura pela categoria. Sem eles, o
-- cliente novo não registra alergia, receita, atestado nem sumário de alta ("O cliente não tem tipo de documento clínico
-- ativo na categoria...") e nenhuma tela diz quais categorias cadastrar.
-- Só para frente e idempotente: a categoria que o hospital já tem fica como está, inclusive inativa.
INSERT IGNORE INTO tipo_documento_clinico (codigo, descricao, categoria, criado_em)
SELECT n.categoria, n.descricao, n.categoria, UTC_TIMESTAMP(3) FROM (
  SELECT 'evolucao' AS categoria, 'Evolução' AS descricao UNION ALL
  SELECT 'anamnese' AS categoria, 'Anamnese' AS descricao UNION ALL
  SELECT 'admissao' AS categoria, 'Admissão' AS descricao UNION ALL
  SELECT 'exame_fisico' AS categoria, 'Exame físico' AS descricao UNION ALL
  SELECT 'diagnostico' AS categoria, 'Diagnóstico' AS descricao UNION ALL
  SELECT 'prescricao' AS categoria, 'Prescrição' AS descricao UNION ALL
  SELECT 'sumario' AS categoria, 'Sumário de alta' AS descricao UNION ALL
  SELECT 'receita' AS categoria, 'Receita' AS descricao UNION ALL
  SELECT 'atestado' AS categoria, 'Atestado' AS descricao UNION ALL
  SELECT 'declaracao' AS categoria, 'Declaração' AS descricao UNION ALL
  SELECT 'laudo' AS categoria, 'Laudo' AS descricao UNION ALL
  SELECT 'termo' AS categoria, 'Termo de consentimento' AS descricao UNION ALL
  SELECT 'registro_cirurgico' AS categoria, 'Registro cirúrgico' AS descricao UNION ALL
  SELECT 'parecer' AS categoria, 'Parecer' AS descricao UNION ALL
  SELECT 'relatorio' AS categoria, 'Relatório' AS descricao UNION ALL
  SELECT 'outro' AS categoria, 'Outro documento' AS descricao) n
 WHERE NOT EXISTS (SELECT 1 FROM tipo_documento_clinico t WHERE t.categoria = n.categoria);

INSERT IGNORE INTO situacao_documento_prontuario (codigo, descricao, categoria, final, criado_em)
SELECT n.categoria, n.descricao, n.categoria, TRUE, UTC_TIMESTAMP(3) FROM (
  SELECT 'assinado' AS categoria, 'Assinado' AS descricao UNION ALL
  SELECT 'suspenso' AS categoria, 'Suspenso' AS descricao UNION ALL
  SELECT 'cancelado' AS categoria, 'Cancelado' AS descricao) n
 WHERE NOT EXISTS (SELECT 1 FROM situacao_documento_prontuario t WHERE t.categoria = n.categoria);
