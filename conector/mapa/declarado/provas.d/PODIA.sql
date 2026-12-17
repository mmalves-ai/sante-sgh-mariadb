SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'segunda' AS valor_produto, 'Segunda- Feira' AS rotulo
  UNION ALL SELECT 2 AS item, 'terca' AS valor_produto, 'Terça- Feira' AS rotulo
  UNION ALL SELECT 3 AS item, 'quarta' AS valor_produto, 'Quarta- Feira' AS rotulo
  UNION ALL SELECT 4 AS item, 'quinta' AS valor_produto, 'Quinta- Feira' AS rotulo
  UNION ALL SELECT 5 AS item, 'sexta' AS valor_produto, 'Sexta-Feira' AS rotulo
  UNION ALL SELECT 6 AS item, 'sabado' AS valor_produto, 'Sábado' AS rotulo
  UNION ALL SELECT 7 AS item, 'domingo' AS valor_produto, 'Domingo' AS rotulo
  UNION ALL SELECT 8 AS item, 'ciclo' AS valor_produto, 'Dia variável' AS rotulo
) d
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'horario_jornada'
                 AND c.CONSTRAINT_NAME = 'ck_horario_jornada_dia'
                 AND LOCATE(CONCAT('''', d.valor_produto, ''''), c.CHECK_CLAUSE) > 0)
-- prova de não copiar (ADR 0006, 1) de PODIA (L5-11): lista fixa do sistema de origem, conferida linha a linha por
-- código E rótulo, cada item tem o valor equivalente no domínio fixo do produto:
-- dia da jornada (horario_jornada.dia) (CHECK ck_horario_jornada_dia, a pertinência ao CHECK vivo é conferida no próprio SQL e nos testes da fatia). Lista real conferida na imagem de
-- referência (X-provas, 17/12): 1 segunda a 7 domingo; 8 Dia variável = ciclo (melhor estimativa, ADR 0007, 18: o consumidor POCICLO usa a lista). Item novo, faltando ou rótulo diferente na origem = prova_nao_conferida
-- (alta), visível.
