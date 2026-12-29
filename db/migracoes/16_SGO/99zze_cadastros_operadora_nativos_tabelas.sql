-- Operadora (revisão das telas): os cadastros que o contrato, o protocolo, o cartão e a rede procuram pelo código ou pela
-- natureza. Sem eles, a operadora nova não inclui contrato, protocolo, segunda via nem prestador.
-- Só para frente e idempotente: o que o hospital já tem fica como está, inclusive inativo.
INSERT IGNORE INTO classificacao_plano (codigo, descricao, tipo_contratacao, criado_em)
  SELECT n.codigo, n.descricao, n.tipo_contratacao, UTC_TIMESTAMP(3) FROM (
    SELECT 'individual_familiar' AS codigo, 'Individual ou familiar' AS descricao, 'individual_familiar' AS tipo_contratacao
    UNION ALL SELECT 'coletivo_empresarial', 'Coletivo empresarial', 'coletivo_empresarial'
    UNION ALL SELECT 'coletivo_adesao', 'Coletivo por adesão', 'coletivo_adesao') n
   WHERE NOT EXISTS (SELECT 1 FROM classificacao_plano x WHERE x.tipo_contratacao <=> n.tipo_contratacao);

INSERT IGNORE INTO motivo_contato_beneficiario (codigo, descricao, tipo_contato, criado_em)
  SELECT n.codigo, n.descricao, n.tipo_contato, UTC_TIMESTAMP(3) FROM (
    SELECT 'informacao' AS codigo, 'Informação' AS descricao, 'informacao' AS tipo_contato
    UNION ALL SELECT 'solicitacao', 'Solicitação', 'solicitacao'
    UNION ALL SELECT 'reclamacao', 'Reclamação', 'reclamacao'
    UNION ALL SELECT 'denuncia', 'Denúncia', 'denuncia'
    UNION ALL SELECT 'elogio', 'Elogio', 'elogio'
    UNION ALL SELECT 'sugestao', 'Sugestão', 'sugestao') n
   WHERE NOT EXISTS (SELECT 1 FROM motivo_contato_beneficiario x WHERE x.tipo_contato <=> n.tipo_contato);

INSERT IGNORE INTO motivo_solicitacao_cartao (codigo, descricao, criado_em) VALUES
  ('perda', 'Perda ou extravio', UTC_TIMESTAMP(3)),
  ('roubo', 'Roubo ou furto', UTC_TIMESTAMP(3)),
  ('dano', 'Cartão danificado', UTC_TIMESTAMP(3)),
  ('alteracao_dados', 'Mudança de dados do beneficiário', UTC_TIMESTAMP(3));

INSERT IGNORE INTO situacao_movimento_rede (codigo, descricao, comunica_ans, ativa_prestador, criado_em) VALUES
  ('inclusao', 'Inclusão', TRUE, TRUE, UTC_TIMESTAMP(3)),
  ('alteracao', 'Alteração', TRUE, TRUE, UTC_TIMESTAMP(3)),
  ('exclusao', 'Exclusão', TRUE, FALSE, UTC_TIMESTAMP(3)),
  ('reinclusao', 'Reinclusão', TRUE, TRUE, UTC_TIMESTAMP(3));

-- Os vínculos com o titular que não estão entre os graus da recepção (99zzc_graus_parentesco_nativos).
INSERT IGNORE INTO grau_parentesco_dependente (codigo, descricao, tipo_beneficiario, criado_em) VALUES
  ('responsavel_legal', 'Responsável legal', 'agregado', UTC_TIMESTAMP(3));
