-- Recusas da cauda (rodada L', L2): marcação de exame migrada cuja agenda a origem excluiu (na ProntoCardio, 133 de
-- 50.116 marcações sem agenda de exames pelo nome; as 133 têm o horário na origem, recriado com a agenda inativa).
-- Sem a agenda, a origem não guarda a duração reservada: ela fica nula só na marcação migrada, com o aviso
-- duracao_ausente do conector; nenhuma duração presumida (decisão 47; precedente da decisão 72). O domínio trata a
-- marcação sem duração como "duração não informada": não recebe itens (crítica de recursos) e ocupa só o próprio
-- horário. A marcação nova continua exigindo a duração.
-- Só relaxa no registro migrado (origem = 'migracao'). Idempotente e válida em qualquer ordem (ADR 0002): MODIFY
-- repetível, DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE marcacao_horario
  MODIFY COLUMN duracao_minutos SMALLINT UNSIGNED NULL COMMENT 'Duração reservada, já com o ajuste de tempo; nula só na marcação migrada sem a duração na origem',
  DROP CONSTRAINT IF EXISTS ck_marcacao_horario_duracao;
ALTER TABLE marcacao_horario
  ADD CONSTRAINT ck_marcacao_horario_duracao CHECK (
    (duracao_minutos IS NOT NULL AND duracao_minutos BETWEEN 1 AND 1440)
    OR (duracao_minutos IS NULL AND origem = 'migracao'));
