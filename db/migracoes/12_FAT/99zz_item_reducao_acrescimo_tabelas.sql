-- Sobras S8-E (09/12/2026): redução ou acréscimo do item da conta, separado do percentual de cobrança.
-- Na origem, o percentual do item é RELATIVO (0 = sem ajuste; -50 = via de acesso a 50%; +30 = acréscimo de urgência;
-- no material, o ajuste do preço sobre a referência) e já está aplicado no valor unitário: o total é quantidade x
-- unitário em praticamente todos os 4,3 milhões de itens. Gravá-lo em percentual_cobranca (que o domínio aplica por cima:
-- quantidade x unitário x percentual / 100) zerava 3,1 milhões de itens (percentual 0) e recusava 423 mil (negativos).
-- O item migrado fica com percentual_cobranca = 100 (o total já está no unitário) e o ajuste da origem nesta coluna,
-- como o fator de redução/acréscimo da guia TISS. Idempotente e válida em qualquer ordem.
ALTER TABLE conta_hospitalar_item
  ADD COLUMN IF NOT EXISTS percentual_reducao_acrescimo DECIMAL(9,4) NULL COMMENT 'Redução (negativo) ou acréscimo (positivo) já aplicado ao valor unitário: via de acesso, urgência, ajuste do preço sobre a referência' AFTER percentual_cobranca;
ALTER TABLE conta_hospitalar_item
  ADD CONSTRAINT IF NOT EXISTS ck_conta_hospitalar_item_reducao_acrescimo CHECK (percentual_reducao_acrescimo IS NULL OR percentual_reducao_acrescimo >= -100);
