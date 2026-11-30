-- Recusas da carga (rodada F, C2; rodada G, G1; precedente da decisão 72, 04_REC/99zz): o agendamento cirúrgico
-- MIGRADO pode entrar sem a sala (a sala citada não existe na origem: 39 agendas na ProntoCardio) e, com o convênio
-- não informado na origem (convênio 0: 2 agendas), sem a cobertura (tipo_cobertura nulo) e sem a fonte pagadora,
-- com os avisos agregados do conector (sala_nao_informada_na_origem, fonte_pagadora_nao_informada). Nada é
-- presumido: nem sala, nem cobertura convênio ou particular. Só relaxa no registro migrado (origem = 'migracao'); o
-- agendamento novo continua exigindo sala, início e duração para agendar, a cobertura e a fonte pagadora no
-- convênio (ck_agendamento_cirurgico_fonte volta a ser a de 01_tabelas.sql). Idempotente e válida em qualquer
-- ordem (ADR 0002): MODIFY repete a mesma definição e cada CHECK é apagado com IF EXISTS antes de recriado.
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_sala;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_sala CHECK (situacao IN ('solicitado','em_analise','reprovado','cancelado') OR (inicio_previsto_em IS NOT NULL AND duracao_prevista_minutos IS NOT NULL AND (sala_cirurgica_id IS NOT NULL OR origem = 'migracao')));
ALTER TABLE agendamento_cirurgico
  MODIFY COLUMN tipo_cobertura VARCHAR(30) NULL DEFAULT 'convenio' COMMENT 'Cobertura da cirurgia; nulo só no agendamento migrado sem o convênio na origem (não informado: o hospital completa)';
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_cobertura_migrada;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_cobertura_migrada CHECK (tipo_cobertura IS NOT NULL OR origem = 'migracao');
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_fonte;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_fonte CHECK (tipo_cobertura <> 'convenio' OR fonte_pagadora_id IS NOT NULL);
