SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'outra' AS valor_produto, 'Nenhum' AS rotulo
  UNION ALL SELECT 2 AS item, 'simples_remessa' AS valor_produto, 'Simples remessa' AS rotulo
  UNION ALL SELECT 3 AS item, 'venda' AS valor_produto, 'Venda de mercadoria' AS rotulo
) d
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'natureza_operacao'
                 AND c.CONSTRAINT_NAME = 'ck_natureza_operacao_finalidade'
                 AND LOCATE(CONCAT('''', d.valor_produto, ''''), c.CHECK_CLAUSE) > 0)
-- prova de não copiar (ADR 0006, 1) de TBTPNATOPENF: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (natureza_operacao.finalidade, mesmo de-para da consumidora TBNATOPE.ID_TBTPNATOPENF, valores.d/L8-12.tsv). Lista real conferida na imagem de referência (X-provas, 17/12): 1 Nenhum = outra, 2 Simples remessa = simples_remessa, 3 Venda de mercadoria = venda.
-- A conferência do domínio contra o CHECK do modelo está em conector/testes/test_l8_12.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
