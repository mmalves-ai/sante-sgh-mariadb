-- Cauda de recusas (S11-B, decisão N?): ocupação de leito migrada cuja internação não existe na origem. Na origem da
-- ProntoCardio, 2 períodos de leito (2020, com saída, leito válido) apontam para um número de internação que não existe
-- no cadastro de internações, nem em atendimento, nem nos números vizinhos (contagem de 11/12). É registro assistencial
-- órfão: nunca é descartado. Dado ausente provado (precedente da decisão 72; o mesmo do ato cirúrgico sem sala,
-- 08_CC/99zz_s9d): internação nula só no registro migrado, com o aviso pai_inexistente do conector aberto (o hospital
-- liga o período à internação certa); a ocupação nova continua exigindo a internação. Nada é presumido.
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS.
ALTER TABLE ocupacao_leito
  MODIFY internacao_id BIGINT UNSIGNED NULL COMMENT 'Internação do período; obrigatória, salvo no registro migrado cuja internação não existe na origem',
  DROP CONSTRAINT IF EXISTS ck_ocupacao_leito_internacao_informada;
ALTER TABLE ocupacao_leito
  ADD CONSTRAINT ck_ocupacao_leito_internacao_informada CHECK (internacao_id IS NOT NULL OR origem = 'migracao');
