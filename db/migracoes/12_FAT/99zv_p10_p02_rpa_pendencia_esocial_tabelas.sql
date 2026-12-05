-- P10-corr P02 (encontro de contas e estorno da baixa): a pendência do RPA no eSocial quando o pagamento dele é
-- desfeito depois de o S-1210 existir (regra rpaAoReabrirTitulo do domínio do repasse): descartar o S-1210 gerado e
-- não transmitido, ou retificar (ou excluir) o já transmitido. Nulo sem pendência. Idempotente.
ALTER TABLE rpa
  ADD COLUMN IF NOT EXISTS pendencia_esocial VARCHAR(30) NULL
    COMMENT 'Pendência no eSocial: o pagamento foi desfeito depois do S-1210 (descartar_s1210, retificar_s1210)'
    AFTER pago_em,
  ADD CONSTRAINT IF NOT EXISTS ck_rpa_pendencia_esocial
    CHECK (pendencia_esocial IS NULL OR pendencia_esocial IN ('descartar_s1210','retificar_s1210'));
