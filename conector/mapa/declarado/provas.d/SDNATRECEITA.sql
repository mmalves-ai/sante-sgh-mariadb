SELECT d.item, d.item, d.rotulo FROM (
  SELECT 0 AS item, 'nao_cumulativo' AS valor_produto, 'Receita de Natureza Não Cumulativa' AS rotulo
  UNION ALL SELECT 1 AS item, 'cumulativo' AS valor_produto, 'Receita de Natureza Cumulativa' AS rotulo
) d
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'apuracao_pis_cofins'
                 AND c.CONSTRAINT_NAME = 'ck_apuracao_pis_cofins_regime'
                 AND LOCATE(CONCAT('''', d.valor_produto, ''''), c.CHECK_CLAUSE) > 0)
-- prova de não copiar (ADR 0006, 1) de SDNATRECEITA: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (apuracao_pis_cofins.regime, regime do PIS/COFINS). Lista real conferida na imagem de referência (X-provas, 17/12): 0 Receita de Natureza Não Cumulativa = nao_cumulativo, 1 Receita de Natureza Cumulativa = cumulativo (códigos 0 e 1).
-- A conferência do domínio contra o CHECK do modelo está em conector/testes/test_l8_10.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
