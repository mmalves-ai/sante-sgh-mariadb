-- Recusas da cauda (rodada L, L6, decisão L6-2; precedente das decisões 72 e 80): o agendamento cirúrgico MIGRADO sem
-- prontuário na origem (707 de 5.265 na ProntoCardio; o CPF dessas agendas é sentinela ou não confere com o nome)
-- entra sem o paciente, com o nome como a agenda o informou (paciente_informado) e o aviso
-- paciente_sem_cadastro_na_origem; o hospital liga ao cadastro. A duração zero na origem (12) entra nula, com o aviso
-- duracao_nao_informada_na_origem; de 1 a 4 minutos (14) entra como veio. Só relaxa no registro migrado
-- (origem = 'migracao'): o agendamento novo continua exigindo paciente (ou o pedido do portal), sala, início e duração
-- de 5 a 1440 minutos. Nome 99zy (não 99zv) porque redefine o ck_agendamento_cirurgico_sala da 99zx, que roda antes.
-- Idempotente e válida em qualquer ordem (ADR 0002): cada CHECK é apagado com IF EXISTS antes de recriado.
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_paciente;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_paciente CHECK (paciente_id IS NOT NULL OR (canal_solicitacao = 'portal' AND paciente_informado IS NOT NULL AND situacao IN ('solicitado','em_analise','reprovado','cancelado')) OR (origem = 'migracao' AND paciente_informado IS NOT NULL));
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_duracao;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_duracao CHECK (duracao_prevista_minutos IS NULL OR duracao_prevista_minutos BETWEEN 5 AND 1440 OR (origem = 'migracao' AND duracao_prevista_minutos BETWEEN 1 AND 1440));
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_sala;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_sala CHECK (situacao IN ('solicitado','em_analise','reprovado','cancelado') OR (inicio_previsto_em IS NOT NULL AND ((sala_cirurgica_id IS NOT NULL AND duracao_prevista_minutos IS NOT NULL) OR origem = 'migracao')));
