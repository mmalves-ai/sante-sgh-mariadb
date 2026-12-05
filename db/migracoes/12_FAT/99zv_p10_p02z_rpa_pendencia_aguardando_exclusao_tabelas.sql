-- P10-resto-corr (esocial-copart): a pendência do RPA no eSocial ganha `aguardando_exclusao`: o S-3000 que exclui o
-- S-1210 foi gerado e a pendência só se resolve no aceite dele; rejeitado ou descartado, volta a `retificar_s1210`
-- (regras pendenciaRpaAoDesfazerS1210 e pendenciaRpaAoConcluirS3000 do domínio do repasse). E `enviar_s1210`: o
-- S-1210 foi excluído no eSocial (S-3000 aceito) com o RPA pago de novo: o pagamento novo vai num S-1210 novo (o
-- excluído não se retifica); a geração dele resolve a pendência. Idempotente.
ALTER TABLE rpa
  MODIFY COLUMN pendencia_esocial VARCHAR(30) NULL
    COMMENT 'Pendência no eSocial: o pagamento foi desfeito depois do S-1210 (descartar_s1210, retificar_s1210, aguardando_exclusao, enviar_s1210)';

ALTER TABLE rpa DROP CONSTRAINT IF EXISTS ck_rpa_pendencia_esocial;

ALTER TABLE rpa
  ADD CONSTRAINT IF NOT EXISTS ck_rpa_pendencia_esocial
    CHECK (pendencia_esocial IS NULL
           OR pendencia_esocial IN ('descartar_s1210','retificar_s1210','aguardando_exclusao','enviar_s1210'));
