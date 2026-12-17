SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'mensal' AS valor_produto, 'Mensal' AS rotulo
  UNION ALL SELECT 2 AS item, 'anual' AS valor_produto, 'Anual' AS rotulo
) d
WHERE EXISTS (SELECT 1 FROM information_schema.CHECK_CONSTRAINTS c
               WHERE c.CONSTRAINT_SCHEMA = DATABASE() AND c.TABLE_NAME = 'tributo'
                 AND c.CONSTRAINT_NAME = 'ck_tributo_forma_apuracao'
                 AND LOCATE(CONCAT('''', d.valor_produto, ''''), c.CHECK_CLAUSE) > 0)
-- prova de não copiar (ADR 0006, 1) de MFTPAPURACAO: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (tributo.forma_apuracao, periodicidade da apuração da contribuição sindical). Lista real conferida na imagem de referência (X-provas, 17/12): 1 Mensal, 2 Anual (não pagamento/emissão, que era o presumido).
-- O valor tem de existir no CHECK vivo do banco (guarda acima), a conferência contra as migrações está em conector/testes/test_l8_10.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
