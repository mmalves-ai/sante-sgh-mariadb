-- Recusas da carga (fase 3, F15): conta bancária migrada encerrada a conferir. Lançamentos, saldos e saldos atuais da
-- origem apontam contas que não existem mais no cadastro da origem; a conta entra encerrada, com banco ou número
-- possivelmente sem par no catálogo, para o hospital conferir. Só relaxa no registro migrado (origem = 'migracao'); a
-- conta nova continua exigindo banco e número (salvo caixa e cartão). Idempotente e válida em qualquer ordem (ADR 0002).
ALTER TABLE conta_bancaria
  DROP CONSTRAINT IF EXISTS ck_conta_bancaria_dados_bancarios;
ALTER TABLE conta_bancaria
  ADD CONSTRAINT ck_conta_bancaria_dados_bancarios CHECK (tipo IN ('caixa','cartao') OR (banco_id IS NOT NULL AND numero_conta IS NOT NULL) OR origem = 'migracao');
