-- Rodada J (J-15c; decisão 132, precedente da decisão 72): o componente de exame migrado sem nenhum valor na origem
-- (51.218 linhas de resultado com componente informado, sem valor numérico nem texto; 37.649 só com a referência, na
-- contagem de 05/12/2026) mostra que o componente foi pedido e não teve resultado. Descartar a linha perderia esse fato;
-- inventar um valor seria presunção. O registro migrado entra sem valor, com o aviso agregado
-- componente_sem_valor_na_origem; o resultado registrado pelo sistema ou pela integração continua exigindo valor.
-- Idempotente e válida em qualquer ordem (ADR 0002): o CHECK é apagado com IF EXISTS antes de recriado.
ALTER TABLE resultado_analito
  DROP CONSTRAINT IF EXISTS ck_resultado_analito_valor;
ALTER TABLE resultado_analito
  ADD CONSTRAINT ck_resultado_analito_valor CHECK (valor_numerico IS NOT NULL OR valor_texto IS NOT NULL OR resposta_padrao_id IS NOT NULL OR origem = 'migracao');
