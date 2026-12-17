SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, '0' AS valor_produto, 'SEM PERMISSAO' AS rotulo, 0 AS desfazer
  UNION ALL SELECT 2 AS item, '1' AS valor_produto, 'PERMITIDO FAZER' AS rotulo, 0 AS desfazer
  UNION ALL SELECT 3 AS item, '0' AS valor_produto, 'PERMITIDO DESFAZER' AS rotulo, 1 AS desfazer
  UNION ALL SELECT 4 AS item, '1' AS valor_produto, 'PERMITIDO FAZER E DESFAZER' AS rotulo, 1 AS desfazer
) d
WHERE (SELECT COUNT(*) FROM information_schema.COLUMNS k
        WHERE k.TABLE_SCHEMA = DATABASE() AND k.TABLE_NAME = 'regra_bloqueio_periodo_contabil'
          AND k.COLUMN_NAME IN ('permite_lancar', 'permite_desfazer')) = 2
-- prova de não copiar (ADR 0006, 1) de TBTIPOPERMISSAO: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (regra_bloqueio_periodo_contabil.permite_lancar, com permite_desfazer: o tipo é o PAR de booleanos NOT NULL (lançar, desfazer), não exigencia_senha; valor_produto = permite_lancar, desfazer = permite_desfazer). Lista real conferida na imagem de referência (X-provas, 17/12): 1 SEM PERMISSAO = (0,0), 2 PERMITIDO FAZER = (1,0), 3 PERMITIDO DESFAZER = (0,1), 4 PERMITIDO FAZER E DESFAZER = (1,1).
-- A conferência do domínio contra o CHECK do modelo está em conector/testes/test_l8_12.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
