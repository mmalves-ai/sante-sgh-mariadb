-- Centro cirúrgico: o recurso da sala pedido no agendamento (vídeo, microscópio, arco…) passa a ser gravado pela
-- marcação. Ao agendar de novo uma cirurgia suspensa, o recurso que saiu do pedido fica inativo (nada é apagado).
-- Só para frente e idempotente (ADR 0002): ADD COLUMN IF NOT EXISTS.
ALTER TABLE agendamento_cirurgico_recurso
  ADD COLUMN IF NOT EXISTS ativo BOOLEAN NOT NULL DEFAULT TRUE COMMENT 'Falso quando o recurso saiu do pedido numa nova marcação';
