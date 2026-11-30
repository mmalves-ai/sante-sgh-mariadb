-- Recusas da carga (rodada F, C2; precedente da decisão 72, 04_REC/99zz): o agendamento cirúrgico MIGRADO pode
-- entrar sem a sala (a sala citada não existe na origem: 39 agendas na ProntoCardio) e sem a fonte pagadora com a
-- cobertura convênio (convênio 0 = não informado na origem: 2 agendas), com o aviso agregado do conector
-- (sala_inexistente_na_origem, fonte_pagadora_nao_informada). Nada é presumido: nem sala, nem cobertura particular.
-- Só relaxa no registro migrado (origem = 'migracao'); o agendamento novo continua exigindo sala, início e duração
-- para agendar e a fonte pagadora no convênio. Idempotente e válida em qualquer ordem (ADR 0002): DROP IF EXISTS
-- antes de recriar, com a mesma regra de 01_tabelas.sql acrescida só da exceção do migrado.
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_sala;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_sala CHECK (situacao IN ('solicitado','em_analise','reprovado','cancelado') OR (sala_cirurgica_id IS NOT NULL AND inicio_previsto_em IS NOT NULL AND duracao_prevista_minutos IS NOT NULL) OR (origem = 'migracao' AND sala_cirurgica_id IS NULL AND inicio_previsto_em IS NOT NULL AND duracao_prevista_minutos IS NOT NULL));
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_fonte;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_fonte CHECK (tipo_cobertura <> 'convenio' OR fonte_pagadora_id IS NOT NULL OR origem = 'migracao');
