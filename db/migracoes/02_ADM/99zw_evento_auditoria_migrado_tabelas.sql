-- Recusas da carga (fase 3, S2a): evento de auditoria migrado de login nunca cadastrado entra sem autor, com pendência (o autor dos demais vem do papel logado, pelo mapa). Só relaxa no registro migrado; no sistema a obrigatoriedade continua.
-- Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar, MODIFY repetível,
-- ADD COLUMN IF NOT EXISTS.

ALTER TABLE evento_auditoria DROP CONSTRAINT IF EXISTS ck_evento_auditoria_autor;
ALTER TABLE evento_auditoria
  ADD CONSTRAINT ck_evento_auditoria_autor CHECK (usuario_id IS NOT NULL OR conta_plataforma_id IS NOT NULL OR resultado <> 'sucesso' OR origem = 'migracao');
