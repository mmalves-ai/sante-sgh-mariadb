-- Rodada J (J-17): a referência impressa no laudo é texto legítimo e pode passar de 1.000 caracteres. Na origem
-- (contagem de 05/12/2026), 19 das 1.515 referências da época do exame passam de 1.000 caracteres (2 passam de 2.000,
-- nenhuma de 4.000), e 570 resultados do próprio exame as levam. Cortar perderia o texto que saiu no laudo; a coluna
-- passa a TEXT, como resultado_exame.referencia_texto (09_tabelas). Idempotente: MODIFY para o mesmo tipo não muda nada.
ALTER TABLE resultado_analito
  MODIFY COLUMN referencia_texto TEXT NULL COMMENT 'Valor de referência como impresso no laudo';
