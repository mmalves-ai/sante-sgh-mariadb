-- P10 (08-SGO L113, F7): idempotência do pedido público de credenciamento. A tela gera uma chave (aleatória, 16 a 80 caracteres) ao abrir a
-- confirmação e a repete nas novas tentativas (rede instável, duplo clique, resposta perdida); o servidor devolve o
-- pedido já gravado com a mesma chave, sem gravar de novo e sem contar nos limites de taxa. A chave é única no
-- estabelecimento (a corrida de duas tentativas iguais bate na chave única e volta o pedido da primeira). Pedidos
-- anteriores e os do portal com sessão ficam sem chave (NULL, várias permitidas pela chave única): nada é presumido.
-- Idempotente e válida em qualquer ordem (ADR 0002): ADD COLUMN/KEY IF NOT EXISTS.
ALTER TABLE pedido_web_prestador
  ADD COLUMN IF NOT EXISTS chave_idempotencia VARCHAR(80) NULL COMMENT 'Chave do pedido público gerada pela tela (aleatória); o mesmo pedido volta nas novas tentativas',
  ADD UNIQUE KEY IF NOT EXISTS uq_pedido_web_prestador_chave_idempotencia (estabelecimento_id, chave_idempotencia);
