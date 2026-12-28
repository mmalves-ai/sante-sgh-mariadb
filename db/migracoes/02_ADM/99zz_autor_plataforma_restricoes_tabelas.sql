-- O administrador da plataforma pode tudo e não tem conta de usuário no cliente: encerrar (ou alterar) a política do
-- segundo fator e cancelar uma versão da política de senha gravam sem usuário do cliente (a trilha de auditoria leva o
-- login dele, em dados.ator). A data e o motivo continuam obrigatórios. A aprovação da área no saneamento de acessos
-- segue exigindo uma pessoa do hospital (a API recusa a conta da plataforma com mensagem própria).
-- Idempotente (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE politica_segundo_fator
  MODIFY COLUMN encerrada_por_usuario_id BIGINT UNSIGNED NULL COMMENT 'Nulo quando encerrada pelo administrador da plataforma',
  DROP CONSTRAINT IF EXISTS ck_politica_segundo_fator_encerramento;
ALTER TABLE politica_segundo_fator
  ADD CONSTRAINT ck_politica_segundo_fator_encerramento CHECK (encerrada_em IS NULL OR motivo_encerramento IS NOT NULL);
ALTER TABLE politica_senha_versao
  MODIFY COLUMN cancelada_por_usuario_id BIGINT UNSIGNED NULL COMMENT 'Nulo quando cancelada pelo administrador da plataforma',
  DROP CONSTRAINT IF EXISTS ck_politica_senha_versao_cancelamento;
ALTER TABLE politica_senha_versao
  ADD CONSTRAINT ck_politica_senha_versao_cancelamento CHECK (situacao <> 'cancelada' OR (cancelada_em IS NOT NULL AND motivo_cancelamento IS NOT NULL));
