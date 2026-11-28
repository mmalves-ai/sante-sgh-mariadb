-- Recusas da carga (fase 3, S2b): botão de relatório migrado sem relatório nem agrupamento
-- (pendência botao_sem_alvo, para o cliente ligar o relatório no painel).
-- Só relaxa no registro migrado (origem = 'migracao'); o dado novo continua com a regra. Idempotente e válida em
-- qualquer ordem (ADR 0002): MODIFY repetível, DROP CONSTRAINT IF EXISTS antes de recriar, ADD COLUMN IF NOT EXISTS.
ALTER TABLE relatorio_tela
  ADD COLUMN IF NOT EXISTS origem VARCHAR(20) NOT NULL DEFAULT 'sistema' COMMENT 'sistema, migracao ou integracao' AFTER ativo,
  DROP CONSTRAINT IF EXISTS ck_relatorio_tela_origem,
  DROP CONSTRAINT IF EXISTS ck_relatorio_tela_alvo;
ALTER TABLE relatorio_tela
  ADD CONSTRAINT ck_relatorio_tela_origem CHECK (origem IN ('sistema','migracao','integracao')),
  ADD CONSTRAINT ck_relatorio_tela_alvo CHECK ((relatorio_id IS NULL) <> (agrupamento_relatorio_id IS NULL) OR (origem = 'migracao' AND relatorio_id IS NULL AND agrupamento_relatorio_id IS NULL));
