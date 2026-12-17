SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'todos' AS valor_produto, 'Sim' AS rotulo
  UNION ALL SELECT 2 AS item, 'nenhum' AS valor_produto, 'Não' AS rotulo
  UNION ALL SELECT 3 AS item, 'so_titular' AS valor_produto, 'Somente titular(es)' AS rotulo
  UNION ALL SELECT 4 AS item, 'so_dependente' AS valor_produto, 'Somente dependente(s)' AS rotulo
) d
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'documento_emitido_operadora'
                 AND c.CONSTRAINT_NAME = 'ck_documento_emitido_operadora_exigencia'
                 AND LOCATE(CONCAT('''', d.valor_produto, ''''), c.CHECK_CLAUSE) > 0)
-- prova de não copiar (ADR 0006, 1) de CDPARDIGOBG: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (documento_emitido_operadora.exigencia_campos, obrigatoriedade do CPF do beneficiário, consumidora na origem CDPARAM.ID_CDPARDIGOBG_CPF). Lista real conferida na imagem de referência (X-provas, 17/12): 1 Sim = todos, 2 Não = nenhum, 3 Somente titular(es) = so_titular, 4 Somente dependente(s) = so_dependente.
-- A conferência do domínio contra o CHECK do modelo está em conector/testes/test_l8_13.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
