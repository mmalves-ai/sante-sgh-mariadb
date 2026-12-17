SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'titular' AS valor_produto, 'Titular' AS rotulo
  UNION ALL SELECT 2 AS item, 'dependente' AS valor_produto, 'Dependente' AS rotulo
  UNION ALL SELECT 3 AS item, 'agregado' AS valor_produto, 'Agregado' AS rotulo
) d
-- prova de não copiar (ADR 0006, 1) de CDFAIXAETATP: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (tabela_preco_plano_faixa.tipo_beneficiario, tipo de beneficiário da variação por faixa etária; consumidora CDFAIXAETAVAR). Lista real conferida na imagem de referência (X-provas, 17/12): 1 Titular, 2 Dependente, 3 Agregado (não o tipo de modelo de faixa, que era o presumido).
-- A conferência do domínio contra o CHECK do modelo está em conector/testes/test_l8_13.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
