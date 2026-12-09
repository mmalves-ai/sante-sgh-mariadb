-- Sobras da carga (S8-D2, decisão N?): geração de grade migrada sem o início do período. A origem marca "sem data"
-- com 1899-12-30 no início do período gerado (4 gerações, contagem de 09/12); o fim, o pedido e a agenda existem.
-- Dado ausente provado (precedente da decisão 72): início nulo só no registro migrado; a geração nova continua
-- exigindo o início. Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS.
ALTER TABLE geracao_grade
  MODIFY periodo_inicio DATE NULL COMMENT 'Obrigatório, salvo no registro migrado (a origem não registrou o início)',
  DROP CONSTRAINT IF EXISTS ck_geracao_grade_inicio;
ALTER TABLE geracao_grade
  ADD CONSTRAINT ck_geracao_grade_inicio CHECK (periodo_inicio IS NOT NULL OR origem = 'migracao');
