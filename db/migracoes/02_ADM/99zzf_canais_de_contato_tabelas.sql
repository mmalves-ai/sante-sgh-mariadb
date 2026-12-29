-- Administração: o meio de contato feito por uma pessoa (telefone, presencial, portal do médico externo) não é canal de
-- entrega do sistema. Como 'central', o despacho dos avisos registrava uma entrega por telefone que ninguém fez. O tipo
-- 'contato' separa os dois: vale na comunicação do resultado crítico e na busca ativa, e fica fora do despacho.
-- Só para frente e idempotente (ADR 0002): DROP CONSTRAINT IF EXISTS antes de recriar; a situação do canal não muda.
ALTER TABLE canal_notificacao
  DROP CONSTRAINT IF EXISTS ck_canal_notificacao_tipo_canal;
ALTER TABLE canal_notificacao
  ADD CONSTRAINT ck_canal_notificacao_tipo_canal CHECK (tipo_canal IN ('central','email','sms','whatsapp','push','painel','contato'));
UPDATE canal_notificacao SET tipo_canal = 'contato', alterado_em = UTC_TIMESTAMP(3), versao = versao + 1
 WHERE codigo IN ('telefone', 'presencial', 'portal_medico_externo') AND tipo_canal = 'central';
