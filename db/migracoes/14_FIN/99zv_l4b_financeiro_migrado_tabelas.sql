-- Recusas da cauda L'4b (financeiro): o que a origem traz fora da regra do título, só no registro migrado
-- (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em qualquer ordem (ADR 0002):
-- ADD COLUMN IF NOT EXISTS e DROP CONSTRAINT IF EXISTS antes de recriar.
-- 1. Título a pagar lançado antes da emissão do documento (221 de 71.267 parcelas na origem: inclusão anterior à
--    emissão; 210 recusas no ensaio 8): as datas entram como a origem as tem, nada presumido.
ALTER TABLE titulo_pagar
  DROP CONSTRAINT IF EXISTS ck_titulo_pagar_datas;
ALTER TABLE titulo_pagar
  ADD CONSTRAINT ck_titulo_pagar_datas CHECK (data_lancamento >= data_emissao OR origem = 'migracao');
-- 2. Título e parcela a receber de valor zero (4 parcelas de 25.059 na origem, nenhuma recebida): o valor zero entra
--    como veio, só no migrado; negativo continua recusado.
ALTER TABLE titulo_receber
  DROP CONSTRAINT IF EXISTS ck_titulo_receber_valores;
ALTER TABLE titulo_receber
  ADD CONSTRAINT ck_titulo_receber_valores CHECK ((valor_bruto > 0 OR (origem = 'migracao' AND valor_bruto = 0)) AND valor_desconto >= 0 AND valor_acrescimo >= 0 AND valor_impostos >= 0 AND valor_liquido >= 0 AND valor_glosa >= 0 AND valor_glosa_aceita BETWEEN 0 AND valor_glosa AND valor_recebido >= 0);
ALTER TABLE parcela_receber
  ADD COLUMN IF NOT EXISTS sequencia_origem INT NULL COMMENT 'Só no migrado: parcela como a origem a numerou (repetida no mesmo título; a sequência foi renumerada)';
ALTER TABLE parcela_receber
  DROP CONSTRAINT IF EXISTS ck_parcela_receber_valores;
ALTER TABLE parcela_receber
  ADD CONSTRAINT ck_parcela_receber_valores CHECK ((valor > 0 OR (origem = 'migracao' AND valor = 0)) AND valor_desconto >= 0 AND valor_acrescimo >= 0 AND valor_juros >= 0 AND valor_multa >= 0 AND valor_glosa >= 0 AND valor_glosa_aceita >= 0 AND valor_glosa_aceita <= valor_glosa AND valor_recurso >= 0 AND valor_recebido >= 0 AND saldo >= 0);
-- 3. Ajuste de título de valor zero (6 de MFDESACR na origem, nenhum negativo): entra como veio, só no migrado.
ALTER TABLE ajuste_titulo
  DROP CONSTRAINT IF EXISTS ck_ajuste_titulo_valor;
ALTER TABLE ajuste_titulo
  ADD CONSTRAINT ck_ajuste_titulo_valor CHECK (valor > 0 OR (origem = 'migracao' AND valor = 0));
