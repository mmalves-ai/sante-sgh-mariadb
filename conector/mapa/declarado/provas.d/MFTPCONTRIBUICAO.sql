SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'contribuicao_sindical' AS valor_produto, 'Contribuição Sindical Compulsória' AS rotulo
  UNION ALL SELECT 2 AS item, 'contribuicao_sindical' AS valor_produto, 'Contribuição Associativa' AS rotulo
  UNION ALL SELECT 3 AS item, 'contribuicao_sindical' AS valor_produto, 'Contribuição Assistencial' AS rotulo
  UNION ALL SELECT 4 AS item, 'contribuicao_sindical' AS valor_produto, 'Contribuição Confederativa' AS rotulo
) d
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'tributo_folha'
                 AND c.CONSTRAINT_NAME = 'ck_tributo_folha_tipo'
                 AND LOCATE(CONCAT('''', d.valor_produto, ''''), c.CHECK_CLAUSE) > 0)
-- prova de não copiar (ADR 0006, 1) de MFTPCONTRIBUICAO: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (tributo_folha.tipo, tributo contribuicao_sindical; o TIPO da contribuição é o do eSocial S-1300 tpContribSind 1 a 4, comparado pelo rótulo, domínio próprio pedido r5-6). Lista real conferida na imagem de referência (X-provas, 17/12): 1 a 4 com cada palavra em inicial maiúscula (compulsória, associativa, assistencial, confederativa).
-- O valor tem de existir no CHECK vivo do banco (guarda acima); a conferência contra as migrações está em conector/testes/test_l8_10.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
