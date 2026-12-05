-- P10 P02 (F3.7, 06-FAT linha 45): a data do pagamento do RPA, gravada pela baixa que quita o título a pagar dele
-- (a situação passa a `pago`); o S-1210 do autônomo sai com ela. Idempotente.
ALTER TABLE rpa
  ADD COLUMN IF NOT EXISTS pago_em DATE NULL COMMENT 'Data do pagamento: a baixa que quitou o título a pagar do RPA' AFTER enviado_esocial_em;
