-- PEP, mudanças de velocidade de infusão (rodada s10-fecho, frente V; 10/12/2026): exclusão lógica (ADR 0002, parte 2:
-- excluido_em). Sem ela, a linha de carga que a condição de hoje retira (a velocidade de uma solução que passou a item
-- de protocolo, gravada antes no principal) não tinha como sair: o motor deixava a pendência
-- destino_retirado_sem_exclusao e a linha antiga ficava viva, sem dono no controle (827 na ProntoCardio, com
-- velocidade 0). Com a coluna, o motor faz a exclusão lógica (nunca DELETE). Só para frente e idempotente. Sem gatilho.
ALTER TABLE prescricao_item_velocidade
  ADD COLUMN IF NOT EXISTS excluido_em DATETIME(3) NULL COMMENT 'Exclusão lógica: a mudança de velocidade deixou de valer (ex.: retirada pela carga quando a solução passou a item de protocolo)' AFTER alterado_por;
