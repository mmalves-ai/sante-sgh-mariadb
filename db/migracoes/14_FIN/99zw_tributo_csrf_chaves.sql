-- Recusas da carga (fase 3, S2b): tributo CSRF (contribuições retidas na fonte: PIS, COFINS e CSLL juntos), para a
-- alíquota de retenção migrada ligar ao tributo pelo código. Espelha db/sementes/14_financeiro.json (tributo) para o
-- cliente que já existe. Idempotente e válida em qualquer ordem (ADR 0002): só inclui o código que falta.
INSERT INTO tributo (codigo, descricao, esfera, forma_apuracao, incidencia, criado_em)
  SELECT 'CSRF', 'Contribuições retidas na fonte (PIS, COFINS e CSLL)', 'federal', 'por_pagamento', 'retido', UTC_TIMESTAMP(3) FROM DUAL
  WHERE NOT EXISTS (SELECT 1 FROM tributo WHERE codigo = 'CSRF');
