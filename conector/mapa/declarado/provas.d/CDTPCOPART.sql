SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'nenhuma' AS valor_produto, 'Nenhum' AS rotulo
  UNION ALL SELECT 2 AS item, 'percentual' AS valor_produto, 'Percentual' AS rotulo
  UNION ALL SELECT 3 AS item, 'valor_fixo' AS valor_produto, 'Valor fixo' AS rotulo
) d
-- prova de não copiar (ADR 0006, 1) de CDTPCOPART: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (regra_coparticipacao.tipo_coparticipacao, tipo de coparticipação). Lista real conferida na imagem de referência (X-provas, 17/12): 1 Nenhum = nenhuma, 2 Percentual = percentual, 3 Valor fixo = valor_fixo.
-- A conferência do domínio contra o CHECK do modelo está em conector/testes/test_l8_13.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
