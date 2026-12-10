-- S10-Q3: o marcador do modelo de documento clínico que é formulário de gerenciamento de riscos assistenciais. O
-- histórico da segurança do paciente (contagem anual dos registros) conta os registros dos modelos marcados; o
-- produto nunca fixa o código do modelo de um hospital (ADR 0002): quem marca é o cliente, no cadastro do modelo.
-- Idempotente (ADD COLUMN IF NOT EXISTS).
ALTER TABLE modelo_documento_clinico
  ADD COLUMN IF NOT EXISTS gerenciamento_risco BOOLEAN NOT NULL DEFAULT FALSE
    COMMENT 'Formulário de gerenciamento de riscos assistenciais: conta no histórico da segurança do paciente';
