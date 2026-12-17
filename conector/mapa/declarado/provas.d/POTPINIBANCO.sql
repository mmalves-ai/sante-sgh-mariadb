SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'zerado' AS valor_produto, 'Saldo Zerado' AS rotulo
  UNION ALL SELECT 2 AS item, 'residual_positivo' AS valor_produto, 'Saldo residual positivo, banco de horas período anterior' AS rotulo
  UNION ALL SELECT 3 AS item, 'residual_negativo' AS valor_produto, 'Saldo residual negativo, banco de horas período anterior' AS rotulo
  UNION ALL SELECT 4 AS item, 'residual_ambos' AS valor_produto, 'Saldo residual positivo/negativo, banco de horas período anterior' AS rotulo
) d
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'regra_banco_horas'
                 AND c.CONSTRAINT_NAME = 'ck_regra_banco_horas_inicio_ciclo'
                 AND LOCATE(CONCAT('''', d.valor_produto, ''''), c.CHECK_CLAUSE) > 0)
-- prova de não copiar (ADR 0006, 1) de POTPINIBANCO (L5-11): lista fixa do sistema de origem, conferida linha a linha por
-- código E rótulo, cada item tem o valor equivalente no domínio fixo do produto:
-- saldo do início do ciclo do banco de horas (regra_banco_horas.inicio_ciclo) (CHECK ck_regra_banco_horas_inicio_ciclo, a pertinência ao CHECK vivo é conferida no próprio SQL e nos testes da fatia). Lista real conferida na imagem de
-- referência (X-provas, 17/12): 1 zerado, 2 residual positivo, 3 residual negativo, 4 residual positivo/negativo do período anterior. Item novo, faltando ou rótulo diferente na origem = prova_nao_conferida
-- (alta), visível.
