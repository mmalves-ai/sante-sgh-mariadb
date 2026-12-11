-- Cauda de recusas (S12-B2, decisão N?): agendamento cirúrgico MIGRADO cuja data na origem é a sentinela (1 de 5.265 na
-- ProntoCardio, contagem de 11/12: data 1899-12-30, sem situação na origem e sala 0). O conversor já troca a data
-- sentinela por nula com o aviso data_sentinela, e a situação entra 'nao_informada' (neutra, fora do mapa do bloco e
-- da fila do dia, V-D1). Dado ausente provado (decisão 72): o início previsto fica nulo só no registro migrado de
-- situação não informada; o agendamento novo continua exigindo início, sala e duração. Nada é presumido.
-- Nome 99zz_s12b2 (depois da 99zy) porque redefine o ck_agendamento_cirurgico_sala dela, mantendo tudo o que ela aceita.
-- Idempotente e válida em qualquer ordem (ADR 0002): o CHECK é apagado com IF EXISTS antes de recriado.
ALTER TABLE agendamento_cirurgico
  DROP CONSTRAINT IF EXISTS ck_agendamento_cirurgico_sala;
ALTER TABLE agendamento_cirurgico
  ADD CONSTRAINT ck_agendamento_cirurgico_sala CHECK (situacao IN ('solicitado','em_analise','reprovado','cancelado') OR (inicio_previsto_em IS NOT NULL AND ((sala_cirurgica_id IS NOT NULL AND duracao_prevista_minutos IS NOT NULL) OR origem = 'migracao')) OR (origem = 'migracao' AND situacao = 'nao_informada'));
