-- O administrador da plataforma pode tudo e não tem conta de usuário no cliente: abrir um ciclo de certificação e
-- resolver uma tarefa do RH gravam sem usuário do cliente (a trilha de auditoria leva o login dele). Idempotente.
ALTER TABLE ciclo_certificacao
  MODIFY COLUMN aberto_por_usuario_id BIGINT UNSIGNED NULL COMMENT 'Nulo quando aberto pelo administrador da plataforma';
ALTER TABLE resolucao_tarefa_rh
  MODIFY COLUMN resolvido_por_usuario_id BIGINT UNSIGNED NULL COMMENT 'Nulo quando resolvida pelo administrador da plataforma';
