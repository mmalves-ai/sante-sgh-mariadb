-- Recusas da carga, rodada V (V-2, decisão 101 do dono, 01/12/2026): ato cirúrgico migrado sem horário de sala
-- coerente na origem. A origem não registra a entrada nem a saída da sala: o conector as deriva do menor e do maior
-- momento conhecido (anestesia e incisão), e a anestesia com início e fim '0000' é NÃO INFORMADA (nunca meia-noite).
-- O ato migrado cujo horário de sala não se prova entra com a entrada e a saída da sala vazias, com o aviso
-- horario_sala_nao_informado do conector; a tela mostra "não informado". Nenhum horário presumido (decisão 47;
-- precedente da decisão 72). O ato registrado no sistema continua exigindo os quatro horários quando realizado.
-- Só relaxa no registro migrado (origem = 'migracao'). Idempotente: DROP CONSTRAINT IF EXISTS antes de recriar.
ALTER TABLE ato_cirurgico
  DROP CONSTRAINT IF EXISTS ck_ato_cirurgico_realizado;
ALTER TABLE ato_cirurgico
  ADD CONSTRAINT ck_ato_cirurgico_realizado CHECK (
    situacao <> 'realizado'
    OR (entrada_sala_em IS NOT NULL AND inicio_cirurgia_em IS NOT NULL AND fim_cirurgia_em IS NOT NULL
        AND saida_sala_em IS NOT NULL)
    OR (origem = 'migracao' AND inicio_cirurgia_em IS NOT NULL AND fim_cirurgia_em IS NOT NULL));
