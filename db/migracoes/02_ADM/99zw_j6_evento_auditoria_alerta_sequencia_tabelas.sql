-- Rodada J (J-6): um evento de auditoria pode ter mais de 65.535 alertas. Medido na carga (execução 48): um único
-- evento da origem tem 553.113 alertas; a posição do alerta no evento (1..n, na ordem da origem) passava do limite
-- do SMALLINT UNSIGNED a partir do 65.536º (487.578 alertas recusados com 1264). O produto aceita alertas sem esse
-- limite: a sequencia passa a INT UNSIGNED para todos os registros (não é relaxamento de regra; a unicidade
-- (evento_auditoria_id, sequencia) continua).
-- Idempotente e válida em qualquer ordem (ADR 0002): MODIFY repetível.

ALTER TABLE evento_auditoria_alerta
  MODIFY COLUMN sequencia INT UNSIGNED NOT NULL
    COMMENT 'Posição do alerta no evento (1..n); um evento pode ter mais de 65.535 alertas';
