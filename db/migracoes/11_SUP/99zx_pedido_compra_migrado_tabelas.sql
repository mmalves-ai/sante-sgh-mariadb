-- Recusas da carga (fase 3, rodada F, C1, decisão 72): pedido de compra migrado sem a homologação e sem o fornecedor.
-- A origem não registra a data de homologação dos pedidos parcialmente recebidos e encerrados (o campo traz só a data
-- sentinela, que vira nula com o aviso agregado data_sentinela) e tem pedidos aguardando aprovação, parcialmente
-- recebidos e encerrados sem fornecedor no cabeçalho nem nos itens. Presumir a data da aprovação ou o fornecedor seria
-- inventar um fato (decisão 47): o pedido migrado entra com a coluna nula ("não informado") e o histórico de recebimento
-- continua pelas notas de entrada. Só relaxa no registro migrado (origem = 'migracao'); o pedido novo continua exigindo
-- a aprovação e o fornecedor. Idempotente e válida em qualquer ordem (ADR 0002): DROP CONSTRAINT IF EXISTS antes de
-- recriar.
ALTER TABLE pedido_compra DROP CONSTRAINT IF EXISTS ck_pedido_compra_aprovacao;
ALTER TABLE pedido_compra
  ADD CONSTRAINT ck_pedido_compra_aprovacao CHECK (situacao NOT IN ('aprovado','enviado','parcialmente_recebido','recebido','encerrado') OR aprovado_em IS NOT NULL OR origem = 'migracao');
ALTER TABLE pedido_compra DROP CONSTRAINT IF EXISTS ck_pedido_compra_fornecedor;
ALTER TABLE pedido_compra
  ADD CONSTRAINT ck_pedido_compra_fornecedor CHECK (empresa_fornecedora_id IS NOT NULL OR situacao IN ('rascunho','em_cotacao','cancelado') OR origem = 'migracao');
-- Rodada G (G1-6, decisão 83): item do pedido migrado sem produto nem serviço na origem (ITEM 0: 47 na ProntoCardio,
-- 7 com valor e 38 em pedidos com outros itens reais; não é lixo provado) entra com insumo e serviço nulos, só no
-- registro migrado, para ficarem a quantidade, o valor e a marca; o aviso item_sem_objeto_na_origem é do conector. O
-- item novo continua exigindo exatamente um dos dois.
ALTER TABLE pedido_compra_item DROP CONSTRAINT IF EXISTS ck_pedido_compra_item_objeto;
ALTER TABLE pedido_compra_item
  ADD CONSTRAINT ck_pedido_compra_item_objeto CHECK ((insumo_id IS NULL) <> (servico_contratavel_id IS NULL) OR (origem = 'migracao' AND insumo_id IS NULL AND servico_contratavel_id IS NULL));
