SELECT d.item, d.item, d.rotulo FROM (
  SELECT 0 AS item, 'nao_informada' AS valor_produto, 'Nao informada' AS rotulo
  UNION ALL SELECT 1 AS item, 'comercial' AS valor_produto, 'Somente horario comercial' AS rotulo
) d
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'empresa_fornecedora'
                 AND c.CONSTRAINT_NAME = 'ck_empresa_fornecedora_disponibilidade'
                 AND LOCATE(CONCAT('''', d.valor_produto, ''''), c.CHECK_CLAUSE) > 0)
-- prova de não copiar (ADR 0006, 1) de TBDISPON: lista real 0 Nao informada, 1 Somente horario comercial (rótulos sem
-- acento na origem). O item 0 só conta quando o domínio do produto (empresa_fornecedora.disponibilidade, CHECK vivo)
-- tiver 'nao_informada': hoje não tem, e a prova FALHA DE PROPÓSITO (1 faltando) até a decisão do domínio (valor
-- nao_informada ou nulo, com o de-para da TBFORNEC) ou a perda registrada. Não tirar o item 0 do SQL.
