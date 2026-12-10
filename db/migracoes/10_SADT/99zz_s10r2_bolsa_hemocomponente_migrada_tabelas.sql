-- Cauda de recusas (S10-R2, decisão N?): bolsa de hemocomponente migrada sem o hemocomponente. Na origem da
-- ProntoCardio o cadastro de hemocomponentes está vazio (0 linhas) e a única bolsa traz uma sigla sem par (contagem de
-- 10/12). Dado ausente provado (precedente da decisão 72; o mesmo do ato cirúrgico sem sala, 08_CC/99zz_s9d): o
-- hemocomponente fica nulo só no registro migrado, com o aviso pai_inexistente do conector; a bolsa nova continua
-- exigindo o hemocomponente. Registro assistencial: nunca descartado, nada é presumido.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS.
ALTER TABLE bolsa_hemocomponente
  MODIFY hemocomponente_id BIGINT UNSIGNED NULL COMMENT 'Hemocomponente da bolsa; obrigatório, salvo no registro migrado sem ele na origem',
  DROP CONSTRAINT IF EXISTS ck_bolsa_hemocomponente_hemocomponente_informado;
ALTER TABLE bolsa_hemocomponente
  ADD CONSTRAINT ck_bolsa_hemocomponente_hemocomponente_informado CHECK (hemocomponente_id IS NOT NULL OR origem = 'migracao');
