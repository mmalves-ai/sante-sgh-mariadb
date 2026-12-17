SELECT d.item, d.item, d.rotulo FROM (
  SELECT 1 AS item, 'mensal' AS valor_produto, 'Mensal' AS rotulo
  UNION ALL SELECT 2 AS item, 'anual' AS valor_produto, 'Anual' AS rotulo
) d
-- prova de não copiar (ADR 0006, 1) de MFTPAPURACAO: cada item da lista fixa da origem, por código E rótulo (NOME), tem o valor
-- equivalente no domínio do produto (tributo.forma_apuracao, periodicidade da apuração da contribuição sindical). Lista real conferida na imagem de referência (X-provas, 17/12): 1 Mensal, 2 Anual (não pagamento/emissão, que era o presumido).
-- A conferência do domínio contra o CHECK do modelo está em conector/testes/test_l8_10.py. Item novo ou removido, ou rótulo
-- trocado no mesmo código: prova_nao_conferida (alta), visível.
