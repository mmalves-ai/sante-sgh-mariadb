-- Checklist de cirurgia segura (revisão das telas): o item do modelo guarda qual resposta pede atenção (exige a
-- observação e vira alerta no quadro do bloco), como "sim" em "O paciente tem alergia conhecida?". Sem a coluna, o
-- modelo cadastrado pelo hospital perdia o alerta. Só para frente e idempotente; as regras ficam no domínio.
ALTER TABLE item_checklist_cirurgia
  ADD COLUMN IF NOT EXISTS resposta_atencao VARCHAR(30) NULL COMMENT 'Resposta que exige a observação e vira alerta no quadro do bloco' AFTER aceita_nao_se_aplica;
ALTER TABLE item_checklist_cirurgia
  ADD CONSTRAINT IF NOT EXISTS ck_item_checklist_cirurgia_resposta_atencao CHECK (resposta_atencao IS NULL OR resposta_atencao IN ('sim', 'nao'));
